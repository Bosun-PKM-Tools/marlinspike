//! Parallel graph edge indexer: correctness, determinism, soft perf bound.

use std::collections::BTreeSet;
use std::fs;
use std::path::PathBuf;
use std::sync::Arc;
use std::thread;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use marlinspike_core::{build_graph_index, extract_note_edges, write_atomic, EdgeKind, GraphIndex};

const NOTE_COUNT: usize = 500;
/// Soft bound for a 500-note indexed vault (generous to avoid flaky CI).
const INDEX_BUDGET: Duration = Duration::from_millis(2_000);

struct TestVault {
    root: PathBuf,
}

impl TestVault {
    fn new(label: &str) -> Self {
        let nanos = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .expect("clock")
            .as_nanos();
        let root = std::env::temp_dir().join(format!(
            "marlinspike-graph-index-{}-{}-{}",
            label,
            std::process::id(),
            nanos
        ));
        fs::create_dir_all(&root).expect("create vault temp dir");
        Self { root }
    }

    fn path(&self, rel: &str) -> PathBuf {
        let mut p = self.root.clone();
        for part in rel.split('/') {
            p.push(part);
        }
        p
    }
}

impl Drop for TestVault {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.root);
    }
}

fn seed_synthetic_hub(vault: &TestVault) {
    let daily = "---\n$pkm:\n  title: Daily\n  relations:\n    - related: \"[[Harbor Log]]\"\n    - supports: urn:note:agenda\n    related:\n      - Other Note\n---\nSee [[Inline Target|alias]] and urn:note:body-pointer\n:::logbook:agenda[2026-09-16]:::\n";
    write_atomic(&vault.path("notes/daily.md"), daily.as_bytes()).expect("daily");
    write_atomic(
        &vault.path("notes/harbor.md"),
        b"---\n$pkm:\n  title: Harbor Log\n---\nHarbor body\n",
    )
    .expect("harbor");
    // Noise the indexer must skip.
    write_atomic(&vault.path(".bosun/state.json"), b"{}").expect("bosun");
    write_atomic(&vault.path("notes/readme.txt"), b"not markdown").expect("txt");
}

fn edge_targets(index: &GraphIndex, path: &str, kind: EdgeKind) -> BTreeSet<String> {
    let Some(edges) = index.edges_from_path(path) else {
        return BTreeSet::new();
    };
    edges
        .iter()
        .filter(|e| e.kind == kind)
        .map(|e| index.resolve(e.target).to_string())
        .collect()
}

fn relation_pairs(index: &GraphIndex, path: &str) -> BTreeSet<(Option<String>, String)> {
    let Some(edges) = index.edges_from_path(path) else {
        return BTreeSet::new();
    };
    edges
        .iter()
        .filter(|e| e.kind == EdgeKind::Relation)
        .map(|e| {
            (
                e.predicate.map(|id| index.resolve(id).to_string()),
                index.resolve(e.target).to_string(),
            )
        })
        .collect()
}

#[test]
fn extract_note_edges_zero_copy_spans() {
    let src = "Body [[Harbor Log]] urn:note:x\n:::lore:excerpt[ch-3]:::\n";
    let edges = extract_note_edges(src);
    assert_eq!(edges.wikilinks, vec!["Harbor Log"]);
    assert_eq!(edges.urns, vec!["urn:note:x"]);
    assert_eq!(edges.transclusions[0].realm, "lore");
    assert_eq!(edges.transclusions[0].selector, "excerpt");
    // Spans must borrow from `src` (same address range).
    let wiki = edges.wikilinks[0];
    let src_start = src.as_ptr() as usize;
    let src_end = src_start + src.len();
    let w = wiki.as_ptr() as usize;
    assert!(w >= src_start && w + wiki.len() <= src_end);
}

#[test]
fn indexes_wikilinks_transclusions_and_relations() {
    let vault = TestVault::new("correctness");
    seed_synthetic_hub(&vault);

    let index = build_graph_index(&vault.root).expect("index");
    assert!(index.lookup("notes/daily.md").is_some());
    assert!(index.lookup("notes/harbor.md").is_some());
    assert!(index.lookup(".bosun/state.json").is_none());
    assert!(index.lookup("notes/readme.txt").is_none());

    let wikis = edge_targets(&index, "notes/daily.md", EdgeKind::Wikilink);
    assert!(wikis.contains("Inline Target"));

    let urns = edge_targets(&index, "notes/daily.md", EdgeKind::Urn);
    assert!(urns.contains("urn:note:body-pointer"));

    let trans = edge_targets(&index, "notes/daily.md", EdgeKind::Transclusion);
    assert!(trans.contains("logbook:agenda"));

    let rels = relation_pairs(&index, "notes/daily.md");
    assert!(rels.contains(&(Some("related".into()), "Harbor Log".into())));
    assert!(rels.contains(&(Some("supports".into()), "urn:note:agenda".into())));
    assert!(rels.contains(&(Some("related".into()), "Other Note".into())));
}

#[test]
fn parallel_index_is_deterministic_across_runs_and_threads() {
    let vault = TestVault::new("determinism");
    seed_synthetic_hub(&vault);
    for i in 0..40 {
        let body = format!(
            "---\n$pkm:\n  title: N{i}\n  relations:\n    - related: Target-{i}\n---\n[[Shared]] urn:note:n{i}\n:::lore:excerpt[ch-{i}]:::\n"
        );
        write_atomic(
            &vault.path(&format!("notes/batch/n-{i:03}.md")),
            body.as_bytes(),
        )
        .expect("seed");
    }

    let root = Arc::new(vault.root.clone());
    let mut handles = Vec::new();
    for _ in 0..4 {
        let root = Arc::clone(&root);
        handles.push(thread::spawn(move || {
            build_graph_index(root.as_path()).expect("concurrent index")
        }));
    }
    let mut results = Vec::new();
    for h in handles {
        results.push(h.join().expect("join"));
    }
    let serial_a = build_graph_index(&vault.root).expect("serial a");
    let serial_b = build_graph_index(&vault.root).expect("serial b");
    assert_eq!(serial_a, serial_b);
    for r in &results {
        assert_eq!(r, &serial_a);
    }
}

fn note_rel(i: usize) -> String {
    format!("notes/batch-{}/note-{:04}.md", i / 100, i)
}

#[test]
fn parallel_index_of_hundreds_of_notes_is_fast() {
    let vault = TestVault::new("budget");
    for i in 0..NOTE_COUNT {
        let body = format!(
            "---\n$pkm:\n  title: Note {i}\n  relations:\n    - related: \"[[Hub]]\"\n---\nLink [[Note-{}]] and urn:note:n{i}\n:::logbook:agenda[d{i}]:::\n",
            (i + 1) % NOTE_COUNT
        );
        write_atomic(&vault.path(&note_rel(i)), body.as_bytes()).expect("seed");
    }

    let started = Instant::now();
    let index = build_graph_index(&vault.root).expect("timed index");
    let elapsed = started.elapsed();

    assert_eq!(index.adjacency.len(), NOTE_COUNT);
    assert!(index.edge_count() >= NOTE_COUNT * 3);
    assert!(
        elapsed < INDEX_BUDGET,
        "{NOTE_COUNT}-note graph index took {:?}, budget {:?}",
        elapsed,
        INDEX_BUDGET
    );
}
