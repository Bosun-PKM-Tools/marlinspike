"""In-memory import shape.

The durable note is UTF-8 CommonMark with YAML frontmatter. This dataclass is a
transfer object for importers. It is not a second vault. See
`marlinspike.canonical.contract`.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional, Any, Dict, List

@dataclass
class CanonicalProperty:
    name: str
    value: Any
    field_type: str  # 'text', 'number', 'url', 'rating', 'checkbox'

@dataclass
class CanonicalTag:
    name: str

@dataclass
class CanonicalAttachment:
    md5: str
    mime_type: str
    filename: str
    data: bytes = b""

@dataclass
class CanonicalNote:
    id: str
    title: str
    body: str
    created_at: str
    updated_at: str
    source_system: str
    lane: Optional[str] = None
    type: Optional[str] = None
    tags: List[str] = field(default_factory=list)
    blurb: Optional[str] = None
    workflow_state: str = "Inbox"
    tree_stage: str = "Seedling"
    star_stage: str = "Nebula"
    personal_excitement: Optional[int] = None
    potential_profit: Optional[int] = None
    readiness: Optional[int] = None
    risk_level: Optional[int] = None
    plane_sync_status: str = "NOT_ELIGIBLE"
    plane_issue_id: Optional[str] = None
    properties: Dict[str, CanonicalProperty] = field(default_factory=dict)
    attachments: List[CanonicalAttachment] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "body": self.body,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "source_system": self.source_system,
            "lane": self.lane,
            "type": self.type,
            "tags": self.tags,
            "blurb": self.blurb,
            "workflow_state": self.workflow_state,
            "tree_stage": self.tree_stage,
            "star_stage": self.star_stage,
            "personal_excitement": self.personal_excitement,
            "potential_profit": self.potential_profit,
            "readiness": self.readiness,
            "risk_level": self.risk_level,
            "plane_sync_status": self.plane_sync_status,
            "plane_issue_id": self.plane_issue_id,
            "properties": {k: {"name": v.name, "value": v.value, "field_type": v.field_type} for k, v in self.properties.items()},
            "attachments": [
                {
                    "md5": a.md5,
                    "mime_type": a.mime_type,
                    "filename": a.filename
                } for a in self.attachments
            ]
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> CanonicalNote:
        note = cls(
            id=data["id"],
            title=data["title"],
            body=data["body"],
            created_at=data["created_at"],
            updated_at=data["updated_at"],
            source_system=data["source_system"],
            lane=data.get("lane"),
            type=data.get("type"),
            tags=data.get("tags", []),
            blurb=data.get("blurb"),
            workflow_state=data.get("workflow_state", "Inbox"),
            tree_stage=data.get("tree_stage", "Seedling"),
            star_stage=data.get("star_stage", "Nebula"),
            personal_excitement=data.get("personal_excitement"),
            potential_profit=data.get("potential_profit"),
            readiness=data.get("readiness"),
            risk_level=data.get("risk_level"),
            plane_sync_status=data.get("plane_sync_status", "NOT_ELIGIBLE"),
            plane_issue_id=data.get("plane_issue_id"),
        )
        for k, v in data.get("properties", {}).items():
            note.properties[k] = CanonicalProperty(
                name=v["name"],
                value=v["value"],
                field_type=v["field_type"]
            )
        for a in data.get("attachments", []):
            note.attachments.append(
                CanonicalAttachment(
                    md5=a["md5"],
                    mime_type=a["mime_type"],
                    filename=a["filename"]
                )
            )
        return note
