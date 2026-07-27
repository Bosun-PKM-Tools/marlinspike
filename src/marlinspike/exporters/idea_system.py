"""
Exporter: idea-system intake API

Converts CanonicalNote objects into HTTP POST payloads for the idea-system
intake API (default port 8765 on Sparky). Defaults to dry-run mode — no
network requests are made unless IDEA_SYSTEM_API and IDEA_SYSTEM_TOKEN env
vars are set and --live is explicitly requested.

Install marlinspike as an editable package on the host running idea-system:
    pip install -e /path/to/marlinspike

Then import directly:
    from marlinspike.exporters.idea_system import push_notes_to_idea_system

See docs/IDEA_SYSTEM_INTEGRATION.md for the full setup guide.
"""

import json
import logging
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import List, Optional

from marlinspike.canonical.models import CanonicalNote

logger = logging.getLogger("marlinspike.exporters.idea_system")

INTAKE_ENDPOINT = "/intake"


@dataclass
class PushResult:
    note_id: str
    title: str
    success: bool
    status_code: Optional[int] = None
    error: Optional[str] = None


def _build_payload(note: CanonicalNote) -> dict:
    """Maps a CanonicalNote to the idea-system /intake JSON schema."""
    # Combine title + body so the enrichment pipeline has full context.
    content_parts = [note.title]
    if note.body and note.body.strip():
        content_parts.append(note.body.strip())
    content = "\n\n".join(content_parts)

    payload = {
        "content": content,
        "title": note.title,
        "source": f"marlinspike/{note.source_system}",
        "content_type": "text",
    }

    if note.tags:
        payload["tags"] = note.tags
    if note.lane:
        payload["lane"] = note.lane

    # Pass through scored fields if they were set during triage — the
    # idea-system enrichment pipeline can skip re-scoring fields that
    # already have values.
    metadata = {}
    if note.personal_excitement is not None:
        metadata["personal_excitement"] = note.personal_excitement
    if note.potential_profit is not None:
        metadata["potential_profit"] = note.potential_profit
    if note.readiness is not None:
        metadata["readiness"] = note.readiness
    if note.risk_level is not None:
        metadata["risk_level"] = note.risk_level
    if note.workflow_state:
        metadata["workflow_state"] = note.workflow_state
    if metadata:
        payload["metadata"] = metadata

    return payload


def _post_one(api_base: str, token: str, note: CanonicalNote) -> PushResult:
    url = api_base.rstrip("/") + INTAKE_ENDPOINT
    payload = _build_payload(note)
    body = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return PushResult(
                note_id=note.id,
                title=note.title,
                success=True,
                status_code=resp.status,
            )
    except urllib.error.HTTPError as e:
        return PushResult(
            note_id=note.id,
            title=note.title,
            success=False,
            status_code=e.code,
            error=str(e.reason),
        )
    except Exception as e:
        return PushResult(
            note_id=note.id,
            title=note.title,
            success=False,
            error=str(e),
        )


def push_notes_to_idea_system(
    notes: List[CanonicalNote],
    *,
    live: bool = False,
    api_base: Optional[str] = None,
    token: Optional[str] = None,
) -> List[PushResult]:
    """
    Push a list of CanonicalNotes to the idea-system intake API.

    Args:
        notes:    Notes to push (typically the output of parse_evernote_enex
                  or load_notes_from_json after a migrate + triage pass).
        live:     Must be True to make real HTTP requests. Defaults to False
                  (dry-run: logs payloads, no network calls).
        api_base: Base URL of the idea-system API, e.g.
                  "http://192.168.0.176:8765". Falls back to the
                  IDEA_SYSTEM_API environment variable.
        token:    Bearer token for the intake API. Falls back to the
                  IDEA_SYSTEM_TOKEN environment variable.

    Returns:
        List of PushResult — one per note. Inspect .success and .error for
        per-note outcomes.
    """
    resolved_api = api_base or os.environ.get("IDEA_SYSTEM_API", "")
    resolved_token = token or os.environ.get("IDEA_SYSTEM_TOKEN", "")

    if not live:
        logger.info("[DRY RUN] idea-system push — no requests will be made.")
        results = []
        for note in notes:
            payload = _build_payload(note)
            logger.info(
                "[DRY RUN] Would POST %s%s — note '%s' (%s): %s",
                resolved_api or "<IDEA_SYSTEM_API not set>",
                INTAKE_ENDPOINT,
                note.title,
                note.id,
                json.dumps(payload, indent=2),
            )
            results.append(
                PushResult(note_id=note.id, title=note.title, success=True)
            )
        return results

    # Live path — validate credentials first so we fail fast before any requests.
    if not resolved_api:
        raise EnvironmentError(
            "IDEA_SYSTEM_API is not set. Pass api_base= or set the env var "
            "to the idea-system server URL (e.g. http://192.168.0.176:8765)."
        )
    if not resolved_token:
        raise EnvironmentError(
            "IDEA_SYSTEM_TOKEN is not set. Pass token= or set the env var "
            "to the INTAKE_TOKEN value from idea-system's ops/.env."
        )

    results = []
    for note in notes:
        result = _post_one(resolved_api, resolved_token, note)
        if result.success:
            logger.info(
                "✅ Pushed '%s' (%s) → HTTP %s", note.title, note.id, result.status_code
            )
        else:
            logger.warning(
                "❌ Failed '%s' (%s) → %s %s",
                note.title,
                note.id,
                result.status_code or "",
                result.error or "",
            )
        results.append(result)

    return results
