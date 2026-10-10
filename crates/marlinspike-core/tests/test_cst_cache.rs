//! Content-hash CST cache: hit/miss, LRU eviction, and concurrent access.

use std::sync::Arc;
use std::thread;

use marlinspike_core::CstCache;

const NOTE_A: &str = "\
# Harbor Log

- [ ] pending task
:::logbook:agenda[2026-09-16]:::\n";

const NOTE_B: &str = "\
# Harbor Log

- [x] pending task
:::logbook:agenda[2026-09-17]:::\n";

#[test]
fn same_content_hits_cache() {
    let cache = CstCache::new(8);
    let hash = CstCache::content_hash(NOTE_A);

    let first = cache.parse_or_cached(NOTE_A);
    assert_eq!(cache.len(), 1);
    assert!(cache.contains(NOTE_A));
    assert_eq!(first.text().to_string(), NOTE_A);
    assert_eq!(CstCache::content_hash(NOTE_A), hash);

    let second = cache.parse_or_cached(NOTE_A);
    assert_eq!(cache.len(), 1, "second parse must not add another entry");
    assert_eq!(CstCache::content_hash(NOTE_A), hash);
    assert_eq!(second.text().to_string(), NOTE_A);
    assert_eq!(first.text().to_string(), second.text().to_string());
}

#[test]
fn different_content_misses() {
    let cache = CstCache::new(8);

    let a = cache.parse_or_cached(NOTE_A);
    let b = cache.parse_or_cached(NOTE_B);

    assert_ne!(
        CstCache::content_hash(NOTE_A),
        CstCache::content_hash(NOTE_B)
    );
    assert_eq!(cache.len(), 2);
    assert!(cache.contains(NOTE_A));
    assert!(cache.contains(NOTE_B));
    assert_eq!(a.text().to_string(), NOTE_A);
    assert_eq!(b.text().to_string(), NOTE_B);
}

#[test]
fn concurrent_parse_or_cached_is_thread_safe() {
    let cache = Arc::new(CstCache::new(32));
    let mut handles = Vec::new();

    for i in 0..8 {
        let cache = Arc::clone(&cache);
        handles.push(thread::spawn(move || {
            let shared = NOTE_A;
            let unique = format!("# note-{i}\n\nbody {i}\n");
            for _ in 0..32 {
                let root = cache.parse_or_cached(shared);
                assert_eq!(root.text().to_string(), shared);
                let root = cache.parse_or_cached(&unique);
                assert_eq!(root.text().to_string(), unique);
            }
        }));
    }

    for handle in handles {
        handle.join().expect("worker panicked");
    }

    assert!(cache.contains(NOTE_A));
    assert!(cache.len() <= cache.capacity());
    assert!(cache.len() >= 1);
}

#[test]
fn lru_evicts_oldest_when_over_capacity() {
    let cache = CstCache::new(2);
    assert_eq!(cache.capacity(), 2);

    let a = "# a\n";
    let b = "# b\n";
    let c = "# c\n";

    cache.parse_or_cached(a);
    cache.parse_or_cached(b);
    assert_eq!(cache.len(), 2);
    assert!(cache.contains(a));
    assert!(cache.contains(b));

    // Touch `a` so `b` is the LRU victim when `c` is inserted.
    let _ = cache.parse_or_cached(a);
    cache.parse_or_cached(c);

    assert_eq!(cache.len(), 2);
    assert!(cache.contains(a), "recently used entry must survive");
    assert!(cache.contains(c));
    assert!(
        !cache.contains(b),
        "least-recently-used entry must be evicted"
    );
}
