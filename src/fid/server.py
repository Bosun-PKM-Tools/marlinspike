"""Marlinspike local HTTP server.

Exposes the fid parsing engine as an HTTP API on localhost:4823.

Routes:
  GET  /health                — health check
  POST /parse                 — parse a file or URL
  GET  /jobs/{id}             — job status + output
  POST /extract-text          — OCR a file (returns raw text)
  GET  /connectors            — list available format connectors

Run: python -m fid.server
or via Dockerfile CMD.
"""

from __future__ import annotations

import json
import os
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse

PORT      = int(os.environ.get("MARLINSPIKE_PORT", "4823"))
DATA_PATH = Path(os.environ.get("MARLINSPIKE_DATA_PATH", "data"))
OUT_PATH  = Path(os.environ.get("MARLINSPIKE_OUTPUT_PATH", str(DATA_PATH / "output")))
QUEUE_PATH = Path(os.environ.get("MARLINSPIKE_QUEUE_PATH", str(DATA_PATH / "queue")))
LOG_PATH  = Path(os.environ.get("MARLINSPIKE_LOG_PATH", str(DATA_PATH / "logs")))
API_TOKEN = os.environ.get("MARLINSPIKE_API_TOKEN", "")

# Registry of available connectors (format → description)
CONNECTORS = {
    "enex":      {"name": "Evernote ENEX", "tier": "free", "extensions": [".enex"]},
    "markdown":  {"name": "Markdown",      "tier": "free", "extensions": [".md", ".markdown"]},
    "txt":       {"name": "Plain Text",    "tier": "free", "extensions": [".txt"]},
    "html":      {"name": "HTML",          "tier": "free", "extensions": [".html", ".htm"]},
    "csv":       {"name": "CSV/TSV",       "tier": "free", "extensions": [".csv", ".tsv"]},
    "json":      {"name": "JSON",          "tier": "free", "extensions": [".json"]},
    "pdf":       {"name": "PDF (text)",    "tier": "free", "extensions": [".pdf"]},
    "opml":      {"name": "OPML",          "tier": "free", "extensions": [".opml"]},
    "image":     {"name": "Image OCR",     "tier": "free", "extensions": [".jpg", ".jpeg", ".png", ".heic", ".webp"]},
    "obsidian":  {"name": "Obsidian Vault", "tier": "professional", "extensions": []},
    "bear":      {"name": "Bear",          "tier": "professional", "extensions": [".bear2bk"]},
    "notion":    {"name": "Notion Export", "tier": "professional", "extensions": []},
    "logseq":    {"name": "Logseq Graph",  "tier": "professional", "extensions": []},
    "roam":      {"name": "Roam Research", "tier": "professional", "extensions": [".json"]},
    "kindle":    {"name": "Kindle Clippings", "tier": "professional", "extensions": [".txt"]},
    "mbox":      {"name": "Email MBOX",    "tier": "professional", "extensions": [".mbox", ".eml"]},
}


def _json(handler: BaseHTTPRequestHandler, code: int, body: object) -> None:
    payload = json.dumps(body, default=str).encode("utf-8")
    handler.send_response(code)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(payload)))
    handler.end_headers()
    handler.wfile.write(payload)


def _read_body(handler: BaseHTTPRequestHandler) -> dict:
    length = int(handler.headers.get("Content-Length", 0))
    if not length:
        return {}
    try:
        return json.loads(handler.rfile.read(length))
    except json.JSONDecodeError:
        return {}


def _check_auth(handler: BaseHTTPRequestHandler) -> bool:
    if not API_TOKEN:
        return True  # no token configured = open
    provided = handler.headers.get("X-API-Token") or handler.headers.get("Authorization", "").removeprefix("Bearer ")
    return provided == API_TOKEN


def _detect_format(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    for fmt, info in CONNECTORS.items():
        if ext in info.get("extensions", []):
            return fmt
    return "unknown"


class MarlinHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002
        pass

    def do_GET(self):  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")

        if path in ("/health", ""):
            self._health()
        elif path == "/connectors":
            _json(self, 200, CONNECTORS)
        elif path.startswith("/jobs/"):
            job_id = path.split("/jobs/", 1)[1]
            self._job_status(job_id)
        else:
            _json(self, 404, {"error": "not found"})

    def do_POST(self):  # noqa: N802
        if not _check_auth(self):
            _json(self, 401, {"error": "unauthorized"})
            return
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")
        if path == "/parse":
            self._handle_parse()
        elif path == "/extract-text":
            self._handle_extract_text()
        else:
            _json(self, 404, {"error": "not found"})

    def _health(self) -> None:
        import time
        _json(self, 200, {
            "status": "ok",
            "service": "marlinspike",
            "connectors": len(CONNECTORS),
            "queue_depth": len(list(QUEUE_PATH.glob("*.json"))) if QUEUE_PATH.exists() else 0,
            "timestamp": time.time(),
        })

    def _handle_parse(self) -> None:
        body = _read_body(self)
        file_path = body.get("file")
        url = body.get("url", "").strip()
        fmt = body.get("format", "auto")
        output_format = body.get("output_format", "markdown")

        if not file_path and not url:
            _json(self, 400, {"error": "provide 'file' path or 'url'"})
            return

        job_id = str(uuid.uuid4())
        job_dir = QUEUE_PATH / job_id
        job_dir.mkdir(parents=True, exist_ok=True)

        job = {
            "job_id": job_id,
            "status": "queued",
            "file": file_path,
            "url": url,
            "format": fmt if fmt != "auto" else (_detect_format(file_path or url)),
            "output_format": output_format,
        }
        (job_dir / "job.json").write_text(json.dumps(job, indent=2), encoding="utf-8")

        _json(self, 202, {"job_id": job_id, "status": "queued",
                          "format_detected": job["format"]})

    def _handle_extract_text(self) -> None:
        body = _read_body(self)
        file_path = body.get("file", "")
        if not file_path or not Path(file_path).exists():
            _json(self, 400, {"error": "provide valid 'file' path"})
            return

        try:
            # Use fid's existing OCR/text extraction
            from fid.parsers.text import extract_text_from_file  # type: ignore[import]
            text = extract_text_from_file(Path(file_path))
            _json(self, 200, {"text": text, "char_count": len(text)})
        except ImportError:
            # Fallback: plain text read
            try:
                text = Path(file_path).read_text(encoding="utf-8", errors="replace")
                _json(self, 200, {"text": text, "char_count": len(text), "method": "plain_read"})
            except Exception as exc:  # noqa: BLE001
                _json(self, 500, {"error": str(exc)})

    def _job_status(self, job_id: str) -> None:
        job_file = QUEUE_PATH / job_id / "job.json"
        if not job_file.exists():
            _json(self, 404, {"error": "job not found"})
            return
        job = json.loads(job_file.read_text(encoding="utf-8"))
        output_file = QUEUE_PATH / job_id / "output.md"
        if output_file.exists():
            job["output_preview"] = output_file.read_text(encoding="utf-8")[:500]
        _json(self, 200, job)


def serve(host: str = "0.0.0.0", port: int = PORT) -> None:
    for p in (DATA_PATH, OUT_PATH, QUEUE_PATH, LOG_PATH):
        p.mkdir(parents=True, exist_ok=True)
    server = HTTPServer((host, port), MarlinHandler)
    print(f"[marlinspike] serving on http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    serve()
