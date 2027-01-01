//! Typed `propose_splice` payloads and dry-run unified patch emission.
//!
//! All mutations are backed by Rowan CST splicing and emit dry-run unified
//! patches targeting `proposals/` branches without writing to disk.

use marlinspike_ast::{apply_frontmatter_patch, parse, PatchError};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use thiserror::Error;

use crate::cst::{replace_range, text_range, RangeEditError};
use crate::tasks::{toggle_task_state, MutationError, TaskState};

/// Policy governing `propose_splice` execution.
#[derive(Debug, Clone, PartialEq, Eq, Default, Serialize, Deserialize)]
pub struct SplicePolicy {
    /// Vault-relative directory prefixes allowed for `create_note`.
    pub allowlisted_dirs: Vec<String>,
}

impl SplicePolicy {
    /// Build a policy from an iterator of allowlisted relative directories.
    pub fn with_allowlisted_dirs<I, S>(dirs: I) -> Self
    where
        I: IntoIterator<Item = S>,
        S: Into<String>,
    {
        Self {
            allowlisted_dirs: dirs.into_iter().map(Into::into).collect(),
        }
    }
}

/// Typed request envelope for `propose_splice`.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ProposeSpliceRequest {
    /// Target proposal branch, required to start with `proposals/`.
    pub target_branch: String,
    /// Vault-relative note path using `/` separators.
    pub note_path: String,
    /// Typed CST splice payload.
    pub payload: ProposeSplicePayload,
}

/// Typed `propose_splice` operation payloads.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum ProposeSplicePayload {
    /// Toggle a Trice 5-state checklist item at `byte_offset`.
    ToggleChecklistItem {
        byte_offset: usize,
        target_state: TaskState,
    },
    /// Apply a JSON object patch to YAML frontmatter.
    PatchFrontmatter { patch: Value },
    /// Append a maintenance log entry, optionally under a Markdown heading.
    AppendMaintenanceLog {
        #[serde(default)]
        section_heading: Option<String>,
        entry: String,
    },
    /// Create a new note inside an allowlisted directory.
    CreateNote { content: String },
}

/// Dry-run unified patch emitted by `propose_splice`.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ProposedSplicePatch {
    /// Validated `proposals/` target branch.
    pub target_branch: String,
    /// Normalized vault-relative note path.
    pub note_path: String,
    /// Always `true`: `propose_splice` never writes to disk.
    pub dry_run: bool,
    /// Unified diff targeting `target_branch`.
    pub unified_diff: String,
    /// In-memory post-splice note content.
    pub proposed_content: String,
}

