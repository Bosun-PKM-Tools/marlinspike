//! Lossless reorder / insert for `$recipe.steps`.
//!
//! Step blocks (top-level list items plus nested continuation lines, sub-lists,
//! and attached comments) are located via the Rowan CST, then spliced as
//! contiguous source spans so `$pkm`, body markdown, CRLF, and untouched
//! trivia stay byte-exact. Ordered-list markers (`1.`, `2.`, …) in top-level
//! step values are renumbered after structural edits.
//!
//! Index semantics are **0-based** throughout: `new_order[i]` is the old step
//! index placed at position `i`, and `insert_recipe_step`'s `index` is the
//! insertion slot (`0` = before the first step, `len` = append).

use std::ops::Range;

use marlinspike_ast::{parse, SyntaxKind, SyntaxNode};
use thiserror::Error;

/// Errors raised while mutating `$recipe.steps`.
#[derive(Debug, Error, Clone, PartialEq, Eq)]
pub enum StepError {
    #[error("document has no $recipe frontmatter block")]
    NoRecipe,
    #[error("document has no $recipe.steps list")]
    NoSteps,
    #[error("new_order must be a permutation of 0..{0}")]
    InvalidOrder(usize),
    #[error("step index {0} out of range for {1} steps")]
    InvalidIndex(usize, usize),
}

#[derive(Debug, Clone)]
struct StepBlock {
    /// Byte range covering this step and its nested lines / leading comments.
    range: Range<usize>,
    text: String,
}

/// Reorder `$recipe.steps` using a **0-based** permutation.
///
/// `new_order[i]` names the old step index that should appear at position `i`.
/// Nested sub-lists, continuation lines, and comments attached to a step move
/// with that step. Top-level ordered markers (`1.`, `2.`, …) are renumbered.
pub fn reorder_recipe_steps(source: &str, new_order: &[usize]) -> Result<String, StepError> {
    let (blocks, span) = collect_step_blocks(source)?;
    let n = blocks.len();
    if n == 0 {
        return Err(StepError::NoSteps);
    }
    validate_permutation(new_order, n)?;

    let mut reordered: Vec<String> = new_order
        .iter()
        .map(|&i| blocks[i].text.clone())
        .collect();
    renumber_step_texts(&mut reordered);

    Ok(splice(source, span, &reordered.concat()))
}

/// Insert a step at **0-based** `index` (`0..=len`).
///
/// `content` is the step value text (without a leading `- ` marker). When
/// existing steps use ordered markers, the new step is numbered and the list
/// is renumbered end-to-end.
pub fn insert_recipe_step(
    source: &str,
    index: usize,
    content: &str,
) -> Result<String, StepError> {
    let layout = analyze_steps(source)?;
    let n = layout.blocks.len();
    if index > n {
        return Err(StepError::InvalidIndex(index, n));
    }

    let newline = detect_newline(source);
    let numbered = layout.blocks.iter().any(|b| step_has_ordered_marker(&b.text));
    let line = format_new_step_line(&layout, content, numbered, &newline);

    let mut texts: Vec<String> = layout.blocks.iter().map(|b| b.text.clone()).collect();
    texts.insert(index, line);
    renumber_step_texts(&mut texts);

    if n == 0 {
        let insert_at = layout.empty_insert_at.ok_or(StepError::NoSteps)?;
        return Ok(splice(source, insert_at..insert_at, &texts.concat()));
    }

    let span = layout.span.ok_or(StepError::NoSteps)?;
    Ok(splice(source, span, &texts.concat()))
}

fn validate_permutation(order: &[usize], n: usize) -> Result<(), StepError> {
    if order.len() != n {
        return Err(StepError::InvalidOrder(n));
    }
    let mut seen = vec![false; n];
    for &i in order {
        if i >= n || seen[i] {
            return Err(StepError::InvalidOrder(n));
        }
        seen[i] = true;
    }
    Ok(())
}

struct StepsLayout {
    blocks: Vec<StepBlock>,
    /// Contiguous span covering all step blocks (when non-empty).
    span: Option<Range<usize>>,
    /// Byte offset immediately after the `steps:` line when the list is empty.
    empty_insert_at: Option<usize>,
    step_indent: usize,
}

fn collect_step_blocks(source: &str) -> Result<(Vec<StepBlock>, Range<usize>), StepError> {
    let layout = analyze_steps(source)?;
    if layout.blocks.is_empty() {
        return Err(StepError::NoSteps);
    }
    let span = layout.span.ok_or(StepError::NoSteps)?;
    Ok((layout.blocks, span))
}

