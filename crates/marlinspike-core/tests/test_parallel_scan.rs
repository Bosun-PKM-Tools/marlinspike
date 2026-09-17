//! Parallel vault scanner: ~1k-note classification + thread-safety checks.

use std::collections::BTreeSet;
use std::fs;
use std::path::PathBuf;
use std::sync::Arc;
use std::thread;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use marlinspike_core::{scan_vault_changes, write_atomic, VaultManifest};

const NOTE_COUNT: usize = 1_000;
/// Soft bound for a 1k-note rescan (unchanged fast-path). Generous to avoid flaky CI.
const RESCAN_BUDGET: Duration = Duration::from_millis(500);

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
            "marlinspike-parallel-scan-{}-{}-{}",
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

fn note_rel(i: usize) -> String {
    format!("notes/batch-{}/note-{:04}.md", i / 100, i)
}

fn seed_notes(vault: &TestVault, count: usize) {
    for i in 0..count {
        let rel = note_rel(i);
        let body = format!("# Note {i}\n\nbody for note {i}\n");
        write_atomic(&vault.path(&rel), body.as_bytes()).expect("seed note");
    }
    // Noise that the scanner must skip.
    write_atomic(&vault.path(".bosun/state.json"), b"{}").expect("bosun state");
    fs::create_dir_all(vault.path(".git")).expect(".git dir");
    write_atomic(&vault.path(".git/HEAD"), b"ref: refs/heads/main\n").expect("git HEAD");
    let tmp = vault.path(&format!("notes/scratch.md.tmp.{}", std::process::id()));
    write_atomic(&tmp, b"tmp noise").expect("atomic tmp noise");
}

fn sorted(v: &[String]) -> Vec<String> {
    let mut out = v.to_vec();
    out.sort();
    out
}

fn keys(manifest: &VaultManifest) -> BTreeSet<String> {
    manifest.files.keys().cloned().collect()
}

#[test]
fn parallel_scan_classifies_thousand_notes() {
    let vault = TestVault::new("classify");
    seed_notes(&vault, NOTE_COUNT);

    let first = scan_vault_changes(&vault.root, None).expect("initial scan");
    assert_eq!(first.added.len(), NOTE_COUNT);
    assert!(first.modified.is_empty());
    assert!(first.unchanged.is_empty());
    assert!(first.tombstoned.is_empty());
    assert_eq!(first.manifest.files.len(), NOTE_COUNT);
    assert!(!first.manifest.files.contains_key(".bosun/state.json"));
    assert!(!first
        .manifest
        .files
        .keys()
        .any(|k| k.contains(".tmp.") || k.starts_with(".git/")));

    // Poison one hash to prove unchanged fast-path does not re-read bodies.
    let mut poisoned = first.manifest.clone();
    let poison_key = note_rel(0);
    poisoned.files.get_mut(&poison_key).unwrap().sha256 = "deadbeef".into();

    let rescan = scan_vault_changes(&vault.root, Some(&poisoned)).expect("unchanged rescan");
    assert!(rescan.added.is_empty());
    assert!(rescan.modified.is_empty());
    assert!(rescan.tombstoned.is_empty());
    assert_eq!(rescan.unchanged.len(), NOTE_COUNT);
    assert_eq!(
        rescan.manifest.files[&poison_key].sha256, "deadbeef",
        "mtime+size match must reuse prior hash without re-hashing"
    );

    // Modify a handful, add new notes, delete others → mixed ChangeSet.
    let modify_idxs = [10usize, 250, 999];
    for &i in &modify_idxs {
        let rel = note_rel(i);
        write_atomic(
            &vault.path(&rel),
            format!("# Note {i}\n\nMODIFIED\n").as_bytes(),
        )
        .expect("modify");
    }

    let add_idxs = [NOTE_COUNT, NOTE_COUNT + 1, NOTE_COUNT + 2];
    for &i in &add_idxs {
        let rel = note_rel(i);
        write_atomic(
            &vault.path(&rel),
            format!("# Note {i}\n\nbrand new\n").as_bytes(),
        )
        .expect("add");
    }

    let tomb_idxs = [42usize, 100, 500];
    for &i in &tomb_idxs {
        fs::remove_file(vault.path(&note_rel(i))).expect("delete");
    }

    let mixed = scan_vault_changes(&vault.root, Some(&first.manifest)).expect("mixed scan");

    let expected_added: Vec<String> = add_idxs.iter().map(|&i| note_rel(i)).collect();
    let expected_modified: Vec<String> = modify_idxs.iter().map(|&i| note_rel(i)).collect();
    let expected_tombstoned: Vec<String> = tomb_idxs.iter().map(|&i| note_rel(i)).collect();

    assert_eq!(sorted(&mixed.added), sorted(&expected_added));
    assert_eq!(sorted(&mixed.modified), sorted(&expected_modified));
    assert_eq!(sorted(&mixed.tombstoned), sorted(&expected_tombstoned));

    // Unchanged = original notes that still exist with matching fingerprint.
    let expected_unchanged = NOTE_COUNT - modify_idxs.len() - tomb_idxs.len();
    assert_eq!(mixed.unchanged.len(), expected_unchanged);
    assert_eq!(
        mixed.manifest.files.len(),
        NOTE_COUNT + add_idxs.len(),
        "tombstones remain in the manifest"
    );
    for &i in &tomb_idxs {
        let rec = &mixed.manifest.files[&note_rel(i)];
        assert!(rec.is_tombstone, "deleted note {i} must be tombstoned");
    }
    for &i in &modify_idxs {
        let rec = &mixed.manifest.files[&note_rel(i)];
        assert!(!rec.is_tombstone);
        assert_ne!(rec.sha256, first.manifest.files[&note_rel(i)].sha256);
    }
}

