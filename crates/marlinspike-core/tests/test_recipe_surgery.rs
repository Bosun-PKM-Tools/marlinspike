use std::fs;
use std::path::PathBuf;

use marlinspike_core::{
    apply_frontmatter_patch, parse, recipe_schema_from_root, SyntaxKind,
};
use serde_json::json;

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
    // Capture contiguous `$pkm` scope lines until the next top-level `$` key or fence.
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

#[test]
fn recipe_surgery_updates_quantity_preserving_crlf_comments_and_body() {
    let path = workspace_root().join("fixtures/notes/recipe_crlf.md");
    let raw = fs::read(&path).expect("read recipe fixture bytes");
    assert!(
        raw.windows(2).any(|w| w == b"\r\n"),
        "fixture must contain CRLF newlines"
    );
    let src = String::from_utf8(raw).expect("utf-8");

    let parsed = parse(&src);
    assert_eq!(
        parsed.to_source(),
        src,
        "CST reconstruction must be bit-identical before patch"
    );
    assert!(
        parsed
            .syntax()
            .descendants()
            .any(|n| n.kind() == SyntaxKind::YamlComment),
        "expected YamlComment node"
    );
    assert!(
        parsed
            .syntax()
            .descendants()
            .any(|n| n.kind() == SyntaxKind::RecipeBlock),
        "expected RecipeBlock for $recipe"
    );
    assert!(
        parsed
            .syntax()
            .descendants()
            .any(|n| n.kind() == SyntaxKind::IngredientItem),
        "expected IngredientItem nodes"
    );

    let schema = recipe_schema_from_root(&parsed.syntax()).expect("typed recipe schema");
    assert_eq!(schema.ingredients.len(), 2);
    assert_eq!(schema.yield_amount.as_deref(), Some("6 servings"));
    assert_eq!(schema.prep_time.as_deref(), Some("PT20M"));
    assert_eq!(schema.cook_time.as_deref(), Some("PT1H"));
    assert_eq!(schema.temperature.as_deref(), Some("350F"));

    let original_body = body_text(&src);
    let original_pkm = pkm_block(&src);
    assert!(
        src.contains("## Instructions"),
        "fixture must include markdown instructions"
    );

    let patched = apply_frontmatter_patch(
        &src,
        &json!({
            "$recipe": {
                "ingredients": {
                    "1": { "quantity": "1.5" }
                },
                "temperature": "375F"
            }
        }),
    )
    .expect("recipe frontmatter patch");

    assert!(patched.contains("quantity: \"1.5\""));
    assert!(patched.contains("temperature: 375F"));
    assert!(
        patched.contains("# keep YAML comments lossless"),
        "YAML comments must survive"
    );
    assert_eq!(
        pkm_block(&patched),
        original_pkm,
        "$pkm block must be byte-identical after $recipe surgery"
    );
    assert_eq!(
        body_text(&patched),
        original_body,
        "markdown body including CRLF and trailing spaces must be unchanged"
    );
    assert!(
        patched.contains("\r\n"),
        "patched output must retain CRLF endings"
    );
    assert_eq!(
        parse(&patched).to_source(),
        patched,
        "patched document must still round-trip"
    );

    let patched_schema = recipe_schema_from_root(&parse(&patched).syntax()).expect("schema");
    assert_eq!(
        patched_schema.ingredients[1].quantity.as_deref(),
        Some("\"1.5\"")
    );
    assert_eq!(patched_schema.temperature.as_deref(), Some("375F"));
}
