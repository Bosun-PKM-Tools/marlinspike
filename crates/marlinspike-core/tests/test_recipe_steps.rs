use std::fs;
use std::path::PathBuf;

use marlinspike_core::{
    insert_recipe_step, parse, recipe_schema_from_root, reorder_recipe_steps, SyntaxKind,
};

fn workspace_root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..")
}

fn body_text(source: &str) -> String {
    parse(source)
        .syntax()
        .descendants()
        .find(|node| node.kind() == SyntaxKind::Body)
        .map(|node| node.text().to_string())
        .expect("body node")
}

fn pkm_block(source: &str) -> String {
    let mut out = String::new();
    let mut in_pkm = false;
    for line in source.split_inclusive(['\n', '\r']) {
        let trimmed = line.trim_start_matches(['\r', '\n']);
        let content = trimmed.trim_end_matches(['\r', '\n']);
        if content.starts_with("$pkm:") {
            in_pkm = true;
            out.push_str(line);
            continue;
        }
        if in_pkm {
            if content.starts_with('$') && !content.starts_with("$pkm") {
                break;
            }
            if content == "---" {
                break;
            }
            out.push_str(line);
        }
    }
    out
}

fn load_steps_fixture() -> String {
    let path = workspace_root().join("fixtures/notes/recipe_steps_crlf.md");
    let raw = fs::read(&path).expect("read recipe steps fixture bytes");
    assert!(
        raw.windows(2).any(|w| w == b"\r\n"),
        "fixture must contain CRLF newlines"
    );
    String::from_utf8(raw).expect("utf-8")
}

#[test]
fn reorder_steps_swaps_renumbers_and_keeps_nested_sublists_crlf() {
    let src = load_steps_fixture();
    assert_eq!(parse(&src).to_source(), src);

    let original_body = body_text(&src);
    let original_pkm = pkm_block(&src);
    let schema = recipe_schema_from_root(&parse(&src).syntax()).expect("schema");
    assert_eq!(schema.steps.len(), 3);
    assert!(schema.steps[0].text.starts_with("1. Prep the base:"));
    assert!(
        src.contains("# phase one"),
        "fixture must embed a step-scoped YAML comment"
    );
    assert!(
        src.contains("      - chop onions"),
        "fixture must embed nested sub-lists under a step"
    );

    // 0-based permutation: move last step to front, shift the rest.
    let out = reorder_recipe_steps(&src, &[2, 0, 1]).expect("reorder");

    assert!(out.contains("- 1. Finish with garnish."));
    assert!(out.contains("- 2. Prep the base:"));
    assert!(out.contains("      - chop onions\r\n"));
    assert!(out.contains("      - heat oil\r\n"));
    assert!(out.contains("# phase one\r\n"));
    assert!(out.contains("- 3. Combine and simmer until thick."));
    assert!(
        out.contains("# keep YAML comments lossless"),
        "YAML comments outside steps must survive"
    );
    assert_eq!(pkm_block(&out), original_pkm);
    assert_eq!(
        body_text(&out),
        original_body,
        "markdown body including CRLF ordered lists must be unchanged"
    );
    assert!(out.contains("\r\n"));
    assert_eq!(parse(&out).to_source(), out);

    let reordered = recipe_schema_from_root(&parse(&out).syntax()).expect("schema");
    assert_eq!(reordered.steps.len(), 3);
    assert!(reordered.steps[0]
        .text
        .starts_with("1. Finish with garnish."));
    assert!(reordered.steps[1].text.starts_with("2. Prep the base:"));
    assert!(reordered.steps[2]
        .text
        .starts_with("3. Combine and simmer until thick."));
}

#[test]
fn insert_step_middle_renumbers_preserving_crlf_and_sublists() {
    let src = load_steps_fixture();
    let original_body = body_text(&src);
    let original_pkm = pkm_block(&src);

    let out = insert_recipe_step(&src, 1, "Bloom the spices.").expect("insert");

    assert!(out.contains("- 1. Prep the base:"));
    assert!(out.contains("      - chop onions\r\n"));
    assert!(out.contains("- 2. Bloom the spices."));
    assert!(out.contains("- 3. Combine and simmer until thick."));
    assert!(out.contains("- 4. Finish with garnish."));
    assert!(out.contains("# phase one\r\n"));
    assert!(out.contains("# keep YAML comments lossless"));
    assert_eq!(pkm_block(&out), original_pkm);
    assert_eq!(body_text(&out), original_body);
    assert!(out.contains("\r\n"));
    assert_eq!(parse(&out).to_source(), out);

    let schema = recipe_schema_from_root(&parse(&out).syntax()).expect("schema");
    assert_eq!(schema.steps.len(), 4);
    assert_eq!(schema.steps[1].text, "2. Bloom the spices.");
}
