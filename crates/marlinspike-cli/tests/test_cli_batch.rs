//! CLI subprocess bridge: `cst batch` multi-op mutations.

use std::fs;
use std::io::Write;
use std::path::PathBuf;
use std::process::{Command, Stdio};
use std::time::{SystemTime, UNIX_EPOCH};

use serde_json::{json, Value};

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
            "marlinspike-cli-batch-{}-{}-{}",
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
    serde_json::from_str(text.trim()).unwrap_or_else(|e| {
        panic!("stderr JSON parse failed: {e}; stderr={text:?}")
    })
}

fn sample_note() -> &'static str {
    "Keep  \n:::logbook:agenda[2026-09-16]:::\n- [ ] pending @due(2026-09-16) [[Harbor]]\n"
}

#[test]
fn batch_toggle_and_transclusion_via_edits_flag() {
    let vault = TestVault::new("edits");
    let note = sample_note();
    fs::write(vault.path("daily.md"), note).unwrap();
    let task_off = note.find("[ ]").unwrap();
    let trans_off = note.find(":::").unwrap();

    let edits = json!([
        {"op": "toggle_task", "offset": task_off, "state": "done"},
        {
            "op": "replace_transclusion",
            "offset": trans_off,
            "content": ":::logbook:agenda[2026-09-17]:::"
        }
    ])
    .to_string();

    let output = bin()
        .args([
            "cst",
            "batch",
            "--vault",
            vault.root.to_str().unwrap(),
            "--file",
            "daily.md",
            "--edits",
            &edits,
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

    let on_disk = fs::read_to_string(vault.path("daily.md")).unwrap();
    assert!(on_disk.contains("- [x] pending @due(2026-09-16) [[Harbor]]"));
    assert!(on_disk.contains(":::logbook:agenda[2026-09-17]:::"));
    assert!(on_disk.contains("Keep  \n"));
    assert!(!on_disk.contains(":::logbook:agenda[2026-09-16]:::"));

    let state: Value = serde_json::from_slice(
        &fs::read(vault.path(".bosun/state.json")).expect("state.json"),
    )
    .unwrap();
    assert_eq!(state["files"]["daily.md"]["sha256"], json["sha256"]);
}

#[test]
fn batch_reads_edits_from_stdin() {
    let vault = TestVault::new("stdin");
    let note = sample_note();
    fs::write(vault.path("note.md"), note).unwrap();
    let task_off = note.find("[ ]").unwrap();
    let trans_off = note.find(":::").unwrap();

    let edits = json!([
        {"op": "toggle_task", "offset": task_off, "state": "blocked"},
        {
            "op": "replace_transclusion",
            "offset": trans_off,
            "content": ":::logbook:agenda[today]:::"
        }
    ])
    .to_string();

    let mut child = bin()
        .args([
            "cst",
            "batch",
            "--vault",
            vault.root.to_str().unwrap(),
            "--file",
            "note.md",
        ])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .expect("spawn");
    {
        let mut stdin = child.stdin.take().expect("stdin");
        stdin.write_all(edits.as_bytes()).unwrap();
    }
    let output = child.wait_with_output().expect("wait");
    assert!(
        output.status.success(),
        "stderr={}",
        String::from_utf8_lossy(&output.stderr)
    );
    let json = stdout_json(&output);
    assert_eq!(json["ok"], true);

    let on_disk = fs::read_to_string(vault.path("note.md")).unwrap();
    assert!(on_disk.contains("- [!] pending"));
    assert!(on_disk.contains(":::logbook:agenda[today]:::"));
}

#[test]
fn batch_bad_json_is_stderr_error() {
    let vault = TestVault::new("badjson");
    fs::write(vault.path("x.md"), sample_note()).unwrap();

    let output = bin()
        .args([
            "cst",
            "batch",
            "--vault",
            vault.root.to_str().unwrap(),
            "--file",
            "x.md",
            "--edits",
            "not-json",
        ])
        .output()
        .expect("run");
    assert!(!output.status.success());
    assert!(output.stdout.is_empty());
    let err = stderr_json(&output);
    assert_eq!(err["error"]["code"], "usage");
    assert!(err["error"]["message"]
        .as_str()
        .unwrap()
        .contains("invalid edits JSON"));
}

#[test]
fn batch_bad_offset_is_stderr_error_and_leaves_file() {
    let vault = TestVault::new("badoff");
    let note = sample_note();
    fs::write(vault.path("x.md"), note).unwrap();

    let edits = json!([{"op": "toggle_task", "offset": 0, "state": "done"}]).to_string();
    let output = bin()
        .args([
            "cst",
            "batch",
            "--vault",
            vault.root.to_str().unwrap(),
            "--file",
            "x.md",
            "--edits",
            &edits,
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
    assert_eq!(fs::read_to_string(vault.path("x.md")).unwrap(), note);
    assert!(!vault.path(".bosun/state.json").is_file());
}
