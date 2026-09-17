//! Rowan CST transclusion blocks (`:::realm:selector[options]:::`).

use marlinspike_core::{
    find_transclusions, parse, replace_transclusion, SyntaxKind, TransclusionError,
};

const DOC: &str = "\
---\n\
$pkm:\n\
  title: Daily\n\
---\n\
Keep  \n\
\t:::logbook:agenda[2026-09-16]:::\n\
- [ ] pending @due(2026-09-16) [[Harbor Log]]\n\
:::lore:excerpt[ch-3]:::\n\
";

#[test]
fn parse_round_trips_and_finds_agenda_transclusion() {
    let parsed = parse(DOC);
    assert_eq!(parsed.to_source(), DOC);
    assert!(parsed
        .syntax()
        .descendants()
        .any(|n| n.kind() == SyntaxKind::TransclusionBlock));

    let found = find_transclusions(DOC);
    assert_eq!(found.len(), 2);
    assert_eq!(found[0].realm, "logbook");
    assert_eq!(found[0].selector, "agenda");
    assert_eq!(found[0].options, "2026-09-16");
    assert_eq!(found[0].core_text(), ":::logbook:agenda[2026-09-16]:::");
    assert_eq!(&DOC[found[0].byte_range.clone()], found[0].core_text());
    assert_eq!(found[1].realm, "lore");
    assert_eq!(found[1].selector, "excerpt");
    assert_eq!(found[1].options, "ch-3");
}

#[test]
fn replace_transclusion_preserves_indent_siblings_and_eof() {
    let found = find_transclusions(DOC);
    let out = replace_transclusion(DOC, 0, ":::logbook:agenda[2026-09-17]:::")
        .expect("replace");

    assert!(out.contains("\t:::logbook:agenda[2026-09-17]:::\n"));
    assert!(!out.contains(":::logbook:agenda[2026-09-16]:::"));
    assert_eq!(
        &out[..found[0].byte_range.start],
        &DOC[..found[0].byte_range.start],
        "bytes before the targeted fence must be identical"
    );
    let old_end = found[0].byte_range.end;
    let new_end = found[0].byte_range.start + ":::logbook:agenda[2026-09-17]:::".len();
    assert_eq!(&out[new_end..], &DOC[old_end..]);
    assert!(out.contains("- [ ] pending @due(2026-09-16) [[Harbor Log]]"));
    assert!(out.contains(":::lore:excerpt[ch-3]:::"));
    assert!(out.ends_with('\n'));
    assert_eq!(parse(&out).to_source(), out);

    let again = find_transclusions(&out);
    assert_eq!(again[0].options, "2026-09-17");
    assert_eq!(again[1].options, "ch-3");
}

#[test]
fn replace_second_block_leaves_first_byte_exact() {
    let out = replace_transclusion(DOC, 1, ":::lore:excerpt[ch-4]:::")
        .expect("replace second");
    assert!(out.contains("\t:::logbook:agenda[2026-09-16]:::\n"));
    assert!(out.contains(":::lore:excerpt[ch-4]:::"));
    assert!(!out.contains(":::lore:excerpt[ch-3]:::"));
}

#[test]
fn replace_index_out_of_range() {
    let err = replace_transclusion(DOC, 9, ":::x:y[z]:::").unwrap_err();
    assert_eq!(
        err,
        TransclusionError::IndexOutOfRange { index: 9, count: 2 }
    );
}

#[test]
fn crlf_transclusion_round_trips() {
    let src = "Intro  \r\n:::logbook:agenda[2026-09-16]:::\r\nDone  \r\n";
    assert_eq!(parse(src).to_source(), src);
    let found = find_transclusions(src);
    assert_eq!(found.len(), 1);
    let out = replace_transclusion(src, 0, ":::logbook:agenda[today]:::")
        .expect("crlf replace");
    assert!(out.contains("\r\n"));
    assert!(out.ends_with("Done  \r\n"));
    assert_eq!(&out[..found[0].byte_range.start], &src[..found[0].byte_range.start]);
}
