import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import HTTPServer
from pathlib import Path

import fid.server as server


class TestMarlinspikeAlphaApi(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_queue_path = server.QUEUE_PATH
        server.QUEUE_PATH = Path(self.temp_dir.name) / "queue"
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

    def request_json(self, method, path, payload=None, headers=None):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            method=method,
            headers={"Content-Type": "application/json", **(headers or {})},
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            try:
                return exc.code, json.loads(exc.read().decode("utf-8"))
            finally:
                exc.close()

    def sample_payload(self):
        return {
            "idempotency_key": "alpha-job-1",
            "ingest": {
                "ingest_id": "ing_1",
                "tenant_id": "alpha_tenant_01",
                "source": "local_folder",
                "source_ref": {"external_id": "sample.md", "path": None, "workspace_id": None},
                "captured_at": "2026-07-26T20:52:00Z",
                "content": {
                    "mime_type": "text/markdown",
                    "text": "# Invoice 4421\nTotal: $1200\n[Source](file://sample.md) #finance",
                    "binary_ref": None,
                },
                "metadata": {"title": "Invoice 4421", "tags": ["finance"], "author": None, "locale": "en-US"},
            },
            "options": {"schema_version": "alpha-v1", "mode": "strict"},
        }

    def test_create_and_poll_alpha_job(self):
        status, created = self.request_json("POST", "/v1/parser/jobs", self.sample_payload())
        self.assertEqual(status, 202)
        self.assertEqual(created["status"], "queued")

        status, job = self.request_json("GET", f"/v1/parser/jobs/{created['job_id']}")
        self.assertEqual(status, 200)
        self.assertEqual(job["status"], "succeeded")
        self.assertEqual(job["result"]["schema_version"], "alpha-v1")
        self.assertIn({"type": "heading", "value": "Invoice 4421", "confidence": 1.0}, job["result"]["entities"])
        self.assertEqual(job["result"]["stats"]["link_count"], 1)

    def test_idempotency_key_reuses_existing_job(self):
        _, first = self.request_json("POST", "/v1/parser/jobs", self.sample_payload())
        status, second = self.request_json("POST", "/v1/parser/jobs", self.sample_payload())

        self.assertEqual(status, 202)
        self.assertEqual(second["job_id"], first["job_id"])
        self.assertTrue(second["idempotent_replay"])

    def test_invalid_payload_returns_failure_envelope(self):
        status, payload = self.request_json("POST", "/v1/parser/jobs", {"ingest": {"content": {}}})

        self.assertEqual(status, 415)
        self.assertEqual(payload["error"]["code"], "UNSUPPORTED_CONTENT_TYPE")
        self.assertFalse(payload["error"]["retryable"])

    def test_unknown_job_returns_failure_envelope(self):
        status, payload = self.request_json("GET", "/v1/parser/jobs/job_missing")

        self.assertEqual(status, 404)
        self.assertEqual(payload["error"]["code"], "JOB_NOT_FOUND")
        self.assertEqual(payload["job_id"], "job_missing")


if __name__ == "__main__":
    unittest.main()
