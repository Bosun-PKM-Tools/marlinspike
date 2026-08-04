import json
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Union, List

logger = logging.getLogger("marlinspike.parsers.cursor_conversation")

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

def parse_single_conversation(convo_id: str, tab: Dict[str, Any]) -> str:
    title = tab.get("chatTitle") or tab.get("title") or ""

    bubbles = tab.get("bubbles") or tab.get("messages") or []

    # Sort stably chronologically
    parsed_bubbles = []
    for idx, bubble in enumerate(bubbles):
        if not isinstance(bubble, dict):
            continue
        ts_val = bubble.get("timestamp") or bubble.get("createdAt")
        ts = parse_timestamp(ts_val)
        parsed_bubbles.append((ts, idx, bubble))

    min_aware_dt = datetime.min.replace(tzinfo=timezone.utc)
    parsed_bubbles.sort(key=lambda x: (x[0] or min_aware_dt, x[1]))
    sorted_bubbles = [item[2] for item in parsed_bubbles]

    messages = []
    for bubble in sorted_bubbles:
        native_role, normalized_role = normalize_role(bubble.get("type") or bubble.get("role") or "unknown")

        content_val = bubble.get("rawText") or bubble.get("text") or bubble.get("content") or ""
        content_str = str(content_val).strip()

        ts_val = bubble.get("timestamp") or bubble.get("createdAt")
        ts = parse_timestamp(ts_val)

        model = bubble.get("model")

        if not content_str and ts is None:
            continue

        messages.append({
            "native_role": native_role,
            "normalized_role": normalized_role,
            "content": content_str,
            "timestamp_dt": ts,
            "model": model
        })

    # Extract model and timestamps
    model = tab.get("model")
    if not model:
        for m in reversed(messages):
            if m.get("model"):
                model = str(m["model"]).strip()
                break

    valid_dts = [m["timestamp_dt"] for m in messages if m["timestamp_dt"] is not None]
    created_at = None
    updated_at = None
    if valid_dts:
        created_at = to_iso_z(min(valid_dts))
        updated_at = to_iso_z(max(valid_dts))
    else:
        created_at_val = tab.get("createdAt") or tab.get("timestamp")
        if created_at_val:
            dt = parse_timestamp(created_at_val)
            if dt:
                created_at = to_iso_z(dt)
        updated_at_val = tab.get("updatedAt")
        if updated_at_val:
            dt = parse_timestamp(updated_at_val)
            if dt:
                updated_at = to_iso_z(dt)

    # Build Frontmatter
    text_blobs = [m.get("content", "") for m in messages]
    repositories_touched = detect_repositories(text_blobs)
    product_names_mentioned = detect_products([title or "", *text_blobs])
    scripts_or_files_created = detect_files_created(text_blobs)
    default_output_path, split_reason = build_output_path("cursor", convo_id, title or "", text_blobs)

    frontmatter = []
    frontmatter.append("---")
    frontmatter.append("source: cursor")
    frontmatter.append("source_system: cursor")
    frontmatter.append("source_application: Cursor")
    frontmatter.append(f"conversation_id: {convo_id}")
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

    # Build Body
    body_parts = []
    display_title = title or f"Conversation {convo_id}"
    body_parts.append(f"# {display_title}\n")
    if created_at:
        body_parts.append(f"_conversation_start: {created_at}_")
    if updated_at:
        body_parts.append(f"_conversation_end: {updated_at}_")
    if created_at or updated_at:
        body_parts.append("")

    for msg in messages:
        body_parts.append(f"## {msg['native_role']} (normalized: {msg['normalized_role']})")
        ts = to_iso_z(msg.get("timestamp_dt"))
        if ts:
            body_parts.append(f"_timestamp: {ts}_")
        body_parts.append(msg["content"])
        body_parts.append("")

    body_str = "\n".join(body_parts).strip()
    return f"{frontmatter_str}\n\n{body_str}\n"

def parse_cursor_conversations(content: Union[str, Dict[str, Any], List[Dict[str, Any]]]) -> Dict[str, str]:
    """
    Parses Cursor chat JSON structure into canonical Markdown with YAML frontmatter.
    """
    if isinstance(content, str):
        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in Cursor export: {exc}") from exc
    else:
        data = content

    if isinstance(data, dict):
        if "tabs" in data:
            tabs = data["tabs"]
        elif "bubbles" in data or "messages" in data or "tabId" in data or "id" in data:
            tabs = [data]
        else:
            tabs = []
    elif isinstance(data, list):
        tabs = data
    else:
        return {}

    results = {}
    for index, tab in enumerate(tabs):
        if not isinstance(tab, dict):
            continue
        convo_id = tab.get("tabId") or tab.get("id")
        if not convo_id:
            convo_id = f"cursor-convo-{index}"
        
        convo_id = str(convo_id)
        try:
            results[convo_id] = parse_single_conversation(convo_id, tab)
        except Exception as e:
            logger.warning(f"Skipped malformed Cursor tab '{convo_id}': {e}")

    return results
