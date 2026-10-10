//! Lossless Rowan CST format preservation: toggles must mutate only the
//! targeted checklist interior while every other byte (siblings, trailing
//! whitespace, CRLF/LF, BOM, irregular frontmatter) round-trips identically.

use marlinspike_core::{parse, toggle_task_state, SyntaxKind, TaskState};

const STATES: [TaskState; 5] = [
    TaskState::Unchecked,
    TaskState::InProgress,
    TaskState::Completed,
    TaskState::Cancelled,
    TaskState::Blocked,
];

const MARKERS: [&str; 6] = ["[ ]", "[/]", "[x]", "[X]", "[-]", "[!]"];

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

fn assert_byte_exact_toggle(before: &str, after: &str, bracket_start: usize, expected: &str) {
    assert_eq!(
        after.len(),
        before.len(),
        "toggle must not change document length"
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
        parse(after).to_source(),
        after,
        "toggled document must still round-trip through the CST"
    );
}

fn assert_siblings_untouched(before: &str, after: &str, mutated_index: usize, expected: &str) {
    let before_hits = task_hits(before);
    let after_hits = task_hits(after);
    assert_eq!(
        before_hits.len(),
        after_hits.len(),
        "task count must be stable"
    );
    for (i, ((_, a_start, a_marker), (_, b_start, b_marker))) in
        before_hits.iter().zip(after_hits.iter()).enumerate()
    {
        assert_eq!(a_start, b_start, "task {i} offset must be stable");
        if i == mutated_index {
            assert_eq!(b_marker, expected, "mutated task {i}");
        } else {
            assert_eq!(b_marker, a_marker, "sibling task {i} must be unchanged");
        }
    }
}

fn assert_line_endings_unchanged(before: &str, after: &str) {
    let before_crlf = before.matches("\r\n").count();
    let after_crlf = after.matches("\r\n").count();
    let before_lone_lf = before
        .as_bytes()
        .windows(2)
        .filter(|w| w[1] == b'\n' && w[0] != b'\r')
        .count()
        + usize::from(before.as_bytes().first() == Some(&b'\n'));
    let after_lone_lf = after
        .as_bytes()
        .windows(2)
        .filter(|w| w[1] == b'\n' && w[0] != b'\r')
        .count()
        + usize::from(after.as_bytes().first() == Some(&b'\n'));
    assert_eq!(before_crlf, after_crlf, "CRLF count must not change");
    assert_eq!(
        before_lone_lf, after_lone_lf,
        "lone LF count must not change"
    );
    assert_eq!(
        before.contains('\r') && !before.contains("\r\n"),
        after.contains('\r') && !after.contains("\r\n"),
        "lone CR presence must not change"
    );
}

/// Deterministic LCG so “fuzz” cases are reproducible without flaky RNG.
struct SeedRng(u64);

impl SeedRng {
    fn next_u32(&mut self) -> u32 {
        self.0 = self.0.wrapping_mul(6364136223846793005).wrapping_add(1);
        (self.0 >> 32) as u32
    }

    fn gen_range(&mut self, max: usize) -> usize {
        debug_assert!(max > 0);
        (self.next_u32() as usize) % max
    }

    fn pick<'a, T>(&mut self, items: &'a [T]) -> &'a T {
        &items[self.gen_range(items.len())]
    }
}

fn nested_blockquote_doc(nl: &str) -> String {
    // Build without `\` continuations that would strip leading indent bytes.
    [
        "---",
        nl,
        "$pkm:",
        nl,
        "  title: Quote Nest",
        nl,
        " $realm:",
        nl,
        "\tzone: dock",
        nl,
        "  flags:",
        nl,
        "   - alpha",
        nl,
        "\t- beta  ",
        nl,
        "---",
        nl,
        "> - [ ] outer pending  ",
        nl,
        "> \t- [/] tab-under-quote",
        nl,
        "> > - [x] nested done",
        nl,
        "> > > - [!] deep blocked",
        nl,
        "> * [-] star sibling",
        nl,
        "- [X] outside trailing\t",
        nl,
    ]
    .concat()
}

#[test]
fn nested_blockquote_round_trips_and_lexes_tasks() {
    let src = nested_blockquote_doc("\n");
    assert_eq!(parse(&src).to_source(), src);
    let hits = task_hits(&src);
    assert_eq!(hits.len(), 6, "expected six tasks, got {hits:?}");
    assert!(src.contains("  "), "trailing spaces must be present");
    assert!(src.contains('\t'), "tabs must be present");
}

