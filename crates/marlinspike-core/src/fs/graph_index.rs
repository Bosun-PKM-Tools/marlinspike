//! Parallel outbound graph-edge extraction for vault notes.
//!
//! Walks markdown notes concurrently via Rayon, collecting:
//! - `[[wikilinks]]` (and `![[embeds]]`) from the note body
//! - bare `urn:…` pointers in the body
//! - `:::realm:selector[options]:::` transclusion targets (CST)
//! - `$pkm.relations` entries from YAML frontmatter
//!
//! Storage is a compact **in-memory** adjacency list backed by a shared string
//! pool (`StringId` indices). SQLite is intentionally omitted: the Rust
//! workspace has no `rusqlite`/`sqlx` dependency, and the indexer is designed
//! for sub-50ms in-process scans rather than durable graph persistence.

use std::collections::{BTreeMap, HashMap};
use std::fs;
use std::path::{Path, PathBuf};

use marlinspike_ast::{parse, SyntaxKind, SyntaxNode};
use rayon::prelude::*;

use super::atomic::is_atomic_tmp_name;
use super::manifest::relative_key;
use super::FsError;

/// Interned string handle into [`GraphIndex::pool`].
pub type StringId = u32;

/// Kind of outbound edge from a note.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub enum EdgeKind {
    /// `[[target]]` or `![[target]]` (alias stripped).
    Wikilink,
    /// Bare `urn:…` pointer in the note body.
    Urn,
    /// Transclusion fence target (`realm:selector`).
    Transclusion,
    /// Entry under `$pkm.relations`.
    Relation,
}

/// One outbound adjacency entry (compact: ids into the string pool).
#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub struct OutboundEdge {
    pub target: StringId,
    pub kind: EdgeKind,
    /// Relation predicate (e.g. `related`, `supports`) when `kind == Relation`.
    pub predicate: Option<StringId>,
}

/// Compact in-memory vault graph.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct GraphIndex {
    /// Interned paths and edge targets.
    pub pool: Vec<String>,
    /// Source note id → sorted outbound edges.
    pub adjacency: BTreeMap<StringId, Vec<OutboundEdge>>,
}

impl GraphIndex {
    /// Resolve a pool id to its string (panics if out of range).
    pub fn resolve(&self, id: StringId) -> &str {
        &self.pool[id as usize]
    }

    /// Look up a pooled string, if present.
    pub fn lookup(&self, s: &str) -> Option<StringId> {
        self.pool
            .iter()
            .position(|p| p == s)
            .map(|i| i as StringId)
    }

    /// Total outbound edges across all sources.
    pub fn edge_count(&self) -> usize {
        self.adjacency.values().map(|v| v.len()).sum()
    }

    /// Outbound edges for a vault-relative path, if that note was indexed.
    pub fn edges_from_path(&self, path: &str) -> Option<&[OutboundEdge]> {
        let id = self.lookup(path)?;
        self.adjacency.get(&id).map(|v| v.as_slice())
    }
}

/// Zero-copy per-note extraction views (spans borrow `source`).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct NoteEdges<'a> {
    pub wikilinks: Vec<&'a str>,
    pub urns: Vec<&'a str>,
    pub transclusions: Vec<TransclusionTarget<'a>>,
    pub relations: Vec<RelationTarget<'a>>,
}

/// Transclusion target borrowed from source (realm/selector/options spans).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct TransclusionTarget<'a> {
    pub realm: &'a str,
    pub selector: &'a str,
    pub options: &'a str,
}

impl<'a> TransclusionTarget<'a> {
    /// Compact pointer form used as the adjacency target: `realm:selector`.
    pub fn pointer(&self) -> String {
        format!("{}:{}", self.realm, self.selector)
    }
}

/// One `$pkm.relations` outbound reference.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RelationTarget<'a> {
    pub predicate: Option<&'a str>,
    pub target: &'a str,
}

/// Extract outbound edges from a single note body (zero-copy spans).
pub fn extract_note_edges(source: &str) -> NoteEdges<'_> {
    let body = body_slice(source);
    let wikilinks = extract_wikilinks(body);
    let urns = extract_urns(body);
    let transclusions = extract_transclusion_targets(source);
    let relations = extract_pkm_relations(source);
    NoteEdges {
        wikilinks,
        urns,
        transclusions,
        relations,
    }
}

