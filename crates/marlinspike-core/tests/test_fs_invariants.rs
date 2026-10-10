//! Atomic swap and vault-manifest invariants.

use std::fs;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

use marlinspike_core::{scan_vault_changes, write_atomic, VaultManifest};
use serde_json::Value;

struct TestVault {
    root: PathBuf,
}

impl TestVault {
    fn new(label: &str) -> Self {
        let nanos = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .expect("clock")
            .as_nanos();
        let root = std::env::temp_dir().join(format!(
            "marlinspike-fs-{}-{}-{}",
            label,
            std::process::id(),
            nanos
        ));
        fs::create_dir_all(&root).expect("create vault temp dir");
        Self { root }
    }

    fn path(&self, rel: &str) -> PathBuf {
        let mut p = self.root.clone();
        for part in rel.split('/') {
            p.push(part);
        }
        p
    }
}

impl Drop for TestVault {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.root);
    }
}

fn tmp_leftovers(dir: &Path) -> Vec<PathBuf> {
    let mut found = Vec::new();
    let Ok(entries) = fs::read_dir(dir) else {
        return found;
    };
    for entry in entries.flatten() {
        let name = entry.file_name();
        let name = name.to_string_lossy();
        if name.contains(".tmp.") {
            found.push(entry.path());
        }
        let path = entry.path();
        if path.is_dir() {
            found.extend(tmp_leftovers(&path));
        }
    }
    found
}

#[test]
fn atomic_write_survives_and_leaves_no_tmp() {
    let vault = TestVault::new("survive");
    let path = vault.path("notes/first.md");
    write_atomic(&path, b"hello vault\n").expect("write");
    assert_eq!(fs::read(&path).expect("read"), b"hello vault\n");
    assert!(tmp_leftovers(&vault.root).is_empty(), "tmp files leaked");
}

#[test]
fn atomic_overwrite_replaces_shorter_content_without_tail_garbage() {
    let vault = TestVault::new("overwrite");
    let path = vault.path("note.md");
    write_atomic(&path, b"HELLO WORLD").expect("first");
    write_atomic(&path, b"hi").expect("second");
    assert_eq!(fs::read(&path).expect("read"), b"hi");
    assert!(tmp_leftovers(&vault.root).is_empty());
}

#[test]
fn atomic_write_cleans_tmp_when_replace_fails() {
    let vault = TestVault::new("cleanup");
    let target = vault.path("blocked");
    fs::create_dir(&target).expect("dir occupies target path");
    let err = write_atomic(&target, b"nope");
    assert!(err.is_err(), "replace onto a directory must fail");
    assert!(target.is_dir(), "original directory must survive");
    assert!(
        tmp_leftovers(&vault.root).is_empty(),
        "failed write must delete <path>.tmp.<pid>, leftovers={:?}",
        tmp_leftovers(&vault.root)
    );
}

#[test]
fn scan_adds_then_marks_unchanged_without_rereading_body() {
    let vault = TestVault::new("unchanged");
    write_atomic(&vault.path("keep.md"), b"stable body").expect("write");
    let first = scan_vault_changes(&vault.root, None).expect("scan");
    assert_eq!(first.added, vec!["keep.md".to_string()]);
    assert!(first.modified.is_empty());
    assert!(first.tombstoned.is_empty());
    assert_eq!(first.manifest.files["keep.md"].is_tombstone, false);

    let mut poisoned = first.manifest.clone();
    poisoned.files.get_mut("keep.md").unwrap().sha256 = "deadbeef".into();

    let second = scan_vault_changes(&vault.root, Some(&poisoned)).expect("rescan");
    assert_eq!(second.unchanged, vec!["keep.md".to_string()]);
    assert!(second.added.is_empty());
    assert!(second.modified.is_empty());
    assert_eq!(
        second.manifest.files["keep.md"].sha256, "deadbeef",
        "mtime+size match must not re-hash the body"
    );
}

#[test]
fn dirty_mtime_forces_rehash_and_content_change_is_modified() {
    let vault = TestVault::new("dirty");
    write_atomic(&vault.path("doc.md"), b"v1").expect("v1");
    let first = scan_vault_changes(&vault.root, None).expect("scan");
    let real_hash = first.manifest.files["doc.md"].sha256.clone();

    let mut stale = first.manifest.clone();
    stale.files.get_mut("doc.md").unwrap().mtime_ns = 1;

    let touched = scan_vault_changes(&vault.root, Some(&stale)).expect("mtime dirty");
    assert_eq!(touched.unchanged, vec!["doc.md".to_string()]);
    assert_ne!(
        touched.manifest.files["doc.md"].mtime_ns, 1,
        "mtime dirty-bit must restat the file"
    );
    assert_eq!(
        touched.manifest.files["doc.md"].sha256, real_hash,
        "same content after re-hash stays unchanged"
    );

    write_atomic(&vault.path("doc.md"), b"v2-longer").expect("v2");
    let changed = scan_vault_changes(&vault.root, Some(&touched.manifest)).expect("content");
    assert_eq!(changed.modified, vec!["doc.md".to_string()]);
    assert_ne!(changed.manifest.files["doc.md"].sha256, real_hash);
    assert!(!changed.manifest.files["doc.md"].is_tombstone);
}

#[test]
fn removed_files_are_tombstoned_in_manifest_json() {
    let vault = TestVault::new("tombstone");
    write_atomic(&vault.path("nested/gone.md"), b"bye").expect("write");
    write_atomic(&vault.path("stay.md"), b"stay").expect("stay");
    let first = scan_vault_changes(&vault.root, None).expect("scan");
    assert_eq!(
        first.added,
        vec!["nested/gone.md".to_string(), "stay.md".to_string()]
    );

    fs::remove_file(vault.path("nested/gone.md")).expect("unlink");
    let second = scan_vault_changes(&vault.root, Some(&first.manifest)).expect("rescan");
    assert_eq!(second.tombstoned, vec!["nested/gone.md".to_string()]);
    assert_eq!(second.unchanged, vec!["stay.md".to_string()]);
    let gone = &second.manifest.files["nested/gone.md"];
    assert!(gone.is_tombstone);
    assert_eq!(gone.size, 3);

    let json: Value = serde_json::from_slice(&second.manifest.to_vec().expect("json")).unwrap();
    assert_eq!(json["files"]["nested/gone.md"]["tombstone"], true);
    assert_eq!(json["files"]["stay.md"]["tombstone"], false);
    assert!(json["files"]["stay.md"]["mtime_ns"].as_u64().is_some());
    assert!(json["files"]["stay.md"]["sha256"].as_str().unwrap().len() == 64);

    let round = VaultManifest::from_slice(&second.manifest.to_vec().unwrap()).unwrap();
    assert_eq!(round, second.manifest);

    let third = scan_vault_changes(&vault.root, Some(&second.manifest)).expect("stable tombstone");
    assert!(
        third.tombstoned.is_empty(),
        "already-tombstoned paths are not re-emitted"
    );
    assert!(third.manifest.files["nested/gone.md"].is_tombstone);
}

#[test]
fn bosun_state_dir_is_not_scanned_as_vault_content() {
    let vault = TestVault::new("bosun");
    write_atomic(&vault.path("note.md"), b"n").expect("note");
    write_atomic(&vault.path(".bosun/state.json"), b"{}").expect("state");
    let changes = scan_vault_changes(&vault.root, None).expect("scan");
    assert_eq!(changes.added, vec!["note.md".to_string()]);
    assert!(!changes.manifest.files.contains_key(".bosun/state.json"));
}
