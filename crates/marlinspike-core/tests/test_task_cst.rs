//! Byte-exact 5-state Trice task checkbox CST coverage.

use marlinspike_core::{parse, toggle_task_state, MutationError, SyntaxKind, TaskState};

const NESTED_TASKS: &str = "\
- [ ] pending @due(2026-09-16) see [[Harbor Log]]\n\
\t- [/] tab-child @priority(high) [[Inner Note]]\n\
\t\t- [x] tab-tab done\n\
    - [X] space-child @due(never)\n\
        - [-] space-space dropped\n\
            - [!] blocked wait\n\
* [ ] star-root @priority(low)\n\
  * [!] star-nested [[Star Link]]\n\
";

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

fn assert_only_interior_changed(before: &str, after: &str, bracket_start: usize, expected: &str) {
    assert_eq!(after.len(), before.len(), "toggle must not change document length");
    assert_eq!(&after[bracket_start..bracket_start + 3], expected);
    assert_eq!(
        &before[..bracket_start],
        &after[..bracket_start],
        "bytes before the targeted bracket must be identical"
    );
    assert_eq!(
        &before[bracket_start + 3..],
        &after[bracket_start + 3..],
        "bytes after the targeted bracket must be identical"
    );
    assert_eq!(
        parse(after).to_source(),
        after,
        "toggled document must still round-trip through the CST"
    );
}

fn expected_marker(current: &str, target: TaskState) -> String {
    if target == TaskState::Completed && matches!(current, "[x]" | "[X]") {
        current.to_string()
    } else {
        target.marker().to_string()
    }
}

#[test]
fn nested_source_round_trips_and_lexes_all_five_states() {
    let parsed = parse(NESTED_TASKS);
    assert_eq!(parsed.to_source(), NESTED_TASKS);
    let hits = task_hits(NESTED_TASKS);
    assert_eq!(hits.len(), 8);
    assert_eq!(hits[0].0, SyntaxKind::TaskUnchecked);
    assert_eq!(hits[1].0, SyntaxKind::TaskInProgress);
    assert_eq!(hits[2].0, SyntaxKind::TaskCompleted);
    assert_eq!(hits[3].0, SyntaxKind::TaskCompleted);
    assert_eq!(hits[4].0, SyntaxKind::TaskCancelled);
    assert_eq!(hits[5].0, SyntaxKind::TaskBlocked);
    assert_eq!(hits[6].0, SyntaxKind::TaskUnchecked);
    assert_eq!(hits[7].0, SyntaxKind::TaskBlocked);
    assert!(NESTED_TASKS.ends_with('\n'));
}

#[test]
fn all_five_state_transitions_are_byte_exact() {
    let states = [
        TaskState::Unchecked,
        TaskState::InProgress,
        TaskState::Completed,
        TaskState::Cancelled,
        TaskState::Blocked,
    ];
    let hits = task_hits(NESTED_TASKS);
        for (kind, start, marker) in &hits {
        assert!(kind.is_task());
        for target in states {
            let out = toggle_task_state(NESTED_TASKS, *start, target)
                .unwrap_or_else(|e| panic!("toggle {marker} -> {target:?} failed: {e}"));
            let expected = expected_marker(marker, target);
            assert_only_interior_changed(NESTED_TASKS, &out, *start, &expected);
            assert!(
                out.contains("@due(2026-09-16)"),
                "tags must survive toggle"
            );
            assert!(
                out.contains("[[Harbor Log]]"),
                "wikilinks must survive toggle"
            );
            assert!(
                out.contains('\t'),
                "tab indentation must survive toggle"
            );
            assert!(out.ends_with('\n'), "EOF newline must survive toggle");
        }
    }
}

#[test]
fn interior_and_bracket_offsets_toggle_the_same_token() {
    let src = "- [ ] one\n";
    let start = src.find("[ ]").expect("marker");
    for offset in start..start + 3 {
        let out = toggle_task_state(src, offset, TaskState::Blocked).expect("toggle");
        assert_only_interior_changed(src, &out, start, "[!]");
    }
}

#[test]
fn uppercase_completed_is_preserved_when_staying_completed() {
    let src = "    - [X] keep-case @priority(high)\n";
    let start = src.find("[X]").expect("marker");
    let out = toggle_task_state(src, start, TaskState::Completed).expect("identity");
    assert_eq!(out, src);
}

#[test]
fn completed_from_other_states_uses_lowercase_x() {
    let src = "- [/] flying\n";
    let start = src.find("[/]").expect("marker");
    let out = toggle_task_state(src, start, TaskState::Completed).expect("toggle");
    assert_only_interior_changed(src, &out, start, "[x]");
}

#[test]
fn deeply_nested_subtask_toggle_leaves_siblings_untouched() {
    let src = NESTED_TASKS;
    let hits = task_hits(src);
    let (kind, start, marker) = &hits[5];
    assert_eq!(*kind, SyntaxKind::TaskBlocked);
    assert_eq!(marker, "[!]");
    let out = toggle_task_state(src, *start, TaskState::InProgress).expect("toggle");
    assert_only_interior_changed(src, &out, *start, "[/]");
    let after_hits = task_hits(&out);
    for (i, ((_, orig_start, orig_marker), (_, new_start, new_marker))) in
        hits.iter().zip(after_hits.iter()).enumerate()
    {
        assert_eq!(orig_start, new_start, "task {i} must stay at the same offset");
        if i == 5 {
            assert_eq!(new_marker, "[/]");
        } else {
            assert_eq!(new_marker, orig_marker, "sibling {i} must be unchanged");
        }
    }
}

#[test]
fn offset_past_eof_is_an_error() {
    let src = "- [ ] x\n";
    let err = toggle_task_state(src, src.len() + 1, TaskState::Completed).unwrap_err();
    assert_eq!(
        err,
        MutationError::OffsetOutOfRange {
            offset: src.len() + 1,
            len: src.len()
        }
    );
}

#[test]
fn wikilink_and_tag_offsets_are_not_tasks() {
    let src = "- [ ] see [[Harbor Log]] @due(2026-09-16)\n";
    let wiki = src.find("[[Harbor Log]]").expect("wikilink");
    let tag = src.find("@due").expect("tag");
    assert!(matches!(
        toggle_task_state(src, wiki, TaskState::Completed),
        Err(MutationError::NotATask { offset }) if offset == wiki
    ));
    assert!(matches!(
        toggle_task_state(src, tag, TaskState::Completed),
        Err(MutationError::NotATask { offset }) if offset == tag
    ));
}

#[test]
fn crlf_and_missing_eof_newline_are_preserved() {
    let crlf = "- [ ] a\r\n\t- [x] b\r\n";
    let start = crlf.find("[ ]").expect("marker");
    let out = toggle_task_state(crlf, start, TaskState::Cancelled).expect("crlf");
    assert_only_interior_changed(crlf, &out, start, "[-]");
    assert!(out.contains("\r\n"));
    assert!(out.ends_with("\r\n"));

    let no_eof = "- [ ] last";
    let start = no_eof.find("[ ]").expect("marker");
    let out = toggle_task_state(no_eof, start, TaskState::Blocked).expect("no eof");
    assert_only_interior_changed(no_eof, &out, start, "[!]");
    assert!(!out.ends_with('\n'));
}
