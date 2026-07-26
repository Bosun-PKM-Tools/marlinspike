"""Functional e2e coverage for Marlinspike local HTTP parse path."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import HTTPServer
from pathlib import Path

import fid.server as server

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_ENEX = ROOT / "sample" / "Photography Notes.enex"


class TestMarlinspikeParseE2E(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_queue_path = server.QUEUE_PATH
        server.QUEUE_PATH = Path(self.temp_dir.name) / "queue"
        server.QUEUE_PATH.mkdir(parents=True, exist_ok=True)
        self.httpd = HTTPServer(("127.0.0.1", 0), server.MarlinHandler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.httpd.server_port}"

    def tearDown(self):
        self.httpd.shutdown()
        self.thread.join(timeout=2)
        self.httpd.server_close()
        server.QUEUE_PATH = self.original_queue_path
        self.temp_dir.cleanup()

    def request_json(self, method, path, payload=None):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            method=method,
            headers={"Content-Type": "application/json"} if data is not None else {},
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            try:
                return exc.code, json.loads(exc.read().decode("utf-8"))
            finally:
                exc.close()

    def test_health_ok(self):
        status, body = self.request_json("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(body["service"], "marlinspike")
        self.assertEqual(body["status"], "ok")

    def test_parse_markdown_succeeds(self):
        md = Path(self.temp_dir.name) / "note.md"
        md.write_text("# Hello\nbody\n", encoding="utf-8")
        status, created = self.request_json("POST", "/parse", {"file": str(md)})
        self.assertEqual(status, 202)
        self.assertEqual(created["status"], "succeeded")
        self.assertEqual(created["format_detected"], "markdown")

        status, job = self.request_json("GET", f"/jobs/{created['job_id']}")
        self.assertEqual(status, 200)
        self.assertEqual(job["status"], "succeeded")
        self.assertTrue(job.get("output_path"))

    def test_parse_enex_succeeds(self):
        if not SAMPLE_ENEX.exists():
            self.skipTest("sample ENEX fixture missing")
        status, created = self.request_json(
            "POST",
            "/parse",
            {"file": str(SAMPLE_ENEX), "format": "enex"},
        )
        self.assertEqual(status, 202)
        self.assertEqual(created["status"], "succeeded")
        self.assertGreaterEqual(created.get("note_count", 0), 1)

    def test_parse_missing_file(self):
        status, body = self.request_json(
            "POST",
            "/parse",
            {"file": str(Path(self.temp_dir.name) / "missing.md")},
        )
        self.assertEqual(status, 400)
        self.assertIn("not found", body.get("error", "").lower())

    def test_alpha_evernote_and_notion_sources(self):
        for source, external_id in (("evernote", "note-a"), ("notion", "page-b")):
            payload = {
                "idempotency_key": f"e2e-test-{source}",
                "ingest": {
                    "ingest_id": f"ing_{source}",
                    "tenant_id": "alpha_tenant_01",
                    "source": source,
                    "source_ref": {
                        "external_id": external_id,
                        "path": None,
                        "workspace_id": "ws_1" if source == "notion" else None,
                    },
                    "captured_at": "2026-07-26T20:52:00Z",
                    "content": {
                        "mime_type": "text/markdown",
                        "text": f"# {source} title\nbody",
                        "binary_ref": None,
                    },
                    "metadata": {"title": external_id, "tags": [], "author": None, "locale": "en-US"},
                },
                "options": {"schema_version": "alpha-v1", "mode": "strict"},
            }
            status, created = self.request_json("POST", "/v1/parser/jobs", payload)
            self.assertEqual(status, 202)
            status, job = self.request_json("GET", f"/v1/parser/jobs/{created['job_id']}")
            self.assertEqual(status, 200)
            self.assertEqual(job["status"], "succeeded")


if __name__ == "__main__":
    unittest.main()