fn analyze_steps(source: &str) -> Result<StepsLayout, StepError> {
    let parsed = parse(source);
    let root = parsed.syntax();
    let body = root
        .descendants()
        .find(|n| n.kind() == SyntaxKind::FrontmatterBody)
        .ok_or(StepError::NoRecipe)?;

    let mut in_recipe = false;
    let mut recipe_indent = 0usize;
    let mut in_steps = false;
    let mut steps_key_indent = 0usize;
    let mut step_item_indent: Option<usize> = None;
    let mut steps_line_end: Option<usize> = None;

    let mut pending: Vec<SyntaxNode> = Vec::new();
    let mut current: Option<Vec<SyntaxNode>> = None;
    let mut blocks: Vec<StepBlock> = Vec::new();

    for child in body.children() {
        if child.kind() == SyntaxKind::YamlComment {
            if !in_steps {
                continue;
            }
            let indent = leading_indent_any(&child);
            if let Some(step_indent) = step_item_indent {
                if let Some(cur) = current.as_mut() {
                    if indent > step_indent {
                        cur.push(child);
                        continue;
                    }
                }
                if let Some(cur) = current.take() {
                    flush_block(source, &mut blocks, &cur);
                }
            }
            pending.push(child);
            continue;
        }

        if !is_yaml_entry(child.kind()) {
            continue;
        }

        let line = entry_payload(&child);
        let indent = leading_indent(&line);
        let is_list = matches!(
            line.kind(),
            SyntaxKind::YamlListItem | SyntaxKind::IngredientItem | SyntaxKind::StepItem
        );
        let key = yaml_key(&line);

        if !in_recipe {
            if key.as_deref() == Some("$recipe") {
                in_recipe = true;
                recipe_indent = indent;
            }
            continue;
        }

        if indent <= recipe_indent && key.as_deref() != Some("$recipe") {
            break;
        }

        if !in_steps {
            if key.as_deref() == Some("steps") {
                in_steps = true;
                steps_key_indent = indent;
                steps_line_end = Some(u32::from(child.text_range().end()) as usize);
            }
            continue;
        }

        // Left the steps section for another recipe field at the same indent.
        if !is_list && key.is_some() && indent <= steps_key_indent {
            break;
        }

        if is_list {
            match step_item_indent {
                None => {
                    step_item_indent = Some(indent);
                    let mut nodes = std::mem::take(&mut pending);
                    nodes.push(child);
                    current = Some(nodes);
                }
                Some(step_indent) if indent == step_indent => {
                    if let Some(cur) = current.take() {
                        flush_block(source, &mut blocks, &cur);
                    }
                    let mut nodes = std::mem::take(&mut pending);
                    nodes.push(child);
                    current = Some(nodes);
                }
                Some(step_indent) if indent > step_indent => {
                    if let Some(cur) = current.as_mut() {
                        cur.push(child);
                    } else {
                        // Orphan nested item — attach to pending / ignore.
                        pending.push(child);
                    }
                }
                _ => break,
            }
            continue;
        }

        // Continuation mapping lines nested under the current step.
        if let Some(step_indent) = step_item_indent {
            if indent > step_indent {
                if let Some(cur) = current.as_mut() {
                    cur.push(child);
                    continue;
                }
            }
        }

        if indent <= steps_key_indent {
            break;
        }
    }

    if let Some(cur) = current.take() {
        flush_block(source, &mut blocks, &cur);
    }

    if !in_recipe {
        return Err(StepError::NoRecipe);
    }
    if !in_steps {
        return Err(StepError::NoSteps);
    }

    let span = if blocks.is_empty() {
        None
    } else {
        Some(blocks.first().unwrap().range.start..blocks.last().unwrap().range.end)
    };

    Ok(StepsLayout {
        step_indent: step_item_indent.unwrap_or(steps_key_indent.saturating_add(2)),
        blocks,
        span,
        empty_insert_at: steps_line_end,
    })
}

fn flush_block(source: &str, blocks: &mut Vec<StepBlock>, nodes: &[SyntaxNode]) {
    if nodes.is_empty() {
        return;
    }
    let start = u32::from(nodes.first().unwrap().text_range().start()) as usize;
    let end = u32::from(nodes.last().unwrap().text_range().end()) as usize;
    blocks.push(StepBlock {
        range: start..end,
        text: source[start..end].to_string(),
    });
}

