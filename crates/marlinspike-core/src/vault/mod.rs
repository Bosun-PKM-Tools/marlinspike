//! Vault-scoped CST task surgery with in-place state-manifest updates.
//!
//! [`toggle_task_in_vault`] applies [`crate::toggle_task_state`] to one note,
//! persists it with [`crate::write_atomic`], then patches only that path's
//! `.bosun/state.json` fingerprint. Sibling entries are left untouched and the
//! vault is not re-walked.
//!
//! Age envelope helpers for sovereign note bodies live in [`crypto`].

pub mod crypto;

pub use crypto::{
    decrypt_vault_note, decrypt_vault_payload, encrypt_vault_note, encrypt_vault_payload,
    split_frontmatter_and_body, CryptoError,
};

use std::fs;
use std::io;
use std::path::{Component, Path, PathBuf};

use thiserror::Error;

use crate::fs::{mtime_ns, relative_key, sha256_bytes, write_atomic, FileRecord, FsError, VaultManifest};
use crate::tasks::{toggle_task_state, SyntaxError, TaskState};

const STATE_JSON: &str = ".bosun/state.json";

/// Single-path fingerprint written back into `.bosun/state.json`.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ChangeRecord {
    /// Vault-relative path using `/` separators.
    pub path: String,
    pub record: FileRecord,
}

/// Errors from vault-scoped task mutation.
#[derive(Debug, Error)]
pub enum VaultError {
    #[error(transparent)]
    Fs(#[from] FsError),
    #[error(transparent)]
    Syntax(#[from] SyntaxError),
    #[error("path is outside the vault root: {0}")]
    PathEscape(String),
    #[error("note is not valid UTF-8: {0}")]
    InvalidUtf8(String),
}

impl From<io::Error> for VaultError {
    fn from(err: io::Error) -> Self {
        VaultError::Fs(err.into())
    }
}

/// Toggle a task checkbox in `rel_path` and update that file's manifest entry.
///
/// The note is rewritten atomically. `.bosun/state.json` is loaded (or created),
/// the single relative-path record is replaced with the new `mtime_ns` / `size`
/// / `sha256`, and the manifest is written atomically. Other vault files are
/// not hashed or walked.
pub fn toggle_task_in_vault(
    vault_root: &Path,
    rel_path: &Path,
    byte_offset: usize,
    target_state: TaskState,
) -> Result<ChangeRecord, VaultError> {
    let (abs_path, _) = resolve_in_vault(vault_root, rel_path)?;
    let source = read_note(&abs_path)?;
    let updated = toggle_task_state(&source, byte_offset, target_state)?;

    write_atomic(&abs_path, updated.as_bytes())?;
    record_file_in_manifest(vault_root, rel_path, updated.as_bytes())
}

/// Walk parents of `start` looking for a `.bosun` directory.
pub fn find_vault_root(start: &Path) -> Option<PathBuf> {
    let mut dir = if start.is_dir() {
        Some(start)
    } else {
        start.parent()
    };
    while let Some(current) = dir {
        if current.join(".bosun").is_dir() {
            return Some(current.to_path_buf());
        }
        dir = current.parent();
    }
    None
}

/// Patch one relative path's fingerprint in `.bosun/state.json` without a vault walk.
pub fn record_file_in_manifest(
    vault_root: &Path,
    rel_path: &Path,
    content: &[u8],
) -> Result<ChangeRecord, VaultError> {
    let (abs_path, key) = resolve_in_vault(vault_root, rel_path)?;
    let meta = fs::metadata(&abs_path)?;
    let record = FileRecord {
        mtime_ns: mtime_ns(&meta)?,
        size: meta.len(),
        sha256: sha256_bytes(content),
        is_tombstone: false,
    };

    let state_path = vault_root.join(STATE_JSON);
    let mut manifest = load_manifest(&state_path)?;
    manifest.files.insert(key.clone(), record.clone());
    write_atomic(&state_path, &manifest.to_vec()?)?;

    Ok(ChangeRecord {
        path: key,
        record,
    })
}

fn resolve_in_vault(vault_root: &Path, rel_path: &Path) -> Result<(PathBuf, String), VaultError> {
    if rel_path.as_os_str().is_empty() || rel_path.is_absolute() {
        return Err(VaultError::PathEscape(rel_path.display().to_string()));
    }
    for component in rel_path.components() {
        match component {
            Component::Normal(_) => {}
            _ => {
                return Err(VaultError::PathEscape(rel_path.display().to_string()));
            }
        }
    }
    Ok((vault_root.join(rel_path), relative_key(rel_path)))
}

fn read_note(path: &Path) -> Result<String, VaultError> {
    let bytes = fs::read(path)?;
    String::from_utf8(bytes).map_err(|_| VaultError::InvalidUtf8(path.display().to_string()))
}

fn load_manifest(path: &Path) -> Result<VaultManifest, VaultError> {
    match fs::read(path) {
        Ok(bytes) => Ok(VaultManifest::from_slice(&bytes)?),
        Err(err) if err.kind() == io::ErrorKind::NotFound => Ok(VaultManifest::default()),
        Err(err) => Err(err.into()),
    }
}
