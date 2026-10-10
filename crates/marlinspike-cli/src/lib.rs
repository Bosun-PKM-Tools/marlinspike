//! High-speed CLI for Rowan CST mutations. JSON on stdout; JSON errors on stderr.

use std::ffi::OsString;
use std::fs;
use std::io::{self, Read, Write};
use std::path::{Component, Path, PathBuf};

use clap::{ColorChoice, Parser, Subcommand, ValueEnum};
use marlinspike_core::{
    apply_batch_mutations_to_path, find_vault_root, record_file_in_manifest,
    replace_transclusion_at_offset, scan_vault_changes, toggle_task_in_vault, write_atomic,
    BatchError, ChangeRecord, FsError, Operation, TaskState, TransclusionError, VaultError,
    VaultManifest,
};
use serde::Deserialize;
use serde_json::{json, Value};
use thiserror::Error;

#[derive(Debug, Parser)]
#[command(
    name = "marlinspike",
    color = ColorChoice::Never,
    disable_help_subcommand = true
)]
struct Cli {
    #[command(subcommand)]
    command: Command,
}

#[derive(Debug, Subcommand)]
enum Command {
    /// Task checkbox CST surgery.
    Task {
        #[command(subcommand)]
        command: TaskCommand,
    },
    /// Transclusion block CST surgery.
    Transclusion {
        #[command(subcommand)]
        command: TransclusionCommand,
    },
    /// Vault state-manifest operations.
    Vault {
        #[command(subcommand)]
        command: VaultCommand,
    },
    /// Multi-op CST batch surgery (single parse pass).
    Cst {
        #[command(subcommand)]
        command: CstCommand,
    },
}

#[derive(Debug, Subcommand)]
enum CstCommand {
    /// Apply a JSON array of edits (task toggle / transclusion replace) atomically.
    Batch {
        #[arg(long)]
        vault: PathBuf,
        #[arg(long)]
        file: PathBuf,
        /// JSON array of edit ops. If omitted, the array is read from stdin.
        #[arg(long)]
        edits: Option<String>,
    },
}

#[derive(Debug, Subcommand)]
enum TaskCommand {
    /// Toggle a task checkbox and patch `.bosun/state.json`.
    Toggle {
        #[arg(long)]
        vault: PathBuf,
        #[arg(long)]
        file: PathBuf,
        #[arg(long)]
        offset: usize,
        #[arg(long)]
        state: CliTaskState,
    },
}

#[derive(Debug, Subcommand)]
enum TransclusionCommand {
    /// Replace the transclusion covering `--offset` and patch `.bosun/state.json`.
    Replace {
        #[arg(long)]
        file: PathBuf,
        #[arg(long)]
        offset: usize,
        #[arg(long)]
        content: String,
    },
}

#[derive(Debug, Subcommand)]
enum VaultCommand {
    /// Scan vault files and atomically rewrite `.bosun/state.json`.
    Scan {
        #[arg(long)]
        vault: PathBuf,
    },
}

#[derive(Debug, Clone, Copy, ValueEnum)]
enum CliTaskState {
    Todo,
    Done,
    #[value(name = "in-progress")]
    InProgress,
    #[value(alias = "cancelled")]
    Canceled,
    Blocked,
}

impl From<CliTaskState> for TaskState {
    fn from(value: CliTaskState) -> Self {
        match value {
            CliTaskState::Todo => TaskState::Unchecked,
            CliTaskState::Done => TaskState::Completed,
            CliTaskState::InProgress => TaskState::InProgress,
            CliTaskState::Canceled => TaskState::Cancelled,
            CliTaskState::Blocked => TaskState::Blocked,
        }
    }
}