fn format_new_step_line(
    layout: &StepsLayout,
    content: &str,
    numbered: bool,
    newline: &str,
) -> String {
    let indent = " ".repeat(layout.step_indent);
    let body = content.trim_end_matches(['\r', '\n']);
    if numbered {
        // Placeholder number; renumber_step_texts rewrites it.
        format!("{indent}- 1. {body}{newline}")
    } else {
        format!("{indent}- {body}{newline}")
    }
}

fn renumber_step_texts(blocks: &mut [String]) {
    let any_numbered = blocks.iter().any(|t| step_has_ordered_marker(t));
    if !any_numbered {
        return;
    }
    for (i, text) in blocks.iter_mut().enumerate() {
        *text = renumber_top_level_marker(text, i + 1);
    }
}

fn renumber_top_level_marker(block_text: &str, number: usize) -> String {
    let Some((line_start, first_line)) = first_step_value_line(block_text) else {
        return block_text.to_string();
    };
    let Some((prefix, _old_num, rest)) = split_ordered_step_line(first_line) else {
        return block_text.to_string();
    };

    let replacement = format!("{prefix}{number}.{rest}");
    let line_end = line_start + first_line.len();
    let mut out = String::with_capacity(block_text.len() + 4);
    out.push_str(&block_text[..line_start]);
    out.push_str(&replacement);

    let after = &block_text[line_end..];
    if let Some(stripped) = after.strip_prefix("\r\n") {
        out.push_str("\r\n");
        out.push_str(stripped);
    } else if let Some(stripped) = after.strip_prefix('\n') {
        out.push('\n');
        out.push_str(stripped);
    } else if let Some(stripped) = after.strip_prefix('\r') {
        out.push('\r');
        out.push_str(stripped);
    } else {
        out.push_str(after);
    }
    out
}

/// First non-comment list-item line in a step block (the top-level step).
/// Returns `(byte_offset, line_without_terminator)`.
fn first_step_value_line(block_text: &str) -> Option<(usize, &str)> {
    let mut offset = 0usize;
    while offset < block_text.len() {
        let rest = &block_text[offset..];
        let rel_end = rest.find(['\n', '\r']).unwrap_or(rest.len());
        let line_end = offset + rel_end;
        let content = &block_text[offset..line_end];
        let trimmed = content.trim_start();
        if !(trimmed.starts_with('#')
            || trimmed.starts_with("- ")
            || trimmed == "-")
        {
            // Non-list continuation (should not appear before the top-level marker).
            if line_end == block_text.len() {
                break;
            }
            offset = skip_newline(block_text, line_end);
            continue;
        }
        if trimmed.starts_with('#') {
            if line_end == block_text.len() {
                break;
            }
            offset = skip_newline(block_text, line_end);
            continue;
        }
        if trimmed.starts_with("- ") || trimmed == "-" {
            return Some((offset, content));
        }
        break;
    }
    None
}

fn skip_newline(text: &str, at: usize) -> usize {
    if text[at..].starts_with("\r\n") {
        at + 2
    } else if text[at..].starts_with('\n') || text[at..].starts_with('\r') {
        at + 1
    } else {
        at
    }
}

fn step_has_ordered_marker(block_text: &str) -> bool {
    first_step_value_line(block_text)
        .map(|(_, line)| ordered_marker_prefix(line).is_some())
        .unwrap_or(false)
}

fn ordered_marker_prefix(line: &str) -> Option<&str> {
    split_ordered_step_line(line).map(|(_, num, _)| num)
}

/// Split `    - 2. Do the thing` into (`    - `, `2`, ` Do the thing`).
fn split_ordered_step_line(line: &str) -> Option<(&str, &str, &str)> {
    let dash = line.find("- ")?;
    let after_dash = &line[dash + 2..];
    let mut num_end = 0usize;
    for (i, c) in after_dash.char_indices() {
        if c.is_ascii_digit() {
            num_end = i + c.len_utf8();
        } else {
            break;
        }
    }
    if num_end == 0 {
        return None;
    }
    let after_num = &after_dash[num_end..];
    let rest = after_num.strip_prefix('.')?;
    let prefix = &line[..dash + 2];
    let num = &after_dash[..num_end];
    Some((prefix, num, rest))
}

