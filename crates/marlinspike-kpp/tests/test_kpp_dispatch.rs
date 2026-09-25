use serde_json::{json, Value};
use std::fs;
use std::io::Write;
use std::path::PathBuf;
use std::process::{Command, Stdio};
use std::time::{SystemTime, UNIX_EPOCH};

use marlinspike_kpp::{run_stdio_loop, JsonRpcResponse};

fn exchange(frame: Value) -> JsonRpcResponse {
    let input = format!("{}\n", serde_json::to_string(&frame).unwrap());
    let mut output = Vec::new();
    run_stdio_loop(input.as_bytes(), &mut output).expect("stdio loop");
    let line = std::str::from_utf8(&output).unwrap().trim();
    serde_json::from_str(line).expect("json-rpc response")
}

fn workspace_root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..")
}

#[test]
fn ping_returns_pong() {
    let resp = exchange(json!({
        "jsonrpc": "2.0",
        "id": 1,
        "method": "marlinspike.ping"
    }));
    assert!(resp.error.is_none());
    let result = resp.result.unwrap();
    assert_eq!(result["pong"], true);
    assert_eq!(result["adapter"], "marlinspike-kpp");
}

#[test]
fn parse_ast_returns_document_tree() {
    let path = workspace_root().join("fixtures/notes/dual_scope_crlf.md");
    let resp = exchange(json!({
        "jsonrpc": "2.0",
        "id": 2,
        "method": "marlinspike.parse_ast",
        "params": { "path": path.to_string_lossy() }
    }));
    assert!(resp.error.is_none(), "{resp:?}");
    let result = resp.result.unwrap();
    assert_eq!(result["type"], "document");
    assert!(!result["children"].as_array().unwrap().is_empty());
}

#[test]
fn patch_frontmatter_writes_non_destructive_update() {
    let src_path = workspace_root().join("fixtures/notes/dual_scope_crlf.md");
    let tmp = std::env::temp_dir().join("marlinspike_kpp_patch_acid.md");
    fs::copy(&src_path, &tmp).expect("copy fixture");
    let before = fs::read_to_string(&tmp).unwrap();
    let body_marker = "Body line with trailing spaces";
    assert!(before.contains(body_marker));

    let resp = exchange(json!({
        "jsonrpc": "2.0",
        "id": 3,
        "method": "marlinspike.patch_frontmatter",
        "params": {
            "path": tmp.to_string_lossy(),
            "patch": {
                "$pkm": { "title": "KPP Patched" },
                "$realm": { "zone": "harbor-gate" }
            }
        }
    }));
    assert!(resp.error.is_none(), "{resp:?}");
    let result = resp.result.unwrap();
    assert_eq!(result["ok"], true);
    assert_eq!(result["patched"], true);

    let after = fs::read_to_string(&tmp).unwrap();
    assert!(after.contains("title: KPP Patched"));
    assert!(after.contains("zone: harbor-gate"));
    assert!(after.contains("# preserve full-line YAML comments losslessly"));
    assert!(after.contains(body_marker));
    assert!(after.contains("\r\n"));
    let _ = fs::remove_file(&tmp);
}

#[test]
fn toggle_task_stdio_mutates_checkbox_and_exits_zero() {
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .expect("clock")
        .as_nanos();
    let tmp = std::env::temp_dir().join(format!(
        "marlinspike_kpp_toggle_task_{}_{}.md",
        std::process::id(),
        nanos
    ));
    let note = "- [ ] pending @due(2026-09-16) see [[Harbor]]\n";
    fs::write(&tmp, note).expect("seed note");
    let offset = note.find("[ ]").expect("checkbox offset");

    let frame = json!({
        "jsonrpc": "2.0",
        "id": 1,
        "method": "marlinspike.toggle_task",
        "params": {
            "path": tmp.to_string_lossy(),
            "offset": offset,
            "state": "done"
        }
    });
    let input = format!("{}\n", serde_json::to_string(&frame).unwrap());

    let mut child = Command::new(env!("CARGO_BIN_EXE_marlinspike-kpp"))
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .expect("spawn marlinspike-kpp");
    {
        let mut stdin = child.stdin.take().expect("stdin");
        stdin.write_all(input.as_bytes()).expect("write frame");
    }
    let output = child.wait_with_output().expect("wait kpp");
    assert_eq!(
        output.status.code(),
        Some(0),
        "stderr={}",
        String::from_utf8_lossy(&output.stderr)
    );

    let line = String::from_utf8_lossy(&output.stdout);
    let resp: JsonRpcResponse = serde_json::from_str(line.trim()).expect("json-rpc response");
    assert!(resp.error.is_none(), "{resp:?}");
    let result = resp.result.expect("result");
    assert_eq!(result["ok"], true);
    assert_eq!(result["state"], "done");
    assert_eq!(result["path"], tmp.to_string_lossy().as_ref());

    let after = fs::read_to_string(&tmp).expect("read after toggle");
    assert!(after.contains("- [x] pending"), "after={after:?}");
    assert!(!after.contains("- [ ] pending"));
    let _ = fs::remove_file(&tmp);
}