#[derive(Debug, Error)]
pub enum CliError {
    #[error("{0}")]
    Usage(String),
    #[error(transparent)]
    Vault(#[from] VaultError),
    #[error(transparent)]
    Transclusion(#[from] TransclusionError),
    #[error(transparent)]
    Batch(#[from] BatchError),
    #[error(transparent)]
    Fs(#[from] FsError),
    #[error(transparent)]
    Io(#[from] io::Error),
    #[error("note is not valid UTF-8: {0}")]
    InvalidUtf8(String),
    #[error("path is outside the vault root: {0}")]
    PathEscape(String),
}

impl CliError {
    fn code(&self) -> &'static str {
        match self {
            Self::Usage(_) => "usage",
            Self::Vault(VaultError::Syntax(_)) => "syntax",
            Self::Vault(VaultError::PathEscape(_)) | Self::PathEscape(_) => "path",
            Self::Vault(VaultError::InvalidUtf8(_)) | Self::InvalidUtf8(_) => "utf8",
            Self::Vault(_) => "vault",
            Self::Transclusion(_) => "transclusion",
            Self::Batch(BatchError::Task(_)) => "syntax",
            Self::Batch(BatchError::Transclusion(_)) => "transclusion",
            Self::Batch(BatchError::Io(_)) => "io",
            Self::Batch(_) => "batch",
            Self::Fs(_) | Self::Io(_) => "io",
        }
    }
}

#[derive(Debug, Deserialize)]
#[serde(tag = "op", rename_all = "snake_case")]
enum EditInstruction {
    ToggleTask {
        offset: usize,
        state: String,
    },
    ReplaceTransclusion {
        offset: usize,
        content: String,
    },
    /// Raw span splice. Accepted for forward compatibility; requires CST-safe content.
    ReplaceText {
        start: usize,
        end: usize,
        content: String,
    },
}

/// Parse argv and run a subcommand. `0` on success (including `--help`).
pub fn run<I, T>(args: I) -> Result<i32, CliError>
where
    I: IntoIterator<Item = T>,
    T: Into<OsString> + Clone,
{
    match Cli::try_parse_from(args) {
        Ok(cli) => {
            dispatch(cli)?;
            Ok(0)
        }
        Err(err) => {
            if err.kind() == clap::error::ErrorKind::DisplayHelp
                || err.kind() == clap::error::ErrorKind::DisplayVersion
            {
                let _ = err.print();
                Ok(0)
            } else {
                Err(CliError::Usage(err.to_string().trim().to_string()))
            }
        }
    }
}

pub fn write_error(err: &CliError) {
    let payload = json!({
        "error": {
            "code": err.code(),
            "message": err.to_string(),
        }
    });
    let _ = writeln!(io::stderr(), "{payload}");
}

fn dispatch(cli: Cli) -> Result<(), CliError> {
    match cli.command {
        Command::Task {
            command:
                TaskCommand::Toggle {
                    vault,
                    file,
                    offset,
                    state,
                },
        } => {
            let rec = toggle_task_in_vault(&vault, &file, offset, state.into())?;
            write_json(&change_json(&rec))?;
        }
        Command::Transclusion {
            command:
                TransclusionCommand::Replace {
                    file,
                    offset,
                    content,
                },
        } => {
            let rec = transclusion_replace(&file, offset, &content)?;
            write_json(&change_json(&rec))?;
        }
        Command::Vault {
            command: VaultCommand::Scan { vault },
        } => {
            write_json(&vault_scan(&vault)?)?;
        }
        Command::Cst {
            command: CstCommand::Batch { vault, file, edits },
        } => {
            let rec = cst_batch(&vault, &file, edits.as_deref())?;
            write_json(&change_json(&rec))?;
        }
    }
    Ok(())
}

fn cst_batch(
    vault: &Path,
    rel_path: &Path,
    edits_arg: Option<&str>,
) -> Result<ChangeRecord, CliError> {
    let raw = match edits_arg {
        Some(s) => s.to_string(),
        None => {
            let mut buf = String::new();
            io::stdin().read_to_string(&mut buf)?;
            buf
        }
    };
    let ops = parse_edit_operations(&raw)?;
    let abs_path = resolve_rel_in_vault(vault, rel_path)?;
    let bytes = fs::read(&abs_path)?;
    let source = String::from_utf8(bytes)
        .map_err(|_| CliError::InvalidUtf8(abs_path.display().to_string()))?;
    let updated = apply_batch_mutations_to_path(&source, &ops, &abs_path)?;
    Ok(record_file_in_manifest(
        vault,
        rel_path,
        updated.as_bytes(),
    )?)
}

fn parse_edit_operations(raw: &str) -> Result<Vec<Operation>, CliError> {
    let trimmed = raw.trim();
    if trimmed.is_empty() {
        return Err(CliError::Usage(
            "edits JSON array is required via --edits or stdin".into(),
        ));
    }
    let instructions: Vec<EditInstruction> = serde_json::from_str(trimmed)
        .map_err(|e| CliError::Usage(format!("invalid edits JSON: {e}")))?;
    let mut ops = Vec::with_capacity(instructions.len());
    for insn in instructions {
        ops.push(instruction_to_operation(insn)?);
    }
    Ok(ops)
}

fn instruction_to_operation(insn: EditInstruction) -> Result<Operation, CliError> {
    match insn {
        EditInstruction::ToggleTask { offset, state } => Ok(Operation::ToggleTask {
            byte_offset: offset,
            target: parse_task_state(&state)?,
        }),
        EditInstruction::ReplaceTransclusion { offset, content } => {
            Ok(Operation::ReplaceTransclusion {
                byte_offset: offset,
                new_block: content,
            })
        }
        EditInstruction::ReplaceText {
            start,
            end,
            content,
        } => Ok(Operation::ReplaceText {
            start,
            end,
            content,
        }),
    }
}

fn parse_task_state(raw: &str) -> Result<TaskState, CliError> {
    match raw {
        "todo" => Ok(TaskState::Unchecked),
        "done" => Ok(TaskState::Completed),
        "in-progress" | "in_progress" => Ok(TaskState::InProgress),
        "canceled" | "cancelled" => Ok(TaskState::Cancelled),
        "blocked" => Ok(TaskState::Blocked),
        other => Err(CliError::Usage(format!(
            "unknown task state {other:?}; expected todo|done|in-progress|canceled|blocked"
        ))),
    }
}

fn resolve_rel_in_vault(vault: &Path, rel_path: &Path) -> Result<PathBuf, CliError> {
    if rel_path.as_os_str().is_empty() || rel_path.is_absolute() {
        return Err(CliError::PathEscape(rel_path.display().to_string()));
    }
    for component in rel_path.components() {
        if !matches!(component, Component::Normal(_)) {
            return Err(CliError::PathEscape(rel_path.display().to_string()));
        }
    }
    Ok(vault.join(rel_path))
}

fn transclusion_replace(
    file: &Path,
    offset: usize,
    content: &str,
) -> Result<ChangeRecord, CliError> {
    let bytes = fs::read(file)?;
    let source =
        String::from_utf8(bytes).map_err(|_| CliError::InvalidUtf8(file.display().to_string()))?;
    let updated = replace_transclusion_at_offset(&source, offset, content)?;
    write_atomic(file, updated.as_bytes())?;

    let vault = find_vault_root(file).unwrap_or_else(|| {
        file.parent()
            .map(Path::to_path_buf)
            .unwrap_or_else(|| PathBuf::from("."))
    });
    let rel = rel_in_vault(&vault, file)?;
    Ok(record_file_in_manifest(&vault, &rel, updated.as_bytes())?)
}

fn vault_scan(vault: &Path) -> Result<Value, CliError> {
    let state_path = vault.join(".bosun/state.json");
    let previous = match fs::read(&state_path) {
        Ok(bytes) => Some(VaultManifest::from_slice(&bytes)?),
        Err(err) if err.kind() == io::ErrorKind::NotFound => None,
        Err(err) => return Err(err.into()),
    };
    let changes = scan_vault_changes(vault, previous.as_ref())?;
    write_atomic(&state_path, &changes.manifest.to_vec()?)?;
    Ok(json!({
        "ok": true,
        "added": changes.added,
        "modified": changes.modified,
        "unchanged": changes.unchanged,
        "tombstoned": changes.tombstoned,
    }))
}

fn rel_in_vault(vault: &Path, file: &Path) -> Result<PathBuf, CliError> {
    let file_abs = if file.is_absolute() {
        file.to_path_buf()
    } else {
        std::env::current_dir()?.join(file)
    };
    let vault_abs = if vault.is_absolute() {
        vault.to_path_buf()
    } else {
        std::env::current_dir()?.join(vault)
    };
    file_abs
        .strip_prefix(&vault_abs)
        .map(Path::to_path_buf)
        .map_err(|_| CliError::PathEscape(file.display().to_string()))
}

fn change_json(rec: &ChangeRecord) -> Value {
    json!({
        "ok": true,
        "path": rec.path,
        "mtime_ns": rec.record.mtime_ns,
        "size": rec.record.size,
        "sha256": rec.record.sha256,
        "tombstone": rec.record.is_tombstone,
    })
}

fn write_json(value: &Value) -> Result<(), CliError> {
    let mut stdout = io::stdout().lock();
    serde_json::to_writer(&mut stdout, value).map_err(FsError::from)?;
    stdout.write_all(b"\n")?;
    stdout.flush()?;
    Ok(())
}

/// Process entry: JSON errors on stderr, never panics on library failures.
pub fn main_entry() -> i32 {
    match run(std::env::args_os()) {
        Ok(code) => code,
        Err(err) => {
            write_error(&err);
            1
        }
    }
}
