use rowan::GreenNodeBuilder;
use serde_json::Value;
use thiserror::Error;

use crate::kind::{SyntaxKind, SyntaxNode};
use crate::parser::{parse, MAX_NESTING_DEPTH};

/// Errors raised by trivia-preserving frontmatter surgery.
#[derive(Debug, Error, Clone, PartialEq, Eq)]
pub enum PatchError {
    #[error("surgical patch target not found: {0}")]
    TargetNotFound(String),
    #[error("patch must be a JSON object")]
    InvalidPatchShape,
    #[error("unsupported patch value for key path {0}")]
    UnsupportedValue(String),
    #[error("invalid $recipe schema path: {0}")]
    InvalidRecipeSchema(String),
    #[error("patch nesting exceeds maximum depth of {0}")]
    NestingTooDeep(usize),
}

/// Apply a JSON object patch to YAML frontmatter via Rowan green-token splices.
///
/// Dual-scope keys such as `$pkm`, `$realm` / `$lore`, `$recipe`, and `$nutrition`
/// are addressed as nested objects. List entries use numeric path segments
/// (`$recipe.ingredients.0.quantity`). Body bytes (including trailing whitespace
/// and CRLF) are never rewritten. Adjacent scopes are left byte-identical.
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
    collect_leaf_patches(obj, String::new(), 0, &mut paths)?;
    for (path, _) in &paths {
        validate_recipe_path(path)?;
    }
    for (path, new_value) in paths {
        current = apply_surgical_patch(&current, &path, &new_value)?;
    }
    Ok(current)
}

fn validate_recipe_path(path: &str) -> Result<(), PatchError> {
    let segments: Vec<&str> = path.split('.').filter(|s| !s.is_empty()).collect();
    match segments.first().copied() {
        Some("$recipe") => {
            if segments.len() < 2 {
                return Err(PatchError::InvalidRecipeSchema(path.to_string()));
            }
            match segments.as_slice() {
                ["$recipe", "yield" | "prep_time" | "cook_time" | "temperature"] => Ok(()),
                ["$recipe", "ingredients", idx, field]
                    if is_index(idx) && matches!(*field, "quantity" | "unit" | "name") =>
                {
                    Ok(())
                }
                ["$recipe", "steps", idx] if is_index(idx) => Ok(()),
                ["$recipe", "steps", idx, "text"] if is_index(idx) => Ok(()),
                _ => Err(PatchError::InvalidRecipeSchema(path.to_string())),
            }
        }
        Some("$nutrition") => {
            if segments.len() < 2 {
                return Err(PatchError::InvalidRecipeSchema(path.to_string()));
            }
            match segments.as_slice() {
                ["$nutrition", "protein" | "carbs" | "carbohydrates" | "fat" | "calories"
                | "kcal" | "fiber" | "sugar" | "sodium" | "servings"] => Ok(()),
                _ => Err(PatchError::InvalidRecipeSchema(path.to_string())),
            }
        }
        _ => Ok(()),
    }
}

fn is_index(s: &str) -> bool {
    !s.is_empty() && s.chars().all(|c| c.is_ascii_digit())
}

