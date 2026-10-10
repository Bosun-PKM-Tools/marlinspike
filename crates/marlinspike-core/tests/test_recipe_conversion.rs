use std::fs;
use std::path::PathBuf;

use marlinspike_core::{
    convert_recipe_units, parse, recipe_schema_from_root, SyntaxKind, UnitSystem,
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

fn load_convert_fixture() -> String {
    let path = workspace_root().join("fixtures/notes/recipe_convert_crlf.md");
    let raw = fs::read(&path).expect("read recipe convert fixture bytes");
    assert!(
        raw.windows(2).any(|w| w == b"\r\n"),
        "fixture must contain CRLF newlines"
    );
    String::from_utf8(raw).expect("utf-8")
}

#[test]
fn convert_imperial_to_metric_preserves_comments_crlf_and_body() {
    let src = load_convert_fixture();
    assert_eq!(parse(&src).to_source(), src);

    let original_body = body_text(&src);
    let original_pkm = pkm_block(&src);
    let schema = recipe_schema_from_root(&parse(&src).syntax()).expect("schema");
    assert_eq!(schema.temperature.as_deref(), Some("350F"));
    assert_eq!(schema.ingredients.len(), 4);
    assert_eq!(schema.steps.len(), 2);

    let converted = convert_recipe_units(&src, UnitSystem::Metric).expect("to metric");
    assert!(converted.contains("temperature: 177C"));
    assert!(
        converted.contains("unit: ml"),
        "cup/tbsp/fl oz should become ml"
    );
    assert!(converted.contains("unit: g"), "oz should become g");
    assert!(
        converted.contains("Warm the pot to 177°C before adding stock."),
        "step temperatures must convert with degree style preserved"
    );
    assert!(
        converted.contains("# keep YAML comments lossless"),
        "YAML comments must survive"
    );
    assert_eq!(pkm_block(&converted), original_pkm);
    assert_eq!(body_text(&converted), original_body);
    assert!(converted.contains("\r\n"));
    assert_eq!(parse(&converted).to_source(), converted);

    let out = recipe_schema_from_root(&parse(&converted).syntax()).expect("converted schema");
    assert_eq!(out.temperature.as_deref(), Some("177C"));
    assert_eq!(out.ingredients[0].unit.as_deref(), Some("ml"));
    assert_eq!(out.ingredients[1].unit.as_deref(), Some("g"));
    assert_eq!(out.ingredients[2].unit.as_deref(), Some("ml"));
    assert_eq!(out.ingredients[3].unit.as_deref(), Some("ml"));
    assert!(out.steps[0].text.contains("177°C"));
}

#[test]
fn convert_metric_to_imperial_round_trip_temperatures_and_mass() {
    let src = load_convert_fixture();
    let to_metric = convert_recipe_units(&src, UnitSystem::Metric).expect("to metric");
    let original_body = body_text(&src);
    let original_pkm = pkm_block(&src);

    let back = convert_recipe_units(&to_metric, UnitSystem::Imperial).expect("to imperial");
    assert!(
        back.contains("temperature: 351F") || back.contains("temperature: 350F"),
        "round-trip temperature should land near 350F, got: {}",
        back.lines()
            .find(|l| l.contains("temperature:"))
            .unwrap_or("")
    );
    assert!(
        back.contains("unit: oz")
            || back.contains("unit: cup")
            || back.contains("unit: tbsp")
            || back.contains("unit: fl oz")
    );
    assert!(
        back.contains("# keep YAML comments lossless"),
        "YAML comments must survive bidirectional conversion"
    );
    assert_eq!(pkm_block(&back), original_pkm);
    assert_eq!(body_text(&back), original_body);
    assert!(back.contains("\r\n"));
    assert_eq!(parse(&back).to_source(), back);

    // Explicit metric source → imperial for mass/volume/temp.
    let metric_src = "---\r\n$pkm:\r\n  title: Metric Bowl\r\n# keep YAML comments lossless\r\n$recipe:\r\n  temperature: 180C\r\n  ingredients:\r\n    - quantity: \"100\"\r\n      unit: g\r\n      name: flour\r\n    - quantity: \"30\"\r\n      unit: ml\r\n      name: milk\r\n  steps:\r\n    - Bake at 180C until set.\r\n---\r\n## Instructions\r\nEat.  \r\n";
    let imperial = convert_recipe_units(metric_src, UnitSystem::Imperial).expect("metric→imperial");
    assert!(imperial.contains("temperature: 356F"));
    assert!(imperial.contains("unit: oz"));
    assert!(imperial.contains("Bake at 356F until set."));
    assert!(imperial.contains("# keep YAML comments lossless"));
    assert!(imperial.contains("\r\n"));
    assert_eq!(body_text(&imperial), body_text(metric_src));
    assert_eq!(parse(&imperial).to_source(), imperial);
}
