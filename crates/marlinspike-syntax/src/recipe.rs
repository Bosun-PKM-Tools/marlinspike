//! Typed AST for `$recipe` frontmatter schemas.
//!
//! Nodes wrap lossless Rowan CST entries so quantity/unit/name, step blocks, and
//! inline yield / prep / cook / temperature attributes can be inspected without
//! dropping whitespace or comments.

use marlinspike_ast::{SyntaxKind, SyntaxNode};

/// Inline recipe timing / yield / temperature attributes under `$recipe`.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RecipeAttribute {
    pub key: String,
    pub value: String,
}

/// One ingredient entry: quantity + optional unit + name.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Ingredient {
    pub quantity: Option<String>,
    pub unit: Option<String>,
    pub name: Option<String>,
}

/// A preparation step under `$recipe.steps` or a markdown instruction block.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Step {
    pub text: String,
}

/// Structured view of a `$recipe` frontmatter block.
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct RecipeSchema {
    pub yield_amount: Option<String>,
    pub prep_time: Option<String>,
    pub cook_time: Option<String>,
    pub temperature: Option<String>,
    pub ingredients: Vec<Ingredient>,
    pub steps: Vec<Step>,
}

impl RecipeSchema {
    /// True when at least one recipe field was present in frontmatter.
    pub fn is_empty(&self) -> bool {
        self.yield_amount.is_none()
            && self.prep_time.is_none()
            && self.cook_time.is_none()
            && self.temperature.is_none()
            && self.ingredients.is_empty()
            && self.steps.is_empty()
    }
}

/// Extract a [`RecipeSchema`] from a parsed document root, if `$recipe` exists.
pub fn recipe_schema_from_root(root: &SyntaxNode) -> Option<RecipeSchema> {
    let body = root
        .descendants()
        .find(|n| n.kind() == SyntaxKind::FrontmatterBody)?;

    let mut schema = RecipeSchema::default();
    let mut in_recipe = false;
    let mut recipe_indent = 0usize;
    let mut section: Section = Section::None;
    let mut current_ingredient: Option<Ingredient> = None;
    // Indent of top-level `$recipe.steps` items; nested sub-lists are ignored.
    let mut step_item_indent: Option<usize> = None;

    for child in body.children() {
        let line = unwrap_entry(&child);
        let indent = leading_indent(&line);
        let key = yaml_key(&line);
        let value = yaml_value(&line);

        if !in_recipe {
            if key.as_deref() == Some("$recipe") {
                in_recipe = true;
                recipe_indent = indent;
            }
            continue;
        }

        if indent <= recipe_indent && key.as_deref() != Some("$recipe") {
            // Left the `$recipe` scope.
            flush_ingredient(&mut schema, &mut current_ingredient);
            break;
        }

        let is_list = matches!(
            line.kind(),
            SyntaxKind::YamlListItem | SyntaxKind::IngredientItem | SyntaxKind::StepItem
        );

        if is_list {
            match section {
                Section::Ingredients => {
                    if let Some(k) = key.as_deref() {
                        // Mapping list head (`- quantity: …`)
                        flush_ingredient(&mut schema, &mut current_ingredient);
                        let mut ing = Ingredient {
                            quantity: None,
                            unit: None,
                            name: None,
                        };
                        assign_ingredient_field(&mut ing, k, value.clone());
                        current_ingredient = Some(ing);
                    } else if let Some(text) = value {
                        flush_ingredient(&mut schema, &mut current_ingredient);
                        schema.ingredients.push(Ingredient {
                            quantity: None,
                            unit: None,
                            name: Some(text),
                        });
                    }
                }
                Section::Steps => {
                    match step_item_indent {
                        None => {
                            step_item_indent = Some(indent);
                            if let Some(text) = value {
                                schema.steps.push(Step { text });
                            }
                        }
                        Some(top) if indent == top => {
                            if let Some(text) = value {
                                schema.steps.push(Step { text });
                            }
                        }
                        // Nested sub-list under a step — not a top-level instruction.
                        _ => {}
                    }
                }
                Section::None => {}
            }
            continue;
        }

        match key.as_deref() {
            Some("yield") => {
                flush_ingredient(&mut schema, &mut current_ingredient);
                section = Section::None;
                step_item_indent = None;
                schema.yield_amount = value;
            }
            Some("prep_time") => {
                flush_ingredient(&mut schema, &mut current_ingredient);
                section = Section::None;
                step_item_indent = None;
                schema.prep_time = value;
            }
            Some("cook_time") => {
                flush_ingredient(&mut schema, &mut current_ingredient);
                section = Section::None;
                step_item_indent = None;
                schema.cook_time = value;
            }
            Some("temperature") => {
                flush_ingredient(&mut schema, &mut current_ingredient);
                section = Section::None;
                step_item_indent = None;
                schema.temperature = value;
            }
            Some("ingredients") => {
                flush_ingredient(&mut schema, &mut current_ingredient);
                section = Section::Ingredients;
                step_item_indent = None;
            }
            Some("steps") => {
                flush_ingredient(&mut schema, &mut current_ingredient);
                section = Section::Steps;
                step_item_indent = None;
            }
            Some(field) if section == Section::Ingredients => {
                if let Some(ing) = current_ingredient.as_mut() {
                    assign_ingredient_field(ing, field, value);
                }
            }
            _ => {}
        }
    }

    flush_ingredient(&mut schema, &mut current_ingredient);
    if schema.is_empty() {
        None
    } else {
        Some(schema)
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Section {
    None,
    Ingredients,
    Steps,
}

fn flush_ingredient(schema: &mut RecipeSchema, current: &mut Option<Ingredient>) {
    if let Some(ing) = current.take() {
        schema.ingredients.push(ing);
    }
}

fn assign_ingredient_field(ing: &mut Ingredient, field: &str, value: Option<String>) {
    match field {
        "quantity" => ing.quantity = value,
        "unit" => ing.unit = value,
        "name" => ing.name = value,
        _ => {}
    }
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
    use marlinspike_ast::parse;

    #[test]
    fn extracts_recipe_schema_with_attrs_and_ingredients() {
        let src = "---\n$pkm:\n  title: Soup\n$recipe:\n  yield: 4 servings\n  prep_time: PT15M\n  cook_time: PT30M\n  temperature: 350F\n  ingredients:\n    - quantity: \"1\"\n      unit: tsp\n      name: salt\n  steps:\n    - Stir gently.\n---\n## Instructions\nEat.  \n";
        let root = parse(src).syntax();
        let schema = recipe_schema_from_root(&root).expect("recipe");
        assert_eq!(schema.yield_amount.as_deref(), Some("4 servings"));
        assert_eq!(schema.prep_time.as_deref(), Some("PT15M"));
        assert_eq!(schema.cook_time.as_deref(), Some("PT30M"));
        assert_eq!(schema.temperature.as_deref(), Some("350F"));
        assert_eq!(schema.ingredients.len(), 1);
        assert_eq!(schema.ingredients[0].quantity.as_deref(), Some("\"1\""));
        assert_eq!(schema.ingredients[0].unit.as_deref(), Some("tsp"));
        assert_eq!(schema.ingredients[0].name.as_deref(), Some("salt"));
        assert_eq!(schema.steps.len(), 1);
        assert_eq!(schema.steps[0].text, "Stir gently.");
    }
}