/// Errors raised while validating or splicing a `propose_splice` request.
#[derive(Debug, Error, Clone, PartialEq, Eq)]
pub enum ProposeSpliceError {
    #[error("target branch must start with 'proposals/': {0}")]
    InvalidProposalBranch(String),
    #[error("invalid vault-relative note path: {0}")]
    InvalidNotePath(String),
    #[error("directory is not allowlisted for create_note: {0}")]
    DirectoryNotAllowlisted(String),
    #[error("note already exists for create_note: {0}")]
    NoteAlreadyExists(String),
    #[error("source content required for splice on existing note: {0}")]
    MissingSource(String),
    #[error("maintenance log entry must not be empty")]
    EmptyLogEntry,
    #[error("maintenance log section heading not found: {0}")]
    SectionNotFound(String),
    #[error("CST lossless round-trip invariant violated")]
    InvariantViolation,
    #[error(transparent)]
    Task(#[from] MutationError),
    #[error(transparent)]
    Frontmatter(#[from] PatchError),
    #[error(transparent)]
    RangeEdit(#[from] RangeEditError),
}

/// Validate `request` and emit a dry-run unified patch targeting a `proposals/`
/// branch. Never writes to disk.
pub fn propose_splice(
    request: &ProposeSpliceRequest,
    source: Option<&str>,
    policy: &SplicePolicy,
) -> Result<ProposedSplicePatch, ProposeSpliceError> {
    validate_proposal_branch(&request.target_branch)?;
    let note_path = normalize_relative_path(&request.note_path)?;

    match &request.payload {
        ProposeSplicePayload::ToggleChecklistItem {
            byte_offset,
            target_state,
        } => {
            let original = source
                .ok_or_else(|| ProposeSpliceError::MissingSource(note_path.clone()))?;
            let updated = toggle_task_state(original, *byte_offset, *target_state)?;
            verify_cst_roundtrip(&updated)?;
            let unified_diff = emit_unified_diff(&note_path, Some(original), &updated);
            Ok(ProposedSplicePatch {
                target_branch: request.target_branch.clone(),
                note_path,
                dry_run: true,
                unified_diff,
                proposed_content: updated,
            })
        }
        ProposeSplicePayload::PatchFrontmatter { patch } => {
            let original = source
                .ok_or_else(|| ProposeSpliceError::MissingSource(note_path.clone()))?;
            let updated = apply_frontmatter_patch(original, patch)?;
            verify_cst_roundtrip(&updated)?;
            let unified_diff = emit_unified_diff(&note_path, Some(original), &updated);
            Ok(ProposedSplicePatch {
                target_branch: request.target_branch.clone(),
                note_path,
                dry_run: true,
                unified_diff,
                proposed_content: updated,
            })
        }
        ProposeSplicePayload::AppendMaintenanceLog {
            section_heading,
            entry,
        } => {
            let original = source
                .ok_or_else(|| ProposeSpliceError::MissingSource(note_path.clone()))?;
            let updated =
                append_maintenance_log_cst(original, section_heading.as_deref(), entry)?;
            verify_cst_roundtrip(&updated)?;
            let unified_diff = emit_unified_diff(&note_path, Some(original), &updated);
            Ok(ProposedSplicePatch {
                target_branch: request.target_branch.clone(),
                note_path,
                dry_run: true,
                unified_diff,
                proposed_content: updated,
            })
        }
        ProposeSplicePayload::CreateNote { content } => {
            if source.is_some() {
                return Err(ProposeSpliceError::NoteAlreadyExists(note_path));
            }
            ensure_allowlisted(&note_path, policy)?;
            verify_cst_roundtrip(content)?;
            let unified_diff = emit_unified_diff(&note_path, None, content);
            Ok(ProposedSplicePatch {
                target_branch: request.target_branch.clone(),
                note_path,
                dry_run: true,
                unified_diff,
                proposed_content: content.clone(),
            })
        }
    }
}

fn validate_proposal_branch(branch: &str) -> Result<(), ProposeSpliceError> {
    let Some(suffix) = branch.strip_prefix("proposals/") else {
        return Err(ProposeSpliceError::InvalidProposalBranch(branch.to_string()));
    };
    if suffix.is_empty()
        || suffix.starts_with('/')
        || suffix.ends_with('/')
        || suffix.ends_with(".lock")
        || suffix.contains("..")
        || suffix.contains("//")
        || suffix.contains('\\')
        || suffix.chars().any(|c| c.is_whitespace() || c.is_control())
    {
        return Err(ProposeSpliceError::InvalidProposalBranch(branch.to_string()));
    }
    Ok(())
}

fn normalize_relative_path(raw: &str) -> Result<String, ProposeSpliceError> {
    if raw.is_empty()
        || raw.starts_with('/')
        || raw.starts_with('\\')
        || raw.contains('\\')
        || raw.contains('\0')
    {
        return Err(ProposeSpliceError::InvalidNotePath(raw.to_string()));
    }
    let bytes = raw.as_bytes();
    if bytes.len() >= 2 && bytes[0].is_ascii_alphabetic() && bytes[1] == b':' {
        return Err(ProposeSpliceError::InvalidNotePath(raw.to_string()));
    }
    let mut parts = Vec::new();
    for seg in raw.split('/') {
        if seg.is_empty() || seg == "." || seg == ".." {
            return Err(ProposeSpliceError::InvalidNotePath(raw.to_string()));
        }
        parts.push(seg);
    }
    if matches!(parts.first().copied(), Some(".git" | ".bosun")) {
        return Err(ProposeSpliceError::InvalidNotePath(raw.to_string()));
    }
    Ok(parts.join("/"))
}

fn ensure_allowlisted(note_path: &str, policy: &SplicePolicy) -> Result<(), ProposeSpliceError> {
    let allowed = policy.allowlisted_dirs.iter().any(|dir| {
        let trimmed = dir.trim_matches('/');
        if trimmed.is_empty() {
            return false;
        }
        if let Ok(norm_dir) = normalize_relative_path(trimmed) {
            note_path.starts_with(&format!("{norm_dir}/"))
        } else {
            false
        }
    });
    if !allowed {
        return Err(ProposeSpliceError::DirectoryNotAllowlisted(
            note_path.to_string(),
        ));
    }
    Ok(())
}

fn verify_cst_roundtrip(text: &str) -> Result<(), ProposeSpliceError> {
    let root = parse(text).syntax();
    if root.text().to_string() != text {
        return Err(ProposeSpliceError::InvariantViolation);
    }
    Ok(())
}

fn append_maintenance_log_cst(
    source: &str,
    section_heading: Option<&str>,
    entry: &str,
) -> Result<String, ProposeSpliceError> {
    let trimmed_entry = entry.trim_matches(|c| c == '\r' || c == '\n');
    if trimmed_entry.trim().is_empty() {
        return Err(ProposeSpliceError::EmptyLogEntry);
    }

    let eol = if source.contains("\r\n") { "\r\n" } else { "\n" };
    let root = parse(source).syntax();

    let insert_offset = match section_heading {
        Some(heading) => find_section_insert_offset(source, heading)?,
        None => source.len(),
    };

    let needs_leading_eol = insert_offset > 0 && !source[..insert_offset].ends_with('\n');
    let mut insertion = String::new();
    if needs_leading_eol {
        insertion.push_str(eol);
    }
    insertion.push_str(trimmed_entry);
    if insert_offset < source.len() || source.ends_with('\n') || source.is_empty() {
        insertion.push_str(eol);
    }

    let new_root = replace_range(&root, text_range(insert_offset, insert_offset), &insertion)?;
    Ok(new_root.text().to_string())
}

fn find_section_insert_offset(source: &str, heading: &str) -> Result<usize, ProposeSpliceError> {
    let target = parse_heading_line(heading.trim())
        .map(|(lvl, title)| (Some(lvl), title.to_string()))
        .unwrap_or_else(|| (None, heading.trim().to_string()));

    let mut offset = 0usize;
    let mut found_level: Option<usize> = None;
    let mut section_end = source.len();

    for segment in source.split_inclusive('\n') {
        let line_no_eol = segment.trim_end_matches(&['\r', '\n'][..]);
        if let Some((lvl, title)) = parse_heading_line(line_no_eol) {
            if let Some(active_lvl) = found_level {
                if lvl <= active_lvl {
                    section_end = offset;
                    break;
                }
            } else {
                let matches = match target.0 {
                    Some(req_lvl) => lvl == req_lvl && title == target.1,
                    None => title == target.1,
                };
                if matches {
                    found_level = Some(lvl);
                }
            }
        }
        offset += segment.len();
    }

    if found_level.is_none() {
        return Err(ProposeSpliceError::SectionNotFound(heading.to_string()));
    }

    // Back up over trailing blank lines immediately preceding the next heading so
    // the new entry lands inside the target section before the blank separator.
    let mut insert_at = section_end;
    while insert_at > 0 {
        let prefix = &source[..insert_at];
        let Some(without_eol) = prefix
            .strip_suffix("\r\n")
            .or_else(|| prefix.strip_suffix('\n'))
        else {
            break;
        };
        let line_start = without_eol.rfind('\n').map_or(0, |idx| idx + 1);
        if without_eol[line_start..].trim().is_empty() {
            insert_at = line_start;
        } else {
            break;
        }
    }

    Ok(insert_at)
}

fn parse_heading_line(line: &str) -> Option<(usize, &str)> {
    let trimmed = line.trim_start();
    let hashes = trimmed.bytes().take_while(|&b| b == b'#').count();
    if hashes == 0 || hashes > 6 {
        return None;
    }
    let rest = &trimmed[hashes..];
    if !rest.starts_with(' ') && !rest.starts_with('\t') {
        return None;
    }
    Some((hashes, rest.trim()))
}

/// Emit a git-compatible unified diff for `note_path`.
fn emit_unified_diff(note_path: &str, old: Option<&str>, new: &str) -> String {
    match old {
        None => {
            let new_lines = split_lines_stripped(new);
            let mut out = format!("--- /dev/null\n+++ b/{note_path}\n");
            if new_lines.is_empty() {
                return out;
            }
            out.push_str(&format!("@@ -0,0 +1,{} @@\n", new_lines.len()));
            for line in new_lines {
                out.push('+');
                out.push_str(line);
                out.push('\n');
            }
            out
        }
        Some(old_text) => {
            if old_text == new {
                return String::new();
            }
            let old_lines = split_lines_stripped(old_text);
            let new_lines = split_lines_stripped(new);
            let ops = lcs_diff(&old_lines, &new_lines);
            format_hunks(note_path, &ops)
        }
    }
}

fn split_lines_stripped(text: &str) -> Vec<&str> {
    if text.is_empty() {
        return Vec::new();
    }
    let mut lines: Vec<&str> = text
        .split_inclusive('\n')
        .map(|l| l.trim_end_matches(&['\r', '\n'][..]))
        .collect();
    if !text.ends_with('\n') && lines.is_empty() {
        lines.push(text);
    }
    lines
}

#[derive(Debug, Clone, Copy)]
enum DiffOp<'a> {
    Context(&'a str),
    Delete(&'a str),
    Insert(&'a str),
}

fn lcs_diff<'a>(old: &[&'a str], new: &[&'a str]) -> Vec<DiffOp<'a>> {
    let n = old.len();
    let m = new.len();
    let mut dp = vec![vec![0usize; m + 1]; n + 1];
    for i in (0..n).rev() {
        for j in (0..m).rev() {
            dp[i][j] = if old[i] == new[j] {
                dp[i + 1][j + 1] + 1
            } else {
                dp[i + 1][j].max(dp[i][j + 1])
            };
        }
    }

    let mut ops = Vec::with_capacity(n + m);
    let (mut i, mut j) = (0, 0);
    while i < n && j < m {
        if old[i] == new[j] {
            ops.push(DiffOp::Context(old[i]));
            i += 1;
            j += 1;
        } else if dp[i + 1][j] >= dp[i][j + 1] {
            ops.push(DiffOp::Delete(old[i]));
            i += 1;
        } else {
            ops.push(DiffOp::Insert(new[j]));
            j += 1;
        }
    }
    while i < n {
        ops.push(DiffOp::Delete(old[i]));
        i += 1;
    }
    while j < m {
        ops.push(DiffOp::Insert(new[j]));
        j += 1;
    }
    ops
}

fn format_hunks(note_path: &str, ops: &[DiffOp<'_>]) -> String {
    const CONTEXT: usize = 3;
    let change_indices: Vec<usize> = ops
        .iter()
        .enumerate()
        .filter_map(|(idx, op)| match op {
            DiffOp::Context(_) => None,
            DiffOp::Delete(_) | DiffOp::Insert(_) => Some(idx),
        })
        .collect();

    if change_indices.is_empty() {
        return String::new();
    }

    let mut groups: Vec<(usize, usize)> = Vec::new();
    for idx in change_indices {
        let start = idx.saturating_sub(CONTEXT);
        let end = (idx + CONTEXT + 1).min(ops.len());
        if let Some(last) = groups.last_mut() {
            if start <= last.1 {
                last.1 = last.1.max(end);
                continue;
            }
        }
        groups.push((start, end));
    }

    let mut out = format!("--- a/{note_path}\n+++ b/{note_path}\n");
    for (start, end) in groups {
        let mut old_before = 0usize;
        let mut new_before = 0usize;
        for op in &ops[..start] {
            match op {
                DiffOp::Context(_) => {
                    old_before += 1;
                    new_before += 1;
                }
                DiffOp::Delete(_) => old_before += 1,
                DiffOp::Insert(_) => new_before += 1,
            }
        }

        let mut old_count = 0usize;
        let mut new_count = 0usize;
        let mut body = String::new();
        for op in &ops[start..end] {
            match op {
                DiffOp::Context(line) => {
                    old_count += 1;
                    new_count += 1;
                    body.push(' ');
                    body.push_str(line);
                    body.push('\n');
                }
                DiffOp::Delete(line) => {
                    old_count += 1;
                    body.push('-');
                    body.push_str(line);
                    body.push('\n');
                }
                DiffOp::Insert(line) => {
                    new_count += 1;
                    body.push('+');
                    body.push_str(line);
                    body.push('\n');
                }
            }
        }

        let old_start = if old_count == 0 { old_before } else { old_before + 1 };
        let new_start = if new_count == 0 { new_before } else { new_before + 1 };
        out.push_str(&format!(
            "@@ -{old_start},{old_count} +{new_start},{new_count} @@\n"
        ));
        out.push_str(&body);
    }

    out
}
