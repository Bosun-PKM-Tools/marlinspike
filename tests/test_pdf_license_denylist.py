import ast
import re
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent

DENYLIST = (
    "pymupdf",
    "fitz",
    "mupdf",
    "ghostscript",
    "pdf2image-poppler",
)

DENYLIST_PATTERN = re.compile(
    r"(?<![a-z0-9_-])(" + "|".join(re.escape(pkg) for pkg in DENYLIST) + r")(?![a-z0-9_-])",
    re.IGNORECASE,
)

MANIFEST_NAMES = {
    "pyproject.toml",
    "setup.py",
    "setup.cfg",
    "requirements.txt",
    "requirements-dev.txt",
    "requirements-test.txt",
    "Pipfile",
    "Pipfile.lock",
    "poetry.lock",
    "uv.lock",
    "Cargo.toml",
    "Cargo.lock",
    "package.json",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
}

SKIP_DIRS = {
    ".git",
    ".pytest_cache",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    "target",
    "archive",
    "runs",
    "logs",
}


def _iter_repo_files():
    for path in REPO_ROOT.rglob("*"):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.is_file():
            yield path


class TestPdfLicenseDenylist(unittest.TestCase):
    def test_manifests_and_lockfiles_have_no_denylisted_packages(self):
        violations = []
        for path in _iter_repo_files():
            if path.name in MANIFEST_NAMES or (
                path.name.startswith("requirements") and path.suffix in {".txt", ".in"}
            ):
                content = path.read_text(encoding="utf-8", errors="replace")
                for line_no, line in enumerate(content.splitlines(), start=1):
                    match = DENYLIST_PATTERN.search(line)
                    if match:
                        rel = path.relative_to(REPO_ROOT)
                        violations.append(f"{rel}:{line_no}: {match.group(1)}")

        self.assertEqual(
            violations,
            [],
            f"Denylisted PDF packages found in manifests/lockfiles: {violations}",
        )

    def test_python_ast_imports_have_no_denylisted_modules(self):
        denied_modules = {pkg.lower() for pkg in DENYLIST}
        violations = []

        for path in _iter_repo_files():
            if path.suffix != ".py":
                continue
            source = path.read_text(encoding="utf-8-sig", errors="replace")
            tree = ast.parse(source, filename=str(path))
            rel = path.relative_to(REPO_ROOT)

            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top_level = alias.name.split(".")[0].lower()
                        if top_level in denied_modules:
                            violations.append(f"{rel}:{node.lineno}: import {alias.name}")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    top_level = node.module.split(".")[0].lower()
                    if top_level in denied_modules:
                        violations.append(f"{rel}:{node.lineno}: from {node.module} import ...")

        self.assertEqual(
            violations,
            [],
            f"Denylisted PDF imports found in Python AST: {violations}",
        )


if __name__ == "__main__":
    unittest.main()