#[test]
fn toggle_inside_nested_blockquote_leaves_siblings_and_trailing_ws() {
    let src = nested_blockquote_doc("\n");
    let hits = task_hits(&src);
    let (mutated_index, start, marker) = (2usize, hits[2].1, hits[2].2.as_str());
    assert_eq!(marker, "[x]");

    let out = toggle_task_state(&src, start, TaskState::InProgress).expect("toggle nested");
    assert_byte_exact_toggle(&src, &out, start, "[/]");
    assert_siblings_untouched(&src, &out, mutated_index, "[/]");
    assert!(
        out.contains("outer pending  \n"),
        "trailing spaces on sibling"
    );
    assert!(
        out.contains("outside trailing\t\n"),
        "trailing tab on sibling"
    );
    assert!(
        out.contains("\t- beta  \n"),
        "irregular FM indent + trailing ws"
    );
    assert!(out.contains(" $realm:\n"), "irregular frontmatter indent");
}

#[test]
fn irregular_frontmatter_indentation_survives_body_task_toggle() {
    let src = "\
---
$pkm:
 title: Offside
\tpriority: high
  nested:
   deep: value  
$realm:
\tzone: quay
---
- [ ] keep fm  
\t- [!] child
";
    assert_eq!(parse(src).to_source(), src);
    let hits = task_hits(src);
    assert_eq!(hits.len(), 2);
    let start = hits[0].1;
    let out = toggle_task_state(src, start, TaskState::Cancelled).expect("toggle");
    assert_byte_exact_toggle(src, &out, start, "[-]");
    assert!(out.starts_with("---\n$pkm:\n title: Offside\n\tpriority: high\n"));
    assert!(out.contains("   deep: value  \n"));
    assert!(out.contains("$realm:\n\tzone: quay\n---\n"));
    assert_eq!(&out[hits[1].1..hits[1].1 + 3], "[!]");
}

#[test]
fn utf8_bom_is_preserved_without_corruption() {
    let bom = "\u{FEFF}";
    let body = "\
---
$pkm:
  title: Bombed
---
> - [ ] quoted
- [x] root
";
    let src = format!("{bom}{body}");
    assert!(src.as_bytes().starts_with(&[0xEF, 0xBB, 0xBF]));
    assert_eq!(parse(&src).to_source(), src, "BOM must round-trip via CST");

    let hits = task_hits(&src);
    assert_eq!(hits.len(), 2, "BOM must not hide task tokens: {hits:?}");
    assert_eq!(&src[hits[0].1..hits[0].1 + 3], "[ ]");

    let out = toggle_task_state(&src, hits[0].1, TaskState::Blocked).expect("bom toggle");
    assert_byte_exact_toggle(&src, &out, hits[0].1, "[!]");
    assert!(
        out.as_bytes().starts_with(&[0xEF, 0xBB, 0xBF]),
        "UTF-8 BOM header must remain intact"
    );
    assert_eq!(&out[..3], bom);
    assert_siblings_untouched(&src, &out, 0, "[!]");
}

#[test]
fn crlf_document_toggle_does_not_rewrite_line_endings() {
    let src = nested_blockquote_doc("\r\n");
    assert!(src.contains("\r\n"));
    assert!(!src.replace("\r\n", "").contains('\n'));
    assert_eq!(parse(&src).to_source(), src);

    let hits = task_hits(&src);
    assert!(!hits.is_empty());
    for (i, (_, start, marker)) in hits.iter().enumerate() {
        for target in STATES {
            let out = toggle_task_state(&src, *start, target).expect("crlf toggle");
            let expected = expected_marker(marker, target);
            assert_byte_exact_toggle(&src, &out, *start, &expected);
            assert_line_endings_unchanged(&src, &out);
            assert_siblings_untouched(&src, &out, i, &expected);
            assert!(
                !out.replace("\r\n", "").contains('\n'),
                "toggle must not introduce lone LF into a CRLF document"
            );
        }
    }
}

#[test]
fn lf_document_toggle_does_not_introduce_crlf() {
    let src = nested_blockquote_doc("\n");
    assert!(!src.contains('\r'));
    let hits = task_hits(&src);
    let start = hits[1].1;
    let out = toggle_task_state(&src, start, TaskState::Cancelled).expect("lf toggle");
    assert_byte_exact_toggle(&src, &out, start, "[-]");
    assert_line_endings_unchanged(&src, &out);
    assert!(!out.contains('\r'), "LF document must stay LF-only");
}