#[test]
fn parallel_scan_is_deterministic_across_runs_and_threads() {
    let vault = TestVault::new("threadsafe");
    seed_notes(&vault, NOTE_COUNT);
    let baseline = scan_vault_changes(&vault.root, None).expect("baseline");
    let prev = Arc::new(baseline.manifest.clone());
    let root = Arc::new(vault.root.clone());

    let mut handles = Vec::new();
    for _ in 0..4 {
        let root = Arc::clone(&root);
        let prev = Arc::clone(&prev);
        handles.push(thread::spawn(move || {
            scan_vault_changes(root.as_path(), Some(prev.as_ref())).expect("concurrent scan")
        }));
    }

    let mut results = Vec::new();
    for h in handles {
        results.push(h.join().expect("join"));
    }

    let serial_a = scan_vault_changes(&vault.root, Some(&baseline.manifest)).expect("serial a");
    let serial_b = scan_vault_changes(&vault.root, Some(&baseline.manifest)).expect("serial b");

    assert_eq!(serial_a, serial_b, "repeated scans must be stable");
    for r in &results {
        assert_eq!(r.manifest, serial_a.manifest);
        assert_eq!(sorted(&r.added), sorted(&serial_a.added));
        assert_eq!(sorted(&r.modified), sorted(&serial_a.modified));
        assert_eq!(sorted(&r.unchanged), sorted(&serial_a.unchanged));
        assert_eq!(sorted(&r.tombstoned), sorted(&serial_a.tombstoned));
    }
    assert_eq!(keys(&serial_a.manifest), keys(&baseline.manifest));
    assert!(
        serial_a.unchanged.len() == NOTE_COUNT
            && serial_a.added.is_empty()
            && serial_a.modified.is_empty()
            && serial_a.tombstoned.is_empty()
    );
}

#[test]
fn parallel_rescan_of_thousand_unchanged_notes_is_fast() {
    let vault = TestVault::new("budget");
    seed_notes(&vault, NOTE_COUNT);
    let first = scan_vault_changes(&vault.root, None).expect("warm");

    let started = Instant::now();
    let second = scan_vault_changes(&vault.root, Some(&first.manifest)).expect("timed rescan");
    let elapsed = started.elapsed();

    assert_eq!(second.unchanged.len(), NOTE_COUNT);
    assert!(
        elapsed < RESCAN_BUDGET,
        "1k-note unchanged rescan took {:?}, budget {:?}",
        elapsed,
        RESCAN_BUDGET
    );
}

#[test]
fn resurrected_tombstone_is_added_again() {
    let vault = TestVault::new("resurrect");
    write_atomic(&vault.path("solo.md"), b"v1").expect("write");
    let first = scan_vault_changes(&vault.root, None).expect("first");
    fs::remove_file(vault.path("solo.md")).expect("rm");
    let tomb = scan_vault_changes(&vault.root, Some(&first.manifest)).expect("tomb");
    assert_eq!(tomb.tombstoned, vec!["solo.md".to_string()]);
    assert!(tomb.manifest.files["solo.md"].is_tombstone);

    write_atomic(&vault.path("solo.md"), b"v2").expect("restore");
    let back = scan_vault_changes(&vault.root, Some(&tomb.manifest)).expect("resurrect");
    assert_eq!(back.added, vec!["solo.md".to_string()]);
    assert!(!back.manifest.files["solo.md"].is_tombstone);
    assert_ne!(
        back.manifest.files["solo.md"].sha256,
        first.manifest.files["solo.md"].sha256
    );
}
