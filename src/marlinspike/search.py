import sqlite3
import math
import re
import struct
import json
import os
from pathlib import Path
from typing import List, Dict, Any, Optional

# Pluggable Local/Remote Embedding Generator
_embeddings_model = None

def get_embedding_generator():
    """Lazy-load and return the embedding generator if available."""
    global _embeddings_model
    if _embeddings_model is not None:
        return _embeddings_model

    # Option 1: Try local SentenceTransformers (all-MiniLM-L6-v2)
    try:
        from sentence_transformers import SentenceTransformer
        # Disable tokenizers parallelism warning
        os.environ["TOKENIZERS_PARALLELISM"] = "false"
        _embeddings_model = SentenceTransformer("all-MiniLM-L6-v2")
        return _embeddings_model
    except ImportError:
        pass

    # Option 2: Fall back to OpenAI if key is present
    api_key = os.environ.get("OPENAI_API_KEY")
    if api_key:
        try:
            import httpx
            class OpenAIEmbedder:
                def __init__(self, key: str):
                    self.key = key
                def encode(self, text: str) -> List[float]:
                    resp = httpx.post(
                        "https://api.openai.com/v1/embeddings",
                        headers={"Authorization": f"Bearer {self.key}"},
                        json={"input": text, "model": "text-embedding-3-small"}
                    )
                    resp.raise_for_status()
                    return resp.json()["data"][0]["embedding"]
            
            _embeddings_model = OpenAIEmbedder(api_key)
            return _embeddings_model
        except Exception:
            pass

    return None

def generate_embedding(text: str) -> Optional[List[float]]:
    """Generate a 384-dimensional float vector embedding for a given text."""
    if not text.strip():
        return [0.0] * 384
        
    embedder = get_embedding_generator()
    if embedder is None:
        return None

    try:
        if hasattr(embedder, "encode"):
            vector = embedder.encode(text)
            if hasattr(vector, "tolist"):
                vector = vector.tolist()
            if len(vector) > 384:
                return vector[:384]
            elif len(vector) < 384:
                return vector + [0.0] * (384 - len(vector))
            return vector
    except Exception:
        pass
    return None

def tokenize(text: str) -> List[str]:
    """Tokenize and lowercase text, stripping punctuation."""
    return re.findall(r"\w+", text.lower())

