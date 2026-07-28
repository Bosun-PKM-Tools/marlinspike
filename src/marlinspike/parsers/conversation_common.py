import re
from datetime import datetime, timezone
from typing import Any, Iterable, List, Optional, Tuple

NORMALIZED_ROLE_STRATEGY = "preserve-native-role-plus-normalized-user-assistant-v1"

_KNOWN_PRODUCTS = {
    "marlinspike": "Marlinspike",
    "freenext": "FreENEXt",
    "claude": "Claude",
    "chatgpt": "ChatGPT",
    "cursor": "Cursor",
}


def parse_timestamp(value: Any) -> Optional[datetime]:
    if not value:
        return None
    if isinstance(value, (int, float)):
        t = float(value)
        if t > 5e10:
            t = t / 1000.0
        return datetime.fromtimestamp(t, tz=timezone.utc)
    if isinstance(value, str):
        candidate = value.strip()
        if not candidate:
            return None
        try:
            t = float(candidate) if "." in candidate else int(candidate)
            if t > 5e10:
                t = t / 1000.0
            return datetime.fromtimestamp(t, tz=timezone.utc)
        except ValueError:
            pass
        try:
            if candidate.endswith("Z"):
                candidate = candidate[:-1] + "+00:00"
            parsed = datetime.fromisoformat(candidate)
            if parsed.tzinfo is None:
                return parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(timezone.utc)
        except ValueError:
            pass
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d"):
            try:
                return datetime.strptime(candidate, fmt).replace(tzinfo=timezone.utc)
            except ValueError:
                pass
    return None


def to_iso_z(value: Optional[datetime]) -> Optional[str]:
    if value is None:
        return None
    dt = value.astimezone(timezone.utc)
    return dt.isoformat().replace("+00:00", "Z")


def normalize_role(raw_role: Any) -> Tuple[str, str]:
    native = str(raw_role or "unknown").strip() or "unknown"
    lowered = native.lower()
    if lowered in ("user", "human"):
        return native, "User"
    if lowered in ("assistant", "ai", "bot"):
        return native, "Assistant"
    return native, native.title()


def sanitize_slug(value: str, fallback: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", (value or "").strip().lower()).strip("-._")
    return cleaned[:120] if cleaned else fallback


def detect_repositories(texts: Iterable[str]) -> List[str]:
    found: List[str] = []
    excluded_owners = {"src", "docs", "tests", "parsers", "scripts", "app", "lib", "data", "ops"}
    branch_prefixes = ("feat/", "fix/", "chore/", "refactor/", "ops/", "ingest/")

    def _append_repo(candidate: str) -> None:
        repo = candidate.strip().strip(".,;:)]}")
        if not repo or repo in found:
            return
        if repo.lower().startswith(("http", "c:")):
            return
        if repo.count("/") != 1:
            return
        if repo.lower().startswith(branch_prefixes):
            return
        owner, name = repo.split("/", 1)
        if owner.lower() in excluded_owners or name.lower() in excluded_owners:
            return
        if "." in owner or "." in name:
            return
        found.append(repo)

    for text in texts:
        if not text:
            continue
        for match in re.findall(r"github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)", text, flags=re.IGNORECASE):
            _append_repo(match)
        for match in re.findall(r"\b([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)\b", text):
            _append_repo(match)
    return found


def detect_products(texts: Iterable[str]) -> List[str]:
    products: List[str] = []
    lowered_blobs = [t.lower() for t in texts if t]
    for needle, canonical in _KNOWN_PRODUCTS.items():
        if any(needle in blob for blob in lowered_blobs):
            products.append(canonical)
    for text in texts:
        if not text:
            continue
        for match in re.findall(r"(?:product|app|tool|project)\s*[:\-]\s*([A-Za-z][A-Za-z0-9+_.-]{1,40})", text, flags=re.IGNORECASE):
            candidate = match.strip().strip(".,;:)]}")
            if candidate and candidate not in products:
                products.append(candidate)
    return products


def detect_files_created(texts: Iterable[str]) -> List[str]:
    files: List[str] = []
    for text in texts:
        if not text:
            continue
        for match in re.findall(
            r"(?:create(?:d)?|add(?:ed)?|write(?:s|n)?)\s+(?:file\s+)?([A-Za-z0-9_./\\-]+\.[A-Za-z0-9]{1,8})",
            text,
            flags=re.IGNORECASE,
        ):
            candidate = match.strip().strip(".,;:)]}")
            candidate = candidate.replace("\\", "/")
            if candidate and candidate not in files:
                files.append(candidate)
    return files


def build_output_path(source: str, conversation_id: str, title: str, texts: Iterable[str]) -> Tuple[str, str]:
    blobs: List[str] = [title] if title else []
    blobs.extend([t for t in texts if t])
    combined = "\n".join(blobs)

    branch_match = re.search(r"\b((?:feat|fix|chore|refactor|ops|ingest)/[a-z0-9][a-z0-9-]*)\b", combined)
    if branch_match:
        split = sanitize_slug(branch_match.group(1), "branch")
        return f"{source}/{split}/{sanitize_slug(conversation_id, 'conversation')}.md", "branch"

    topic_match = re.search(r"(?:topic|subject)\s*[:\-]\s*([A-Za-z0-9 _-]{3,60})", combined, flags=re.IGNORECASE)
    if topic_match:
        split = sanitize_slug(topic_match.group(1), "topic")
        return f"{source}/{split}/{sanitize_slug(conversation_id, 'conversation')}.md", "topic"

    return f"{source}/{sanitize_slug(conversation_id, 'conversation')}.md", "none"
