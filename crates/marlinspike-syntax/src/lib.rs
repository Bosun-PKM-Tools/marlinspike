//! Typed syntax views over the Marlinspike Rowan CST.
//!
//! The green tree and surgical patchers live in [`marlinspike_ast`]. This crate
//! exposes dialect-specific AST wrappers without rewriting trivia.

pub mod convert;
pub mod recipe;
pub mod scale;
pub mod steps;

pub use convert::{convert_recipe_units, ConvertError, UnitSystem};
pub use recipe::{
    Ingredient, RecipeAttribute, RecipeSchema, Step, recipe_schema_from_root,
};
pub use scale::{scale_recipe_yield, ScaleError};
pub use steps::{insert_recipe_step, reorder_recipe_steps, StepError};
