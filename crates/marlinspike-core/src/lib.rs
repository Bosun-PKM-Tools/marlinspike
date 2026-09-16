//! Integration façade for Marlinspike CST surgery.
//!
//! Re-exports the Rowan patcher and recipe dialect typed views used by KPP and
//! acid tests.

pub use marlinspike_ast::{
    apply_frontmatter_patch, apply_surgical_patch, parse, syntax_to_json, Parse, PatchError,
    SyntaxKind, SyntaxNode,
};
pub use marlinspike_syntax::{
    convert_recipe_units, recipe_schema_from_root, scale_recipe_yield, ConvertError,
    Ingredient, RecipeAttribute, RecipeSchema, ScaleError, Step, UnitSystem,
};
