//! Integration facade for Marlinspike CST surgery.
//!
//! Re-exports the Rowan patcher and recipe dialect typed views used by KPP and
//! acid tests.

pub mod cst;
pub mod fs;
pub mod propose_splice;
pub mod tasks;
pub mod transclusion;
pub mod vault;

pub use cst::{
    apply_batch_mutations, apply_batch_mutations_to_path, replace_range, replace_range_in_source,
    text_range, BatchError, CstCache, Operation, RangeEditError, DEFAULT_CST_CACHE_CAPACITY,
};
pub use fs::{
    build_graph_index, extract_note_edges, find_link_candidates, find_urn_candidates,
    find_urn_candidates_scalar, find_wikilink_candidates, find_wikilink_candidates_scalar,
    scan_vault_changes, write_atomic, ChangeSet, EdgeKind, FileRecord, FsError, GraphIndex,
    LinkCandidate, LinkCandidateKind, NoteEdges, OutboundEdge, RelationTarget, StringId,
    TransclusionTarget, VaultManifest,
};
pub use propose_splice::{
    propose_splice, ProposeSpliceError, ProposeSplicePayload, ProposeSpliceRequest,
    ProposedSplicePatch, SplicePolicy,
};
pub use marlinspike_ast::{
    apply_frontmatter_patch, apply_surgical_patch, parse, syntax_to_json, Parse, PatchError,
    SyntaxKind, SyntaxNode, MAX_NESTING_DEPTH,
};
pub use marlinspike_syntax::{
    convert_recipe_units, insert_recipe_step, macro_summary_blocks_from_root,
    nutrition_schema_from_root, recipe_schema_from_root, reorder_recipe_steps, scale_nutrition,
    scale_recipe_yield, ConvertError, Ingredient, MacroSummaryBlock, MacroSummaryEntry,
    NutritionError, NutritionMacro, NutritionSchema, RecipeAttribute, RecipeSchema, ScaleError,
    Step, StepError, UnitSystem,
};
pub use tasks::{toggle_task_state, MutationError, SyntaxError, TaskState};
pub use transclusion::{
    find_transclusions, replace_transclusion, replace_transclusion_at_offset, Transclusion,
    TransclusionError,
};
pub use vault::{
    decrypt_vault_note, decrypt_vault_payload, encrypt_vault_note, encrypt_vault_payload,
    find_vault_root, record_file_in_manifest, split_frontmatter_and_body, toggle_task_in_vault,
    ChangeRecord, CryptoError, VaultError,
};