/// Scan `vault_root` for `.md` notes and build a parallel in-memory graph index.
///
/// Directory collection is serial (same pattern as [`super::manifest::scan_vault_changes`]);
/// per-file read + edge extraction runs in a Rayon pool. Aggregation into the
/// string pool and adjacency map is deterministic (`BTreeMap` / sorted edges).
pub fn build_graph_index(vault_root: &Path) -> Result<GraphIndex, FsError> {
    let mut on_disk: BTreeMap<String, PathBuf> = BTreeMap::new();
    collect_markdown_files(vault_root, vault_root, &mut on_disk)?;

    let mut outcomes: Vec<(String, Vec<OwnedEdge>)> = on_disk
        .par_iter()
        .map(|(key, path)| {
            let source = fs::read_to_string(path)?;
            let owned = owned_edges_from_source(&source);
            Ok::<_, FsError>((key.clone(), owned))
        })
        .collect::<Result<Vec<_>, FsError>>()?;

    outcomes.sort_by(|a, b| a.0.cmp(&b.0));

    let mut index = GraphIndex::default();
    let mut intern = Interner::new();

    for (path, edges) in outcomes {
        let source_id = intern.intern(&mut index.pool, &path);
        let mut outbound = Vec::with_capacity(edges.len());
        for edge in edges {
            let target = intern.intern(&mut index.pool, &edge.target);
            let predicate = edge
                .predicate
                .as_deref()
                .map(|p| intern.intern(&mut index.pool, p));
            outbound.push(OutboundEdge {
                target,
                kind: edge.kind,
                predicate,
            });
        }
        outbound.sort();
        outbound.dedup();
        index.adjacency.insert(source_id, outbound);
    }

    Ok(index)
}

#[derive(Debug, Clone)]
struct OwnedEdge {
    kind: EdgeKind,
    target: String,
    predicate: Option<String>,
}

fn owned_edges_from_source(source: &str) -> Vec<OwnedEdge> {
    let extracted = extract_note_edges(source);
    let mut out = Vec::new();

    for target in extracted.wikilinks {
        out.push(OwnedEdge {
            kind: EdgeKind::Wikilink,
            target: target.to_string(),
            predicate: None,
        });
    }
    for target in extracted.urns {
        out.push(OwnedEdge {
            kind: EdgeKind::Urn,
            target: target.to_string(),
            predicate: None,
        });
    }
    for t in extracted.transclusions {
        out.push(OwnedEdge {
            kind: EdgeKind::Transclusion,
            target: t.pointer(),
            predicate: None,
        });
    }
    for r in extracted.relations {
        out.push(OwnedEdge {
            kind: EdgeKind::Relation,
            target: normalize_relation_target(r.target).to_string(),
            predicate: r.predicate.map(str::to_string),
        });
    }
    out
}

struct Interner {
    map: HashMap<String, StringId>,
}

impl Interner {
    fn new() -> Self {
        Self {
            map: HashMap::new(),
        }
    }

    fn intern(&mut self, pool: &mut Vec<String>, s: &str) -> StringId {
        if let Some(&id) = self.map.get(s) {
            return id;
        }
        let id = pool.len() as StringId;
        pool.push(s.to_string());
        self.map.insert(s.to_string(), id);
        id
    }
}

fn collect_markdown_files(
    root: &Path,
    dir: &Path,
    out: &mut BTreeMap<String, PathBuf>,
) -> Result<(), FsError> {
    for entry in fs::read_dir(dir)? {
        let entry = entry?;
        let path = entry.path();
        let name = entry.file_name();
        let name_str = name.to_string_lossy();
        if name_str == ".bosun" || name_str == ".git" {
            continue;
        }
        let file_type = entry.file_type()?;
        if file_type.is_symlink() {
            continue;
        }
        if file_type.is_dir() {
            collect_markdown_files(root, &path, out)?;
        } else if file_type.is_file() {
            if is_atomic_tmp_name(&name_str) {
                continue;
            }
            if !name_str.ends_with(".md") {
                continue;
            }
            let rel = path.strip_prefix(root).unwrap_or(&path);
            out.insert(relative_key(rel), path);
        }
    }
    Ok(())
}

/// Body after closing frontmatter fence, or the full source when absent.
fn body_slice(source: &str) -> &str {
    match split_frontmatter(source) {
        Some((_, body)) => body,
        None => source,
    }
}

fn split_frontmatter(source: &str) -> Option<(&str, &str)> {
    // Mirror vault::crypto::split_frontmatter_and_body_str (without error on unclosed).
    if !source.starts_with("---") {
        return None;
    }
    let after_open = if source.starts_with("---\r\n") {
        5
    } else if source.starts_with("---\n") {
        4
    } else {
        return None;
    };
    let rest = &source[after_open..];
    let mut search_from = 0usize;
    while let Some(rel) = rest[search_from..].find("---") {
        let abs = search_from + rel;
        let at_line_start = abs == 0 || rest.as_bytes()[abs - 1] == b'\n';
        if !at_line_start {
            search_from = abs + 3;
            continue;
        }
        let after_close = abs + 3;
        let fence_end = if rest[after_close..].starts_with("\r\n") {
            after_close + 2
        } else if rest[after_close..].starts_with('\n') {
            after_close + 1
        } else if after_close == rest.len() {
            after_close
        } else {
            search_from = abs + 3;
            continue;
        };
        let frontmatter_end = after_open + fence_end;
        return Some((&source[..frontmatter_end], &source[frontmatter_end..]));
    }
    None
}

