//! Typed AST for `$nutrition` frontmatter and Markdown macro summary blocks.
//!
//! Nodes wrap lossless Rowan CST entries so protein / carbs / fat / calories
//! (and related macros) can be inspected and scaled without dropping whitespace
//! or comments. Body prose stays byte-exact; only `$nutrition` value leaves are
//! rewritten via surgical frontmatter patches.

use marlinspike_ast::{apply_frontmatter_patch, parse, PatchError, SyntaxKind, SyntaxNode};
use serde_json::{json, Map, Value};
use thiserror::Error;

use crate::scale::{scale_amount_preserving_suffix, AmountError, MAX_SCALE_FACTOR};

/// Errors raised while scaling a nutrition document.
#[derive(Debug, Error, Clone, PartialEq)]
pub enum NutritionError {
    #[error("scale factor must be a finite positive number within allowed range")]
    InvalidFactor,
    #[error("document has no $nutrition frontmatter block")]
    NoNutrition,
    #[error("unparseable nutrition value for {0}: {1}")]
    UnparseableValue(String, String),
    #[error("arithmetic overflow while scaling nutrition values")]
    ArithmeticOverflow,
    #[error(transparent)]
    Patch(#[from] PatchError),
}

/// One macro row under `$nutrition` (protein, carbs, …).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct NutritionMacro {
    pub key: String,
    pub value: String,
}

/// Structured view of a `$nutrition` frontmatter block.
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct NutritionSchema {
    pub servings: Option<String>,
    pub protein: Option<String>,
    pub carbs: Option<String>,
    pub fat: Option<String>,
    pub calories: Option<String>,
    pub fiber: Option<String>,
    /// Original key/value pairs in document order (used for surgical patches).
    pub fields: Vec<NutritionMacro>,
}

impl NutritionSchema {
    /// True when at least one nutrition field was present in frontmatter.
    pub fn is_empty(&self) -> bool {
        self.fields.is_empty()
    }
}

/// One line in a Markdown macro summary under a nutrition heading.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct MacroSummaryEntry {
    pub label: String,
    pub value: String,
}

/// Markdown macro summary block following a `## Nutrition` / `## Macros` heading.
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct MacroSummaryBlock {
    pub heading: String,
    pub entries: Vec<MacroSummaryEntry>,
}

fn is_scalable_nutrition_key(key: &str) -> bool {
    matches!(
        key,
        "servings"
            | "protein"
            | "carbs"
            | "carbohydrates"
            | "fat"
            | "calories"
            | "kcal"
            | "fiber"
            | "sugar"
            | "sodium"
    )
}

/// Extract a [`NutritionSchema`] from a parsed document root, if `$nutrition` exists.
pub fn nutrition_schema_from_root(root: &SyntaxNode) -> Option<NutritionSchema> {
    let body = root
        .descendants()
        .find(|n| n.kind() == SyntaxKind::FrontmatterBody)?;

    let mut schema = NutritionSchema::default();
    let mut in_nutrition = false;
    let mut nutrition_indent = 0usize;

    for child in body.children() {
        let line = unwrap_entry(&child);
        let indent = leading_indent(&line);
        let key = yaml_key(&line);
        let value = yaml_value(&line);

        if !in_nutrition {
            if key.as_deref() == Some("$nutrition") {
                in_nutrition = true;
                nutrition_indent = indent;
            }
            continue;
        }

        if indent <= nutrition_indent && key.as_deref() != Some("$nutrition") {
            break;
        }

        let Some(field) = key.as_deref() else {
            continue;
        };
        let Some(val) = value else {
            continue;
        };
        if !is_scalable_nutrition_key(field) {
            continue;
        }

        schema.fields.push(NutritionMacro {
            key: field.to_string(),
            value: val.clone(),
        });

        match field {
            "servings" => schema.servings = Some(val),
            "protein" => schema.protein = Some(val),
            "carbs" | "carbohydrates" => schema.carbs = Some(val),
            "fat" => schema.fat = Some(val),
            "calories" | "kcal" => schema.calories = Some(val),
            "fiber" => schema.fiber = Some(val),
            _ => {}
        }
    }

    if schema.is_empty() {
        None
    } else {
        Some(schema)
    }
}

/// Extract Markdown macro summary blocks (`## Nutrition` / `## Macros` + bullets).
pub fn macro_summary_blocks_from_root(root: &SyntaxNode) -> Vec<MacroSummaryBlock> {
    let Some(body) = root.descendants().find(|n| n.kind() == SyntaxKind::Body) else {
        return Vec::new();
    };

    let mut blocks = Vec::new();
    let mut current: Option<MacroSummaryBlock> = None;

    for child in body.children() {
        match child.kind() {
            SyntaxKind::NutritionSection => {
                if let Some(block) = current.take() {
                    blocks.push(block);
                }
                current = Some(MacroSummaryBlock {
                    heading: child.text().to_string(),
                    entries: Vec::new(),
                });
            }
            SyntaxKind::Heading | SyntaxKind::RecipeSection => {
                if let Some(block) = current.take() {
                    blocks.push(block);
                }
            }
            SyntaxKind::BulletItem => {
                if let Some(block) = current.as_mut() {
                    if let Some(entry) = parse_macro_bullet(&child.text().to_string()) {
                        block.entries.push(entry);
                    }
                }
            }
            _ => {}
        }
    }
    if let Some(block) = current.take() {
        blocks.push(block);
    }
    blocks
}

