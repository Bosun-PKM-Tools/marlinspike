import json
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Union, List, Optional

logger = logging.getLogger("marlinspike.parsers.claude_conversation")

from marlinspike.parsers.conversation_common import (
    NORMALIZED_ROLE_STRATEGY,
    build_output_path,
    detect_files_created,
    detect_products,
    detect_repositories,
    normalize_role,
    parse_timestamp,
    to_iso_z,
)

def extract_claude_artifacts(convo: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Scan a raw Claude conversation dict for message-level `attachments`/
    `files` carrying `extracted_content` -- Claude's export format embeds the
    extracted text of uploaded documents directly in the JSON, so unlike
    ChatGPT's asset pointers this resolves with no separate byte lookup.

    Returns a list of {filename, mime_type, data} dicts ready to become
    CanonicalAttachment objects. Pure function, no I/O.
    """
    artifacts: List[Dict[str, Any]] = []
    if not isinstance(convo, dict):
        return artifacts

    messages = convo.get("chat_messages") or convo.get("messages") or []
    if not isinstance(messages, list):
        return artifacts

    for msg in messages:
        if not isinstance(msg, dict):
            continue
        for key in ("attachments", "files"):
            entries = msg.get(key)
            if not isinstance(entries, list):
                continue
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                extracted = entry.get("extracted_content")
                if not extracted:
                    continue
                filename = entry.get("file_name") or entry.get("name") or "attachment.txt"
                artifacts.append({
                    "filename": filename,
                    "mime_type": "text/plain",
                    "data": str(extracted).encode("utf-8"),
                })

    return artifacts


def parse_single_conversation(conversation_id: str, messages: List[Dict[str, Any]], title: Optional[str] = None, model: Optional[str] = None) -> str:
    """
    Parses messages belonging to a single conversation into canonical Markdown + YAML frontmatter.
    """
    # 1. Parse timestamps and sort stably
    parsed_messages = []
    for idx, msg in enumerate(messages):
        ts_val = msg.get("timestamp") or msg.get("created_at")
        ts = parse_timestamp(ts_val)
        native_role, normalized_role = normalize_role(msg.get("role") or msg.get("sender"))
        content_val = msg.get("content") or msg.get("text") or ""
        if isinstance(content_val, list):
            content_str = " ".join(block.get("text", "") for block in content_val if isinstance(block, dict)).strip()
        else:
            content_str = str(content_val).strip()
        parsed_messages.append((ts, idx, msg))
        msg["_native_role"] = native_role
        msg["_normalized_role"] = normalized_role
        msg["_content_str"] = content_str
        msg["_timestamp_dt"] = ts

    # Stably sort: messages with timestamps are sorted chronologically,
    # fallback to their original index. Use offset-aware datetime.min for compatibility.
    min_aware_dt = datetime.min.replace(tzinfo=timezone.utc)
    parsed_messages.sort(key=lambda x: (x[0] or min_aware_dt, x[1]))
    sorted_messages = [item[2] for item in parsed_messages]

    # 2. Extract model and timestamps
    if not model:
        for msg in sorted_messages:
            if msg.get("model"):
                model = str(msg["model"]).strip()
                break

    valid_dts = [ts for ts, _, _ in parsed_messages if ts is not None]
    created_at = None
    updated_at = None
    if valid_dts:
        created_at = to_iso_z(min(valid_dts))
        updated_at = to_iso_z(max(valid_dts))

    # 3. Build YAML Frontmatter
    text_blobs = [m.get("_content_str", "") for m in sorted_messages]
    repositories_touched = detect_repositories(text_blobs)
    product_names_mentioned = detect_products([title or "", *text_blobs])
    scripts_or_files_created = detect_files_created(text_blobs)
    default_output_path, split_reason = build_output_path("claude", conversation_id, title or "", text_blobs)

    frontmatter = []
    frontmatter.append("---")
    frontmatter.append("source: claude")
    frontmatter.append("source_system: claude")
    frontmatter.append("source_application: Claude")
    frontmatter.append(f"conversation_id: {conversation_id}")
    if title:
        frontmatter.append(f"title: {json.dumps(title)}")
    if model:
        frontmatter.append(f"model: {json.dumps(model)}")
    if created_at:
        frontmatter.append(f"created_at: {created_at}")
    if updated_at:
        frontmatter.append(f"updated_at: {updated_at}")
    frontmatter.append(f"repositories_touched: {json.dumps(repositories_touched)}")
    frontmatter.append(f"product_names_mentioned: {json.dumps(product_names_mentioned)}")
    frontmatter.append(f"scripts_or_files_created: {json.dumps(scripts_or_files_created)}")
    frontmatter.append(f"default_output_path: {json.dumps(default_output_path)}")
    frontmatter.append(f"topic_branch_split: {split_reason}")
    frontmatter.append(f"split_detected: {'true' if split_reason != 'none' else 'false'}")
    frontmatter.append(f"normalized_role_strategy: {NORMALIZED_ROLE_STRATEGY}")
    frontmatter.append("---")
    frontmatter_str = "\n".join(frontmatter)

    # 4. Build Markdown Body
    body_parts = []
    display_title = title or f"Conversation {conversation_id}"
    body_parts.append(f"# {display_title}\n")
    if created_at:
        body_parts.append(f"_conversation_start: {created_at}_")
    if updated_at:
        body_parts.append(f"_conversation_end: {updated_at}_")
    if created_at or updated_at:
        body_parts.append("")
    for msg in sorted_messages:
        body_parts.append(f"## {msg.get('_native_role')} (normalized: {msg.get('_normalized_role')})")
        ts = to_iso_z(msg.get("_timestamp_dt"))
        if ts:
            body_parts.append(f"_timestamp: {ts}_")
        body_parts.append(msg.get("_content_str", ""))
        body_parts.append("")

    body_str = "\n".join(body_parts).strip()
    return f"{frontmatter_str}\n\n{body_str}\n"

def parse_claude_conversations(content: Union[str, List[Dict[str, Any]]]) -> Dict[str, str]:
    """
    Parses Claude Desktop conversation records (as JSON string or list of dicts)
    into a dictionary of {conversation_id: markdown_content}.
    """
    if isinstance(content, str):
        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in Claude export: {exc}") from exc
    else:
        data = content

    if not isinstance(data, list):
        raise ValueError("Input conversation data must be a list of records or conversations.")

    # Check if this is a flat list of message records or a list of conversations
    is_flat_messages = False
    if data and isinstance(data, list) and isinstance(data[0], dict):
        first_item = data[0]
        if "conversation_id" in first_item:
            is_flat_messages = True

    results: Dict[str, str] = {}
    if is_flat_messages:
        # Group flat messages by conversation_id
        grouped: Dict[str, List[Dict[str, Any]]] = {}
        for msg in data:
            if not isinstance(msg, dict):
                continue
            cid = str(msg.get("conversation_id") or "unknown").strip()
            grouped.setdefault(cid, []).append(msg)
        for cid, messages in grouped.items():
            try:
                results[cid] = parse_single_conversation(cid, messages)
            except Exception as e:
                logger.warning(f"Skipped malformed Claude conversation '{cid}': {e}")
    else:
        # Nested conversations
        for convo in data:
            if not isinstance(convo, dict):
                continue
            cid = str(convo.get("uuid") or convo.get("id") or "unknown").strip()
            title = convo.get("name") or convo.get("title")
            messages = convo.get("chat_messages") or convo.get("messages") or []
            model = convo.get("model")
            try:
                results[cid] = parse_single_conversation(cid, messages, title=title, model=model)
            except Exception as e:
                logger.warning(f"Skipped malformed Claude conversation '{cid}': {e}")

    return results
