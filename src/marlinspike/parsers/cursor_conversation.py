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

def parse_single_conversation(convo_id: str, tab: Dict[str, Any]) -> str:
    title = tab.get("chatTitle") or tab.get("title") or ""

    bubbles = tab.get("bubbles") or tab.get("messages") or []

    # Sort stably chronologically
    parsed_bubbles = []
    for idx, bubble in enumerate(bubbles):
        if not isinstance(bubble, dict):
            continue
        ts_val = bubble.get("timestamp") or bubble.get("createdAt")
        ts = _parse_timestamp(ts_val)
        parsed_bubbles.append((ts, idx, bubble))

    min_aware_dt = datetime.min.replace(tzinfo=timezone.utc)
    parsed_bubbles.sort(key=lambda x: (x[0] or min_aware_dt, x[1]))
    sorted_bubbles = [item[2] for item in parsed_bubbles]

    messages = []
    for bubble in sorted_bubbles:
        raw_role = str(bubble.get("type") or bubble.get("role") or "unknown").strip().lower()
        if raw_role in ("user", "human"):
            role = "User"
        elif raw_role in ("assistant", "ai", "bot"):
            role = "Assistant"
        else:
            role = raw_role.title()

        content_val = bubble.get("rawText") or bubble.get("text") or bubble.get("content") or ""
        content_str = str(content_val).strip()

        ts_val = bubble.get("timestamp") or bubble.get("createdAt")
        ts = _parse_timestamp(ts_val)

        model = bubble.get("model")

        if not content_str and ts is None:
            continue

        messages.append({
            "role": role,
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
        created_at = min(valid_dts).isoformat().replace("+00:00", "Z")
        updated_at = max(valid_dts).isoformat().replace("+00:00", "Z")
    else:
        created_at_val = tab.get("createdAt") or tab.get("timestamp")
        if created_at_val:
            dt = _parse_timestamp(created_at_val)
            if dt:
                created_at = dt.isoformat().replace("+00:00", "Z")
        updated_at_val = tab.get("updatedAt")
        if updated_at_val:
            dt = _parse_timestamp(updated_at_val)
            if dt:
                updated_at = dt.isoformat().replace("+00:00", "Z")

    # Build Frontmatter
    frontmatter = []
    frontmatter.append("---")
    frontmatter.append("source: cursor")
    frontmatter.append("source_system: cursor")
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

def parse_cursor_conversations(content: Union[str, Dict[str, Any], List[Dict[str, Any]]]) -> Dict[str, str]:
    """
    Parses Cursor chat JSON structure into canonical Markdown with YAML frontmatter.
    """
    if isinstance(content, str):
        data = json.loads(content)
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
        results[convo_id] = parse_single_conversation(convo_id, tab)

    return results
