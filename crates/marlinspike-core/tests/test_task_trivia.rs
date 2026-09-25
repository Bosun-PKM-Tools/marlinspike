//! Property suite: 5-state task toggles preserve every byte outside the
//! targeted checkbox interior.
//!
//! Architectural invariants:
//! 1. A mutation inside `marlinspike-core` may change only the single character
//!    between `[` and `]`.
//! 2. Leading and trailing slices, including whitespace, line endings, comments,
//!    and UTF-8 trivia, stay bit-identical (0-byte drift).

use marlinspike_core::{parse, toggle_task_state, SyntaxKind, TaskState};
use proptest::prelude::*;
use proptest::test_runner::TestCaseError;

/// Lower bound on generated documents per property run.
const MIN_CASES: u32 = 1_000;

/// pending -> active -> completed -> cancelled -> blocked -> pending
const STATE_CYCLE: [TaskState; 6] = [
    TaskState::Unchecked,
    TaskState::InProgress,
    TaskState::Completed,
    TaskState::Cancelled,
    TaskState::Blocked,
    TaskState::Unchecked,
];

const CAFE: &str = "caf\u{00E9}";
const JOSE: &str = "Jos\u{00E9}";
const NAIVE: &str = "na\u{00EF}ve";
const WAVE: &str = "\u{1F30A}";
const CHECK: &str = "\u{2705}";
const ANCHOR: &str = "\u{2693}\u{FE0F}";

fn arb_ws(len: std::ops::RangeInclusive<usize>) -> impl Strategy<Value = String> {
    proptest::collection::vec(prop_oneof![Just(' '), Just('\t')], len)
        .prop_map(|chars| chars.into_iter().collect())
}

/// Indent that always mixes spaces and tabs, in either order.
fn arb_mixed_indent() -> impl Strategy<Value = String> {
    (
        1..=4usize,
        1..=3usize,
        proptest::collection::vec(prop_oneof![Just(' '), Just('\t')], 0..=4),
        any::<bool>(),
    )
        .prop_map(|(spaces, tabs, more, tabs_first)| {
            let mut indent = String::new();
            if tabs_first {
                indent.extend(std::iter::repeat('\t').take(tabs));
                indent.extend(std::iter::repeat(' ').take(spaces));
            } else {
                indent.extend(std::iter::repeat(' ').take(spaces));
                indent.extend(std::iter::repeat('\t').take(tabs));
            }
            indent.extend(more);
            indent
        })
}

fn arb_quotes(min_depth: usize, max_depth: usize) -> impl Strategy<Value = String> {
    (min_depth..=max_depth).prop_flat_map(|depth| {
        proptest::collection::vec(prop_oneof![Just(0u8), Just(1u8), Just(2u8)], depth).prop_map(
            move |seps| {
                let mut quotes = String::with_capacity(depth.saturating_mul(2));
                for sep in seps {
                    quotes.push('>');
                    match sep {
                        0 => quotes.push(' '),
                        1 => quotes.push('\t'),
                        _ => {}
                    }
                }
                quotes
            },
        )
    })
}

fn arb_marker() -> impl Strategy<Value = &'static str> {
    prop_oneof![
        Just("[ ]"),
        Just("[/]"),
        Just("[x]"),
        Just("[X]"),
        Just("[-]"),
        Just("[!]"),
    ]
}

fn arb_eol_pair() -> impl Strategy<Value = (&'static str, &'static str)> {
    prop_oneof![Just(("\n", "\r\n")), Just(("\r\n", "\n")),]
}

fn arb_before_text() -> impl Strategy<Value = String> {
    prop_oneof![
        Just(CAFE.to_string()),
        Just(JOSE.to_string()),
        Just(NAIVE.to_string()),
        Just(WAVE.to_string()),
        Just(format!("{CAFE} {WAVE}")),
        Just(format!("{JOSE} {CHECK}")),
        Just(format!("{NAIVE} {ANCHOR}")),
    ]
}

fn arb_inline() -> impl Strategy<Value = String> {
    prop_oneof![
        Just(format!(" {CAFE}")),
        Just(format!(" {JOSE}")),
        Just(format!(" {NAIVE}")),
        Just(format!(" item {WAVE}")),
        Just(format!(" {CHECK}")),
        Just(format!(" {ANCHOR}")),
        Just(format!(" see [[Harbor]] {JOSE}")),
        Just(format!(" @due(2026-09-16) {CAFE}")),
    ]
}

