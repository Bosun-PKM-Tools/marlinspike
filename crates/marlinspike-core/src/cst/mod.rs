//! CST batch mutation: parse once, apply many edits atomically.

pub mod batch;

pub use batch::{
    apply_batch_mutations, apply_batch_mutations_to_path, BatchError, Operation,
};
