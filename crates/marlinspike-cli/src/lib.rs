//! High-speed CLI for Rowan CST mutations. JSON on stdout; JSON errors on stderr.

use std::ffi::OsString;
use std::fs;
use std::io::{self, Write};
use std::path::{Path, PathBuf};

use clap::{ColorChoice, Parser, Subcommand, ValueEnum};
use marlinspike_core::{
    find_vault_root, record_file_in_manifest, replace_transclusion_at_offset, scan_vault_changes,
    toggle_task_in_vault, write_atomic, ChangeRecord, FsError, TaskState, TransclusionError,
    VaultError, VaultManifest,
};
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
            Self::Fs(_) | Self::Io(_) => "io",
        }
    }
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
            command: TaskCommand::Toggle {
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
            command: TransclusionCommand::Replace {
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
    }
    Ok(())
}

fn transclusion_replace(
    file: &Path,
    offset: usize,
    content: &str,
) -> Result<ChangeRecord, CliError> {
    let bytes = fs::read(file)?;
    let source = String::from_utf8(bytes)
        .map_err(|_| CliError::InvalidUtf8(file.display().to_string()))?;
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
