use std::fs;
use std::path::PathBuf;

use marlinspike_core::{
    macro_summary_blocks_from_root, nutrition_schema_from_root, parse, scale_nutrition, SyntaxKind,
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

fn recipe_block(source: &str) -> String {
    let mut out = String::new();
    let mut in_recipe = false;
    for line in source.split_inclusive(['\n', '\r']) {
        let trimmed = line.trim_start_matches(['\r', '\n']);
        let content = trimmed.trim_end_matches(['\r', '\n']);
        if content.starts_with("$recipe:") {
            in_recipe = true;
            out.push_str(line);
            continue;
        }
        if in_recipe {
            if content.starts_with('$') && !content.starts_with("$recipe") {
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

fn load_nutrition_fixture() -> String {
    let path = workspace_root().join("fixtures/notes/nutrition_scale_crlf.md");
    let raw = fs::read(&path).expect("read nutrition scale fixture bytes");
    assert!(
        raw.windows(2).any(|w| w == b"\r\n"),
        "fixture must contain CRLF newlines"
    );
    String::from_utf8(raw).expect("utf-8")
}

#[test]
fn scale_nutrition_2x_preserves_comments_body_and_crlf() {
    let src = load_nutrition_fixture();
    assert_eq!(parse(&src).to_source(), src);

    let original_body = body_text(&src);
    let original_pkm = pkm_block(&src);
    let original_recipe = recipe_block(&src);
    let schema = nutrition_schema_from_root(&parse(&src).syntax()).expect("schema");
    assert_eq!(schema.servings.as_deref(), Some("4"));
    assert_eq!(schema.protein.as_deref(), Some("12g"));
    assert_eq!(schema.carbs.as_deref(), Some("24g"));
    assert_eq!(schema.fat.as_deref(), Some("8g"));
    assert_eq!(schema.calories.as_deref(), Some("220"));

    let blocks = macro_summary_blocks_from_root(&parse(&src).syntax());
    assert_eq!(blocks.len(), 1);
    assert!(blocks[0].heading.contains("Nutrition"));
    assert_eq!(blocks[0].entries.len(), 4);

    let scaled = scale_nutrition(&src, 2.0).expect("2x scale");
    assert!(scaled.contains("servings: 8"));
    assert!(scaled.contains("protein: 24g"));
    assert!(scaled.contains("carbs: 48g"));
    assert!(scaled.contains("fat: 16g"));
    assert!(scaled.contains("calories: 440"));
    assert!(scaled.contains("fiber: 6g"));
    assert!(
        scaled.contains("# keep YAML comments lossless"),
        "YAML comments must survive"
    );
    assert_eq!(pkm_block(&scaled), original_pkm);
    assert_eq!(recipe_block(&scaled), original_recipe);
    assert_eq!(body_text(&scaled), original_body);
    assert!(scaled.contains("\r\n"));
    assert_eq!(parse(&scaled).to_source(), scaled);

    let out = nutrition_schema_from_root(&parse(&scaled).syntax()).expect("scaled schema");
    assert_eq!(out.servings.as_deref(), Some("8"));
    assert_eq!(out.protein.as_deref(), Some("24g"));
    assert_eq!(out.carbs.as_deref(), Some("48g"));
    assert_eq!(out.fat.as_deref(), Some("16g"));
    assert_eq!(out.calories.as_deref(), Some("440"));
}

#[test]
fn scale_nutrition_half_preserves_fractional_servings_and_trivia() {
    let src = load_nutrition_fixture();
    let original_body = body_text(&src);
    let original_pkm = pkm_block(&src);
    let original_recipe = recipe_block(&src);

    let scaled = scale_nutrition(&src, 0.5).expect("0.5x scale");
    assert!(scaled.contains("servings: 2"));
    assert!(scaled.contains("protein: 6g"));
    assert!(scaled.contains("carbs: 12g"));
    assert!(scaled.contains("fat: 4g"));
    assert!(scaled.contains("calories: 110"));
    assert!(scaled.contains("fiber: 1 1/2g"));
    assert!(
        scaled.contains("# keep YAML comments lossless"),
        "YAML comments must survive"
    );
    assert_eq!(pkm_block(&scaled), original_pkm);
    assert_eq!(recipe_block(&scaled), original_recipe);
    assert_eq!(body_text(&scaled), original_body);
    assert!(scaled.contains("\r\n"));
    assert_eq!(parse(&scaled).to_source(), scaled);
}

#[test]
fn scale_nutrition_fractional_servings_fixture_values() {
    // Inline fractional servings / macros (LF ok) — mirrors half-batch cooking.
    let src = "---\n$pkm:\n  title: Half Batch\n$nutrition:\n  servings: 1/2\n  protein: 1 1/2g\n  carbs: 3g\n  fat: 0.5g\n  calories: 25\n---\n## Nutrition\n- Protein: 1 1/2g\n\nKeep body.  \n";
    let scaled = scale_nutrition(src, 2.0).expect("2x fractional");
    assert!(scaled.contains("servings: 1"));
    assert!(scaled.contains("protein: 3g"));
    assert!(scaled.contains("carbs: 6g"));
    assert!(scaled.contains("fat: 1g"));
    assert!(scaled.contains("calories: 50"));
    assert!(scaled.contains("- Protein: 1 1/2g"));
    assert!(scaled.ends_with("Keep body.  \n"));
}
