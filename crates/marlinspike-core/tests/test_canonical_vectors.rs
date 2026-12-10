//! Offline contract for the shared canonical vector fixture.
//!
//! A note with a leading UTF-8 BOM, a YAML frontmatter comment, and body bytes
//! must round-trip through `Parse::to_source`. The same note bytes expose the
//! comment and the body as CST nodes. SHA-256 and Ed25519 checks live in
//! `bosun-core`.

use marlinspike_core::{parse, SyntaxKind};

fn sample_note() -> String {
    [
        "---",
        "$pkm:",
        "  # yard comment stays on this line",
        "  title: Vector Note",
        "---",
        "Body line stays.  ",
        "- [ ] untouched task",
        "",
    ]
    .join("\n")
}

#[test]
fn rowan_cst_preserves_bom_frontmatter_comment_and_body() {
    let note = sample_note();
    let comment = "  # yard comment stays on this line\n";
    let body = "Body line stays.  \n- [ ] untouched task\n";
    assert!(note.contains(comment));
    assert!(note.ends_with(body));

    let parsed = parse(&note);
    assert!(
        parsed.errors.is_empty(),
        "frontmatter note should parse cleanly: {:?}",
        parsed.errors
    );
    assert_eq!(parsed.to_source(), note);
    assert!(
        parsed.syntax().descendants().any(
            |node| node.kind() == SyntaxKind::YamlComment && node.text().to_string() == comment
        ),
        "YAML frontmatter comment must survive as its own CST node"
    );
    let body_node = parsed
        .syntax()
        .descendants()
        .find(|node| node.kind() == SyntaxKind::Body)
        .expect("body node");
    assert_eq!(body_node.text().to_string(), body);

    let src = format!("\u{FEFF}{note}");
    assert_eq!(&src.as_bytes()[..3], &[0xEF, 0xBB, 0xBF]);
    let round_trip = parse(&src).to_source();
    assert_eq!(round_trip, src);
    assert_eq!(&round_trip.as_bytes()[..3], &[0xEF, 0xBB, 0xBF]);
    assert!(round_trip.contains(comment));
    assert!(round_trip.ends_with(body));
    assert_eq!(&round_trip[3..], note);
}

#[test]
fn canonical_vectors_match_streaming_sha256_and_ed25519() {
    let vectors = bosun_core::embedded().expect("canonical vectors");
    assert_eq!(vectors.attribution, bosun_core::ATTRIBUTION);
    assert!(vectors.attribution.contains("Alan Woodyard"));
    assert_eq!(vectors.schema, bosun_core::SCHEMA);
    bosun_core::verify(&vectors).expect("sha256 and ed25519 vectors");
}
