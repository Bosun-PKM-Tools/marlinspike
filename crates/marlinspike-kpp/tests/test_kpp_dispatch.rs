use serde_json::{json, Value};
use std::fs;
use std::path::PathBuf;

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
