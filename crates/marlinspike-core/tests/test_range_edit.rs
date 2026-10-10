//! Precision TextRange replacement: prefix/suffix trivia preservation and
//! green-node recycling of untouched sibling subtrees.

use marlinspike_core::{
    parse, replace_range, replace_range_in_source, text_range, RangeEditError, SyntaxKind,
    SyntaxNode,
};
use rowan::GreenNode;

fn assert_prefix_suffix(before: &str, after: &str, start: usize, end: usize, replacement: &str) {
    assert_eq!(
        &after[..start],
        &before[..start],
        "prefix bytes must be identical"
    );
    assert_eq!(
        &after[start..start + replacement.len()],
        replacement,
        "replacement must land at the edit site"
    );
    let after_suffix_start = start + replacement.len();
    assert_eq!(
        &after[after_suffix_start..],
        &before[end..],
        "suffix bytes must be identical"
    );
}

fn green_data_ptr(node: &SyntaxNode) -> *const () {
    let green: GreenNode = node.green().into();
    let data: &rowan::GreenNodeData = &*green;
    data as *const rowan::GreenNodeData as *const ()
}

fn first_body_child(root: &SyntaxNode, kind: SyntaxKind) -> SyntaxNode {
    root.descendants()
        .find(|n| n.kind() == SyntaxKind::Body)
        .expect("body")
        .children()
        .find(|n| n.kind() == kind)
        .unwrap_or_else(|| panic!("missing {kind:?} child"))
}

#[test]
fn replace_mid_document_preserves_prefix_suffix() {
    let src = "# Title\n\nHello world.\n\nFooter\n";
    let start = src.find("world").unwrap();
    let end = start + "world".len();
    let replacement = "harbor";

    let root = parse(src).syntax();
    let edited = replace_range(&root, text_range(start, end), replacement).unwrap();
    let out = edited.text().to_string();

    assert_prefix_suffix(src, &out, start, end, replacement);
    assert_eq!(out, "# Title\n\nHello harbor.\n\nFooter\n");
    assert_eq!(parse(&out).to_source(), out);
}

#[test]
fn trailing_whitespace_and_crlf_outside_range_preserved() {
    let src = "Line one  \r\nLine two\t\r\n";
    let start = src.find("one").unwrap();
    let end = start + "one".len();
    let replacement = "ONE";

    let edited = replace_range_in_source(src, text_range(start, end), replacement).unwrap();
    let out = edited.text().to_string();

    assert_prefix_suffix(src, &out, start, end, replacement);
    assert!(
        out.contains("ONE  \r\n"),
        "trailing spaces before CRLF kept"
    );
    assert!(out.ends_with("two\t\r\n"), "trailing tab + CRLF kept");
    assert_eq!(parse(&out).to_source(), out);
}

#[test]
fn nested_bullet_paragraph_round_trips() {
    let src = "\
# Log

- keep this bullet
- mutate this item now
- leave this alone

Done.  \n";
    let needle = "this item";
    let start = src.find(needle).unwrap();
    let end = start + needle.len();
    let replacement = "the target";

    let root = parse(src).syntax();
    let edited = replace_range(&root, text_range(start, end), replacement).unwrap();
    let out = edited.text().to_string();

    assert_prefix_suffix(src, &out, start, end, replacement);
    assert!(out.contains("- mutate the target now"));
    assert!(out.contains("- keep this bullet"));
    assert!(out.contains("- leave this alone"));
    assert!(out.ends_with("Done.  \n"));
    assert_eq!(parse(&out).to_source(), out);
}

#[test]
fn empty_replacement_deletes_span() {
    let src = "alpha beta gamma\n";
    let start = src.find(" beta").unwrap();
    let end = start + " beta".len();

    let out = replace_range_in_source(src, text_range(start, end), "")
        .unwrap()
        .text()
        .to_string();
    assert_eq!(out, "alpha gamma\n");
    assert_prefix_suffix(src, &out, start, end, "");
}

#[test]
fn empty_range_inserts_without_touching_neighbors() {
    let src = "aaabbb\n";
    let at = 3;
    let replacement = "XXX";
    let out = replace_range_in_source(src, text_range(at, at), replacement)
        .unwrap()
        .text()
        .to_string();
    assert_eq!(out, "aaaXXXbbb\n");
    assert_prefix_suffix(src, &out, at, at, replacement);
}

#[test]
fn untouched_sibling_green_nodes_share_arc_identity() {
    let src = "\
First paragraph stays.

Second paragraph changes here.

Third paragraph stays.
";
    let root = parse(src).syntax();
    let first_before = first_body_child(&root, SyntaxKind::Paragraph);
    let third_before = root
        .descendants()
        .filter(|n| n.kind() == SyntaxKind::Paragraph)
        .nth(2)
        .expect("third paragraph");
    let first_ptr = green_data_ptr(&first_before);
    let third_ptr = green_data_ptr(&third_before);

    let start = src.find("changes").unwrap();
    let end = start + "changes".len();
    let edited = replace_range(&root, text_range(start, end), "mutates").unwrap();

    let first_after = first_body_child(&edited, SyntaxKind::Paragraph);
    let third_after = edited
        .descendants()
        .filter(|n| n.kind() == SyntaxKind::Paragraph)
        .nth(2)
        .expect("third paragraph");

    assert_eq!(
        green_data_ptr(&first_after),
        first_ptr,
        "untouched first paragraph green Arc must be recycled"
    );
    assert_eq!(
        green_data_ptr(&third_after),
        third_ptr,
        "untouched third paragraph green Arc must be recycled"
    );
    assert_eq!(
        first_after.text().to_string(),
        first_before.text().to_string()
    );
    assert_eq!(
        third_after.text().to_string(),
        third_before.text().to_string()
    );
}

#[test]
fn errors_on_out_of_bounds_and_utf8() {
    let src = "ok\n";
    let err = replace_range_in_source(src, text_range(0, 99), "x").unwrap_err();
    assert!(matches!(
        err,
        RangeEditError::OutOfBounds {
            start: 0,
            end: 99,
            len: 3
        }
    ));

    let src = "a\u{00e9}b"; // bytes: 61 C3 A9 62
    let err = replace_range_in_source(src, text_range(2, 3), "x").unwrap_err();
    assert_eq!(err, RangeEditError::InvalidUtf8Boundary { offset: 2 });
}
