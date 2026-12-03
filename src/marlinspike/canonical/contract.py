"""Shared vault contract constants.

The durable note is UTF-8 CommonMark with YAML frontmatter. SQLite and DuckDB
are disposable caches. In-vault Markdown edits go through the Rowan CST.
Knowledge Provider Protocol traffic is line-delimited JSON-RPC 2.0 on stdio.

See docs/DATA_CONTRACT.md and docs/VAULT_SYNC.md.
"""

CANONICAL_ENCODING = "utf-8"
CANONICAL_MARKUP = "commonmark"
CANONICAL_FRONTMATTER = "yaml"
DISPOSABLE_CACHES = ("sqlite", "duckdb")
MUTATION_ENGINE = "rowan-cst"
KPP_NAME = "Knowledge Provider Protocol"
KPP_TRANSPORT = "stdio"
KPP_FRAMING = "line-delimited-json-rpc-2.0"
KPP_VERSION = "2.0"

# Workspace dependency names that would make a durable index or a regex rewriter.
FORBIDDEN_WORKSPACE_DEPS = ("duckdb", "regex", "rusqlite", "sqlx")
