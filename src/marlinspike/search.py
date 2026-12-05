import sqlite3
import math
import re
from pathlib import Path
from typing import List, Dict, Any

def tokenize(text: str) -> List[str]:
    """Tokenize and lowercase text, stripping punctuation."""
    return re.findall(r"\w+", text.lower())

class LocalSearchEngine:
    """
    Local search over a SQLite FTS5 table with a TF-IDF cosine reranker.

    The database is a disposable search cache. Rebuild it from the Markdown notes.
    """
    def __init__(self, db_path: str):
        self.db_path = Path(db_path)
        self.table_name = "notes"
        self._init_table_name()
        self._init_fts()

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

    def _init_fts(self):
        """Create the FTS virtual table if it doesn't exist."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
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
            
            # Create FTS5 virtual table for lightning-fast keyword matching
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
                # Fallback if FTS5 is not compiled in
                pass
            conn.commit()

    def rebuild_index(self):
        """Rebuild/sync FTS5 index from the main table."""
        with sqlite3.connect(self.db_path) as conn:
            try:
                conn.execute(f"DELETE FROM {self.table_name}_fts")
                conn.execute(f"""
                    INSERT INTO {self.table_name}_fts (id, title, body, tags)
                    SELECT id, title, body, tags FROM {self.table_name}
                """)
                conn.commit()
            except sqlite3.OperationalError:
                pass

    def search(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        """
        Execute semantic query and rerank using local TF-IDF cosine similarity.
        """
        tokens = tokenize(query)
        if not tokens:
            return []

        # Step 1: Fetch candidate notes
        candidates = []
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            # Try FTS5 first
            try:
                cursor.execute(f"""
                    SELECT n.* FROM {self.table_name} n
                    JOIN {self.table_name}_fts f ON n.id = f.id
                    WHERE {self.table_name}_fts MATCH ? 
                    LIMIT 100
                """, (query,))
                candidates = [dict(row) for row in cursor.fetchall()]
            except sqlite3.OperationalError:
                # Fallback to standard LIKE matching if FTS5 fails/not present
                like_clause = " OR ".join(["title LIKE ? OR body LIKE ?" for _ in tokens])
                params = []
                for t in tokens:
                    params.extend([f"%{t}%", f"%{t}%"])
                cursor.execute(f"SELECT * FROM {self.table_name} WHERE {like_clause} LIMIT 100", params)
                candidates = [dict(row) for row in cursor.fetchall()]

            # If no results found, fallback to pulling last 50 notes to match anyway
            if not candidates:
                cursor.execute(f"SELECT * FROM {self.table_name} ORDER BY id DESC LIMIT 50")
                candidates = [dict(row) for row in cursor.fetchall()]

        if not candidates:
            return []

        # Step 2: Compute TF-IDF vector representations and rank
        # Calculate doc frequencies (DF)
        df: Dict[str, int] = {}
        for doc in candidates:
            doc_text = (doc.get("title") or "") + " " + (doc.get("body") or "")
            doc_tokens = set(tokenize(doc_text))
            for t in doc_tokens:
                df[t] = df.get(t, 0) + 1

        num_docs = len(candidates)
        
        # Calculate term vectors
        query_vector: Dict[str, float] = {}
        for t in tokens:
            # Inverse document frequency with smoothing
            idf = math.log((1 + num_docs) / (1 + df.get(t, 0))) + 1
            query_vector[t] = query_vector.get(t, 0.0) + 1.0 * idf

        # Score docs
        scored = []
        for doc in candidates:
            title_text = doc.get("title") or ""
            body_text = doc.get("body") or ""
            doc_text = (title_text * 3) + " " + body_text # boost title weight
            doc_tokens = tokenize(doc_text)
            doc_counts: Dict[str, int] = {}
            for t in doc_tokens:
                doc_counts[t] = doc_counts.get(t, 0) + 1
                
            doc_vector: Dict[str, float] = {}
            for t, count in doc_counts.items():
                if t in df:
                    idf = math.log((1 + num_docs) / (1 + df.get(t, 0))) + 1
                    doc_vector[t] = count * idf
            
            # Cosine similarity
            dot_product = 0.0
            for t, val in query_vector.items():
                dot_product += val * doc_vector.get(t, 0.0)
                
            query_mag = math.sqrt(sum(v**2 for v in query_vector.values()))
            doc_mag = math.sqrt(sum(v**2 for v in doc_vector.values()))
            
            similarity = dot_product / (query_mag * doc_mag) if (query_mag * doc_mag) > 0 else 0.0
            scored.append((similarity, doc))

        # Sort by similarity descending
        scored.sort(key=lambda x: x[0], reverse=True)
        
        results = []
        for sim, doc in scored[:limit]:
            doc["search_score"] = sim
            results.append(doc)
            
        return results

    def get_stats(self) -> Dict[str, Any]:
        """Collect and return statistics about the local database."""
        stats = {
            "total_notes": 0,
            "unique_tags": 0,
            "lanes_distribution": {},
            "total_words": 0,
            "file_size_kb": 0
        }
        
        if not self.db_path.exists():
            return stats
            
        stats["file_size_kb"] = round(self.db_path.stat().st_size / 1024, 2)
        
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                
                # Count total notes
                cursor.execute(f"SELECT COUNT(*) FROM {self.table_name}")
                stats["total_notes"] = cursor.fetchone()[0]
                
                # Count total words in body text
                cursor.execute(f"SELECT body FROM {self.table_name}")
                total_words = 0
                for row in cursor.fetchall():
                    body = row[0] or ""
                    total_words += len(body.split())
                stats["total_words"] = total_words
                
                # Lanes distribution
                cursor.execute(f"SELECT lane, COUNT(*) FROM {self.table_name} GROUP BY lane")
                for row in cursor.fetchall():
                    lane = row[0] or "unassigned"
                    stats["lanes_distribution"][lane] = row[1]
                    
                # Count unique tags
                cursor.execute(f"SELECT tags FROM {self.table_name}")
                unique_tags = set()
                for row in cursor.fetchall():
                    tags_str = row[0] or ""
                    # Split tags by commas or custom delimiters if format is list-like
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
            with sqlite3.connect(self.db_path) as conn:
                # Optimize FTS5 table
                try:
                    conn.execute(f"INSERT INTO {self.table_name}_fts({self.table_name}_fts) VALUES('optimize')")
                except sqlite3.OperationalError:
                    pass
                # Vacuum clean database file to reclaim deleted space
                conn.execute("VACUUM")
                conn.commit()
            return True
        except Exception:
            return False