fn arb_comment() -> impl Strategy<Value = String> {
    prop_oneof![
        Just(" <!-- comment -->".to_string()),
        Just(format!(" <!-- {CAFE} {WAVE} -->")),
        Just("<!-- comment -->".to_string()),
        Just(format!(" <!-- {JOSE} -->")),
    ]
}

fn arb_trailing() -> impl Strategy<Value = String> {
    (arb_inline(), arb_comment()).prop_map(|(inline, comment)| format!("{inline}{comment}"))
}

fn arb_after_text() -> impl Strategy<Value = String> {
    prop_oneof![
        Just(format!("<!-- comment --> {CAFE}")),
        Just(format!("trailing <!-- comment --> {WAVE}")),
        Just(format!("{JOSE} <!-- comment -->")),
        Just(format!("<!-- {NAIVE} --> {ANCHOR}")),
        Just(format!("<!-- comment -->\t{CHECK}")),
    ]
}

fn arb_trivia_line() -> impl Strategy<Value = String> {
    (
        arb_ws(0..=6),
        prop_oneof![
            Just(String::new()),
            Just(format!("<!-- comment --> {CAFE}")),
            Just(format!("{JOSE} {WAVE}")),
            Just(format!("keep  {ANCHOR}")),
            Just("   ".to_string()),
        ],
        prop_oneof![Just("\n".to_string()), Just("\r\n".to_string())],
    )
        .prop_map(|(indent, body, eol)| format!("{indent}{body}{eol}"))
}

fn arb_task_line() -> impl Strategy<Value = String> {
    (
        arb_ws(0..=8),
        arb_quotes(0, 3),
        prop_oneof![Just('-'), Just('*')],
        arb_ws(0..=3),
        arb_marker(),
        arb_trailing(),
        prop_oneof![Just("\n".to_string()), Just("\r\n".to_string())],
    )
        .prop_map(|(indent, quotes, bullet, gap, marker, trailing, eol)| {
            format!("{indent}{quotes}{bullet}{gap}{marker}{trailing}{eol}")
        })
}

fn arb_nested_body() -> impl Strategy<Value = String> {
    (
        arb_ws(0..=8),
        arb_quotes(2, 3),
        prop_oneof![Just('-'), Just('*')],
        arb_ws(0..=3),
        arb_marker(),
        arb_trailing(),
        arb_ws(1..=4),
    )
        .prop_map(|(indent, quotes, bullet, gap, marker, trailing, pad)| {
            format!("{indent}{quotes}{bullet}{gap}{marker}{trailing}{pad}")
        })
}

fn arb_document() -> impl Strategy<Value = String> {
    (
        arb_eol_pair(),
        arb_mixed_indent(),
        arb_before_text(),
        proptest::collection::vec(arb_trivia_line(), 0..=2),
        arb_nested_body(),
        proptest::collection::vec(arb_task_line(), 0..=2),
        arb_ws(0..=4),
        arb_after_text(),
        any::<bool>(),
    )
        .prop_map(
            |(eols, lead_ws, lead_text, trivia, nested, extra, trail_ws, trail, keep_final_nl)| {
                let (eol_a, eol_b) = eols;
                let mut doc = String::new();
                doc.push_str(&lead_ws);
                doc.push_str(&lead_text);
                doc.push_str(eol_a);
                for line in trivia {
                    doc.push_str(&line);
                }
                doc.push_str(&nested);
                doc.push_str(eol_b);
                for line in extra {
                    doc.push_str(&line);
                }
                doc.push_str(&trail_ws);
                doc.push_str(&trail);
                if keep_final_nl {
                    doc.push_str(eol_a);
                }
                doc
            },
        )
}

