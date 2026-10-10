//! Integration gate: lossless 5-state Trice task bracket surgery.
//!
//! Every transition must splice exactly one ASCII interior byte inside `[…]`
//! while surrounding markdown (indent, list markers, tags, wikilinks, comments,
//! CRLF/LF, EOF newline) is retained bit-for-bit.

use marlinspike_core::{parse, toggle_task_state, MutationError, SyntaxKind, TaskState};

const ALL_STATES: [TaskState; 5] = [
    TaskState::Unchecked,
    TaskState::InProgress,
    TaskState::Completed,
    TaskState::Cancelled,
    TaskState::Blocked,
];

/// Surrounding blocks exercise trivia the mutator must never rewrite.
const SURGERY_FIXTURE: &str = "\
---
$pkm:
  title: Surgery Gate
# keep this YAML comment
$realm:
  zone: dock
---
<!-- HTML comment must survive -->

- [ ] unchecked @due(2026-09-16) see [[Harbor Log]]
\t- [/] in-progress @priority(high)
\t\t- [x] completed-lower
    - [X] completed-upper
        - [-] cancelled
            - [!] blocked

* [ ] star root
  * [/] star nested

> - [ ] quoted pending  
> \t- [x] quoted done

Trailing paragraph with spaces   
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

fn expected_marker(current: &str, target: TaskState) -> String {
    if target == TaskState::Completed && matches!(current, "[x]" | "[X]") {
        current.to_string()
    } else {
        target.marker().to_string()
    }
}

/// Bit-for-bit: only the interior glyph at `bracket_start + 1` may change.
fn assert_bit_exact_interior_splice(
    before: &str,
    after: &str,
    bracket_start: usize,
    expected: &str,
) {
    assert_eq!(
        after.len(),
        before.len(),
        "surgical toggle must preserve exact buffer length"
    );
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
        before.as_bytes()[bracket_start],
        after.as_bytes()[bracket_start],
        "'[' must be untouched"
    );
    assert_eq!(
        before.as_bytes()[bracket_start + 2],
        after.as_bytes()[bracket_start + 2],
        "']' must be untouched"
    );
    let before_interior = before.as_bytes()[bracket_start + 1];
    let after_interior = after.as_bytes()[bracket_start + 1];
    if before_interior != after_interior {
        assert_eq!(after_interior, expected.as_bytes()[1]);
    } else {
        assert_eq!(expected.as_bytes()[1], before_interior);
    }
    assert_eq!(
        parse(after).to_source(),
        after,
        "toggled buffer must still round-trip through the CST"
    );
}

fn assert_trivia_blocks_intact(before: &str, after: &str) {
    for fragment in [
        "---\n$pkm:\n  title: Surgery Gate\n# keep this YAML comment\n",
        "<!-- HTML comment must survive -->",
        "@due(2026-09-16)",
        "[[Harbor Log]]",
        "@priority(high)",
        "\t- ",
        "\t\t- ",
        "    - ",
        "        - ",
        "            - ",
        "> - ",
        "> \t- ",
        "Trailing paragraph with spaces   \n",
    ] {
        assert!(
            before.contains(fragment),
            "fixture must contain fragment {fragment:?}"
        );
        assert!(
            after.contains(fragment),
            "trivia/fragment must survive surgery: {fragment:?}"
        );
    }
}

#[test]
fn fixture_lexes_all_five_canonical_checkbox_states() {
    assert_eq!(parse(SURGERY_FIXTURE).to_source(), SURGERY_FIXTURE);
    let hits = task_hits(SURGERY_FIXTURE);
    assert!(
        hits.len() >= 10,
        "expected nested + quoted tasks, got {}",
        hits.len()
    );

    let kinds: Vec<SyntaxKind> = hits.iter().map(|(k, _, _)| *k).collect();
    assert!(kinds.contains(&SyntaxKind::TaskUnchecked));
    assert!(kinds.contains(&SyntaxKind::TaskInProgress));
    assert!(kinds.contains(&SyntaxKind::TaskCompleted));
    assert!(kinds.contains(&SyntaxKind::TaskCancelled));
    assert!(kinds.contains(&SyntaxKind::TaskBlocked));

    let markers: Vec<&str> = hits.iter().map(|(_, _, m)| m.as_str()).collect();
    assert!(markers.contains(&"[ ]"));
    assert!(markers.contains(&"[/]"));
    assert!(markers.contains(&"[x]"));
    assert!(markers.contains(&"[X]"));
    assert!(markers.contains(&"[-]"));
    assert!(markers.contains(&"[!]"));

    // List markers and indent trivia remain discrete CST tokens (not absorbed).
    let root = parse(SURGERY_FIXTURE).syntax();
    let has_dash = root
        .descendants_with_tokens()
        .filter_map(|e| e.into_token())
        .any(|t| t.kind() == SyntaxKind::Dash);
    let has_asterisk = root
        .descendants_with_tokens()
        .filter_map(|e| e.into_token())
        .any(|t| t.kind() == SyntaxKind::Asterisk);
    let has_tab_ws = root
        .descendants_with_tokens()
        .filter_map(|e| e.into_token())
        .any(|t| t.kind() == SyntaxKind::Whitespace && t.text().contains('\t'));
    assert!(has_dash, "list dash markers must remain discrete tokens");
    assert!(
        has_asterisk,
        "list asterisk markers must remain discrete tokens"
    );
    assert!(
        has_tab_ws,
        "tab indent trivia must remain discrete whitespace"
    );
}

