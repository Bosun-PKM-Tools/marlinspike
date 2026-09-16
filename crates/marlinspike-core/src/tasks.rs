//! Lossless Trice 5-state task checkbox mutator.
//!
//! Checklist markers are 3-byte ASCII tokens (`[ ]`, `[/]`, `[x]`/`[X]`, `[-]`,
//! `[!]`). State toggles splice only the interior byte at the CST token's exact
//! offset so indentation, tags, wikilinks, and EOF newlines stay identical.

use marlinspike_ast::{parse, SyntaxKind};
use thiserror::Error;

/// Trice task checkbox states. Every marker is three ASCII bytes so toggles
/// never shift surrounding source.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum TaskState {
    /// `[ ]` pending.
    Unchecked,
    /// `[/]` active / in-flight.
    InProgress,
    /// `[x]` or `[X]` done.
    Completed,
    /// `[-]` dropped / abandoned.
    Cancelled,
    /// `[!]` impeded / waiting.
    Blocked,
}

impl TaskState {
    /// Canonical 3-byte marker. Completed uses lowercase `[x]`.
    pub fn marker(self) -> &'static str {
        match self {
            Self::Unchecked => "[ ]",
            Self::InProgress => "[/]",
            Self::Completed => "[x]",
            Self::Cancelled => "[-]",
            Self::Blocked => "[!]",
        }
    }

    /// Rowan token kind for this state.
    pub fn syntax_kind(self) -> SyntaxKind {
        match self {
            Self::Unchecked => SyntaxKind::TaskUnchecked,
            Self::InProgress => SyntaxKind::TaskInProgress,
            Self::Completed => SyntaxKind::TaskCompleted,
            Self::Cancelled => SyntaxKind::TaskCancelled,
            Self::Blocked => SyntaxKind::TaskBlocked,
        }
    }

    /// Parse a 3-byte checklist token, accepting both `[x]` and `[X]`.
    pub fn from_marker(text: &str) -> Option<Self> {
        match text {
            "[ ]" => Some(Self::Unchecked),
            "[/]" => Some(Self::InProgress),
            "[x]" | "[X]" => Some(Self::Completed),
            "[-]" => Some(Self::Cancelled),
            "[!]" => Some(Self::Blocked),
            _ => None,
        }
    }
}

/// Errors raised while locating or mutating a task checkbox.
#[derive(Debug, Error, Clone, PartialEq, Eq)]
pub enum SyntaxError {
    #[error("byte offset {offset} is outside source of length {len}")]
    OffsetOutOfRange { offset: usize, len: usize },
    #[error("no task checkbox at byte offset {offset}")]
    NotATask { offset: usize },
}

struct TaskHit {
    start: usize,
    marker: String,
}

/// Replace the checklist marker covering `byte_offset` with `target_state`.
///
/// Only the bracket interior is rewritten. Untouched lines, trivia, tags,
/// wikilinks, and a trailing EOF newline are copied byte-for-byte.
pub fn toggle_task_state(
    source: &str,
    byte_offset: usize,
    target_state: TaskState,
) -> Result<String, SyntaxError> {
    let hit = find_task_at(source, byte_offset)?;
    let replacement = if target_state == TaskState::Completed
        && matches!(hit.marker.as_str(), "[x]" | "[X]")
    {
        hit.marker.clone()
    } else {
        target_state.marker().to_string()
    };

    if replacement == hit.marker {
        return Ok(source.to_string());
    }

    debug_assert_eq!(hit.marker.len(), 3);
    debug_assert_eq!(replacement.len(), 3);
    let interior = hit.start + 1;
    let mut out = String::with_capacity(source.len());
    out.push_str(&source[..interior]);
    out.push_str(&replacement[1..2]);
    out.push_str(&source[interior + 1..]);
    Ok(out)
}

fn find_task_at(source: &str, byte_offset: usize) -> Result<TaskHit, SyntaxError> {
    if byte_offset > source.len() {
        return Err(SyntaxError::OffsetOutOfRange {
            offset: byte_offset,
            len: source.len(),
        });
    }

    let parsed = parse(source);
    for element in parsed.syntax().descendants_with_tokens() {
        let Some(token) = element.into_token() else {
            continue;
        };
        if !token.kind().is_task() {
            continue;
        }
        let range = token.text_range();
        let start = u32::from(range.start()) as usize;
        let end = u32::from(range.end()) as usize;
        if byte_offset >= start && byte_offset < end {
            return Ok(TaskHit {
                start,
                marker: token.text().to_string(),
            });
        }
    }

    Err(SyntaxError::NotATask {
        offset: byte_offset,
    })
}