/// Scan body for `[[target]]` / `![[target]]`, returning borrowed target spans
/// (alias after `|` stripped; surrounding whitespace trimmed via subslice).
fn extract_wikilinks(body: &str) -> Vec<&str> {
    let bytes = body.as_bytes();
    let mut out = Vec::new();
    let mut i = 0;
    while i + 3 < bytes.len() {
        if bytes[i] == b'[' && bytes[i + 1] == b'[' {
            let start = i + 2;
            if let Some(end) = find_wikilink_close(bytes, start) {
                let inner = &body[start..end];
                let target = wikilink_target(inner);
                if !target.is_empty() {
                    out.push(target);
                }
                i = end + 2;
                continue;
            }
        }
        i += 1;
    }
    out
}

fn find_wikilink_close(bytes: &[u8], start: usize) -> Option<usize> {
    let mut j = start;
    while j + 1 < bytes.len() {
        if bytes[j] == b']' && bytes[j + 1] == b']' {
            return Some(j);
        }
        if bytes[j] == b'\n' || bytes[j] == b'\r' {
            return None;
        }
        j += 1;
    }
    None
}

fn wikilink_target(inner: &str) -> &str {
    let before_alias = inner.split_once('|').map(|(t, _)| t).unwrap_or(inner);
    trim_str(before_alias)
}

fn trim_str(s: &str) -> &str {
    s.trim_matches(|c: char| c == ' ' || c == '\t')
}

/// Bare `urn:` pointers in the body (not already captured as wikilink targets).
fn extract_urns(body: &str) -> Vec<&str> {
    let bytes = body.as_bytes();
    let mut out = Vec::new();
    let mut i = 0;
    while i + 4 < bytes.len() {
        if &bytes[i..i + 4] == b"urn:" {
            let prev = i.checked_sub(1).and_then(|p| bytes.get(p)).copied();
            if prev == Some(b'[') {
                i += 4;
                continue;
            }
            let start = i;
            let mut end = i + 4;
            while end < bytes.len() && is_urn_continue(bytes[end]) {
                end += 1;
            }
            if end > start + 4 {
                out.push(&body[start..end]);
            }
            i = end;
            continue;
        }
        i += 1;
    }
    out
}

fn is_urn_continue(b: u8) -> bool {
    b.is_ascii_alphanumeric() || matches!(b, b':' | b'_' | b'-' | b'.' | b'/')
}

fn extract_transclusion_targets(source: &str) -> Vec<TransclusionTarget<'_>> {
    let parsed = parse(source);
    parsed
        .syntax()
        .descendants()
        .filter(|node| node.kind() == SyntaxKind::TransclusionBlock)
        .filter_map(|node| transclusion_target_from_node(source, &node))
        .collect()
}

fn transclusion_target_from_node<'a>(
    source: &'a str,
    node: &SyntaxNode,
) -> Option<TransclusionTarget<'a>> {
    let realm = child_span(source, node, SyntaxKind::TransclusionRealm)?;
    let selector = child_span(source, node, SyntaxKind::TransclusionSelector)?;
    let options = child_span(source, node, SyntaxKind::TransclusionOptions).unwrap_or("");
    Some(TransclusionTarget {
        realm: trim_str(realm),
        selector: trim_str(selector),
        options: trim_str(options),
    })
}

fn child_span<'a>(source: &'a str, node: &SyntaxNode, kind: SyntaxKind) -> Option<&'a str> {
    let child = node.descendants().find(|c| c.kind() == kind)?;
    let range = child.text_range();
    let start = u32::from(range.start()) as usize;
    let end = u32::from(range.end()) as usize;
    source.get(start..end)
}

