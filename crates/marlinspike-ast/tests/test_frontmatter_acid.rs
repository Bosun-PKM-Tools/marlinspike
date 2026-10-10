use std::fs;
use std::path::PathBuf;

use marlinspike_ast::{apply_frontmatter_patch, parse, SyntaxKind};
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

#[test]
fn acid_crlf_comments_nested_yaml_non_destructive() {
    let path = workspace_root().join("fixtures/notes/dual_scope_crlf.md");
    let raw = fs::read(&path).expect("read fixture bytes");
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
        "expected YamlComment node for full-line comment"
    );

    let original_body = body_text(&src);
    let trailing: Vec<&str> = src.lines().filter(|line| line.ends_with("  ")).collect();
    assert!(
        !trailing.is_empty(),
        "fixture must include trailing double spaces"
    );

    let patched = apply_frontmatter_patch(
        &src,
        &json!({
            "$pkm": { "title": "Patched Acid Title" },
            "$realm": { "nested": { "gate": "rift" } },
            "$lore": { "setting": "Helix Observatory" }
        }),
    )
    .expect("frontmatter patch");

    assert!(patched.contains("title: Patched Acid Title"));
    assert!(patched.contains("gate: rift"));
    assert!(patched.contains("setting: Helix Observatory"));
    assert!(
        patched.contains("# preserve full-line YAML comments losslessly"),
        "full-line comments must survive"
    );
    assert!(
        patched.contains("depth: 3"),
        "untouched nested sibling must survive"
    );
    assert_eq!(
        body_text(&patched),
        original_body,
        "body bytes including CRLF and trailing whitespace must be unchanged"
    );
    assert_eq!(
        parse(&patched).to_source(),
        patched,
        "patched document must still round-trip"
    );

    // CRLF retained wherever present in the original buffer reconstruction.
    assert!(
        patched.contains("\r\n"),
        "patched output must retain CRLF endings"
    );
}

#[test]
fn dialects_markdown_outline_recipe_fountain_round_trip() {
    let md = "---\n$pkm:\n  title: MD\n---\n# Heading\nParagraph  \n";
    let outline = "---\n$pkm:\n  title: Outline\n---\n# Act 1\n- Beat: Dock\n";
    let recipe =
        "---\n$pkm:\n  title: Soup\n---\n## Ingredients\n- salt\n## Instructions\nStir.  \n";
    let fountain = "---\n$pkm:\n  title: Airlock\n---\nINT. AIRLOCK - NIGHT\nVOSS\nHold.\n";
    for src in [md, outline, recipe, fountain] {
        assert_eq!(parse(src).to_source(), src);
    }
}
