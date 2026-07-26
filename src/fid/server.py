"""Marlinspike local HTTP server.

Exposes the fid parsing engine as an HTTP API on localhost:4823.

Routes:
  GET  /health                — health check
  POST /parse                 — parse a local file (sync alpha path for md/txt/enex)
  GET  /jobs/{id}             — job status + output
  POST /v1/parser/jobs        — alpha normalized ingest jobs
  GET  /v1/parser/jobs/{id}   — alpha job status + result
  POST /extract-text          — OCR/plain-text extract
  GET  /connectors            — list available format connectors

Run: python -m fid.server
or via Dockerfile CMD.
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from hashlib import sha256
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


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _error(code: str, message: str, retryable: bool, details: dict | None = None) -> dict:
    return {
        "error": {
            "code": code,
            "message": message,
            "retryable": retryable,
            "details": details or {},
        },
        "request_id": f"req_{uuid.uuid4().hex[:8]}",
    }


def _job_dir(job_id: str) -> Path:
    return QUEUE_PATH / job_id


def _job_file(job_id: str) -> Path:
    return _job_dir(job_id) / "job.json"


def _idempotency_file(idempotency_key: str) -> Path:
    digest = sha256(idempotency_key.encode("utf-8")).hexdigest()
    return QUEUE_PATH / "_idempotency" / f"{digest}.json"


def _load_job(job_id: str) -> dict | None:
    job_path = _job_file(job_id)
    if not job_path.exists():
        return None
    return json.loads(job_path.read_text(encoding="utf-8"))


def _save_job(job: dict) -> None:
    job_path = _job_file(job["job_id"])
    job_path.parent.mkdir(parents=True, exist_ok=True)
    job_path.write_text(json.dumps(job, indent=2), encoding="utf-8")


def _extract_markdown_result(text: str) -> dict:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    headings = [line.lstrip("#").strip() for line in lines if line.startswith("#")]
    tags = sorted({part[1:].strip(".,:;!?") for line in lines for part in line.split() if part.startswith("#") and len(part) > 1})
    links = []
    for line in lines:
        if "](" not in line:
            continue
        before, _, rest = line.partition("](")
        label = before.rsplit("[", 1)[-1] if "[" in before else ""
        href = rest.split(")", 1)[0]
        if label and href:
            links.append({"label": label, "href": href})
    return {
        "schema_version": "alpha-v1",
        "markdown": text,
        "entities": [
            {"type": "heading", "value": heading, "confidence": 1.0}
            for heading in headings
        ] + [
            {"type": "tag", "value": tag, "confidence": 1.0}
            for tag in tags
        ] + [
            {"type": "link", "value": link["href"], "label": link["label"], "confidence": 1.0}
            for link in links
        ],
        "warnings": [],
        "stats": {
            "line_count": len(lines),
            "char_count": len(text),
            "heading_count": len(headings),
            "tag_count": len(tags),
            "link_count": len(links),
        },
    }


def _run_local_parse_job(
    job_id: str,
    file_path: Path,
    detected_format: str,
    output_format: str = "markdown",
) -> dict:
    """Synchronously parse a local file into the job queue (alpha e2e path)."""
    job_dir = QUEUE_PATH / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    created_at = _now_iso()
    job: dict = {
        "job_id": job_id,
        "status": "running",
        "file": str(file_path),
        "url": "",
        "format": detected_format,
        "output_format": output_format,
        "created_at": created_at,
        "request_id": f"req_{uuid.uuid4().hex[:8]}",
    }

    if detected_format == "enex":
        from fid.importers.evernote import parse_evernote_enex

        notes, warnings = parse_evernote_enex(file_path)
        out_dir = job_dir / "notes"
        out_dir.mkdir(parents=True, exist_ok=True)
        written = []
        for note in notes:
            title = note.title or "untitled"
            safe = "".join(ch if ch.isalnum() or ch in (" ", "-", "_") else "_" for ch in title).strip() or "untitled"
            target = out_dir / f"{safe}.md"
            target.write_text(f"# {title}\n\n{note.body}\n", encoding="utf-8")
            written.append(str(target))
        job["status"] = "succeeded"
        job["note_count"] = len(written)
        job["output_path"] = str(out_dir)
        job["outputs"] = written
        if warnings:
            job["warnings"] = warnings
        job["completed_at"] = _now_iso()
    elif detected_format in {"markdown", "txt", "html", "csv", "json", "opml"} or file_path.suffix.lower() in {
        ".md", ".markdown", ".txt", ".html", ".htm", ".csv", ".tsv", ".json", ".opml",
    }:
        text = file_path.read_text(encoding="utf-8", errors="replace")
        result = _extract_markdown_result(text)
        output_file = job_dir / "output.md"
        output_file.write_text(text, encoding="utf-8")
        job["status"] = "succeeded"
        job["result"] = result
        job["note_count"] = 1
        job["output_path"] = str(output_file)
        job["completed_at"] = _now_iso()
    else:
        job["status"] = "failed"
        job["error"] = {
            "code": "UNSUPPORTED_CONTENT_TYPE",
            "message": f"local parse does not support format '{detected_format}' yet",
            "retryable": False,
        }
        job["completed_at"] = _now_iso()

    (job_dir / "job.json").write_text(json.dumps(job, indent=2), encoding="utf-8")
    return job


def create_alpha_job(body: dict, header_idempotency_key: str = "") -> tuple[int, dict]:
    idempotency_key = (body.get("idempotency_key") or header_idempotency_key or "").strip()
    if idempotency_key:
        idem_path = _idempotency_file(idempotency_key)
        if idem_path.exists():
            existing = json.loads(idem_path.read_text(encoding="utf-8"))
            job = _load_job(existing["job_id"])
            if job:
                return 202, {
                    "job_id": job["job_id"],
                    "status": job["status"],
                    "request_id": job["request_id"],
                    "created_at": job["created_at"],
                    "idempotent_replay": True,
                }

    ingest = body.get("ingest")
    if not isinstance(ingest, dict):
        return 400, _error("INVALID_INPUT", "ingest object is required", False, {"field": "ingest"})

    content = ingest.get("content")
    if not isinstance(content, dict):
        return 400, _error("INVALID_INPUT", "ingest.content object is required", False, {"field": "ingest.content"})

    mime_type = content.get("mime_type")
    text = content.get("text")
    if mime_type not in {"text/plain", "text/markdown", "application/json"}:
        return 415, _error("UNSUPPORTED_CONTENT_TYPE", f"unsupported mime_type: {mime_type}", False, {"field": "ingest.content.mime_type"})
    if not isinstance(text, str) or not text.strip():
        return 400, _error("INVALID_INPUT", "content.text is required", False, {"field": "ingest.content.text"})

    job_id = f"job_{uuid.uuid4().hex[:16]}"
    request_id = f"req_{uuid.uuid4().hex[:8]}"
    created_at = _now_iso()
    result = _extract_markdown_result(text)
    job = {
        "job_id": job_id,
        "status": "succeeded",
        "result": result,
        "usage": {
            "input_tokens": len(text.split()),
            "output_tokens": len(json.dumps(result).split()),
            "total_tokens": len(text.split()) + len(json.dumps(result).split()),
        },
        "parser_version": "marlinspike-alpha.1",
        "request_id": request_id,
        "created_at": created_at,
        "completed_at": _now_iso(),
        "ingest": ingest,
    }
    _save_job(job)

    if idempotency_key:
        idem_path = _idempotency_file(idempotency_key)
        idem_path.parent.mkdir(parents=True, exist_ok=True)
        idem_path.write_text(json.dumps({"job_id": job_id}, indent=2), encoding="utf-8")

    return 202, {
        "job_id": job_id,
        "status": "queued",
        "request_id": request_id,
        "created_at": created_at,
    }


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
        elif path.startswith("/v1/parser/jobs/"):
            job_id = path.split("/v1/parser/jobs/", 1)[1]
            self._alpha_job_status(job_id)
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
        if path == "/v1/parser/jobs":
            self._handle_alpha_job()
        elif path == "/parse":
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

        if url and not file_path:
            _json(self, 501, {"error": "url parse not implemented in alpha; provide local 'file'"})
            return

        path = Path(str(file_path))
        if not path.exists() or not path.is_file():
            _json(self, 400, {"error": f"file not found: {file_path}"})
            return

        job_id = str(uuid.uuid4())
        detected = fmt if fmt != "auto" else _detect_format(str(path))
        try:
            job = _run_local_parse_job(
                job_id=job_id,
                file_path=path,
                detected_format=detected,
                output_format=output_format,
            )
        except Exception as exc:  # noqa: BLE001
            _json(self, 500, {"error": str(exc), "job_id": job_id})
            return

        _json(self, 202, {
            "job_id": job_id,
            "status": job["status"],
            "format_detected": job["format"],
            "output_path": job.get("output_path"),
            "note_count": job.get("note_count"),
        })

    def _handle_alpha_job(self) -> None:
        body = _read_body(self)
        status_code, payload = create_alpha_job(
            body,
            header_idempotency_key=self.headers.get("Idempotency-Key", ""),
        )
        _json(self, status_code, payload)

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

    def _alpha_job_status(self, job_id: str) -> None:
        job = _load_job(job_id)
        if not job:
            payload = _error("JOB_NOT_FOUND", "unknown job_id", False, {"job_id": job_id})
            payload["job_id"] = job_id
            _json(self, 404, payload)
            return
        _json(self, 200, {
            "job_id": job["job_id"],
            "status": job["status"],
            "result": job.get("result"),
            "usage": job.get("usage"),
            "parser_version": job.get("parser_version"),
            "request_id": job.get("request_id"),
            "completed_at": job.get("completed_at"),
        })


def serve(host: str = "0.0.0.0", port: int = PORT) -> None:
    for p in (DATA_PATH, OUT_PATH, QUEUE_PATH, LOG_PATH):
        p.mkdir(parents=True, exist_ok=True)
    server = HTTPServer((host, port), MarlinHandler)
    print(f"[marlinspike] serving on http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    serve()
