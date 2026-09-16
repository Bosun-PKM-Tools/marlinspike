use std::fs;
use std::path::PathBuf;

use marlinspike_core::{
    parse, recipe_schema_from_root, scale_recipe_yield, SyntaxKind,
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

fn load_scale_fixture() -> String {
    let path = workspace_root().join("fixtures/notes/recipe_scale_crlf.md");
    let raw = fs::read(&path).expect("read recipe scale fixture bytes");
    assert!(
        raw.windows(2).any(|w| w == b"\r\n"),
        "fixture must contain CRLF newlines"
    );
    String::from_utf8(raw).expect("utf-8")
}

#[test]
fn scale_recipe_2x_preserves_fractions_comments_and_crlf() {
    let src = load_scale_fixture();
    assert_eq!(parse(&src).to_source(), src);

    let original_body = body_text(&src);
    let original_pkm = pkm_block(&src);
    let schema = recipe_schema_from_root(&parse(&src).syntax()).expect("schema");
    assert_eq!(schema.yield_amount.as_deref(), Some("4 servings"));
    assert_eq!(schema.ingredients.len(), 4);

    let scaled = scale_recipe_yield(&src, 2.0).expect("2x scale");
    assert!(scaled.contains("yield: 8 servings"));
    assert!(scaled.contains("quantity: \"1\""));
    assert!(scaled.contains("quantity: \"3\""));
    assert!(scaled.contains("quantity: \"4\""));
    assert!(scaled.contains("quantity: \"0.5\""));
    assert!(
        scaled.contains("# keep YAML comments lossless"),
        "YAML comments must survive"
    );
    assert!(scaled.contains("unit: cup"));
    assert!(scaled.contains("unit: tsp"));
    assert_eq!(pkm_block(&scaled), original_pkm);
    assert_eq!(body_text(&scaled), original_body);
    assert!(scaled.contains("\r\n"));
    assert_eq!(parse(&scaled).to_source(), scaled);

    let out = recipe_schema_from_root(&parse(&scaled).syntax()).expect("scaled schema");
    assert_eq!(out.yield_amount.as_deref(), Some("8 servings"));
    assert_eq!(out.ingredients[0].quantity.as_deref(), Some("\"1\""));
    assert_eq!(out.ingredients[1].quantity.as_deref(), Some("\"3\""));
    assert_eq!(out.ingredients[2].quantity.as_deref(), Some("\"4\""));
    assert_eq!(out.ingredients[3].quantity.as_deref(), Some("\"0.5\""));
}

#[test]
fn scale_recipe_half_preserves_fraction_forms_and_trivia() {
    let src = load_scale_fixture();
    let original_body = body_text(&src);
    let original_pkm = pkm_block(&src);

    let scaled = scale_recipe_yield(&src, 0.5).expect("0.5x scale");
    assert!(scaled.contains("yield: 2 servings"));
    assert!(scaled.contains("quantity: \"1/4\""));
    assert!(scaled.contains("quantity: \"3/4\""));
    assert!(scaled.contains("quantity: \"1\""));
    assert!(scaled.contains("quantity: \"0.125\""));
    assert!(
        scaled.contains("# keep YAML comments lossless"),
        "YAML comments must survive"
    );
    assert_eq!(pkm_block(&scaled), original_pkm);
    assert_eq!(body_text(&scaled), original_body);
    assert!(scaled.contains("\r\n"));
    assert_eq!(parse(&scaled).to_source(), scaled);

    let out = recipe_schema_from_root(&parse(&scaled).syntax()).expect("scaled schema");
    assert_eq!(out.yield_amount.as_deref(), Some("2 servings"));
    assert_eq!(out.ingredients[0].quantity.as_deref(), Some("\"1/4\""));
    assert_eq!(out.ingredients[1].quantity.as_deref(), Some("\"3/4\""));
    assert_eq!(out.ingredients[2].quantity.as_deref(), Some("\"1\""));
}