class LocalSearchEngine:
    """
    Zero-config local hybrid search engine using SQLite FTS5 
    and sqlite-vec vector search with TF-IDF fallback.
    """
    def __init__(self, db_path: str):
        self.db_path = Path(db_path)
        self.table_name = "notes"
        self.vec_enabled = False
        
        self._init_table_name()
        self._init_fts_and_vec()

    def _init_table_name(self):
        """Determine whether we are querying the ideas or notes table."""
        if not self.db_path.exists():
            return
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='ideas'")
                if cursor.fetchone():
                    self.table_name = "ideas"
        except Exception:
            pass

    def _init_fts_and_vec(self):
        """Create FTS and sqlite-vec tables if extensions load successfully."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        with sqlite3.connect(self.db_path) as conn:
            # 1. Ensure basic table exists
            if self.table_name == "notes":
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS notes (
                        id TEXT PRIMARY KEY,
                        title TEXT NOT NULL,
                        blurb TEXT,
                        body TEXT,
                        tags TEXT,
                        lane TEXT,
                        workflow_state TEXT,
                        personal_excitement INTEGER,
                        potential_profit INTEGER,
                        readiness INTEGER,
                        risk_level INTEGER
                    )
                """)
            
            # 2. Create FTS5 virtual table
            try:
                conn.execute(f"""
                    CREATE VIRTUAL TABLE IF NOT EXISTS {self.table_name}_fts USING fts5(
                        id UNINDEXED,
                        title,
                        body,
                        tags
                    )
                """)
            except sqlite3.OperationalError:
                pass

            # 3. Load sqlite-vec extension and create vector virtual table
            try:
                import sqlite_vec
                conn.enable_load_extension(True)
                sqlite_vec.load(conn)
                self.vec_enabled = True
                
                # Create vector index table for 384-dimensional embeddings (float[384])
                conn.execute(f"""
                    CREATE VIRTUAL TABLE IF NOT EXISTS {self.table_name}_vec USING vec0(
                        id TEXT PRIMARY KEY,
                        embedding float[384]
                    )
                """)
            except Exception:
                # Fallback to pure keyword search if extension loading fails
                self.vec_enabled = False

            conn.commit()

    def rebuild_index(self):
        """Rebuild/sync FTS5 and vector indices from the main table."""
        with sqlite3.connect(self.db_path) as conn:
            # Rebuild FTS
            try:
                conn.execute(f"DELETE FROM {self.table_name}_fts")
                conn.execute(f"""
                    INSERT INTO {self.table_name}_fts (id, title, body, tags)
                    SELECT id, title, body, tags FROM {self.table_name}
                """)
            except sqlite3.OperationalError:
                pass

            # Rebuild Vectors (if enabled and embedding generator is available)
            if self.vec_enabled:
                try:
                    import sqlite_vec
                    conn.enable_load_extension(True)
                    sqlite_vec.load(conn)
                    
                    conn.execute(f"DELETE FROM {self.table_name}_vec")
                    
                    # Fetch all notes to generate embeddings
                    cursor = conn.cursor()
                    cursor.execute(f"SELECT id, title, body FROM {self.table_name}")
                    rows = cursor.fetchall()
                    
                    for note_id, title, body in rows:
                        combined_text = f"{title or ''}\n{body or ''}"
                        vector = generate_embedding(combined_text)
                        if vector:
                            # Serialize float list to 384 raw float bytes
                            vector_bytes = struct.pack("384f", *vector)
                            conn.execute(
                                f"INSERT INTO {self.table_name}_vec (id, embedding) VALUES (?, ?)",
                                (note_id, vector_bytes)
                            )
                except Exception:
                    pass

            conn.commit()

    def search(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        """
        Execute search using SQLite FTS5, TF-IDF cosine-similarity,
        and optionally sqlite-vec semantic matching.
        """
        tokens = tokenize(query)
        if not tokens:
            return []

        # Generate query embedding if vector search is active
        query_vector = None
        if self.vec_enabled:
            query_vector = generate_embedding(query)

        # Step 1: Query database for candidates
        candidates = {}
        
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            # Load sqlite-vec extension if enabled
            if self.vec_enabled:
                try:
                    import sqlite_vec
                    conn.enable_load_extension(True)
                    sqlite_vec.load(conn)
                except Exception:
                    self.vec_enabled = False

            # Vector KNN search candidates
            vector_ranks = {}
            if self.vec_enabled and query_vector:
                try:
                    query_bytes = struct.pack("384f", *query_vector)
                    # Query closest 100 notes via KNN match
                    cursor.execute(f"""
                        SELECT id, distance FROM {self.table_name}_vec
                        WHERE embedding MATCH ? AND k = 100
                    """, (query_bytes,))
                    for idx, row in enumerate(cursor.fetchall()):
                        note_id = row["id"]
                        dist = row["distance"]
                        vector_ranks[note_id] = 1.0 / (1.0 + dist)
                except Exception:
                    pass

            # FTS5 keyword candidates
            fts_ranks = {}
            try:
                cursor.execute(f"""
                    SELECT n.* FROM {self.table_name} n
                    JOIN {self.table_name}_fts f ON n.id = f.id
                    WHERE {self.table_name}_fts MATCH ?
                    LIMIT 100
                """, (query,))
                for idx, row in enumerate(cursor.fetchall()):
                    doc = dict(row)
                    note_id = doc["id"]
                    candidates[note_id] = doc
                    fts_ranks[note_id] = 1.0 / (idx + 1)
            except sqlite3.OperationalError:
                # Fallback to standard LIKE matching
                like_clause = " OR ".join(["title LIKE ? OR body LIKE ?" for _ in tokens])
                params = []
                for t in tokens:
                    params.extend([f"%{t}%", f"%{t}%"])
                cursor.execute(f"SELECT * FROM {self.table_name} WHERE {like_clause} LIMIT 100", params)
                for idx, row in enumerate(cursor.fetchall()):
                    doc = dict(row)
                    note_id = doc["id"]
                    candidates[note_id] = doc
                    fts_ranks[note_id] = 1.0 / (idx + 1)

            # If we did vector search, fetch the actual candidate note records
            if vector_ranks:
                missing_ids = [nid for nid in vector_ranks.keys() if nid not in candidates]
                if missing_ids:
                    placeholders = ",".join(["?" for _ in missing_ids])
                    cursor.execute(f"SELECT * FROM {self.table_name} WHERE id IN ({placeholders})", missing_ids)
                    for row in cursor.fetchall():
                        doc = dict(row)
                        candidates[doc["id"]] = doc

            # Fallback if absolutely no candidates found
            if not candidates:
                cursor.execute(f"SELECT * FROM {self.table_name} ORDER BY id DESC LIMIT 50")
                for row in cursor.fetchall():
                    doc = dict(row)
                    candidates[doc["id"]] = doc

        if not candidates:
            return []

        # Step 2: Rerank candidates using Hybrid scoring (Reciprocal Rank Fusion or cosine fallback)
        scored = []
        for note_id, doc in candidates.items():
            score = 0.0
            
            if vector_ranks:
                score += vector_ranks.get(note_id, 0.0) * 0.7  # 70% weight to vector semantics
                score += fts_ranks.get(note_id, 0.0) * 0.3     # 30% weight to keyword match
            else:
                title_text = doc.get("title") or ""
                body_text = doc.get("body") or ""
                doc_text = (title_text * 3) + " " + body_text
                doc_tokens = tokenize(doc_text)
                
                matches = sum(1 for t in tokens if t in doc_tokens)
                score = matches / len(tokens) if tokens else 0.0

            scored.append((score, doc))

        scored.sort(key=lambda x: x[0], reverse=True)
        
        results = []
        for score, doc in scored[:limit]:
            doc["search_score"] = score
            results.append(doc)
            
        return results

    def get_stats(self) -> Dict[str, Any]:
        """Collect and return statistics about the local database."""
        stats = {
            "total_notes": 0,
            "unique_tags": 0,
            "lanes_distribution": {},
            "total_words": 0,
            "file_size_kb": 0,
            "vector_search_enabled": self.vec_enabled
        }
        
        if not self.db_path.exists():
            return stats
            
        stats["file_size_kb"] = round(self.db_path.stat().st_size / 1024, 2)
        
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                
                cursor.execute(f"SELECT COUNT(*) FROM {self.table_name}")
                stats["total_notes"] = cursor.fetchone()[0]
                
                cursor.execute(f"SELECT body FROM {self.table_name}")
                total_words = 0
                for row in cursor.fetchall():
                    body = row[0] or ""
                    total_words += len(body.split())
                stats["total_words"] = total_words
                
                cursor.execute(f"SELECT lane, COUNT(*) FROM {self.table_name} GROUP BY lane")
                for row in cursor.fetchall():
                    lane = row[0] or "unassigned"
                    stats["lanes_distribution"][lane] = row[1]
                    
                cursor.execute(f"SELECT tags FROM {self.table_name}")
                unique_tags = set()
                for row in cursor.fetchall():
                    tags_str = row[0] or ""
                    for t in tags_str.split(","):
                        clean_tag = t.strip().lower()
                        if clean_tag:
                            unique_tags.add(clean_tag)
                stats["unique_tags"] = len(unique_tags)
        except Exception as e:
            stats["error"] = str(e)
            
        return stats

    def optimize_db(self) -> bool:
        """Optimize SQLite file storage size and clean virtual tables."""
        if not self.db_path.exists():
            return False
        try:
            conn = sqlite3.connect(self.db_path)
            conn.isolation_level = None
            cursor = conn.cursor()
            try:
                cursor.execute(f"INSERT INTO {self.table_name}_fts({self.table_name}_fts) VALUES('optimize')")
            except sqlite3.OperationalError:
                pass
            cursor.execute("VACUUM")
            conn.close()
            return True
        except Exception:
            return False