/// Parse `$pkm.relations` from frontmatter with a lightweight indent-aware walk.
///
/// Supported shapes:
/// ```yaml
/// $pkm:
///   relations:
///     - "[[Harbor Log]]"
///     - urn:note:harbor
///     - related: Agenda
///     related:
///       - "[[Other]]"
/// ```
fn extract_pkm_relations(source: &str) -> Vec<RelationTarget<'_>> {
    let Some((fm, _)) = split_frontmatter(source) else {
        return Vec::new();
    };

    // Locate the `$pkm:` block, then its `relations:` subsection by indent.
    let lines: Vec<&str> = fm.lines().collect();
    let mut out = Vec::new();

    let mut i = 0usize;
    while i < lines.len() {
        let content = lines[i].trim_start_matches([' ', '\t']);
        if content == "$pkm:" || content.starts_with("$pkm:") {
            let pkm_indent = leading_indent(lines[i]);
            i += 1;
            while i < lines.len() {
                let indent = leading_indent(lines[i]);
                let c = lines[i].trim_start_matches([' ', '\t']);
                if c.starts_with("---") {
                    return out;
                }
                if !c.is_empty() && indent <= pkm_indent && c.starts_with('$') {
                    break;
                }
                if (c == "relations:" || c.starts_with("relations:")) && indent > pkm_indent {
                    let rel_indent = indent;
                    i += 1;
                    let mut pred: Option<&str> = None;
                    let mut pred_indent = 0usize;
                    while i < lines.len() {
                        let ind = leading_indent(lines[i]);
                        let row = lines[i].trim_start_matches([' ', '\t']);
                        if row.is_empty() || row.starts_with('#') {
                            i += 1;
                            continue;
                        }
                        if ind <= rel_indent {
                            break;
                        }
                        if let Some(rest) = row.strip_prefix("- ") {
                            let rest = rest.trim();
                            if let Some((key, value)) = split_yaml_key_value(rest) {
                                let target = strip_quotes(trim_str(value));
                                if !target.is_empty() {
                                    out.push(RelationTarget {
                                        predicate: Some(key),
                                        target: normalize_relation_target(target),
                                    });
                                }
                            } else {
                                let target = strip_quotes(trim_str(rest));
                                if !target.is_empty() {
                                    out.push(RelationTarget {
                                        predicate: pred,
                                        target: normalize_relation_target(target),
                                    });
                                }
                            }
                            i += 1;
                            continue;
                        }
                        if let Some((key, value)) = split_yaml_key_value(row) {
                            if value.trim().is_empty() {
                                pred = Some(key);
                                pred_indent = ind;
                            } else {
                                let target = strip_quotes(trim_str(value));
                                if !target.is_empty() {
                                    out.push(RelationTarget {
                                        predicate: Some(key),
                                        target: normalize_relation_target(target),
                                    });
                                }
                                pred = None;
                            }
                            i += 1;
                            continue;
                        }
                        if pred.is_some() && ind <= pred_indent {
                            pred = None;
                        }
                        i += 1;
                    }
                    return out;
                }
                i += 1;
            }
            return out;
        }
        i += 1;
    }
    out
}

fn leading_indent(line: &str) -> usize {
    line.chars().take_while(|c| *c == ' ' || *c == '\t').count()
}

fn split_yaml_key_value(s: &str) -> Option<(&str, &str)> {
    let (key, value) = s.split_once(':')?;
    let key = key.trim();
    if key.is_empty() || key.contains(' ') {
        return None;
    }
    // Avoid treating `urn:note:…` as a key/value pair.
    if key == "urn" {
        return None;
    }
    Some((key, value))
}

fn strip_quotes(s: &str) -> &str {
    if s.len() >= 2 {
        let bytes = s.as_bytes();
        if (bytes[0] == b'"' && bytes[s.len() - 1] == b'"')
            || (bytes[0] == b'\'' && bytes[s.len() - 1] == b'\'')
        {
            return &s[1..s.len() - 1];
        }
    }
    s
}

fn normalize_relation_target(target: &str) -> &str {
    let t = trim_str(target);
    if let Some(inner) = t.strip_prefix("[[").and_then(|s| s.strip_suffix("]]")) {
        return wikilink_target(inner);
    }
    t
}

#[cfg(test)]
mod unit_tests {
    use super::*;

    #[test]
    fn extracts_wikilink_alias_and_embed() {
        let src = "See [[Harbor Log|alias]] and ![[dock.png]]\n";
        let edges = extract_note_edges(src);
        assert_eq!(edges.wikilinks, vec!["Harbor Log", "dock.png"]);
    }

    #[test]
    fn extracts_transclusion_and_relations() {
        let src = "---\n$pkm:\n  title: Daily\n  relations:\n    - related: \"[[Harbor Log]]\"\n    - supports: urn:note:agenda\n    related:\n      - Other Note\n---\nBody [[Inline]] urn:note:body\n:::logbook:agenda[2026-09-16]:::\n";
        let edges = extract_note_edges(src);
        assert_eq!(edges.wikilinks, vec!["Inline"]);
        assert_eq!(edges.urns, vec!["urn:note:body"]);
        assert_eq!(edges.transclusions.len(), 1);
        assert_eq!(edges.transclusions[0].realm, "logbook");
        assert_eq!(edges.transclusions[0].selector, "agenda");
        assert_eq!(edges.transclusions[0].options, "2026-09-16");
        let rel_targets: Vec<_> = edges
            .relations
            .iter()
            .map(|r| (r.predicate, r.target))
            .collect();
        assert!(rel_targets.contains(&(Some("related"), "Harbor Log")));
        assert!(rel_targets.contains(&(Some("supports"), "urn:note:agenda")));
        assert!(rel_targets.contains(&(Some("related"), "Other Note")));
    }
}