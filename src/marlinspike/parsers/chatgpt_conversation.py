import json
from datetime import datetime, timezone
from typing import Dict, Any, Union, List, Optional
from dateutil import parser as dateparser

def _parse_timestamp(val: Any) -> Optional[datetime]:
    if not val:
        return None
    if isinstance(val, (int, float)):
        t = float(val)
        if t > 5e10:  # Heuristic for millisecond epoch
            t = t / 1000.0
        return datetime.fromtimestamp(t, tz=timezone.utc)
    if isinstance(val, str):
        val = val.strip()
        if not val:
            return None
        try:
            if "." in val:
                t = float(val)
            else:
                t = int(val)
            if t > 5e10:
                t = t / 1000.0
            return datetime.fromtimestamp(t, tz=timezone.utc)
        except ValueError:
            pass
        try:
            if val.endswith("Z"):
                val = val[:-1] + "+00:00"
            return datetime.fromisoformat(val)
        except ValueError:
            pass
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d"):
            try:
                return datetime.strptime(val, fmt).replace(tzinfo=timezone.utc)
            except ValueError:
                pass
    return None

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
                raw_role = str(author.get("role") or "unknown").strip().lower()
                if raw_role in ("user", "human"):
                    role = "User"
                elif raw_role in ("assistant", "ai"):
                    role = "Assistant"
                else:
                    role = raw_role.title()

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
                ts = _parse_timestamp(ts_val)

                model_slug = msg.get("metadata", {}).get("model_slug") or msg.get("model")

                messages.append({
                    "role": role,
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
        created_at = min(valid_dts).isoformat().replace("+00:00", "Z")
        updated_at = max(valid_dts).isoformat().replace("+00:00", "Z")
    else:
        created_at_val = convo.get("create_time")
        if created_at_val:
            dt = _parse_timestamp(created_at_val)
            if dt:
                created_at = dt.isoformat().replace("+00:00", "Z")
        updated_at_val = convo.get("update_time")
        if updated_at_val:
            dt = _parse_timestamp(updated_at_val)
            if dt:
                updated_at = dt.isoformat().replace("+00:00", "Z")

    # Build Frontmatter
    frontmatter = []
    frontmatter.append("---")
    frontmatter.append("source: chatgpt")
    frontmatter.append("source_system: chatgpt")
    frontmatter.append(f"conversation_id: {convo_id}")
    if title:
        frontmatter.append(f"title: {json.dumps(title) if (':' in title or ',' in title or ' ' in title) else title}")
    if model:
        frontmatter.append(f"model: {model}")
    if created_at:
        frontmatter.append(f"created_at: {created_at}")
    if updated_at:
        frontmatter.append(f"updated_at: {updated_at}")
    frontmatter.append("---")
    frontmatter_str = "\n".join(frontmatter)

    # Build Body
    body_parts = []
    display_title = title or f"Conversation {convo_id}"
    body_parts.append(f"# {display_title}\n")

    for msg in messages:
        body_parts.append(f"## {msg['role']}")
        body_parts.append(msg["content"])
        body_parts.append("")

    body_str = "\n".join(body_parts).strip()
    return f"{frontmatter_str}\n\n{body_str}\n"

def parse_chatgpt_conversations(content: Union[str, List[Dict[str, Any]], Dict[str, Any]]) -> Dict[str, str]:
    """
    Parses ChatGPT export JSON structure into canonical Markdown with YAML frontmatter.
    """
    if isinstance(content, str):
        data = json.loads(content)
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
        results[convo_id] = parse_single_conversation(convo_id, convo)

    return results