fn task_hits(source: &str) -> Vec<(SyntaxKind, usize, String)> {
    parse(source)
        .syntax()
        .descendants_with_tokens()
        .filter_map(|el| el.into_token())
        .filter(|token| token.kind().is_task())
        .map(|token| {
            let start = u32::from(token.text_range().start()) as usize;
            (token.kind(), start, token.text().to_string())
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

fn first_non_interior_drift(before: &[u8], after: &[u8], interior: usize) -> Option<usize> {
    before
        .iter()
        .zip(after.iter())
        .enumerate()
        .find_map(|(index, (left, right))| {
            if index != interior && left != right {
                Some(index)
            } else {
                None
            }
        })
}

fn assert_only_interior_byte(
    before: &str,
    after: &str,
    bracket_start: usize,
    expected: &str,
) -> Result<(), TestCaseError> {
    prop_assert_eq!(
        after.len(),
        before.len(),
        "surgical toggle changed the buffer length"
    );
    prop_assert!(
        bracket_start + 3 <= before.len(),
        "bracket offset {} is outside a buffer of length {}",
        bracket_start,
        before.len()
    );
    prop_assert!(before.is_char_boundary(bracket_start));
    prop_assert!(before.is_char_boundary(bracket_start + 3));

    let lead_before = &before.as_bytes()[..bracket_start];
    let lead_after = &after.as_bytes()[..bracket_start];
    prop_assert_eq!(lead_after.len(), lead_before.len());
    prop_assert_eq!(
        lead_after,
        lead_before,
        "leading slice drifted before byte {}",
        bracket_start
    );

    let trail_before = &before.as_bytes()[bracket_start + 3..];
    let trail_after = &after.as_bytes()[bracket_start + 3..];
    prop_assert_eq!(trail_after.len(), trail_before.len());
    prop_assert_eq!(
        trail_after,
        trail_before,
        "trailing slice drifted after byte {}",
        bracket_start + 3
    );

    prop_assert_eq!(&after[bracket_start..bracket_start + 3], expected);
    prop_assert_eq!(before.as_bytes()[bracket_start], b'[');
    prop_assert_eq!(after.as_bytes()[bracket_start], b'[');
    prop_assert_eq!(before.as_bytes()[bracket_start + 2], b']');
    prop_assert_eq!(after.as_bytes()[bracket_start + 2], b']');
    prop_assert_eq!(after.as_bytes()[bracket_start + 1], expected.as_bytes()[1]);

    let drift = first_non_interior_drift(before.as_bytes(), after.as_bytes(), bracket_start + 1);
    prop_assert!(
        drift.is_none(),
        "byte drift outside the checkbox interior at {:?}",
        drift
    );

    prop_assert_eq!(
        before.bytes().filter(|byte| *byte == b'\r').count(),
        after.bytes().filter(|byte| *byte == b'\r').count(),
        "CR bytes changed (line-ending normalization)"
    );
    prop_assert_eq!(
        before.bytes().filter(|byte| *byte == b'\n').count(),
        after.bytes().filter(|byte| *byte == b'\n').count(),
        "LF bytes changed (line-ending normalization)"
    );
    prop_assert_eq!(
        before.bytes().filter(|byte| *byte == b'\t').count(),
        after.bytes().filter(|byte| *byte == b'\t').count(),
        "tab bytes were stripped or inserted"
    );

    let spaces_before = before.bytes().filter(|byte| *byte == b' ').count() as i32;
    let spaces_after = after.bytes().filter(|byte| *byte == b' ').count() as i32;
    let expected_space_delta = match (
        before.as_bytes()[bracket_start + 1] == b' ',
        after.as_bytes()[bracket_start + 1] == b' ',
    ) {
        (true, false) => -1,
        (false, true) => 1,
        _ => 0,
    };
    prop_assert_eq!(
        spaces_after - spaces_before,
        expected_space_delta,
        "space bytes changed outside the checkbox interior"
    );

    prop_assert_eq!(
        parse(after).to_source(),
        after,
        "toggled buffer did not round-trip through the CST"
    );
    Ok(())
}

fn assert_required_trivia(
    doc: &str,
    hits: &[(SyntaxKind, usize, String)],
) -> Result<(), TestCaseError> {
    prop_assert!(
        doc.starts_with(' ') || doc.starts_with('\t'),
        "document is missing leading whitespace"
    );
    prop_assert!(
        doc.contains(' ') && doc.contains('\t'),
        "indent is not mixed"
    );
    prop_assert!(
        doc.as_bytes().windows(2).any(|pair| pair == b"\r\n"),
        "document is missing CRLF"
    );
    prop_assert!(
        doc.as_bytes().iter().enumerate().any(|(index, byte)| {
            *byte == b'\n' && (index == 0 || doc.as_bytes()[index - 1] != b'\r')
        }),
        "document is missing a lone LF"
    );

    let (first_start, first_marker) = (hits[0].1, hits[0].2.as_str());
    let line_start = doc[..first_start]
        .rfind(['\n', '\r'])
        .map(|index| index + 1)
        .unwrap_or(0);
    prop_assert!(
        doc[line_start..first_start].matches('>').count() >= 2,
        "first task is not inside a nested blockquote: {:?}",
        &doc[line_start..first_start + first_marker.len()]
    );
    prop_assert!(
        doc.char_indices()
            .any(|(index, ch)| index < first_start && ch.len_utf8() > 1),
        "missing UTF-8 before the task marker"
    );
    prop_assert!(
        doc.char_indices()
            .any(|(index, ch)| index >= first_start + 3 && ch.len_utf8() > 1),
        "missing UTF-8 after the task marker"
    );
    prop_assert!(
        doc[first_start + 3..].contains("<!--"),
        "missing trailing comment"
    );
    prop_assert!(doc[first_start + 3..].contains("-->"));
    Ok(())
}

fn cycle_task(
    original: &str,
    hits: &[(SyntaxKind, usize, String)],
    idx: usize,
) -> Result<(), TestCaseError> {
    let start = hits[idx].1;
    let mut marker = hits[idx].2.clone();
    let mut current = original.to_string();

    for target in STATE_CYCLE {
        let out = match toggle_task_state(&current, start, target) {
            Ok(out) => out,
            Err(err) => {
                return Err(TestCaseError::fail(format!(
                    "toggle {marker} -> {target:?} at {start} failed: {err}"
                )));
            }
        };
        let expected = expected_marker(&marker, target);
        assert_only_interior_byte(original, &out, start, &expected)?;
        assert_only_interior_byte(&current, &out, start, &expected)?;

        let after = task_hits(&out);
        prop_assert_eq!(after.len(), hits.len(), "task count changed");
        for (hit_idx, (before, after_hit)) in hits.iter().zip(after.iter()).enumerate() {
            prop_assert_eq!(before.1, after_hit.1, "task {} offset drifted", hit_idx);
            if hit_idx == idx {
                prop_assert_eq!(after_hit.2.as_str(), expected.as_str());
                let kind = TaskState::from_marker(&expected)
                    .expect("cycled marker")
                    .syntax_kind();
                prop_assert_eq!(after_hit.0, kind);
            } else {
                prop_assert_eq!(
                    after_hit.2.as_str(),
                    before.2.as_str(),
                    "sibling {} marker changed",
                    hit_idx
                );
                prop_assert_eq!(after_hit.0, before.0, "sibling {} kind changed", hit_idx);
            }
        }

        current = out;
        marker = expected;
    }

    prop_assert_eq!(&current[start..start + 3], "[ ]");
    if hits[idx].2 == "[ ]" {
        prop_assert_eq!(current.as_str(), original);
    }
    Ok(())
}

fn check_document(doc: &str) -> Result<(), TestCaseError> {
    prop_assert_eq!(
        parse(doc).to_source(),
        doc,
        "parser dropped trivia before any toggle"
    );
    let hits = task_hits(doc);
    prop_assert!(!hits.is_empty(), "no task checkbox in {:?}", doc);
    for (_, start, marker) in &hits {
        prop_assert_eq!(marker.len(), 3);
        prop_assert_eq!(&doc[*start..*start + 3], marker.as_str());
        prop_assert!(TaskState::from_marker(marker).is_some());
    }
    assert_required_trivia(doc, &hits)?;
    for idx in 0..hits.len() {
        cycle_task(doc, &hits, idx)?;
    }
    Ok(())
}

#[test]
fn representative_mixed_trivia_document_cycles_bit_exact() {
    let doc = [
        " \t",
        CAFE,
        " ",
        WAVE,
        "\r\n",
        "> > - [ ] ",
        JOSE,
        " <!-- comment -->  \n",
        "\t\t- [X] ",
        NAIVE,
        " ",
        ANCHOR,
        "\r\n",
        "  * [/] ",
        CHECK,
        " <!-- comment -->\n",
        "<!-- comment --> trailing\t",
        WAVE,
    ]
    .concat();

    if let Err(err) = check_document(&doc) {
        panic!("{err}");
    }
}

proptest! {
    #![proptest_config(ProptestConfig {
        cases: MIN_CASES,
        failure_persistence: None,
        ..ProptestConfig::default()
    })]

    #[test]
    fn property_five_state_cycle_preserves_trivia_bit_exact(doc in arb_document()) {
        check_document(&doc)?;
    }
}