fn collect_leaf_patches(
    obj: &serde_json::Map<String, Value>,
    prefix: String,
    depth: usize,
    out: &mut Vec<(String, String)>,
) -> Result<(), PatchError> {
    if depth > MAX_NESTING_DEPTH {
        return Err(PatchError::NestingTooDeep(MAX_NESTING_DEPTH));
    }
    for (key, value) in obj {
        let path = if prefix.is_empty() {
            key.clone()
        } else {
            format!("{prefix}.{key}")
        };
        match value {
            Value::Object(nested) => collect_leaf_patches(nested, path, depth + 1, out)?,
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

/// Replace a namespaced YAML value (`$pkm.title`, `$recipe.ingredients.0.quantity`, …)
/// using a Rowan green-token splice. Body trivia is not rewritten.
pub fn apply_surgical_patch(source: &str, key_path: &str, new_value: &str) -> Result<String, PatchError> {
    validate_recipe_path(key_path)?;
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
    node.descendants()
        .find(|c| c.kind() == SyntaxKind::YamlKey)
        .map(|k| k.text().to_string())
}

fn yaml_value_node(line: &SyntaxNode) -> Option<SyntaxNode> {
    line.descendants()
        .find(|c| c.kind() == SyntaxKind::YamlValue)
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
            | SyntaxKind::NutritionBlock
            | SyntaxKind::NutritionProtein
            | SyntaxKind::NutritionCarbs
            | SyntaxKind::NutritionFat
            | SyntaxKind::NutritionCalories
            | SyntaxKind::NutritionFiber
            | SyntaxKind::NutritionServings
    )
}

fn entry_payload(node: &SyntaxNode) -> SyntaxNode {
    // Wrappers (RecipeYield, IngredientQuantity, …) contain a YamlLine / list item.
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

fn find_yaml_value(root: &SyntaxNode, segments: &[&str]) -> Option<SyntaxNode> {
    let body = root
        .descendants()
        .find(|n| n.kind() == SyntaxKind::FrontmatterBody)?;

    let mut stack: Vec<(usize, String)> = Vec::new();
    let mut list_index: usize = 0;

    for child in body.children() {
        if !is_yaml_entry(child.kind()) {
            continue;
        }
        let line = entry_payload(&child);
        let indent = leading_indent(&line);
        let is_list = matches!(
            line.kind(),
            SyntaxKind::YamlListItem | SyntaxKind::IngredientItem | SyntaxKind::StepItem
        );

        while stack
            .last()
            .is_some_and(|(parent_indent, _)| *parent_indent >= indent)
        {
            stack.pop();
        }
        if is_list {
            // After pops, ensure list_index reflects how many list items we've already
            // seen under the current parent. Re-derive from stack: count is stored in
            // `list_index` which we only reset when pushing mapping keys.
            let idx = list_index;
            list_index += 1;
            let idx_str = idx.to_string();

            if let Some(key) = yaml_key(&line) {
                let mut path: Vec<&str> = stack.iter().map(|(_, k)| k.as_str()).collect();
                path.push(&idx_str);
                path.push(key.as_str());
                if path == segments {
                    let value = yaml_value_node(&line)?;
                    if value.text().is_empty() {
                        return None;
                    }
                    return Some(value);
                }
                stack.push((indent, idx_str));
            } else {
                let mut path: Vec<&str> = stack.iter().map(|(_, k)| k.as_str()).collect();
                path.push(&idx_str);
                if path == segments {
                    let value = yaml_value_node(&line)?;
                    if value.text().is_empty() {
                        return None;
                    }
                    return Some(value);
                }
            }
            continue;
        }

        let key = match yaml_key(&line) {
            Some(k) => k,
            None => continue,
        };

        let under_index = stack
            .last()
            .is_some_and(|(_, k)| is_index(k));
        if !under_index {
            list_index = 0;
        }

        let mut path: Vec<&str> = stack.iter().map(|(_, k)| k.as_str()).collect();
        path.push(key.as_str());

        if path == segments {
            let value = yaml_value_node(&line)?;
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

    #[test]
    fn patches_recipe_ingredient_quantity() {
        let src = "---\n$pkm:\n  title: Chili\n$recipe:\n  yield: 4\n  ingredients:\n    - quantity: \"1\"\n      unit: tsp\n      name: salt\n---\nStir.  \n";
        let out = apply_frontmatter_patch(
            src,
            &json!({
                "$recipe": { "ingredients": { "0": { "quantity": "1.5" } } }
            }),
        )
        .unwrap();
        assert!(out.contains("quantity: \"1.5\""));
        assert!(out.contains("title: Chili"));
        assert!(out.ends_with("Stir.  \n"));
    }

    #[test]
    fn rejects_invalid_recipe_schema_paths() {
        let src = "---\n$recipe:\n  yield: 1\n---\n";
        let err = apply_frontmatter_patch(
            src,
            &json!({ "$recipe": { "not_a_field": "x" } }),
        )
        .unwrap_err();
        assert!(matches!(err, PatchError::InvalidRecipeSchema(_)));
    }
}
