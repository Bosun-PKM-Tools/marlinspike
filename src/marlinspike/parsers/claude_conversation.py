import json
from datetime import datetime, timezone
from typing import Dict, Any, Union, List, Optional

def _parse_timestamp(val: Any) -> Optional[datetime]:
    """
    Parses a timestamp val (numeric epoch or ISO string) into a UTC datetime.
    """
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
        # Handle string epoch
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
            # Handle Z suffix for fromisoformat compatibility in Python versions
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

def parse_single_conversation(conversation_id: str, messages: List[Dict[str, Any]], title: Optional[str] = None, model: Optional[str] = None) -> str:
    """
    Parses messages belonging to a single conversation into canonical Markdown + YAML frontmatter.
    """
    # 1. Parse timestamps and sort stably
    parsed_messages = []
    for idx, msg in enumerate(messages):
        ts_val = msg.get("timestamp") or msg.get("created_at")
        ts = _parse_timestamp(ts_val)
        parsed_messages.append((ts, idx, msg))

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
        created_at = min(valid_dts).isoformat().replace("+00:00", "Z")
        updated_at = max(valid_dts).isoformat().replace("+00:00", "Z")

    # 3. Build YAML Frontmatter
    frontmatter = []
    frontmatter.append("---")
    frontmatter.append("source: claude")
    frontmatter.append("source_system: claude")
    frontmatter.append(f"conversation_id: {conversation_id}")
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

    # 4. Build Markdown Body
    body_parts = []
    display_title = title or f"Conversation {conversation_id}"
    body_parts.append(f"# {display_title}\n")
    for msg in sorted_messages:
        raw_role = str(msg.get("role") or msg.get("sender") or "unknown").strip().lower()
        if raw_role in ("user", "human"):
            role = "User"
        elif raw_role in ("assistant", "ai"):
            role = "Assistant"
        else:
            role = raw_role.title()

        content_val = msg.get("content") or msg.get("text") or ""
        if isinstance(content_val, list):
            content_str = " ".join(block.get("text", "") for block in content_val if isinstance(block, dict)).strip()
        else:
            content_str = str(content_val).strip()

        body_parts.append(f"## {role}")
        body_parts.append(content_str)
        body_parts.append("")

    body_str = "\n".join(body_parts).strip()
    return f"{frontmatter_str}\n\n{body_str}\n"

def parse_claude_conversations(content: Union[str, List[Dict[str, Any]]]) -> Dict[str, str]:
    """
    Parses Claude Desktop conversation records (as JSON string or list of dicts)
    into a dictionary of {conversation_id: markdown_content}.
    """
    if isinstance(content, str):
        data = json.loads(content)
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
            results[cid] = parse_single_conversation(cid, messages)
    else:
        # Nested conversations
        for convo in data:
            if not isinstance(convo, dict):
                continue
            cid = str(convo.get("uuid") or convo.get("id") or "unknown").strip()
            title = convo.get("name") or convo.get("title")
            messages = convo.get("chat_messages") or convo.get("messages") or []
            model = convo.get("model")
            results[cid] = parse_single_conversation(cid, messages, title=title, model=model)

    return results
