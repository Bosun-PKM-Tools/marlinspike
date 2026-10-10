//! Vault task mutation: CST surgery + atomic write + in-place manifest patch.

use std::fs;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

use marlinspike_core::{
    scan_vault_changes, toggle_task_in_vault, toggle_task_state, write_atomic, TaskState,
    VaultError, VaultManifest,
};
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
            "marlinspike-vault-{}-{}-{}",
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

fn seed_manifest(vault: &TestVault) -> VaultManifest {
    let changes = scan_vault_changes(&vault.root, None).expect("initial scan");
    let state = vault.path(".bosun/state.json");
    write_atomic(&state, &changes.manifest.to_vec().expect("json")).expect("seed state");
    changes.manifest
}

const NOTE: &str = "\
- [ ] pending @due(2026-09-16) see [[Harbor Log]]\n\
\t- [/] nested @priority(high)\n\
";

const SIBLING: &str = "- [x] leave me @priority(low) [[Other]]\n";

#[test]
fn toggle_updates_note_bytes_and_state_json_without_dirtying_siblings() {
    let vault = TestVault::new("toggle");
    write_atomic(&vault.path("notes/alpha.md"), NOTE.as_bytes()).expect("alpha");
    write_atomic(&vault.path("notes/beta.md"), SIBLING.as_bytes()).expect("beta");
    let before = seed_manifest(&vault);
    let sibling_before = before.files["notes/beta.md"].clone();
    let alpha_before = before.files["notes/alpha.md"].clone();

    let offset = NOTE.find("[ ]").expect("checkbox");
    let expected = toggle_task_state(NOTE, offset, TaskState::Completed).expect("cst");

    let change = toggle_task_in_vault(
        &vault.root,
        Path::new("notes/alpha.md"),
        offset,
        TaskState::Completed,
    )
    .expect("vault toggle");

    let on_disk = fs::read(&vault.path("notes/alpha.md")).expect("read alpha");
    assert_eq!(
        on_disk,
        expected.as_bytes(),
        "note must match CST surgery bytes"
    );
    assert_eq!(
        fs::read(&vault.path("notes/beta.md")).expect("read beta"),
        SIBLING.as_bytes(),
        "sibling body must be byte-identical"
    );

    assert_eq!(change.path, "notes/alpha.md");
    assert!(!change.record.is_tombstone);
    assert_eq!(change.record.size, expected.len() as u64);
    assert_ne!(change.record.sha256, alpha_before.sha256);
    assert_eq!(change.record.sha256.len(), 64);

    let state_bytes = fs::read(vault.path(".bosun/state.json")).expect("state.json");
    let manifest = VaultManifest::from_slice(&state_bytes).expect("parse state");
    let json: Value = serde_json::from_slice(&state_bytes).expect("json");
    assert_eq!(json["files"]["notes/alpha.md"]["tombstone"], false);
    assert_eq!(
        json["files"]["notes/alpha.md"]["sha256"].as_str().unwrap(),
        change.record.sha256
    );
    assert_eq!(
        json["files"]["notes/alpha.md"]["size"].as_u64().unwrap(),
        change.record.size
    );
    assert_eq!(
        json["files"]["notes/alpha.md"]["mtime_ns"]
            .as_u64()
            .unwrap(),
        change.record.mtime_ns
    );

    assert_eq!(
        manifest.files["notes/beta.md"], sibling_before,
        "untouched sibling fingerprint must be copied through unchanged"
    );
    assert_eq!(manifest.files["notes/alpha.md"], change.record);

    let rescan = scan_vault_changes(&vault.root, Some(&manifest)).expect("rescan");
    assert!(
        rescan.modified.is_empty(),
        "in-place fingerprint must not dirty siblings or the toggled file, got {:?}",
        rescan.modified
    );
    assert!(rescan.added.is_empty());
    assert!(rescan.tombstoned.is_empty());
    assert!(rescan.unchanged.contains(&"notes/alpha.md".to_string()));
    assert!(rescan.unchanged.contains(&"notes/beta.md".to_string()));
}

#[test]
fn path_escape_is_rejected_without_writing() {
    let vault = TestVault::new("escape");
    write_atomic(&vault.path("ok.md"), b"- [ ] x\n").expect("seed");
    seed_manifest(&vault);
    let err = toggle_task_in_vault(
        &vault.root,
        Path::new("../outside.md"),
        0,
        TaskState::Completed,
    )
    .unwrap_err();
    assert!(matches!(err, VaultError::PathEscape(_)));
    assert_eq!(fs::read(vault.path("ok.md")).unwrap(), b"- [ ] x\n");
}

#[test]
fn missing_checkbox_does_not_rewrite_note_or_manifest() {
    let vault = TestVault::new("syntax");
    write_atomic(&vault.path("ok.md"), b"- [ ] x\n").expect("seed");
    let before = seed_manifest(&vault);
    let err =
        toggle_task_in_vault(&vault.root, Path::new("ok.md"), 0, TaskState::Completed).unwrap_err();
    assert!(matches!(err, VaultError::Syntax(_)));
    assert_eq!(fs::read(vault.path("ok.md")).unwrap(), b"- [ ] x\n");
    let after =
        VaultManifest::from_slice(&fs::read(vault.path(".bosun/state.json")).expect("state"))
            .expect("parse");
    assert_eq!(after, before);
}