/// Scale `$nutrition` macro values by `factor`.
///
/// Fraction / mixed / decimal formatting and unit suffixes (`g`, `kcal`, …) are
/// preserved when sensible. Comments, `$pkm` / `$recipe`, body markdown, and
/// CRLF outside the rewritten value leaves stay byte-exact.
pub fn scale_nutrition(source: &str, factor: f64) -> Result<String, NutritionError> {
    if !factor.is_finite() || factor <= 0.0 || factor > MAX_SCALE_FACTOR {
        return Err(NutritionError::InvalidFactor);
    }

    let parsed = parse(source);
    let schema =
        nutrition_schema_from_root(&parsed.syntax()).ok_or(NutritionError::NoNutrition)?;

    let mut nutrition = Map::new();
    for field in &schema.fields {
        let scaled = scale_amount_preserving_suffix(&field.value, factor).map_err(|e| match e {
            AmountError::Overflow => NutritionError::ArithmeticOverflow,
            AmountError::Unparseable => {
                NutritionError::UnparseableValue(field.key.clone(), field.value.clone())
            }
        })?;
        nutrition.insert(field.key.clone(), json!(scaled));
    }

    if nutrition.is_empty() {
        return Ok(source.to_string());
    }

    let patch = json!({ "$nutrition": Value::Object(nutrition) });
    Ok(apply_frontmatter_patch(source, &patch)?)
}

fn parse_macro_bullet(line: &str) -> Option<MacroSummaryEntry> {
    let trimmed = line.trim_start();
    let content = trimmed.strip_prefix('-')?.trim_start();
    let (label, value) = content.split_once(':')?;
    let label = label.trim();
    let value = value.trim();
    if label.is_empty() || value.is_empty() {
        return None;
    }
    Some(MacroSummaryEntry {
        label: label.to_string(),
        value: value.to_string(),
    })
}

fn unwrap_entry(node: &SyntaxNode) -> SyntaxNode {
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

fn yaml_key(node: &SyntaxNode) -> Option<String> {
    node.descendants()
        .find(|c| c.kind() == SyntaxKind::YamlKey)
        .map(|k| k.text().to_string())
}

fn yaml_value(node: &SyntaxNode) -> Option<String> {
    node.descendants()
        .find(|c| c.kind() == SyntaxKind::YamlValue)
        .map(|v| v.text().to_string())
        .filter(|s| !s.is_empty())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn extracts_nutrition_schema_and_macro_summary() {
        let src = "---\n$pkm:\n  title: Chili\n# comment\n$nutrition:\n  servings: 4\n  protein: 12g\n  carbs: 24g\n  fat: 8g\n  calories: 220\n  fiber: 3g\n---\n## Nutrition\n- Protein: 12g\n- Carbs: 24g\n\n## Instructions\nEat.  \n";
        let root = parse(src).syntax();
        let schema = nutrition_schema_from_root(&root).expect("nutrition");
        assert_eq!(schema.servings.as_deref(), Some("4"));
        assert_eq!(schema.protein.as_deref(), Some("12g"));
        assert_eq!(schema.carbs.as_deref(), Some("24g"));
        assert_eq!(schema.fat.as_deref(), Some("8g"));
        assert_eq!(schema.calories.as_deref(), Some("220"));
        assert_eq!(schema.fiber.as_deref(), Some("3g"));

        let blocks = macro_summary_blocks_from_root(&root);
        assert_eq!(blocks.len(), 1);
        assert!(blocks[0].heading.contains("Nutrition"));
        assert_eq!(blocks[0].entries.len(), 2);
        assert_eq!(blocks[0].entries[0].label, "Protein");
        assert_eq!(blocks[0].entries[0].value, "12g");
    }

    #[test]
    fn scales_macros_2x_preserving_comment_and_body() {
        let src = "---\n$pkm:\n  title: Chili\n# keep YAML comments lossless\n$recipe:\n  yield: 4 servings\n$nutrition:\n  servings: 4\n  protein: 12g\n  carbs: 24g\n  fat: 8g\n  calories: 220\n---\n## Nutrition\n- Protein: 12g\n\nBody stays.  \n";
        let out = scale_nutrition(src, 2.0).unwrap();
        assert!(out.contains("servings: 8"));
        assert!(out.contains("protein: 24g"));
        assert!(out.contains("carbs: 48g"));
        assert!(out.contains("fat: 16g"));
        assert!(out.contains("calories: 440"));
        assert!(out.contains("# keep YAML comments lossless"));
        assert!(out.contains("yield: 4 servings"));
        assert!(out.contains("- Protein: 12g"));
        assert!(out.ends_with("Body stays.  \n"));
    }

    #[test]
    fn rejects_non_positive_factor() {
        let src = "---\n$nutrition:\n  protein: 1g\n---\n";
        assert_eq!(
            scale_nutrition(src, 0.0).unwrap_err(),
            NutritionError::InvalidFactor
        );
    }
}
