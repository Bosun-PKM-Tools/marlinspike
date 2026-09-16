//! Typed syntax views over the Marlinspike Rowan CST.
//!
//! The green tree and surgical patchers live in [`marlinspike_ast`]. This crate
//! exposes dialect-specific AST wrappers without rewriting trivia.

pub mod convert;
pub mod nutrition;
pub mod recipe;
pub mod scale;
pub mod steps;

pub use convert::{convert_recipe_units, ConvertError, UnitSystem};
pub use nutrition::{
    macro_summary_blocks_from_root, nutrition_schema_from_root, scale_nutrition, MacroSummaryBlock,
    MacroSummaryEntry, NutritionError, NutritionMacro, NutritionSchema,
};
pub use recipe::{
    recipe_schema_from_root, Ingredient, RecipeAttribute, RecipeSchema, Step,
};
pub use scale::{scale_recipe_yield, ScaleError, MAX_SCALE_FACTOR};
pub use steps::{insert_recipe_step, reorder_recipe_steps, StepError};
