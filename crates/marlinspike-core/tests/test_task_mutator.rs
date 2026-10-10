//! Verification suite for Realm 03 (Trice) zero-allocation task mutation.
//!
//! Covers nested lists, blockquotes, and CRLF preservation: every toggle must
//! rewrite only the single interior glyph inside `[…]` while leaving all other
//! source bytes (indent, trivia, tags, wikilinks, line endings) untouched.

use marlinspike_core::{parse, toggle_task_state, SyntaxKind, TaskState};

fn task_hits(source: &str) -> Vec<(SyntaxKind, usize, String)> {
    parse(source)
        .syntax()
        .descendants_with_tokens()
        .filter_map(|el| el.into_token())
        .filter(|t| t.kind().is_task())
        .map(|t| {
            let start = u32::from(t.text_range().start()) as usize;
            (t.kind(), start, t.text().to_string())
        })
        .collect()
}

fn assert_single_byte_interior_mutation(
    before: &str,
    after: &str,
    bracket_start: usize,
    expected_marker: &str,
) {
    assert_eq!(
        after.len(),
        before.len(),
        "mutation must not change document length"
    );
    assert_eq!(&after[bracket_start..bracket_start + 3], expected_marker);
    assert_eq!(
        &before[..bracket_start],
        &after[..bracket_start],
        "prefix bytes must be identical"
    );
    assert_eq!(
        &before[bracket_start + 3..],
        &after[bracket_start + 3..],
        "suffix bytes must be identical"
    );
    // Interior-only: brackets stay, only the middle glyph may differ.
    assert_eq!(
        before.as_bytes()[bracket_start],
        after.as_bytes()[bracket_start]
    );
    assert_eq!(
        before.as_bytes()[bracket_start + 2],
        after.as_bytes()[bracket_start + 2]
    );
    if before.as_bytes()[bracket_start + 1] != after.as_bytes()[bracket_start + 1] {
        assert_eq!(
            expected_marker.as_bytes()[1],
            after.as_bytes()[bracket_start + 1]
        );
    }
    assert_eq!(parse(after).to_source(), after);
}

#[test]
fn nested_list_toggle_preserves_indent_tags_and_wikilinks() {
    // Build with concat so leading spaces survive (unlike `\` line continuations).
    let src = [
        "- [ ] pending @due(2026-09-16) see [[Harbor Log]]\n",
        "\t- [/] tab-child @priority(high)\n",
        "\t\t- [x] tab-tab done\n",
        "    - [!] space-child [[Inner]]\n",
        "        - [-] space-space dropped\n",
    ]
    .concat();
    assert_eq!(parse(&src).to_source(), src);
    let hits = task_hits(&src);
    assert_eq!(hits.len(), 5);
    assert_eq!(hits[0].0, SyntaxKind::TaskUnchecked);
    assert_eq!(hits[1].0, SyntaxKind::TaskInProgress);
    assert_eq!(hits[2].0, SyntaxKind::TaskCompleted);
    assert_eq!(hits[3].0, SyntaxKind::TaskBlocked);
    assert_eq!(hits[4].0, SyntaxKind::TaskCancelled);

    let (start, marker) = (hits[3].1, hits[3].2.as_str());
    assert_eq!(marker, "[!]");
    let out = toggle_task_state(&src, start, TaskState::Completed).expect("nested toggle");
    assert_single_byte_interior_mutation(&src, &out, start, "[x]");
    assert!(out.contains('\t'), "tab indentation must survive");
    assert!(out.contains("    - "), "space indentation must survive");
    assert!(out.contains("@due(2026-09-16)"), "tags must survive");
    assert!(out.contains("[[Harbor Log]]"), "wikilinks must survive");
    assert!(out.contains("[[Inner]]"), "nested wikilink must survive");

    let after = task_hits(&out);
    for (i, ((_, a_start, a_marker), (_, b_start, b_marker))) in
        hits.iter().zip(after.iter()).enumerate()
    {
        assert_eq!(a_start, b_start);
        if i == 3 {
            assert_eq!(b_marker, "[x]");
        } else {
            assert_eq!(b_marker, a_marker, "sibling {i} must be unchanged");
        }
    }
}

#[test]
fn blockquote_nested_tasks_lex_and_toggle_byte_exact() {
    let src = "\
> - [ ] outer pending  \n\
> \t- [/] tab-under-quote\n\
> > - [x] nested done\n\
> > > - [!] deep blocked\n\
> * [-] star sibling\n\
";
    assert_eq!(parse(src).to_source(), src);
    let hits = task_hits(src);
    assert_eq!(hits.len(), 5);
    assert_eq!(hits[0].2, "[ ]");
    assert_eq!(hits[1].2, "[/]");
    assert_eq!(hits[2].2, "[x]");
    assert_eq!(hits[3].2, "[!]");
    assert_eq!(hits[4].2, "[-]");

    let start = hits[0].1;
    let out = toggle_task_state(src, start, TaskState::Blocked).expect("blockquote toggle");
    assert_single_byte_interior_mutation(src, &out, start, "[!]");
    assert!(out.contains("> \t- [/]"), "blockquote + tab child intact");
    assert!(out.contains("> > > - [!]"), "deep nested quote intact");
    assert!(out.contains("outer pending  \n"), "trailing spaces intact");

    let after = task_hits(&out);
    assert_eq!(after[0].2, "[!]");
    for i in 1..hits.len() {
        assert_eq!(after[i].2, hits[i].2, "blockquote sibling {i}");
    }
}

#[test]
fn crlf_toggle_preserves_line_endings_exactly() {
    let src = "- [ ] a\r\n\t- [x] b\r\n> - [/] quoted\r\n";
    assert!(src.contains("\r\n"));
    assert_eq!(parse(src).to_source(), src);

    let hits = task_hits(src);
    assert_eq!(hits.len(), 3);
    let start = hits[0].1;
    let out = toggle_task_state(src, start, TaskState::Cancelled).expect("crlf");
    assert_single_byte_interior_mutation(src, &out, start, "[-]");
    assert_eq!(
        out.matches("\r\n").count(),
        src.matches("\r\n").count(),
        "CRLF count must be unchanged"
    );
    assert!(
        !out.replace("\r\n", "").contains('\n'),
        "must not introduce lone LF into a CRLF document"
    );
    assert!(out.ends_with("\r\n"));
    assert!(out.contains("\t- [x] b\r\n"), "sibling CRLF line intact");
    assert!(out.contains("> - [/] quoted\r\n"), "blockquote CRLF intact");
}

#[test]
fn all_five_states_round_trip_via_interior_byte() {
    let states = [
        (TaskState::Unchecked, "[ ]", SyntaxKind::TaskUnchecked),
        (TaskState::InProgress, "[/]", SyntaxKind::TaskInProgress),
        (TaskState::Completed, "[x]", SyntaxKind::TaskCompleted),
        (TaskState::Cancelled, "[-]", SyntaxKind::TaskCancelled),
        (TaskState::Blocked, "[!]", SyntaxKind::TaskBlocked),
    ];
    let src = "- [ ] seed\n";
    let start = src.find("[ ]").expect("marker");
    for (target, marker, kind) in states {
        let out = toggle_task_state(src, start, target).expect("toggle");
        assert_single_byte_interior_mutation(src, &out, start, marker);
        assert_eq!(target.marker(), marker);
        assert_eq!(target.syntax_kind(), kind);
        let hits = task_hits(&out);
        assert_eq!(hits.len(), 1);
        assert_eq!(hits[0].0, kind);
        assert_eq!(hits[0].2, marker);
    }
}
