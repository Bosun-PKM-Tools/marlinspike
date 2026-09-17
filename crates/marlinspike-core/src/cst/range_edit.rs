//! Precision [`TextRange`] replacement with Rowan green-node recycling.
//!
//! Rebuilds only the ancestor chain on the edit path. Unmodified sibling green
//! children are cloned by `Arc` (pointer identity preserved). Tokens that only
//! partially overlap the range are split so that **trivia and text outside the
//! replaced span stay byte-identical** to the input.

use marlinspike_ast::{parse, SyntaxElement, SyntaxKind, SyntaxNode, SyntaxToken};
use rowan::{GreenNode, GreenToken, NodeOrToken, TextRange, TextSize};
use thiserror::Error;

/// Errors from validating or applying a CST range replacement.
#[derive(Debug, Error, Clone, PartialEq, Eq)]
pub enum RangeEditError {
    /// `range` is empty-inverted or extends past the root's text length.
    #[error("range {start}..{end} out of bounds for source of length {len}")]
    OutOfBounds {
        start: usize,
        end: usize,
        len: usize,
    },
    /// `range` start or end is not a UTF-8 character boundary.
    #[error("range boundary {offset} is not a UTF-8 character boundary")]
    InvalidUtf8Boundary { offset: usize },
}

/// Replace `range` inside `root` with `replacement`, recycling untouched greens.
///
/// # Trivia invariant
///
/// Bytes in `[0, range.start)` and `[range.end, len)` are copied from existing
/// green tokens/nodes without re-lexing. Adjacent whitespace, CRLF, and other
/// trivia outside the span are therefore byte-unmodified.
///
/// The replacement is inserted as a single [`SyntaxKind::Text`] token (empty
/// replacement inserts nothing). Structural kinds along the ancestor path are
/// preserved; only the edited leaf region changes shape.
///
/// Complexity is proportional to tree depth plus the number of children of
/// nodes on the edit path (not the full document size).
pub fn replace_range(
    root: &SyntaxNode,
    range: TextRange,
    replacement: &str,
) -> Result<SyntaxNode, RangeEditError> {
    let source = root.text().to_string();
    validate_range(&source, range)?;

    if range.is_empty() && replacement.is_empty() {
        return Ok(root.clone());
    }

    let cover = covering_node(root, range);
    let mut inserted = false;
    let new_cover = rebuild_node(&cover, range, replacement, &mut inserted);
    debug_assert!(
        inserted || replacement.is_empty(),
        "replacement must be spliced when non-empty"
    );

    let new_root_green = cover.replace_with(new_cover);
    Ok(SyntaxNode::new_root(new_root_green))
}

/// Parse `source`, then [`replace_range`]. Convenience for callers that hold
/// text rather than an existing CST root.
pub fn replace_range_in_source(
    source: &str,
    range: TextRange,
    replacement: &str,
) -> Result<SyntaxNode, RangeEditError> {
    validate_range(source, range)?;
    let root = parse(source).syntax();
    replace_range(&root, range, replacement)
}

fn validate_range(source: &str, range: TextRange) -> Result<(), RangeEditError> {
    let start: usize = range.start().into();
    let end: usize = range.end().into();
    let len = source.len();

    if start > end || end > len {
        return Err(RangeEditError::OutOfBounds { start, end, len });
    }
    if !source.is_char_boundary(start) {
        return Err(RangeEditError::InvalidUtf8Boundary { offset: start });
    }
    if !source.is_char_boundary(end) {
        return Err(RangeEditError::InvalidUtf8Boundary { offset: end });
    }
    Ok(())
}

fn covering_node(root: &SyntaxNode, range: TextRange) -> SyntaxNode {
    match root.covering_element(range) {
        NodeOrToken::Node(node) => node,
        NodeOrToken::Token(token) => token
            .parent()
            .unwrap_or_else(|| root.clone()),
    }
}

fn rebuild_node(
    node: &SyntaxNode,
    range: TextRange,
    replacement: &str,
    inserted: &mut bool,
) -> GreenNode {
    let mut children: Vec<NodeOrToken<GreenNode, GreenToken>> = Vec::new();

    for child in node.children_with_tokens() {
        let child_range = child.text_range();

        if child_range.end() <= range.start() {
            children.push(recycle_element(&child));
            continue;
        }

        if child_range.start() >= range.end() {
            ensure_replacement(&mut children, replacement, inserted);
            children.push(recycle_element(&child));
            continue;
        }

        // Overlaps the edit range.
        match &child {
            NodeOrToken::Token(token) => {
                splice_token(&mut children, token, range, replacement, inserted);
            }
            NodeOrToken::Node(child_node) => {
                if range.contains_range(child_range) {
                    // Whole subtree is deleted by the edit.
                    ensure_replacement(&mut children, replacement, inserted);
                } else {
                    children.push(
                        rebuild_node(child_node, range, replacement, inserted).into(),
                    );
                }
            }
        }
    }

    ensure_replacement(&mut children, replacement, inserted);

    GreenNode::new(node.kind().into(), children)
}

fn splice_token(
    children: &mut Vec<NodeOrToken<GreenNode, GreenToken>>,
    token: &SyntaxToken,
    range: TextRange,
    replacement: &str,
    inserted: &mut bool,
) {
    let token_range = token.text_range();
    let text = token.text();
    let kind = token.kind();

    if token_range.start() < range.start() {
        let prefix_end: usize = (range.start() - token_range.start()).into();
        push_token_text(children, kind, &text[..prefix_end]);
    }

    ensure_replacement(children, replacement, inserted);

    if token_range.end() > range.end() {
        let suffix_start: usize = (range.end() - token_range.start()).into();
        push_token_text(children, kind, &text[suffix_start..]);
    }
}

fn ensure_replacement(
    children: &mut Vec<NodeOrToken<GreenNode, GreenToken>>,
    replacement: &str,
    inserted: &mut bool,
) {
    if *inserted {
        return;
    }
    *inserted = true;
    if replacement.is_empty() {
        return;
    }
    children.push(GreenToken::new(SyntaxKind::Text.into(), replacement).into());
}

fn push_token_text(
    children: &mut Vec<NodeOrToken<GreenNode, GreenToken>>,
    kind: SyntaxKind,
    text: &str,
) {
    if text.is_empty() {
        return;
    }
    children.push(GreenToken::new(kind.into(), text).into());
}

fn recycle_element(element: &SyntaxElement) -> NodeOrToken<GreenNode, GreenToken> {
    match element {
        NodeOrToken::Node(node) => NodeOrToken::Node(node.green().into_owned()),
        NodeOrToken::Token(token) => NodeOrToken::Token(token.green().to_owned()),
    }
}

/// Build a [`TextRange`] from byte offsets (caller must validate bounds).
pub fn text_range(start: usize, end: usize) -> TextRange {
    TextRange::new(
        TextSize::from(start as u32),
        TextSize::from(end as u32),
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rejects_out_of_bounds() {
        let root = parse("abc").syntax();
        let err = replace_range(&root, text_range(0, 4), "x").unwrap_err();
        assert!(matches!(err, RangeEditError::OutOfBounds { .. }));
    }

    #[test]
    fn rejects_non_utf8_boundary() {
        let root = parse("a\u{00e9}c").syntax(); // é is 2 bytes
        let err = replace_range(&root, text_range(2, 3), "x").unwrap_err();
        assert!(matches!(err, RangeEditError::InvalidUtf8Boundary { offset: 2 }));
    }
}
