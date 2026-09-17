//! Rowan CST for Marlinspike notes with trivia-preserving surgical patches.
//!
//! Every input byte is retained as a token so [`Parse::to_source`] round-trips,
//! including Markdown hard-break trailing spaces and CRLF newlines. Dual-scope
//! frontmatter (`$pkm` + realm / `$recipe` / `$nutrition` blocks) is first-class in the lexer and CST.
//!
//! ```
//! use marlinspike_ast::{apply_frontmatter_patch, parse};
//! use serde_json::json;
//!
//! let src = "---\n$pkm:\n  title: X\n$realm:\n  zone: dock\n---\nHello  \n";
//! assert_eq!(parse(src).to_source(), src);
//! let patched = apply_frontmatter_patch(src, &json!({ "$pkm": { "title": "Y" } })).unwrap();
//! assert!(patched.contains("title: Y"));
//! assert!(patched.ends_with("Hello  \n"));
//! ```

pub mod kind;
pub mod lexer;
pub mod parser;
pub mod patch;

pub use kind::{MarlinspikeLanguage, SyntaxElement, SyntaxKind, SyntaxNode, SyntaxToken};
pub use parser::{parse, Parse, MAX_NESTING_DEPTH};
pub use patch::{apply_frontmatter_patch, apply_surgical_patch, PatchError};

use serde_json::{json, Value};

/// Serialize a CST root into a JSON-friendly AST summary for KPP clients.
pub fn syntax_to_json(root: &SyntaxNode) -> Value {
    node_to_json(root, 0)
}

fn node_to_json(node: &SyntaxNode, depth: usize) -> Value {
    if depth > MAX_NESTING_DEPTH {
        return json!({
            "type": "error",
            "kind": "NestingTooDeep",
            "value": format!("AST nesting exceeds maximum depth of {MAX_NESTING_DEPTH}"),
        });
    }

    let kind = format!("{:?}", node.kind());
    let mut children: Vec<Value> = node
        .children()
        .map(|child| node_to_json(&child, depth + 1))
        .collect();

    // Leaf-ish body lines expose their text for Harbormaster-style consumers.
    if children.is_empty() {
        let text = node.text().to_string();
        return json!({
            "type": kind_to_type(node.kind()),
            "kind": kind,
            "value": text,
        });
    }

    // Promote Root → document for adapter contracts.
    let ty = kind_to_type(node.kind());
    if node.kind() == SyntaxKind::Heading {
        let depth_marks = node
            .children_with_tokens()
            .filter_map(|el| el.into_token())
            .find(|t| t.kind() == SyntaxKind::HeadingMarks)
            .map(|t| t.text().chars().filter(|c| *c == '#').count())
            .unwrap_or(1);
        return json!({
            "type": ty,
            "kind": kind,
            "depth": depth_marks,
            "children": children,
        });
    }

    // Drop empty structural noise from JSON view while keeping CST lossless.
    children.retain(|c| c.get("type").and_then(|t| t.as_str()) != Some("trivia"));

    json!({
        "type": ty,
        "kind": kind,
        "children": children,
    })
}

fn kind_to_type(kind: SyntaxKind) -> &'static str {
    match kind {
        SyntaxKind::Root => "document",
        SyntaxKind::Frontmatter => "frontmatter",
        SyntaxKind::FrontmatterBody => "frontmatter_body",
        SyntaxKind::YamlLine => "yaml_line",
        SyntaxKind::YamlListItem => "yaml_list_item",
        SyntaxKind::YamlComment => "yaml_comment",
        SyntaxKind::YamlKey => "yaml_key",
        SyntaxKind::YamlValue => "yaml_value",
        SyntaxKind::Body => "body",
        SyntaxKind::Heading => "heading",
        SyntaxKind::BulletItem => "bullet_item",
        SyntaxKind::Paragraph => "paragraph",
        SyntaxKind::SceneHeading => "scene_heading",
        SyntaxKind::CharacterCue => "character_cue",
        SyntaxKind::Dialogue => "dialogue",
        SyntaxKind::Parenthetical => "parenthetical",
        SyntaxKind::Transition => "transition",
        SyntaxKind::Action => "action",
        SyntaxKind::RecipeSection => "recipe_section",
        SyntaxKind::RecipeBlock => "recipe_block",
        SyntaxKind::IngredientList => "ingredient_list",
        SyntaxKind::IngredientItem => "ingredient_item",
        SyntaxKind::IngredientQuantity => "ingredient_quantity",
        SyntaxKind::IngredientUnit => "ingredient_unit",
        SyntaxKind::IngredientName => "ingredient_name",
        SyntaxKind::StepList => "step_list",
        SyntaxKind::StepItem => "step_item",
        SyntaxKind::RecipeYield => "recipe_yield",
        SyntaxKind::RecipePrepTime => "recipe_prep_time",
        SyntaxKind::RecipeCookTime => "recipe_cook_time",
        SyntaxKind::RecipeTemperature => "recipe_temperature",
        SyntaxKind::NutritionSection => "nutrition_section",
        SyntaxKind::NutritionBlock => "nutrition_block",
        SyntaxKind::NutritionProtein => "nutrition_protein",
        SyntaxKind::NutritionCarbs => "nutrition_carbs",
        SyntaxKind::NutritionFat => "nutrition_fat",
        SyntaxKind::NutritionCalories => "nutrition_calories",
        SyntaxKind::NutritionFiber => "nutrition_fiber",
        SyntaxKind::NutritionServings => "nutrition_servings",
        SyntaxKind::TransclusionBlock => "transclusion_block",
        SyntaxKind::TransclusionRealm => "transclusion_realm",
        SyntaxKind::TransclusionSelector => "transclusion_selector",
        SyntaxKind::TransclusionOptions => "transclusion_options",
        _ => "node",
    }
}
