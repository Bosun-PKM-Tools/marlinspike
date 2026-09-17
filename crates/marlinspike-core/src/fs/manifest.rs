//! Vault state manifest (`.bosun/state.json`) and change detection.
//!
//! Unchanged files are classified from `mtime_ns` + `size` only — their bodies
//! are not re-read. Missing files stay in the manifest with `is_tombstone = true`.
//!
//! Live-file metadata and hashing run concurrently via Rayon; aggregation into
//! `ChangeSet` / `VaultManifest` is done on the calling thread after workers
//! finish (no shared mutable state across threads).

use std::collections::BTreeMap;
use std::fs::{self, File};
use std::io::Read;
use std::path::{Path, PathBuf};
use std::time::UNIX_EPOCH;

use rayon::prelude::*;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

use super::atomic::is_atomic_tmp_name;
use super::FsError;

/// 64 KiB streaming window — never a multi-megabyte bounce buffer.
const STREAM_BUF: usize = 64 * 1024;

/// On-disk `.bosun/state.json` document.
#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct VaultManifest {
    pub files: BTreeMap<String, FileRecord>,
}

/// Per-file fingerprint stored in the manifest.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct FileRecord {
    pub mtime_ns: u64,
    pub size: u64,
    pub sha256: String,
    #[serde(rename = "tombstone")]
    pub is_tombstone: bool,
}

/// Classification of vault paths relative to a previous manifest.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ChangeSet {
    pub added: Vec<String>,
    pub modified: Vec<String>,
    pub unchanged: Vec<String>,
    pub tombstoned: Vec<String>,
    /// Manifest to persist as the next `.bosun/state.json`.
    pub manifest: VaultManifest,
}

impl VaultManifest {
    /// Parse a `.bosun/state.json` document from bytes.
    pub fn from_slice(bytes: &[u8]) -> Result<Self, FsError> {
        Ok(serde_json::from_slice(bytes)?)
    }

    /// Serialize to compact JSON bytes.
    pub fn to_vec(&self) -> Result<Vec<u8>, FsError> {
        Ok(serde_json::to_vec(self)?)
    }
}

#[derive(Debug)]
enum LiveKind {
    Added,
    Modified,
    Unchanged,
}

#[derive(Debug)]
struct LiveOutcome {
    key: String,
    kind: LiveKind,
    record: FileRecord,
}

/// Diff `vault_root` against `previous_manifest`.
///
/// Directory entries are collected first, then metadata comparison and hashing
/// run in a Rayon worker pool. Live files whose stored `mtime_ns` and `size`
/// still match are listed as `unchanged` without hashing. Paths present in the
/// previous manifest but missing on disk are recorded with `is_tombstone = true`.
pub fn scan_vault_changes(
    vault_root: &Path,
    previous_manifest: Option<&VaultManifest>,
) -> Result<ChangeSet, FsError> {
    let mut on_disk: BTreeMap<String, PathBuf> = BTreeMap::new();
    collect_files(vault_root, vault_root, &mut on_disk)?;

    let prev_files = previous_manifest.map(|m| &m.files);

    // Parallel metadata / hash phase — each worker owns its outcome; no shared
    // mutable aggregation across threads.
    let mut outcomes: Vec<LiveOutcome> = on_disk
        .par_iter()
        .map(|(key, path)| process_live_file(key, path, prev_files))
        .collect::<Result<Vec<_>, FsError>>()?;

    // Restore BTreeMap key order so ChangeSet vectors match the serial scanner.
    outcomes.sort_by(|a, b| a.key.cmp(&b.key));

    let mut added = Vec::new();
    let mut modified = Vec::new();
    let mut unchanged = Vec::new();
    let mut tombstoned = Vec::new();
    let mut files: BTreeMap<String, FileRecord> = BTreeMap::new();

    for outcome in outcomes {
        match outcome.kind {
            LiveKind::Added => added.push(outcome.key.clone()),
            LiveKind::Modified => modified.push(outcome.key.clone()),
            LiveKind::Unchanged => unchanged.push(outcome.key.clone()),
        }
        files.insert(outcome.key, outcome.record);
    }

    if let Some(prev_files) = prev_files {
        for (key, rec) in prev_files {
            if files.contains_key(key) {
                continue;
            }
            if rec.is_tombstone {
                unchanged.push(key.clone());
                files.insert(key.clone(), rec.clone());
            } else {
                tombstoned.push(key.clone());
                files.insert(
                    key.clone(),
                    FileRecord {
                        mtime_ns: rec.mtime_ns,
                        size: rec.size,
                        sha256: rec.sha256.clone(),
                        is_tombstone: true,
                    },
                );
            }
        }
    }

    Ok(ChangeSet {
        added,
        modified,
        unchanged,
        tombstoned,
        manifest: VaultManifest { files },
    })
}

