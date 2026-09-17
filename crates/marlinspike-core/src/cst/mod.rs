//! CST batch mutation: parse once, apply many edits atomically.
//! Incremental content-hash cache for green-tree reuse.

pub mod batch;
pub mod cache;

pub use batch::{
    apply_batch_mutations, apply_batch_mutations_to_path, BatchError, Operation,
};
pub use cache::{CstCache, DEFAULT_CST_CACHE_CAPACITY};