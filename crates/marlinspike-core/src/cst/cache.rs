//! In-memory CST cache keyed by SHA-256 of note content.
//!
//! Stores Rowan green trees so identical note bytes skip re-parsing. Roots are
//! rebuilt with [`SyntaxNode::new_root`] on hit; green clones are cheap (`Arc`).
//!
//! Green nodes are stored (not red `SyntaxNode` handles) so the cache is
//! `Send` + `Sync` for concurrent callers.

use std::num::NonZeroUsize;
use std::sync::{Arc, RwLock};

use lru::LruCache;
use marlinspike_ast::{parse, SyntaxNode};
use rowan::GreenNode;
use sha2::{Digest, Sha256};

/// Default entry budget when constructed via [`CstCache::default`].
pub const DEFAULT_CST_CACHE_CAPACITY: usize = 256;

/// Thread-safe LRU of parsed CST green trees keyed by content SHA-256.
#[derive(Clone, Debug)]
pub struct CstCache {
    inner: Arc<RwLock<LruCache<[u8; 32], GreenNode>>>,
}

impl Default for CstCache {
    fn default() -> Self {
        Self::new(DEFAULT_CST_CACHE_CAPACITY)
    }
}

impl CstCache {
    /// Create a cache that retains at most `capacity` green trees.
    ///
    /// `capacity` of `0` is treated as `1` so the LRU constructor always
    /// receives a non-zero size.
    pub fn new(capacity: usize) -> Self {
        let cap = NonZeroUsize::new(capacity.max(1)).expect("capacity >= 1");
        Self {
            inner: Arc::new(RwLock::new(LruCache::new(cap))),
        }
    }

    /// SHA-256 of UTF-8 note bytes (raw digest, not hex).
    pub fn content_hash(content: &str) -> [u8; 32] {
        let mut hasher = Sha256::new();
        hasher.update(content.as_bytes());
        hasher.finalize().into()
    }

    /// Return a CST root for `content`, reusing a cached green tree on hash hit.
    ///
    /// On miss, parses via [`marlinspike_ast::parse`], inserts the green tree,
    /// and returns a fresh root. Concurrent callers may briefly double-parse
    /// the same content; the later insert wins with an equivalent tree.
    pub fn parse_or_cached(&self, content: &str) -> SyntaxNode {
        let hash = Self::content_hash(content);

        if let Some(green) = self.get_cached(&hash) {
            return SyntaxNode::new_root(green);
        }

        let node = parse(content).syntax();
        let green: GreenNode = node.green().into();

        let mut guard = self
            .inner
            .write()
            .expect("cst cache lock poisoned");
        // Another thread may have filled this key while we parsed.
        if let Some(existing) = guard.get(&hash) {
            return SyntaxNode::new_root(existing.clone());
        }
        guard.put(hash, green.clone());
        SyntaxNode::new_root(green)
    }

    /// Number of entries currently retained.
    pub fn len(&self) -> usize {
        self.inner
            .read()
            .expect("cst cache lock poisoned")
            .len()
    }

    /// Whether the cache is empty.
    pub fn is_empty(&self) -> bool {
        self.len() == 0
    }

    /// Whether `content`'s hash is present (does not update LRU order).
    pub fn contains(&self, content: &str) -> bool {
        let hash = Self::content_hash(content);
        self.inner
            .read()
            .expect("cst cache lock poisoned")
            .contains(&hash)
    }

    /// Configured maximum number of entries.
    pub fn capacity(&self) -> usize {
        self.inner
            .read()
            .expect("cst cache lock poisoned")
            .cap()
            .get()
    }

    fn get_cached(&self, hash: &[u8; 32]) -> Option<GreenNode> {
        // `LruCache::get` needs `&mut self` to promote the entry.
        let mut guard = self
            .inner
            .write()
            .expect("cst cache lock poisoned");
        guard.get(hash).cloned()
    }
}