fn process_live_file(
    key: &str,
    path: &Path,
    prev_files: Option<&BTreeMap<String, FileRecord>>,
) -> Result<LiveOutcome, FsError> {
    let meta = fs::metadata(path)?;
    let mtime = mtime_ns(&meta)?;
    let size = meta.len();
    let prev_rec = prev_files.and_then(|p| p.get(key));

    let (kind, record) = if let Some(prev_rec) = prev_rec {
        if !prev_rec.is_tombstone && prev_rec.mtime_ns == mtime && prev_rec.size == size {
            // Fast path: fingerprint match — reuse prior hash, skip body read.
            (
                LiveKind::Unchanged,
                FileRecord {
                    mtime_ns: mtime,
                    size,
                    sha256: prev_rec.sha256.clone(),
                    is_tombstone: false,
                },
            )
        } else {
            let sha256 = sha256_file(path)?;
            let kind = if prev_rec.is_tombstone {
                LiveKind::Added
            } else if sha256 != prev_rec.sha256 {
                LiveKind::Modified
            } else {
                LiveKind::Unchanged
            };
            (
                kind,
                FileRecord {
                    mtime_ns: mtime,
                    size,
                    sha256,
                    is_tombstone: false,
                },
            )
        }
    } else {
        (
            LiveKind::Added,
            FileRecord {
                mtime_ns: mtime,
                size,
                sha256: sha256_file(path)?,
                is_tombstone: false,
            },
        )
    };

    Ok(LiveOutcome {
        key: key.to_string(),
        kind,
        record,
    })
}

fn collect_files(
    root: &Path,
    dir: &Path,
    out: &mut BTreeMap<String, PathBuf>,
) -> Result<(), FsError> {
    for entry in fs::read_dir(dir)? {
        let entry = entry?;
        let path = entry.path();
        let name = entry.file_name();
        let name_str = name.to_string_lossy();
        if name_str == ".bosun" || name_str == ".git" {
            continue;
        }
        let file_type = entry.file_type()?;
        if file_type.is_symlink() {
            continue;
        }
        if file_type.is_dir() {
            collect_files(root, &path, out)?;
        } else if file_type.is_file() {
            if is_atomic_tmp_name(&name_str) {
                continue;
            }
            let rel = path.strip_prefix(root).unwrap_or(&path);
            out.insert(relative_key(rel), path);
        }
    }
    Ok(())
}

pub(crate) fn relative_key(rel: &Path) -> String {
    rel.components()
        .map(|c| c.as_os_str().to_string_lossy())
        .collect::<Vec<_>>()
        .join("/")
}

pub(crate) fn mtime_ns(meta: &fs::Metadata) -> std::io::Result<u64> {
    let modified = meta.modified()?;
    Ok(modified
        .duration_since(UNIX_EPOCH)
        .map(|d| {
            d.as_secs()
                .saturating_mul(1_000_000_000)
                .saturating_add(u64::from(d.subsec_nanos()))
        })
        .unwrap_or(0))
}

pub(crate) fn sha256_bytes(bytes: &[u8]) -> String {
    let mut hasher = Sha256::new();
    for chunk in bytes.chunks(STREAM_BUF) {
        hasher.update(chunk);
    }
    format!("{:x}", hasher.finalize())
}

fn sha256_file(path: &Path) -> Result<String, FsError> {
    let mut file = File::open(path)?;
    let mut hasher = Sha256::new();
    let mut buf = [0u8; STREAM_BUF];
    loop {
        let n = file.read(&mut buf)?;
        if n == 0 {
            break;
        }
        hasher.update(&buf[..n]);
    }
    Ok(format!("{:x}", hasher.finalize()))
}