#[test]
fn transitions_across_all_five_states_are_bit_exact() {
    let hits = task_hits(SURGERY_FIXTURE);
    for (kind, start, marker) in &hits {
        assert!(kind.is_task());
        for target in ALL_STATES {
            let out = toggle_task_state(SURGERY_FIXTURE, *start, target)
                .unwrap_or_else(|e| panic!("toggle {marker} @ {start} -> {target:?} failed: {e}"));
            let expected = expected_marker(marker, target);
            assert_bit_exact_interior_splice(SURGERY_FIXTURE, &out, *start, &expected);
            assert_trivia_blocks_intact(SURGERY_FIXTURE, &out);
        }
    }
}

#[test]
fn seed_cycles_every_state_pair_via_one_byte_splice() {
    let seeds = [
        ("[ ]", TaskState::Unchecked),
        ("[/]", TaskState::InProgress),
        ("[x]", TaskState::Completed),
        ("[X]", TaskState::Completed),
        ("[-]", TaskState::Cancelled),
        ("[!]", TaskState::Blocked),
    ];
    for (seed_marker, _seed_state) in seeds {
        let buffer = format!("- {seed_marker} body @tag [[Link]]\n");
        let start = buffer.find(seed_marker).expect("marker");
        for target in ALL_STATES {
            let out = toggle_task_state(&buffer, start, target).expect("toggle");
            let expected = expected_marker(seed_marker, target);
            assert_bit_exact_interior_splice(&buffer, &out, start, &expected);
            assert!(out.contains("@tag"), "tag trivia retained");
            assert!(out.contains("[[Link]]"), "wikilink trivia retained");
            assert!(out.ends_with('\n'), "EOF newline retained");
        }
    }
}

#[test]
fn caret_anywhere_in_bracket_bounds_locates_the_same_task() {
    let buffer = "    - [/] mid\n";
    let start = buffer.find("[/]").expect("marker");
    for offset in start..start + 3 {
        let out = toggle_task_state(buffer, offset, TaskState::Cancelled).expect("toggle");
        assert_bit_exact_interior_splice(buffer, &out, start, "[-]");
    }
}

#[test]
fn uppercase_completed_identity_preserves_x_case() {
    let buffer = "\t- [X] keep\n";
    let start = buffer.find("[X]").expect("marker");
    let out = toggle_task_state(buffer, start, TaskState::Completed).expect("identity");
    assert_eq!(out, buffer);
}

#[test]
fn completed_from_non_completed_uses_lowercase_x() {
    let buffer = "- [!] impeded\n";
    let start = buffer.find("[!]").expect("marker");
    let out = toggle_task_state(buffer, start, TaskState::Completed).expect("toggle");
    assert_bit_exact_interior_splice(buffer, &out, start, "[x]");
}

#[test]
fn sibling_tasks_and_surrounding_blocks_stay_byte_identical() {
    let hits = task_hits(SURGERY_FIXTURE);
    let mutate_idx = hits
        .iter()
        .position(|(_, _, m)| m == "[!]")
        .expect("blocked task");
    let (_, start, _) = &hits[mutate_idx];
    let out = toggle_task_state(SURGERY_FIXTURE, *start, TaskState::InProgress).expect("toggle");
    assert_bit_exact_interior_splice(SURGERY_FIXTURE, &out, *start, "[/]");
    assert_trivia_blocks_intact(SURGERY_FIXTURE, &out);

    let after = task_hits(&out);
    assert_eq!(hits.len(), after.len());
    for (i, ((_, a_start, a_marker), (_, b_start, b_marker))) in
        hits.iter().zip(after.iter()).enumerate()
    {
        assert_eq!(a_start, b_start, "task {i} offset stable");
        if i == mutate_idx {
            assert_eq!(b_marker, "[/]");
        } else {
            assert_eq!(b_marker, a_marker, "sibling {i} unchanged");
        }
    }
}

#[test]
fn mutation_errors_for_bad_offsets() {
    let buffer = "- [ ] x\n";
    let err = toggle_task_state(buffer, buffer.len() + 1, TaskState::Completed).unwrap_err();
    assert_eq!(
        err,
        MutationError::OffsetOutOfRange {
            offset: buffer.len() + 1,
            len: buffer.len()
        }
    );

    let wiki = buffer.find('x').expect("body");
    assert!(matches!(
        toggle_task_state(buffer, wiki, TaskState::Blocked),
        Err(MutationError::NotATask { offset }) if offset == wiki
    ));
}

#[test]
fn crlf_document_preserves_line_endings_bit_for_bit() {
    let buffer = "- [ ] a\r\n\t- [x] b\r\n> - [/] c\r\n";
    let start = buffer.find("[ ]").expect("marker");
    let out = toggle_task_state(buffer, start, TaskState::Blocked).expect("crlf");
    assert_bit_exact_interior_splice(buffer, &out, start, "[!]");
    assert_eq!(out.matches("\r\n").count(), buffer.matches("\r\n").count());
    assert!(
        !out.replace("\r\n", "").contains('\n'),
        "must not introduce lone LF"
    );
}
