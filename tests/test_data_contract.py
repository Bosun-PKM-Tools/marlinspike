"""Lock the shared data contract and the README/docs copy rules."""

from __future__ import annotations

import re
from pathlib import Path

from marlinspike.canonical.contract import (
    CANONICAL_ENCODING,
    CANONICAL_FRONTMATTER,
    CANONICAL_MARKUP,
    DISPOSABLE_CACHES,
    FORBIDDEN_WORKSPACE_DEPS,
    KPP_FRAMING,
    KPP_VERSION,
    MUTATION_ENGINE,
)

ROOT = Path(__file__).resolve().parents[1]

BANNED_WORDS = (
    "best-in-class",
    "cutting-edge",
    "delve",
    "ecosystem",
    "empower",
    "foster",
    "game-changer",
    "game-changing",
    "holistic",
    "leverage",
    "next-gen",
    "paradigm",
    "robust",
    "seamless",
    "streamline",
    "synergy",
    "turnkey",
    "world-class",
)

EM_DASH = "\u2014"
EN_DASH = "\u2013"


def _workspace_dep_names(cargo_toml: str) -> set[str]:
    names: set[str] = set()
    in_deps = False
    for line in cargo_toml.splitlines():
        stripped = line.strip()
        if stripped.startswith("["):
            in_deps = stripped == "[workspace.dependencies]"
            continue
        if not in_deps or not stripped or stripped.startswith("#"):
            continue
        name = stripped.split("=", 1)[0].strip()
        if name:
            names.add(name)
    return names


def _copy_files() -> list[Path]:
    files = [
        ROOT / "README.md",
        ROOT / "web" / "README.md",
        ROOT / "web" / "index.html",
        ROOT / "site" / "index.html",
    ]
    files.extend(sorted((ROOT / "docs").rglob("*.md")))
    return files


def _prose_for_parens(text: str) -> str:
    lines = []
    fenced = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        line = re.sub(r"`[^`]*`", "", line)
        line = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", line)
        line = re.sub(r"\[[^\]]*\]\([^)]*\)", "", line)
        lines.append(line)
    return "\n".join(lines)


def _has_stacked_parens(line: str) -> bool:
    if ") (" in line or ")(" in line:
        return True
    depth = 0
    for char in line:
        if char == "(":
            if depth >= 1:
                return True
            depth += 1
        elif char == ")" and depth:
            depth -= 1
    return False


def test_contract_constants():
    assert CANONICAL_ENCODING == "utf-8"
    assert CANONICAL_MARKUP == "commonmark"
    assert CANONICAL_FRONTMATTER == "yaml"
    assert DISPOSABLE_CACHES == ("sqlite", "duckdb")
    assert MUTATION_ENGINE == "rowan-cst"
    assert KPP_FRAMING == "line-delimited-json-rpc-2.0"
    assert KPP_VERSION == "2.0"


def test_workspace_has_no_durable_index_or_regex_dep():
    cargo = (ROOT / "Cargo.toml").read_text(encoding="utf-8")
    names = _workspace_dep_names(cargo)
    overlap = names.intersection(FORBIDDEN_WORKSPACE_DEPS)
    assert not overlap, overlap


def test_rust_sources_do_not_call_the_regex_crate():
    for path in (ROOT / "crates").rglob("*.rs"):
        text = path.read_text(encoding="utf-8")
        assert "regex::" not in text, path
        assert "Regex::new" not in text, path


def test_kpp_is_line_delimited_jsonrpc_on_stdio():
    server = (ROOT / "crates/marlinspike-kpp/src/server.rs").read_text(encoding="utf-8")
    lib = (ROOT / "crates/marlinspike-kpp/src/lib.rs").read_text(encoding="utf-8")
    protocol = (ROOT / "crates/marlinspike-kpp/src/protocol.rs").read_text(encoding="utf-8")
    assert "newline-delimited JSON-RPC 2.0" in server
    assert "batch requests are not supported" in server
    assert 'JSONRPC_VERSION: &str = "2.0"' in protocol
    assert "no sockets" in lib


def test_frontmatter_mutation_is_rowan():
    patch = (ROOT / "crates/marlinspike-ast/src/patch.rs").read_text(encoding="utf-8")
    assert "Rowan" in patch
    assert "regex" not in patch.lower()


def test_gitignore_drops_caches_and_secrets():
    text = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for needle in (".env", "*.pem", "*.key", "*.db", "*.sqlite", "*.sqlite3"):
        assert needle in text.splitlines(), needle