fn splice(source: &str, range: Range<usize>, replacement: &str) -> String {
    let mut out = String::with_capacity(source.len() - (range.end - range.start) + replacement.len());
    out.push_str(&source[..range.start]);
    out.push_str(replacement);
    out.push_str(&source[range.end..]);
    out
}

fn detect_newline(source: &str) -> String {
    if source.contains("\r\n") {
        "\r\n".into()
    } else if source.contains('\r') {
        "\r".into()
    } else {
        "\n".into()
    }
}

fn is_yaml_entry(kind: SyntaxKind) -> bool {
    matches!(
        kind,
        SyntaxKind::YamlLine
            | SyntaxKind::YamlListItem
            | SyntaxKind::IngredientItem
            | SyntaxKind::StepItem
            | SyntaxKind::RecipeBlock
            | SyntaxKind::RecipeYield
            | SyntaxKind::RecipePrepTime
            | SyntaxKind::RecipeCookTime
            | SyntaxKind::RecipeTemperature
            | SyntaxKind::IngredientList
            | SyntaxKind::IngredientQuantity
            | SyntaxKind::IngredientUnit
            | SyntaxKind::IngredientName
            | SyntaxKind::StepList
    )
}

fn entry_payload(node: &SyntaxNode) -> SyntaxNode {
    if matches!(
        node.kind(),
        SyntaxKind::YamlLine
            | SyntaxKind::YamlListItem
            | SyntaxKind::IngredientItem
            | SyntaxKind::StepItem
    ) {
        return node.clone();
    }
    node.children()
        .find(|c| {
            matches!(
                c.kind(),
                SyntaxKind::YamlLine
                    | SyntaxKind::YamlListItem
                    | SyntaxKind::IngredientItem
                    | SyntaxKind::StepItem
            )
        })
        .unwrap_or_else(|| node.clone())
}

fn leading_indent(node: &SyntaxNode) -> usize {
    node.children_with_tokens()
        .next()
        .and_then(|el| el.into_token())
        .filter(|t| t.kind() == SyntaxKind::Whitespace)
        .map(|t| t.text().chars().count())
        .unwrap_or(0)
}

fn leading_indent_any(node: &SyntaxNode) -> usize {
    node.children_with_tokens()
        .next()
        .and_then(|el| el.into_token())
        .filter(|t| t.kind() == SyntaxKind::Whitespace)
        .map(|t| t.text().chars().count())
        .unwrap_or(0)
}

fn yaml_key(node: &SyntaxNode) -> Option<String> {
    node.descendants()
        .find(|c| c.kind() == SyntaxKind::YamlKey)
        .map(|k| k.text().to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reorder_swaps_and_renumbers_preserving_nested_sublists() {
        let src = "---\n$pkm:\n  title: Stew\n# keep YAML comments lossless\n$recipe:\n  steps:\n    # phase one\n    - 1. Prep the base:\n      - chop onions\n      - heat oil\n    - 2. Combine and simmer.\n    - 3. Finish with garnish.\n---\n## Instructions\nKeep body.  \n";
        let out = reorder_recipe_steps(src, &[2, 0, 1]).unwrap();
        assert!(out.contains("- 1. Finish with garnish."));
        assert!(out.contains("- 2. Prep the base:"));
        assert!(out.contains("      - chop onions\n"));
        assert!(out.contains("      - heat oil\n"));
        assert!(out.contains("# phase one\n"));
        assert!(out.contains("- 3. Combine and simmer."));
        assert!(out.contains("# keep YAML comments lossless"));
        assert!(out.contains("title: Stew"));
        assert!(out.ends_with("## Instructions\nKeep body.  \n"));
        assert_eq!(parse(&out).to_source(), out);
    }

    #[test]
    fn insert_at_zero_renumbers() {
        let src = "---\n$recipe:\n  steps:\n    - 1. Alpha\n    - 2. Bravo\n---\n";
        let out = insert_recipe_step(src, 0, "New first").unwrap();
        assert!(out.contains("- 1. New first\n"));
        assert!(out.contains("- 2. Alpha\n"));
        assert!(out.contains("- 3. Bravo\n"));
    }

    #[test]
    fn rejects_invalid_permutation() {
        let src = "---\n$recipe:\n  steps:\n    - A\n    - B\n---\n";
        assert_eq!(
            reorder_recipe_steps(src, &[0]).unwrap_err(),
            StepError::InvalidOrder(2)
        );
        assert_eq!(
            reorder_recipe_steps(src, &[0, 0]).unwrap_err(),
            StepError::InvalidOrder(2)
        );
    }
}
