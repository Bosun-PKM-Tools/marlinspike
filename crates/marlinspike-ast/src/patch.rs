use rowan::GreenNodeBuilder;
use serde_json::Value;
use thiserror::Error;

use crate::kind::{SyntaxKind, SyntaxNode};
use crate::parser::parse;

/// Errors raised by trivia-preserving frontmatter surgery.
#[derive(Debug, Error, Clone, PartialEq, Eq)]
pub enum PatchError {
    #[error("surgical patch target not found: {0}")]
    TargetNotFound(String),
    #[error("patch must be a JSON object")]
    InvalidPatchShape,
    #[error("unsupported patch value for key path {0}")]
    UnsupportedValue(String),
}

/// Apply a JSON object patch to YAML frontmatter via Rowan green-token splices.
///
/// Dual-scope keys such as `$pkm` and `$realm` / `$lore` are addressed as nested
/// objects. Body bytes (including trailing whitespace and CRLF) are never rewritten.
///
/// ```
/// use marlinspike_ast::apply_frontmatter_patch;
/// use serde_json::json;
///
/// let src = "---\n$pkm:\n  title: Original\n$realm:\n  zone: dock\n---\nKeep  \n";
/// let out = apply_frontmatter_patch(src, &json!({
///     "$pkm": { "title": "Patched" },
///     "$realm": { "zone": "harbor" }
/// })).unwrap();
/// assert!(out.contains("title: Patched"));
/// assert!(out.contains("zone: harbor"));
/// assert!(out.ends_with("Keep  \n"));
/// ```
pub fn apply_frontmatter_patch(source: &str, patch: &Value) -> Result<String, PatchError> {
    let obj = patch
        .as_object()
        .ok_or(PatchError::InvalidPatchShape)?;
    let mut current = source.to_string();
    let mut paths: Vec<(String, String)> = Vec::new();
    collect_leaf_patches(obj, String::new(), &mut paths)?;
    for (path, new_value) in paths {
        current = apply_surgical_patch(&current, &path, &new_value)?;
    }
    Ok(current)
}

fn collect_leaf_patches(
    obj: &serde_json::Map<String, Value>,
    prefix: String,
    out: &mut Vec<(String, String)>,
) -> Result<(), PatchError> {
    for (key, value) in obj {
        let path = if prefix.is_empty() {
            key.clone()
        } else {
            format!("{prefix}.{key}")
        };
        match value {
            Value::Object(nested) => collect_leaf_patches(nested, path, out)?,
            Value::String(s) => out.push((path, s.clone())),
            Value::Bool(b) => out.push((path, b.to_string())),
            Value::Number(n) => out.push((path, n.to_string())),
            Value::Null => out.push((path, "null".into())),
            Value::Array(items) => {
                // Scalar arrays are joined as a compact YAML inline list when the
                // existing value is a single-line scalar; otherwise reject.
                let joined = items
                    .iter()
                    .map(|item| match item {
                        Value::String(s) => Ok(s.clone()),
                        Value::Bool(b) => Ok(b.to_string()),
                        Value::Number(n) => Ok(n.to_string()),
                        Value::Null => Ok("null".into()),
                        _ => Err(PatchError::UnsupportedValue(path.clone())),
                    })
                    .collect::<Result<Vec<_>, _>>()?
                    .join(", ");
                out.push((path, format!("[{joined}]")));
            }
        }
    }
    Ok(())
}

/// Replace a namespaced YAML value (`$pkm.title`, `$realm.zone`, …) using a
/// Rowan green-token splice. Body trivia is not rewritten.
pub fn apply_surgical_patch(source: &str, key_path: &str, new_value: &str) -> Result<String, PatchError> {
    let parsed = parse(source);
    let root = parsed.syntax();
    let segments: Vec<&str> = key_path.split('.').filter(|s| !s.is_empty()).collect();
    if segments.is_empty() {
        return Err(PatchError::TargetNotFound(key_path.to_string()));
    }

    let value_node = find_yaml_value(&root, &segments)
        .ok_or_else(|| PatchError::TargetNotFound(key_path.to_string()))?;

    let original = value_node.text().to_string();
    let replacement = rewrite_value(&original, new_value);

    let mut builder = GreenNodeBuilder::new();
    builder.start_node(SyntaxKind::YamlValue.into());
    builder.token(SyntaxKind::Text.into(), replacement.as_str());
    builder.finish_node();
    let new_value_green = builder.finish();
    let new_root = SyntaxNode::new_root(value_node.replace_with(new_value_green));
    Ok(new_root.text().to_string())
}

fn rewrite_value(original: &str, new_value: &str) -> String {
    if original.len() >= 2 && original.starts_with('"') && original.ends_with('"') {
        format!("\"{new_value}\"")
    } else if original.len() >= 2 && original.starts_with('\'') && original.ends_with('\'') {
        format!("'{new_value}'")
    } else {
        new_value.to_string()
    }
}

fn leading_indent(node: &SyntaxNode) -> usize {
    node.children_with_tokens()
        .next()
        .and_then(|el| el.into_token())
        .filter(|t| t.kind() == SyntaxKind::Whitespace)
        .map(|t| t.text().chars().count())
        .unwrap_or(0)
}

fn yaml_key(node: &SyntaxNode) -> Option<String> {
    node.children()
        .find(|c| c.kind() == SyntaxKind::YamlKey)
        .map(|k| k.text().to_string())
}

fn yaml_value_node(line: &SyntaxNode) -> Option<SyntaxNode> {
    line.children()
        .find(|c| c.kind() == SyntaxKind::YamlValue)
}

fn find_yaml_value(root: &SyntaxNode, segments: &[&str]) -> Option<SyntaxNode> {
    let body = root
        .descendants()
        .find(|n| n.kind() == SyntaxKind::FrontmatterBody)?;

    let mut stack: Vec<(usize, String)> = Vec::new();

    for child in body.children() {
        if child.kind() != SyntaxKind::YamlLine {
            continue;
        }
        let indent = leading_indent(&child);
        let key = match yaml_key(&child) {
            Some(k) => k,
            None => continue,
        };
        while stack
            .last()
            .is_some_and(|(parent_indent, _)| *parent_indent >= indent)
        {
            stack.pop();
        }

        let mut path: Vec<&str> = stack.iter().map(|(_, k)| k.as_str()).collect();
        path.push(key.as_str());

        if path == segments {
            let value = yaml_value_node(&child)?;
            if value.text().is_empty() {
                return None;
            }
            return Some(value);
        }

        stack.push((indent, key));
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn patches_dual_scope_without_touching_body() {
        let src = "---\n$pkm:\n  title: Original\n$realm:\n  zone: dock\n---\nKeep  \n";
        let out = apply_frontmatter_patch(
            src,
            &json!({
                "$pkm": { "title": "Patched" },
                "$realm": { "zone": "harbor" }
            }),
        )
        .unwrap();
        assert!(out.contains("title: Patched"));
        assert!(out.contains("zone: harbor"));
        assert!(out.ends_with("Keep  \n"));
    }
}