def test_dual_license_files_match_metadata():
    cargo = (ROOT / "Cargo.toml").read_text(encoding="utf-8")
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    choice = (ROOT / "LICENSE").read_text(encoding="utf-8")
    mit = (ROOT / "LICENSE-MIT").read_text(encoding="utf-8")
    apache = (ROOT / "LICENSE-APACHE").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert 'license = "MIT OR Apache-2.0"' in cargo
    assert 'license = { text = "MIT OR Apache-2.0" }' in pyproject
    assert "License :: OSI Approved :: MIT License" in pyproject
    assert "License :: OSI Approved :: Apache Software License" in pyproject
    assert "Copyright (c) 2026 Alan Woodyard" in choice
    assert "LICENSE-MIT" in choice
    assert "LICENSE-APACHE" in choice
    assert not choice.startswith("\ufeff")
    assert not mit.startswith("\ufeff")
    assert not apache.startswith("\ufeff")
    assert mit.startswith("MIT License\n")
    assert "Copyright (c) 2026 Alan Woodyard" in mit
    assert "Permission is hereby granted" in mit
    assert "Version 2.0, January 2004" in apache
    assert "2. Grant of Copyright License." in apache
    assert "3. Grant of Patent License." in apache
    assert "Copyright 2026 Alan Woodyard" in apache
    assert "MIT OR Apache-2.0" in readme
    assert "`LICENSE-MIT`" in readme
    assert "`LICENSE-APACHE`" in readme


def test_authors_are_alan_woodyard():
    cargo = (ROOT / "Cargo.toml").read_text(encoding="utf-8")
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "Alan Woodyard <aewoodyard@gmail.com>" in cargo
    assert 'name = "Alan Woodyard"' in pyproject


def test_contract_docs_name_the_rules():
    data = (ROOT / "docs/DATA_CONTRACT.md").read_text(encoding="utf-8")
    sync = (ROOT / "docs/VAULT_SYNC.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in (
        "UTF-8",
        "CommonMark",
        "YAML",
        "SQLite",
        "DuckDB",
        "Rowan",
        "JSON-RPC 2.0",
        "Knowledge Provider Protocol",
    ):
        assert needle in data, needle
    for needle in ("git status --short", "rebase", "frontmatter", ".env", "vault scan"):
        assert needle in sync, needle
    assert "docs/DATA_CONTRACT.md" in readme
    assert "docs/VAULT_SYNC.md" in readme


def test_readme_and_docs_copy():
    word_re = re.compile(
        r"\b(" + "|".join(re.escape(word) for word in BANNED_WORDS) + r")\w*\b",
        re.IGNORECASE,
    )
    failures = []
    for path in _copy_files():
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(ROOT).as_posix()
        if EM_DASH in text or EN_DASH in text:
            failures.append(f"{rel}: em dash or en dash")
        if "meridian" in text.lower():
            failures.append(f"{rel}: meridian")
        if rel != "docs/templates/idea_template.md" and "Alan Woodyard" not in text:
            failures.append(f"{rel}: missing Alan Woodyard attribution")
        for match in word_re.finditer(text):
            failures.append(f"{rel}: banned word {match.group(0)!r}")
        prose = _prose_for_parens(text)
        for lineno, line in enumerate(prose.splitlines(), start=1):
            if _has_stacked_parens(line):
                failures.append(f"{rel}:{lineno}: stacked parentheticals")
    assert not failures, "\n".join(failures)


def test_public_site_meta_and_links():
    site = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
    web = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    css = (ROOT / "site" / "styles.css").read_text(encoding="utf-8")
    config = (ROOT / "netlify.toml").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in (
        "og:title",
        "og:description",
        "og:type",
        "og:url",
        "og:image",
        "twitter:card",
        "twitter:title",
        "twitter:description",
        "twitter:image",
        "favicon.svg",
        "https://github.com/Bosun-PKM-Tools/marlinspike",
        "https://alanwoodyard.com",
        "Alan Woodyard",
    ):
        assert needle in site, needle
        assert needle in web, needle
    assert 'publish = "site"' in config
    assert "cargo test" in readme
    assert "--bg:" in css
    assert "var(--bg)" in css
    assert (ROOT / "site" / "favicon.svg").is_file()
    assert (ROOT / "web" / "public" / "favicon.svg").is_file()