#[test]
fn seeded_fuzz_blockquote_frontmatter_bom_and_endings() {
    // Fixed seed for reproducible synthetic cases.
    let mut rng = SeedRng(0xC570_F044_A700_u64);

    let endings = ["\n", "\r\n"];
    let indents = ["", " ", "  ", "\t", " \t", "\t "];
    let quote_depths = [0usize, 1, 2, 3];
    let list_marks = ["-", "*"];

    for case in 0..128 {
        let nl = *rng.pick(&endings);
        let with_bom = rng.gen_range(2) == 0;
        let fm_indent_a = *rng.pick(&indents);
        let fm_indent_b = *rng.pick(&indents);

        let mut src = String::new();
        if with_bom {
            src.push('\u{FEFF}');
        }
        src.push_str("---");
        src.push_str(nl);
        src.push_str("$pkm:");
        src.push_str(nl);
        src.push_str(fm_indent_a);
        src.push_str("title: Fuzz");
        // Trailing whitespace on a frontmatter line.
        src.push_str("  ");
        src.push_str(nl);
        src.push_str(fm_indent_b);
        src.push_str("tag: value");
        src.push_str(nl);
        src.push_str("---");
        src.push_str(nl);

        let task_count = 2 + rng.gen_range(4);
        let mut expected_tasks = Vec::new();
        for t in 0..task_count {
            let depth = *rng.pick(&quote_depths);
            for _ in 0..depth {
                src.push('>');
                src.push(' ');
            }
            let indent = *rng.pick(&indents);
            src.push_str(indent);
            let mark = *rng.pick(&list_marks);
            // Asterisk tasks require a checklist marker in this dialect.
            let marker = if mark == "*" {
                *rng.pick(&MARKERS)
            } else {
                *rng.pick(&MARKERS)
            };
            src.push_str(mark);
            src.push(' ');
            src.push_str(marker);
            src.push(' ');
            src.push_str(&format!("task-{case}-{t}"));
            // Irregular trailing whitespace / tabs.
            match rng.gen_range(4) {
                0 => src.push_str("  "),
                1 => src.push('\t'),
                2 => src.push_str(" \t "),
                _ => {}
            }
            src.push_str(nl);
            expected_tasks.push(marker.to_string());
        }

        // Untouched trailing sibling line with whitespace.
        src.push_str("plain trailing  ");
        src.push_str(nl);

        assert_eq!(
            parse(&src).to_source(),
            src,
            "case {case}: parse/to_source must be lossless"
        );

        let hits = task_hits(&src);
        assert_eq!(
            hits.len(),
            expected_tasks.len(),
            "case {case}: expected {} tasks, got {hits:?}",
            expected_tasks.len()
        );

        if hits.is_empty() {
            continue;
        }

        let mutate_i = rng.gen_range(hits.len());
        let target = *rng.pick(&STATES);
        let (_, start, marker) = &hits[mutate_i];
        let out = toggle_task_state(&src, *start, target)
            .unwrap_or_else(|e| panic!("case {case}: toggle failed: {e}"));
        let expected = expected_marker(marker, target);
        assert_byte_exact_toggle(&src, &out, *start, &expected);
        assert_siblings_untouched(&src, &out, mutate_i, &expected);
        assert_line_endings_unchanged(&src, &out);

        if with_bom {
            assert!(
                out.as_bytes().starts_with(&[0xEF, 0xBB, 0xBF]),
                "case {case}: BOM corrupted"
            );
        }
        assert!(
            out.contains("plain trailing  "),
            "case {case}: trailing sibling whitespace lost"
        );
        assert!(
            out.contains("title: Fuzz  "),
            "case {case}: frontmatter trailing spaces lost"
        );
    }
}

#[test]
fn mixed_crlf_lf_spans_keep_their_own_endings() {
    // Mixed endings are rare but must not be normalized by a toggle.
    let src = "\
---\r\n\
$pkm:\r\n\
  title: Mixed\n\
---\r\n\
> - [ ] crlf-line\r\n\
- [x] lf-line\n\
";
    assert_eq!(parse(src).to_source(), src);
    let hits = task_hits(src);
    assert_eq!(hits.len(), 2);

    let out = toggle_task_state(src, hits[0].1, TaskState::Cancelled).expect("mixed");
    assert_byte_exact_toggle(src, &out, hits[0].1, "[-]");
    assert_line_endings_unchanged(src, &out);
    assert!(out.contains("crlf-line\r\n"));
    assert!(out.contains("lf-line\n"));
    assert!(out.contains("title: Mixed\n---\r\n"));
}
