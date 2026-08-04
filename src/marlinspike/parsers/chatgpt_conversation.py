import json
import logging
from typing import Dict, Any, Union, List

logger = logging.getLogger("marlinspike.parsers.chatgpt_conversation")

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

_ASSET_CONTENT_TYPES = {
    "image_asset_pointer": "image",
    "audio_asset_pointer": "audio",
    "video_container_asset_pointer": "video",
}


def extract_chatgpt_artifact_refs(convo: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Scan a raw ChatGPT conversation dict for referenced uploaded/generated
    file artifacts: image/audio/video asset pointers embedded in message
    content, and message-level `metadata.attachments` entries.

    Returns a list of {id, name, mime_type, kind} refs. This is a pure
    function -- no I/O, no zip access -- resolving these ids to actual bytes
    happens at the adapter layer, which has access to the export bundle.
    """
    refs: List[Dict[str, Any]] = []
    seen_ids = set()

    mapping = convo.get("mapping") if isinstance(convo, dict) else None
    if not isinstance(mapping, dict):
        return refs

    for node in mapping.values():
        if not isinstance(node, dict):
            continue
        msg = node.get("message")
        if not isinstance(msg, dict):
            continue

        content_obj = msg.get("content")
        if isinstance(content_obj, dict):
            content_type = content_obj.get("content_type")
            kind = _ASSET_CONTENT_TYPES.get(content_type)
            if kind:
                pointer = content_obj.get("asset_pointer") or ""
                file_id = pointer.split("file-service://", 1)[-1] if "file-service://" in pointer else pointer
                if file_id and file_id not in seen_ids:
                    seen_ids.add(file_id)
                    refs.append({"id": file_id, "name": None, "mime_type": None, "kind": kind})

        metadata = msg.get("metadata")
        if isinstance(metadata, dict):
            attachments = metadata.get("attachments")
            if isinstance(attachments, list):
                for att in attachments:
                    if not isinstance(att, dict):
                        continue
                    att_id = att.get("id")
                    if not att_id or att_id in seen_ids:
                        continue
                    seen_ids.add(att_id)
                    refs.append({
                        "id": att_id,
                        "name": att.get("name"),
                        "mime_type": att.get("mime_type") or att.get("mimeType"),
                        "kind": "file",
                    })

    return refs


def parse_single_conversation(convo_id: str, convo: Dict[str, Any]) -> str:
    title = convo.get("title") or ""

    # Walk active path starting from root nodes (no parent or parent not in mapping)
    mapping = convo.get("mapping") or {}
    roots = []
    for node_id, node in mapping.items():
        if not isinstance(node, dict):
            continue
        parent_id = node.get("parent")
        if not parent_id or parent_id not in mapping:
            roots.append(node_id)

    messages = []
    for root_id in roots:
        current_id = root_id
        while current_id:
            node = mapping.get(current_id)
            if not node or not isinstance(node, dict):
                break

            msg = node.get("message")
            if msg and isinstance(msg, dict):
                author = msg.get("author") or {}
                native_role, normalized_role = normalize_role(author.get("role") or "unknown")

                content_obj = msg.get("content") or {}
                parts = content_obj.get("parts") or []

                content_parts = []
                for p in parts:
                    if p is not None:
                        if isinstance(p, dict):
                            if "text" in p:
                                content_parts.append(str(p["text"]))
                            else:
                                content_parts.append(json.dumps(p))
                        else:
                            content_parts.append(str(p))
                
                content_str = "\n".join(content_parts).strip()

                ts_val = msg.get("create_time")
                ts = parse_timestamp(ts_val)

                model_slug = msg.get("metadata", {}).get("model_slug") or msg.get("model")

                messages.append({
                    "native_role": native_role,
                    "normalized_role": normalized_role,
                    "content": content_str,
                    "timestamp_dt": ts,
                    "model": model_slug
                })

            children = node.get("children") or []
            current_id = children[-1] if children else None

    # Extract model and timestamps
    model = convo.get("model")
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
        created_at_val = convo.get("create_time")
        if created_at_val:
            dt = parse_timestamp(created_at_val)
            if dt:
                created_at = to_iso_z(dt)
        updated_at_val = convo.get("update_time")
        if updated_at_val:
            dt = parse_timestamp(updated_at_val)
            if dt:
                updated_at = to_iso_z(dt)

    # Build Frontmatter
    text_blobs = [m.get("content", "") for m in messages]
    repositories_touched = detect_repositories(text_blobs)
    product_names_mentioned = detect_products([title or "", *text_blobs])
    scripts_or_files_created = detect_files_created(text_blobs)
    default_output_path, split_reason = build_output_path("chatgpt", convo_id, title or "", text_blobs)

    frontmatter = []
    frontmatter.append("---")
    frontmatter.append("source: chatgpt")
    frontmatter.append("source_system: chatgpt")
    frontmatter.append("source_application: ChatGPT")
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

def parse_chatgpt_conversations(content: Union[str, List[Dict[str, Any]], Dict[str, Any]]) -> Dict[str, str]:
    """
    Parses ChatGPT export JSON structure into canonical Markdown with YAML frontmatter.
    """
    if isinstance(content, str):
        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in ChatGPT export: {exc}") from exc
    else:
        data = content

    if isinstance(data, dict):
        convo_list = data.get("conversations") or data.get("chats") or [data]
    elif isinstance(data, list):
        convo_list = data
    else:
        return {}

    results = {}
    for convo in convo_list:
        if not isinstance(convo, dict):
            continue
        convo_id = convo.get("id") or convo.get("conversation_id")
        if not convo_id:
            continue
        convo_id = str(convo_id)
        try:
            results[convo_id] = parse_single_conversation(convo_id, convo)
        except Exception as e:
            logger.warning(f"Skipped malformed ChatGPT conversation '{convo_id}': {e}")

    return results
