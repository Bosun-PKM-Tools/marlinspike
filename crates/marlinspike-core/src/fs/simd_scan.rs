//! High-throughput prefilter for wikilink (`[[`) and URN (`urn:`) byte offsets.
//!
//! Scans note buffers for candidate openers before a full Rowan CST parse.
//! Uses [`memchr`] (runtime-detected SIMD: AVX2 / SSE / NEON / scalar) with a
//! pure scalar reference path exported for correctness tests.

use memchr::{memchr, memmem};

/// Kind of link-like opener located by the prefilter.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum LinkCandidateKind {
    /// Byte index of a `[[` opener (wikilink / embed).
    Wikilink,
    /// Byte index of a case-sensitive `urn:` prefix.
    Urn,
}

/// Tagged candidate offset into a note byte buffer.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub struct LinkCandidate {
    pub kind: LinkCandidateKind,
    pub offset: usize,
}

const WIKILINK_OPEN: &[u8] = b"[[";
const URN_PREFIX: &[u8] = b"urn:";

/// Fast path: locate every `[[` start index (overlapping-aware).
pub fn find_wikilink_candidates(bytes: &[u8]) -> Vec<usize> {
    find_wikilink_candidates_memchr(bytes)
}

/// Fast path: locate every case-sensitive `urn:` start index.
pub fn find_urn_candidates(bytes: &[u8]) -> Vec<usize> {
    find_urn_candidates_memchr(bytes)
}

/// Combined scan returning tagged offsets sorted by ascending byte index.
///
/// When both a wikilink and URN share the same offset (impossible for these
/// patterns), wikilink is emitted first; otherwise order is by offset.
pub fn find_link_candidates(bytes: &[u8]) -> Vec<LinkCandidate> {
    let wiki = find_wikilink_candidates(bytes);
    let urns = find_urn_candidates(bytes);
    let mut out = Vec::with_capacity(wiki.len() + urns.len());
    let mut wi = 0;
    let mut ui = 0;
    while wi < wiki.len() || ui < urns.len() {
        match (wiki.get(wi), urns.get(ui)) {
            (Some(&w), Some(&u)) if w <= u => {
                out.push(LinkCandidate {
                    kind: LinkCandidateKind::Wikilink,
                    offset: w,
                });
                wi += 1;
            }
            (Some(&w), None) => {
                out.push(LinkCandidate {
                    kind: LinkCandidateKind::Wikilink,
                    offset: w,
                });
                wi += 1;
            }
            (Some(_), Some(&u)) | (None, Some(&u)) => {
                out.push(LinkCandidate {
                    kind: LinkCandidateKind::Urn,
                    offset: u,
                });
                ui += 1;
            }
            (None, None) => break,
        }
    }
    out
}

/// Pure scalar `[[` scan — reference implementation for tests / fallback.
pub fn find_wikilink_candidates_scalar(bytes: &[u8]) -> Vec<usize> {
    let mut out = Vec::new();
    if bytes.len() < 2 {
        return out;
    }
    let last = bytes.len() - 1;
    let mut i = 0;
    while i < last {
        if bytes[i] == b'[' && bytes[i + 1] == b'[' {
            out.push(i);
        }
        i += 1;
    }
    out
}

/// Pure scalar `urn:` scan — reference implementation for tests / fallback.
pub fn find_urn_candidates_scalar(bytes: &[u8]) -> Vec<usize> {
    let mut out = Vec::new();
    if bytes.len() < URN_PREFIX.len() {
        return out;
    }
    let last = bytes.len() - URN_PREFIX.len();
    let mut i = 0;
    while i <= last {
        if &bytes[i..i + URN_PREFIX.len()] == URN_PREFIX {
            out.push(i);
            // Non-overlapping advance for a fixed 4-byte needle; still finds
            // adjacent `urn:urn:` at the next start.
            i += URN_PREFIX.len();
        } else {
            i += 1;
        }
    }
    out
}

fn find_wikilink_candidates_memchr(bytes: &[u8]) -> Vec<usize> {
    let mut out = Vec::new();
    if bytes.len() < WIKILINK_OPEN.len() {
        return out;
    }
    // Overlapping-aware: after a hit at `abs`, resume at `abs + 1` so `[[[`
    // yields candidates at both 0 and 1.
    let mut from = 0;
    while let Some(rel) = memchr(b'[', &bytes[from..]) {
        let abs = from + rel;
        if abs + 1 < bytes.len() && bytes[abs + 1] == b'[' {
            out.push(abs);
        }
        from = abs + 1;
        if from >= bytes.len() {
            break;
        }
    }
    out
}

fn find_urn_candidates_memchr(bytes: &[u8]) -> Vec<usize> {
    let mut out = Vec::new();
    if bytes.len() < URN_PREFIX.len() {
        return out;
    }
    let finder = memmem::Finder::new(URN_PREFIX);
    let mut from = 0;
    while let Some(rel) = finder.find(&bytes[from..]) {
        let abs = from + rel;
        out.push(abs);
        from = abs + URN_PREFIX.len();
        if from >= bytes.len() {
            break;
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn empty_and_short_buffers() {
        assert!(find_wikilink_candidates(b"").is_empty());
        assert!(find_wikilink_candidates(b"[").is_empty());
        assert!(find_urn_candidates(b"").is_empty());
        assert!(find_urn_candidates(b"urn").is_empty());
    }

    #[test]
    fn wikilink_overlapping_brackets() {
        assert_eq!(find_wikilink_candidates(b"[[[["), vec![0, 1, 2]);
        assert_eq!(
            find_wikilink_candidates_scalar(b"[[[["),
            find_wikilink_candidates(b"[[[[")
        );
    }
}
