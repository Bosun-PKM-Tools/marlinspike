//! Find and replace `:::realm:selector[options]:::` transclusion blocks.
//!
//! Surgery uses CST node ranges so indent, surrounding prose, tags, and EOF
//! newlines stay byte-identical.

use std::ops::Range;

use marlinspike_ast::{parse, SyntaxKind, SyntaxNode};
use thiserror::Error;

/// One transclusion block in document order.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Transclusion {
    pub realm: String,
    pub selector: String,
    pub options: String,
    /// Byte range of the core `:::...:::` (excludes leading indent / newline).
    pub byte_range: Range<usize>,
}

impl Transclusion {
    /// Reconstruct the core fence text from structured fields.
    pub fn core_text(&self) -> String {
        format!(
            ":::{}:{}[{}]:::",
            self.realm, self.selector, self.options
        )
    }
}

/// Errors from transclusion lookup or splice.
#[derive(Debug, Error, Clone, PartialEq, Eq)]
pub enum TransclusionError {
    #[error("transclusion index {index} out of range for {count} blocks")]
    IndexOutOfRange { index: usize, count: usize },
    #[error("byte offset {offset} is outside source of length {len}")]
    OffsetOutOfRange { offset: usize, len: usize },
    #[error("no transclusion block at byte offset {offset}")]
    NotATransclusion { offset: usize },
}

/// Collect transclusion blocks in source order.
pub fn find_transclusions(source: &str) -> Vec<Transclusion> {
    let parsed = parse(source);
    parsed
        .syntax()
        .descendants()
        .filter(|node| node.kind() == SyntaxKind::TransclusionBlock)
        .filter_map(|node| transclusion_from_node(&node))
        .collect()
}

/// Replace the `index`th transclusion's core `:::...:::` with `new_block`.
///
/// Leading indent and the trailing newline on that line are copied through.
pub fn replace_transclusion(
    source: &str,
    index: usize,
    new_block: &str,
) -> Result<String, TransclusionError> {
    let found = find_transclusions(source);
    let target = found.get(index).ok_or(TransclusionError::IndexOutOfRange {
        index,
        count: found.len(),
    })?;
    Ok(splice(source, target.byte_range.clone(), new_block))
}

/// Replace the transclusion whose core range covers `byte_offset`.
pub fn replace_transclusion_at_offset(
    source: &str,
    byte_offset: usize,
    new_block: &str,
) -> Result<String, TransclusionError> {
    if byte_offset > source.len() {
        return Err(TransclusionError::OffsetOutOfRange {
            offset: byte_offset,
            len: source.len(),
        });
    }
    let found = find_transclusions(source);
    let target = found
        .iter()
        .find(|t| byte_offset >= t.byte_range.start && byte_offset < t.byte_range.end)
        .ok_or(TransclusionError::NotATransclusion {
            offset: byte_offset,
        })?;
    Ok(splice(source, target.byte_range.clone(), new_block))
}

fn splice(source: &str, range: Range<usize>, new_block: &str) -> String {
    let mut out = String::with_capacity(source.len() - range.len() + new_block.len());
    out.push_str(&source[..range.start]);
    out.push_str(new_block);
    out.push_str(&source[range.end..]);
    out
}

fn transclusion_from_node(node: &SyntaxNode) -> Option<Transclusion> {
    let realm = child_text(node, SyntaxKind::TransclusionRealm)?;
    let selector = child_text(node, SyntaxKind::TransclusionSelector)?;
    let options = child_text(node, SyntaxKind::TransclusionOptions).unwrap_or_default();
    let byte_range = core_range(node)?;
    Some(Transclusion {
        realm,
        selector,
        options,
        byte_range,
    })
}

fn child_text(node: &SyntaxNode, kind: SyntaxKind) -> Option<String> {
    node.descendants()
        .find(|child| child.kind() == kind)
        .map(|child| child.text().to_string())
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
