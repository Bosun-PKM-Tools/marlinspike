//! Correctness and soft throughput checks for the SIMD wikilink / URN prefilter.

use std::time::{Duration, Instant};

use marlinspike_core::{
    find_link_candidates, find_urn_candidates, find_urn_candidates_scalar,
    find_wikilink_candidates, find_wikilink_candidates_scalar, LinkCandidate, LinkCandidateKind,
};

fn assert_wiki_eq(bytes: &[u8]) {
    assert_eq!(
        find_wikilink_candidates(bytes),
        find_wikilink_candidates_scalar(bytes),
        "wikilink memchr vs scalar mismatch on {:?}",
        String::from_utf8_lossy(bytes)
    );
}

fn assert_urn_eq(bytes: &[u8]) {
    assert_eq!(
        find_urn_candidates(bytes),
        find_urn_candidates_scalar(bytes),
        "urn memchr vs scalar mismatch on {:?}",
        String::from_utf8_lossy(bytes)
    );
}

#[test]
fn finds_all_wikilink_openers_in_fixture() {
    let src = b"See [[Harbor]] and ![[dock.png]] then [[[nested]] and bare [link].";
    let got = find_wikilink_candidates(src);
    // Indices of every `[[` (including overlapping `[[[` at nested).
    let nested = src
        .windows(3)
        .position(|w| w == b"[[[")
        .expect("nested triple bracket");
    assert!(got.contains(&src.windows(2).position(|w| w == b"[[").unwrap()));
    assert!(got.iter().any(|&i| i == nested));
    assert!(got.iter().any(|&i| i == nested + 1));
    assert_wiki_eq(src);
}

#[test]
fn finds_wikilinks_with_missing_closers_and_crlf() {
    let src = b"open [[unclosed\r\nand [[closed]]\r\n[[eof";
    let got = find_wikilink_candidates(src);
    assert_eq!(got.len(), 3);
    for &i in &got {
        assert_eq!(&src[i..i + 2], b"[[");
    }
    assert_wiki_eq(src);
}

#[test]
fn finds_urn_prefixes_case_sensitive() {
    let src = b"urn:note:a URN:note:b Urn:note:c urn: and urn:note:d";
    let got = find_urn_candidates(src);
    // Only lowercase `urn:` — including the bare `urn: ` (prefix still matches).
    assert_eq!(got.len(), 3);
    for &i in &got {
        assert_eq!(&src[i..i + 4], b"urn:");
    }
    assert!(
        !String::from_utf8_lossy(src)
            .to_ascii_lowercase()
            .contains("urn:")
            || got.iter().all(|&i| &src[i..i + 4] == b"urn:")
    );
    assert_urn_eq(src);
}

#[test]
fn urn_adjacent_and_near_wikilink() {
    let src = b"[[urn:note:inside]] urn:urn:chained\r\nurn:tail";
    let wiki = find_wikilink_candidates(src);
    let urns = find_urn_candidates(src);
    assert_eq!(wiki, vec![0]);
    // `urn:` inside wikilink, then `urn:urn:` (two), then trailing.
    assert_eq!(urns.len(), 4);
    assert_urn_eq(src);
    assert_wiki_eq(src);
}

#[test]
fn near_misses_are_ignored() {
    let src = b"[ [not] [alone] ur n:fake urnx:fake uurn:almost";
    assert!(find_wikilink_candidates(src).is_empty());
    // `uurn:almost` contains `urn:` starting at index 1 of `uurn:` → offset of `urn:` inside.
    let urns = find_urn_candidates(src);
    assert_eq!(urns, find_urn_candidates_scalar(src));
    // Exactly one true `urn:` substring lives inside `uurn:`.
    assert_eq!(urns.len(), 1);
    assert_eq!(&src[urns[0]..urns[0] + 4], b"urn:");
}

#[test]
fn combined_candidates_sorted_and_tagged() {
    let src = b"pre [[A]] mid urn:x post [[B]] urn:y";
    let combined = find_link_candidates(src);
    let offsets: Vec<usize> = combined.iter().map(|c| c.offset).collect();
    let mut sorted = offsets.clone();
    sorted.sort_unstable();
    assert_eq!(offsets, sorted);

    let wiki_n = combined
        .iter()
        .filter(|c| c.kind == LinkCandidateKind::Wikilink)
        .count();
    let urn_n = combined
        .iter()
        .filter(|c| c.kind == LinkCandidateKind::Urn)
        .count();
    assert_eq!(wiki_n, find_wikilink_candidates(src).len());
    assert_eq!(urn_n, find_urn_candidates(src).len());

    assert_eq!(
        combined,
        [
            LinkCandidate {
                kind: LinkCandidateKind::Wikilink,
                offset: find_wikilink_candidates(src)[0],
            },
            LinkCandidate {
                kind: LinkCandidateKind::Urn,
                offset: find_urn_candidates(src)[0],
            },
            LinkCandidate {
                kind: LinkCandidateKind::Wikilink,
                offset: find_wikilink_candidates(src)[1],
            },
            LinkCandidate {
                kind: LinkCandidateKind::Urn,
                offset: find_urn_candidates(src)[1],
            },
        ]
    );
}

#[test]
fn scalar_matches_accelerated_on_varied_fixtures() {
    let long_x = vec![b'x'; 64];
    let fixtures: Vec<&[u8]> = vec![
        b"",
        b"[",
        b"[[",
        b"]]",
        b"urn",
        b"urn:",
        b"[[[[",
        b"urn:urn:urn:",
        b"Hello [[World|alias]] and urn:note:harbor\r\n![[embed]]",
        b"[[\r\n]] urn:\n[[x]]",
        long_x.as_slice(),
    ];

    for f in &fixtures {
        assert_wiki_eq(f);
        assert_urn_eq(f);
    }

    let mut dense = Vec::with_capacity(8_192);
    for i in 0..8_192 {
        match i % 17 {
            0 => dense.extend_from_slice(b"[["),
            5 => dense.extend_from_slice(b"urn:"),
            _ => dense.push(b'a' + (i % 26) as u8),
        }
    }
    assert_wiki_eq(&dense);
    assert_urn_eq(&dense);
}

#[test]
fn soft_throughput_large_buffer() {
    // ~2 MiB buffer with sparse needles — soft budget, non-flaky.
    const SIZE: usize = 2 * 1024 * 1024;
    let mut buf = vec![b'.'; SIZE];
    for i in (0..SIZE).step_by(1_024) {
        if i + 2 <= SIZE {
            buf[i] = b'[';
            buf[i + 1] = b'[';
        }
        if i + 512 + 4 <= SIZE {
            buf[i + 512..i + 516].copy_from_slice(b"urn:");
        }
    }

    let budget = Duration::from_millis(500);
    let start = Instant::now();
    let wiki = find_wikilink_candidates(&buf);
    let urns = find_urn_candidates(&buf);
    let elapsed = start.elapsed();

    assert!(!wiki.is_empty());
    assert!(!urns.is_empty());
    assert_eq!(wiki, find_wikilink_candidates_scalar(&buf));
    assert_eq!(urns, find_urn_candidates_scalar(&buf));
    assert!(
        elapsed < budget,
        "scan of {SIZE} bytes took {elapsed:?}, budget {budget:?}"
    );
}
