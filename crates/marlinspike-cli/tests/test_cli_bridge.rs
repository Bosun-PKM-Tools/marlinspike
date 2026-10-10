//! CLI subprocess bridge: task toggle, transclusion replace, vault scan.

use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::{SystemTime, UNIX_EPOCH};

use serde_json::Value;

fn bin() -> Command {
    Command::new(env!("CARGO_BIN_EXE_marlinspike"))
}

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
            "marlinspike-cli-{}-{}-{}",
            label,
            std::process::id(),
            nanos
        ));
        fs::create_dir_all(&root).expect("vault dir");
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

fn stdout_json(output: &std::process::Output) -> Value {
    let text = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(text.trim()).unwrap_or_else(|e| {
        panic!(
            "stdout JSON parse failed: {e}; stdout={text:?} stderr={}",
            String::from_utf8_lossy(&output.stderr)
        )
    })
}

fn stderr_json(output: &std::process::Output) -> Value {
    let text = String::from_utf8_lossy(&output.stderr);
    serde_json::from_str(text.trim())
        .unwrap_or_else(|e| panic!("stderr JSON parse failed: {e}; stderr={text:?}"))
}

#[test]
fn task_toggle_updates_note_and_state_json() {
    let vault = TestVault::new("task");
    let note = "- [ ] pending @due(2026-09-16) [[Harbor]]\n";
    fs::write(vault.path("daily.md"), note).unwrap();
    let offset = note.find("[ ]").unwrap();

    let output = bin()
        .args([
            "task",
            "toggle",
            "--vault",
            vault.root.to_str().unwrap(),
            "--file",
            "daily.md",
            "--offset",
            &offset.to_string(),
            "--state",
            "done",
        ])
        .output()
        .expect("run");
    assert!(
        output.status.success(),
        "stderr={}",
        String::from_utf8_lossy(&output.stderr)
    );
    let json = stdout_json(&output);
    assert_eq!(json["ok"], true);
    assert_eq!(json["path"], "daily.md");
    assert_eq!(json["tombstone"], false);
    assert_eq!(
        fs::read_to_string(vault.path("daily.md")).unwrap(),
        "- [x] pending @due(2026-09-16) [[Harbor]]\n"
    );

    let state: Value =
        serde_json::from_slice(&fs::read(vault.path(".bosun/state.json")).expect("state.json"))
            .unwrap();
    assert_eq!(state["files"]["daily.md"]["sha256"], json["sha256"]);
    assert_eq!(state["files"]["daily.md"]["tombstone"], false);
}

#[test]
fn transclusion_replace_by_offset_patches_manifest() {
    let vault = TestVault::new("trans");
    fs::create_dir_all(vault.path(".bosun")).unwrap();
    fs::create_dir_all(vault.path("notes")).unwrap();
    let src = "Keep  \n:::logbook:agenda[2026-09-16]:::\n";
    fs::write(vault.path("notes/day.md"), src).unwrap();
    let offset = src.find(":::").unwrap();

    let output = bin()
        .args([
            "transclusion",
            "replace",
            "--file",
            vault.path("notes/day.md").to_str().unwrap(),
            "--offset",
            &offset.to_string(),
            "--content",
            ":::logbook:agenda[2026-09-17]:::",
        ])
        .output()
        .expect("run");
    assert!(
        output.status.success(),
        "stderr={}",
        String::from_utf8_lossy(&output.stderr)
    );
    let json = stdout_json(&output);
    assert_eq!(json["ok"], true);
    assert_eq!(json["path"], "notes/day.md");
    let on_disk = fs::read_to_string(vault.path("notes/day.md")).unwrap();
    assert_eq!(on_disk, "Keep  \n:::logbook:agenda[2026-09-17]:::\n");
    assert!(on_disk.contains("Keep  \n"));

    let state: Value =
        serde_json::from_slice(&fs::read(vault.path(".bosun/state.json")).expect("state.json"))
            .unwrap();
    assert_eq!(state["files"]["notes/day.md"]["sha256"], json["sha256"]);
}

#[test]
fn vault_scan_writes_state_json_and_lists_added() {
    let vault = TestVault::new("scan");
    fs::write(vault.path("a.md"), "- [ ] a\n").unwrap();
    fs::write(vault.path("b.md"), ":::logbook:agenda[2026-09-16]:::\n").unwrap();

    let output = bin()
        .args(["vault", "scan", "--vault", vault.root.to_str().unwrap()])
        .output()
        .expect("run");
    assert!(
        output.status.success(),
        "stderr={}",
        String::from_utf8_lossy(&output.stderr)
    );
    let json = stdout_json(&output);
    assert_eq!(json["ok"], true);
    let added = json["added"].as_array().unwrap();
    assert!(added.iter().any(|v| v == "a.md"));
    assert!(added.iter().any(|v| v == "b.md"));
    assert!(json["modified"].as_array().unwrap().is_empty());
    assert!(Path::new(&vault.path(".bosun/state.json")).is_file());

    let again = bin()
        .args(["vault", "scan", "--vault", vault.root.to_str().unwrap()])
        .output()
        .expect("rescan");
    assert!(again.status.success());
    let json2 = stdout_json(&again);
    assert!(json2["added"].as_array().unwrap().is_empty());
    assert!(json2["unchanged"].as_array().unwrap().len() >= 2);
}

#[test]
fn errors_are_json_on_stderr_with_nonzero_exit() {
    let vault = TestVault::new("err");
    fs::write(vault.path("ok.md"), "- [ ] x\n").unwrap();
    let output = bin()
        .args([
            "task",
            "toggle",
            "--vault",
            vault.root.to_str().unwrap(),
            "--file",
            "ok.md",
            "--offset",
            "0",
            "--state",
            "done",
        ])
        .output()
        .expect("run");
    assert!(!output.status.success());
    assert!(output.stdout.is_empty());
    let err = stderr_json(&output);
    assert_eq!(err["error"]["code"], "syntax");
    assert!(err["error"]["message"]
        .as_str()
        .unwrap()
        .contains("no task checkbox"));
    assert_eq!(
        fs::read_to_string(vault.path("ok.md")).unwrap(),
        "- [ ] x\n"
    );
}

#[test]
fn usage_error_is_json() {
    let output = bin().args(["task", "toggle"]).output().expect("run");
    assert!(!output.status.success());
    let err = stderr_json(&output);
    assert_eq!(err["error"]["code"], "usage");
}
