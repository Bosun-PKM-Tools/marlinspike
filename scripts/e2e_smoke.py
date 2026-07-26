#!/usr/bin/env python3
"""Marlinspike end-to-end smoke runner.

Runs a local, secrets-free functional path:
  1) HTTP /health
  2) Alpha parser jobs (local_folder / evernote / notion shaped ingest)
  3) POST /parse for markdown + ENEX fixtures
  4) CLI `import` of sample ENEX

Exit 0 on full pass; non-zero on any failure.
"""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import traceback
import urllib.error
import urllib.request
from http.server import HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import fid.server as server  # noqa: E402


class Result:
    def __init__(self) -> None:
        self.passed: list[str] = []
        self.failed: list[tuple[str, str]] = []

    def ok(self, name: str) -> None:
        self.passed.append(name)
        print(f"PASS  {name}")

    def fail(self, name: str, detail: str) -> None:
        self.failed.append((name, detail))
        print(f"FAIL  {name}: {detail}")


def request_json(base_url: str, method: str, path: str, payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8")
        try:
            parsed = json.loads(body)
        except json.JSONDecodeError:
            parsed = {"raw": body}
        return exc.code, parsed


def alpha_payload(source: str, text: str, external_id: str) -> dict:
    return {
        "idempotency_key": f"e2e-{source}-{external_id}",
        "ingest": {
            "ingest_id": f"ing_{source}_{external_id}",
            "tenant_id": "alpha_tenant_e2e",
            "source": source,
            "source_ref": {
                "external_id": external_id,
                "path": None if source != "local_folder" else f"/tmp/{external_id}",
                "workspace_id": "ws_e2e" if source == "notion" else None,
            },
            "captured_at": "2026-07-26T20:52:00Z",
            "content": {
                "mime_type": "text/markdown",
                "text": text,
                "binary_ref": None,
            },
            "metadata": {
                "title": external_id,
                "tags": ["e2e"],
                "author": None,
                "locale": "en-US",
            },
        },
        "options": {"schema_version": "alpha-v1", "mode": "strict"},
    }


def run() -> int:
    result = Result()
    sample_enex = ROOT / "sample" / "Photography Notes.enex"
    fixture_md = None
    temp_dir = tempfile.TemporaryDirectory(prefix="marlinspike-e2e-")
    original_queue = server.QUEUE_PATH
    httpd = None
    thread = None

    try:
        work = Path(temp_dir.name)
        server.QUEUE_PATH = work / "queue"
        server.QUEUE_PATH.mkdir(parents=True, exist_ok=True)

        httpd = HTTPServer(("127.0.0.1", 0), server.MarlinHandler)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{httpd.server_port}"

        # 1) Health
        status, health = request_json(base, "GET", "/health")
        if status == 200 and health.get("service") == "marlinspike" and health.get("status") == "ok":
            result.ok("health")
        else:
            result.fail("health", f"status={status} body={health}")

        # 2) Alpha jobs for Harbor alpha sources
        for source, text, external_id in (
            ("local_folder", "# Local Invoice\nTotal: $42\n", "local-invoice.md"),
            ("evernote", "# Evernote Invoice\nTotal: $99\n#finance", "enex-note-1"),
            ("notion", "# Notion Page\nDue: 2026-08-01\n", "notion-page-1"),
        ):
            name = f"alpha_job_{source}"
            st, created = request_json(base, "POST", "/v1/parser/jobs", alpha_payload(source, text, external_id))
            if st != 202 or "job_id" not in created:
                result.fail(name, f"create status={st} body={created}")
                continue
            st, job = request_json(base, "GET", f"/v1/parser/jobs/{created['job_id']}")
            if st == 200 and job.get("status") == "succeeded" and job.get("result"):
                result.ok(name)
            else:
                result.fail(name, f"poll status={st} body={job}")

        # Invalid local-folder style empty content
        st, bad = request_json(
            base,
            "POST",
            "/v1/parser/jobs",
            {
                "ingest": {
                    "source": "local_folder",
                    "content": {"mime_type": "text/markdown", "text": ""},
                }
            },
        )
        if st == 400 and bad.get("error", {}).get("code") == "INVALID_INPUT":
            result.ok("alpha_invalid_empty_text")
        else:
            result.fail("alpha_invalid_empty_text", f"status={st} body={bad}")

        # 3) POST /parse markdown
        fixture_md = work / "sample.md"
        fixture_md.write_text("# Smoke Note\nParsed by Marlinspike e2e.\n", encoding="utf-8")
        st, parsed = request_json(base, "POST", "/parse", {"file": str(fixture_md)})
        if st == 202 and parsed.get("status") == "succeeded" and parsed.get("job_id"):
            st2, job = request_json(base, "GET", f"/jobs/{parsed['job_id']}")
            if st2 == 200 and job.get("status") == "succeeded":
                result.ok("parse_markdown")
            else:
                result.fail("parse_markdown", f"job poll status={st2} body={job}")
        else:
            result.fail("parse_markdown", f"status={st} body={parsed}")

        # 3b) POST /parse ENEX
        if sample_enex.exists():
            st, enex_job = request_json(base, "POST", "/parse", {"file": str(sample_enex), "format": "enex"})
            if st == 202 and enex_job.get("status") == "succeeded" and (enex_job.get("note_count") or 0) >= 1:
                result.ok("parse_enex")
            else:
                result.fail("parse_enex", f"status={st} body={enex_job}")
        else:
            result.fail("parse_enex", f"missing fixture {sample_enex}")

        # Missing file
        st, missing = request_json(base, "POST", "/parse", {"file": str(work / "does-not-exist.md")})
        if st == 400:
            result.ok("parse_missing_file")
        else:
            result.fail("parse_missing_file", f"status={st} body={missing}")

        # 4) CLI ENEX import
        if sample_enex.exists():
            from fid.cli import main as cli_main

            out_dir = work / "cli-out"
            out_dir.mkdir(parents=True, exist_ok=True)
            argv_backup = sys.argv[:]
            try:
                sys.argv = ["marlinspike", "import", str(sample_enex), "-o", str(out_dir)]
                try:
                    cli_main()
                    code = 0
                except SystemExit as exc:
                    code = int(exc.code or 0)
            finally:
                sys.argv = argv_backup
            md_count = len(list(out_dir.rglob("*.md")))
            if code == 0 and md_count >= 1:
                result.ok(f"cli_import_enex({md_count}_notes)")
            else:
                result.fail("cli_import_enex", f"exit={code} md_count={md_count}")
        else:
            result.fail("cli_import_enex", f"missing fixture {sample_enex}")

    except Exception as exc:  # noqa: BLE001
        result.fail("runner", f"{exc}\n{traceback.format_exc()}")
    finally:
        if httpd is not None:
            httpd.shutdown()
            if thread is not None:
                thread.join(timeout=2)
            httpd.server_close()
        server.QUEUE_PATH = original_queue
        temp_dir.cleanup()

    print("")
    print(f"Marlinspike e2e smoke: {len(result.passed)} passed, {len(result.failed)} failed")
    for name, detail in result.failed:
        print(f"  - {name}: {detail}")
    return 1 if result.failed else 0


if __name__ == "__main__":
    raise SystemExit(run())
