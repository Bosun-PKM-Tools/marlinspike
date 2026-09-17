//! Filesystem invariants: atomic durable writes and vault state manifests.

mod atomic;
mod manifest;

pub use atomic::write_atomic;
pub use manifest::{scan_vault_changes, ChangeSet, FileRecord, VaultManifest};

pub(crate) use manifest::{mtime_ns, relative_key, sha256_bytes};

use thiserror::Error;

/// Errors from atomic writes and vault scans.
#[derive(Debug, Error)]
pub enum FsError {
    #[error(transparent)]
    Io(#[from] std::io::Error),
    #[error(transparent)]
    Json(#[from] serde_json::Error),
}
