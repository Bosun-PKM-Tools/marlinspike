//! CST batch mutation: parse once, apply many edits atomically.
//! Incremental content-hash cache for green-tree reuse.
//! Precision TextRange replacement with green-node recycling.

pub mod batch;
pub mod cache;
pub mod range_edit;

pub use batch::{
    apply_batch_mutations, apply_batch_mutations_to_path, BatchError, Operation,
};
pub use cache::{CstCache, DEFAULT_CST_CACHE_CAPACITY};
pub use range_edit::{
    replace_range, replace_range_in_source, text_range, RangeEditError,
};
