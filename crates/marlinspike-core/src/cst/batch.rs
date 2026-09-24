//! Atomic batch CST note mutations.
//!
//! Resolves every operation against a single parse of the source, then applies
//! edits in descending byte-offset order so length-changing transclusion
//! replacements do not invalidate earlier (lower) offsets. Successful batches
//! may be persisted with [`crate::write_atomic`].

use std::ops::Range;
use std::path::Path;

use marlinspike_ast::{parse, SyntaxKind, SyntaxNode};
use thiserror::Error;

use crate::fs::{write_atomic, FsError};
use crate::tasks::{MutationError, TaskState};
use crate::transclusion::TransclusionError;

/// One mutation in a batch, addressed by byte offset into the original source.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Operation {
    /// Toggle the checklist marker covering `byte_offset` to `target`.
    ToggleTask {
        byte_offset: usize,
        target: TaskState,
    },
    /// Replace the `:::realm:selector[opts]:::` core covering `byte_offset`.
    ReplaceTransclusion {
        byte_offset: usize,
        new_block: String,
    },
    /// Replace bytes `[start, end)` with `content` (raw span surgery).
    ReplaceText {
        start: usize,
        end: usize,
        content: String,
    },
}

/// Errors from resolving, applying, verifying, or persisting a batch.
#[derive(Debug, Error)]
pub enum BatchError {
    #[error(transparent)]
    Task(#[from] MutationError),
    #[error(transparent)]
    Transclusion(#[from] TransclusionError),
    #[error("invalid replace range {start}..{end} for source of length {len}")]
    InvalidRange {
        start: usize,
        end: usize,
        len: usize,
    },
    #[error("overlapping edits at {a:?} and {b:?}")]
    OverlappingEdits { a: Range<usize>, b: Range<usize> },
    #[error("batch result failed CST lossless round-trip")]
    InvariantViolation,
    #[error(transparent)]
    Io(#[from] FsError),
}

struct Edit {
    range: Range<usize>,
    replacement: String,
}

/// Apply `ops` to `source` in one parse pass; returns the mutated note text.
///
/// Edits are applied in descending start-offset order. Task markers stay
/// 3 bytes; transclusion cores may grow or shrink. The result is checked for
/// lossless `parse(...).to_source()` round-trip before returning.
pub fn apply_batch_mutations(source: &str, ops: &[Operation]) -> Result<String, BatchError> {
    if ops.is_empty() {
        return Ok(source.to_string());
    }

    let parsed = parse(source);
    let root = parsed.syntax();

    let tasks = collect_tasks(&root);
    let transclusions = collect_transclusion_ranges(&root);

    let mut edits = Vec::with_capacity(ops.len());
    for op in ops {
        edits.push(resolve_edit(source, op, &tasks, &transclusions)?);
    }

    ensure_no_overlap(&edits)?;

    edits.sort_by(|a, b| b.range.start.cmp(&a.range.start));

    let mut out = source.to_string();
    for edit in &edits {
        out = splice(&out, edit.range.clone(), &edit.replacement);
    }

    if parse(&out).to_source() != out {
        return Err(BatchError::InvariantViolation);
    }

    Ok(out)
}

/// Apply `ops` then atomically write the result to `path`.
///
/// On write failure the original file (if any) is left intact by
/// [`write_atomic`]. Returns the mutated note text.
pub fn apply_batch_mutations_to_path(
    source: &str,
    ops: &[Operation],
    path: &Path,
) -> Result<String, BatchError> {
    let updated = apply_batch_mutations(source, ops)?;
    write_atomic(path, updated.as_bytes())?;
    Ok(updated)
}

struct TaskHit {
    start: usize,
    end: usize,
    marker: String,
}

fn collect_tasks(root: &SyntaxNode) -> Vec<TaskHit> {
    root.descendants_with_tokens()
        .filter_map(|el| el.into_token())
        .filter(|t| t.kind().is_task())
        .map(|t| {
            let range = t.text_range();
            TaskHit {
                start: u32::from(range.start()) as usize,
                end: u32::from(range.end()) as usize,
                marker: t.text().to_string(),
            }
        })
        .collect()
}

fn collect_transclusion_ranges(root: &SyntaxNode) -> Vec<Range<usize>> {
    root.descendants()
        .filter(|node| node.kind() == SyntaxKind::TransclusionBlock)
        .filter_map(|node| core_range(&node))
        .collect()
}

fn core_range(node: &SyntaxNode) -> Option<Range<usize>> {
    let mut first = None;
    let mut last_end = None;
    for element in node.children_with_tokens() {
        let Some(token) = element.into_token() else {
            continue;
        };
        if token.kind() != SyntaxKind::TransclusionFence {
            continue;
        }
        let start = u32::from(token.text_range().start()) as usize;
        let end = u32::from(token.text_range().end()) as usize;
        if first.is_none() {
            first = Some(start);
        }
        last_end = Some(end);
    }
    Some(first?..last_end?)
}

fn resolve_edit(
    source: &str,
    op: &Operation,
    tasks: &[TaskHit],
    transclusions: &[Range<usize>],
) -> Result<Edit, BatchError> {
    match op {
        Operation::ToggleTask {
            byte_offset,
            target,
        } => {
            if *byte_offset > source.len() {
                return Err(MutationError::OffsetOutOfRange {
                    offset: *byte_offset,
                    len: source.len(),
                }
                .into());
            }
            let hit = tasks
                .iter()
                .find(|t| *byte_offset >= t.start && *byte_offset < t.end)
                .ok_or(MutationError::NotATask {
                    offset: *byte_offset,
                })?;

            let replacement = if *target == TaskState::Completed
                && matches!(hit.marker.as_str(), "[x]" | "[X]")
            {
                hit.marker.clone()
            } else {
                target.marker().to_string()
            };

            Ok(Edit {
                range: hit.start..hit.end,
                replacement,
            })
        }
        Operation::ReplaceTransclusion {
            byte_offset,
            new_block,
        } => {
            if *byte_offset > source.len() {
                return Err(TransclusionError::OffsetOutOfRange {
                    offset: *byte_offset,
                    len: source.len(),
                }
                .into());
            }
            let range = transclusions
                .iter()
                .find(|r| *byte_offset >= r.start && *byte_offset < r.end)
                .cloned()
                .ok_or(TransclusionError::NotATransclusion {
                    offset: *byte_offset,
                })?;
            Ok(Edit {
                range,
                replacement: new_block.clone(),
            })
        }
        Operation::ReplaceText {
            start,
            end,
            content,
        } => {
            if *end > source.len() || *start > *end {
                return Err(BatchError::InvalidRange {
                    start: *start,
                    end: *end,
                    len: source.len(),
                });
            }
            Ok(Edit {
                range: *start..*end,
                replacement: content.clone(),
            })
        }
    }
}

fn ensure_no_overlap(edits: &[Edit]) -> Result<(), BatchError> {
    let mut ordered: Vec<&Edit> = edits.iter().collect();
    ordered.sort_by_key(|e| e.range.start);
    for window in ordered.windows(2) {
        let a = &window[0].range;
        let b = &window[1].range;
        if a.end > b.start {
            return Err(BatchError::OverlappingEdits {
                a: a.clone(),
                b: b.clone(),
            });
        }
    }
    Ok(())
}

fn splice(source: &str, range: Range<usize>, replacement: &str) -> String {
    let mut out = String::with_capacity(source.len() - range.len() + replacement.len());
    out.push_str(&source[..range.start]);
    out.push_str(replacement);
    out.push_str(&source[range.end..]);
    out
}
