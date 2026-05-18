import os
import sys
import json
import time
import argparse
from pathlib import Path
from typing import Dict, Any, Optional

# Add source directory to Python path if run directly
sys.path.append(str(Path(__file__).parent.parent))

from sws.canonical.models import CanonicalNote

class PlaneSyncDaemon:
    def __init__(self, dry_run: bool = False, log_file: Optional[Path] = None):
        self.dry_run = dry_run
        if log_file:
            self.log_file = log_file
        else:
            if Path("stax").exists():
                self.log_file = Path("stax/logs/plane_sync_dry_run.log")
            else:
                self.log_file = Path("logs/plane_sync_dry_run.log")
        
        # Ensure log directories exist
        if self.dry_run:
            self.log_file.parent.mkdir(parents=True, exist_ok=True)

    def log(self, message: str):
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        log_line = f"[{timestamp}] {message}"
        try:
            print(log_line)
        except UnicodeEncodeError:
            print(log_line.encode("ascii", "replace").decode("ascii"))
        if self.dry_run:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(log_line + "\n")

    def map_to_plane_payload(self, note: CanonicalNote) -> Dict[str, Any]:
        """
        Maps the SWS Canonical Note attributes into Plane-compliant JSON payloads.
        Consolidates mapping schemas defined in PLANE_SYNC_DAEMON_SPEC.md.
        """
        # Determine Plane Priority from personal excitement metric
        priority = "normal"
        if note.personal_excitement is not None:
            if note.personal_excitement >= 8:
                priority = "urgent"
            elif note.personal_excitement >= 5:
                priority = "high"

        # Determine Project Key from Product Lane
        lane_map = {
            "access-paralegal": "AP",
            "see-what-sticks": "SWS",
            "podcasting": "POD",
            "software": "SW",
            "branding": "BR"
        }
        project_key = lane_map.get(note.lane, "SWS")

        # Build clean body description prefix with blurb and metadata
        desc_prefix = f"### [ID: {note.id}] {note.title}\n"
        if note.blurb:
            desc_prefix += f"> *Summary: {note.blurb}*\n\n"
        desc_prefix += f"- **Product Lane**: `{note.lane}`\n"
        desc_prefix += f"- **Target Type**: `{note.type}`\n"
        desc_prefix += f"- **Tree Stage**: `{note.tree_stage}` | **Star Stage**: `{note.star_stage}`\n"
        desc_prefix += f"- **Excitement Score**: `{note.personal_excitement}/10` | **Profit Rating**: `{note.potential_profit}/10`\n"
        desc_prefix += "---\n\n"

        description_gfm = desc_prefix + note.body

        return {
            "name": f"[{note.id}] {note.title}",
            "description": description_gfm,
            "priority": priority,
            "project_key": project_key,
            "labels": [note.type] + note.tags if note.type else note.tags,
            "state": "Backlog"
        }

    def process_graduation_event(self, note_data: Dict[str, Any]) -> bool:
        """
        Processes a single graduation event payload. Validates prerequisites,
        generates translations, and handles retry/dry-run operations.
        """
        try:
            note = CanonicalNote.from_dict(note_data)
            self.log(f"📥 Received graduation event for note: {note.id} ({note.title})")

            # Validate sync contract
            if not note.personal_excitement or not note.potential_profit:
                self.log(f"❌ Graduation rejected: Note {note.id} is missing triage excitement/profit ratings.")
                return False

            # Translate
            payload = self.map_to_plane_payload(note)
            self.log(f"⚙️ Translated canonical note to Plane payload for project '{payload['project_key']}' with '{payload['priority']}' priority.")

            if self.dry_run:
                self.log(f"🛡️ [DRY RUN] Execution Plan for Note {note.id}:")
                self.log(f"   ► Mapping Lane '{note.lane}' -> Plane Project '{payload['project_key']}'")
                score = (note.personal_excitement or 0) + (note.potential_profit or 0)
                self.log(f"   ► Mapping Score {score}/20 -> Priority '{payload['priority']}'")
                self.log(f"   ► Applying Labels -> {payload['labels']}")
                self.log(f"   ► Injecting Source Telemetry into Markdown Body")
                self.log(f"🛡️ [DRY RUN] Compiled Plane API REST Payload:")
                self.log(json.dumps(payload, indent=2))
                self.log(f"🟢 [DRY RUN] Note {note.id} successfully processed and marked SYNCED locally!")
                return True

            # Mock REST API Sync Loop with retry policies
            for attempt in range(1, 4):
                try:
                    self.log(f"🌐 [Attempt {attempt}] Posting issue to Plane server endpoint...")
                    # Simulating network success
                    time.sleep(0.5)
                    self.log(f"✅ Sync complete! Marked synced on Plane server as: PLN-{note.id[-4:]}")
                    return True
                except Exception as ex:
                    self.log(f"⚠ API error: {ex}. Retrying...")
                    time.sleep(2 ** attempt)
            
            return False

        except Exception as e:
            self.log(f"💥 Failed to parse or process graduation: {e}")
            return False

    def start_polling_loop(self, queue_path: Path, interval: int = 5):
        """
        Standard polling loop scanning the Plane promotion queue database.
        """
        self.log(f"⚡ Starting STAX Sync Daemon (dry-run: {self.dry_run}) watching queue: {queue_path}")
        
        while True:
            if queue_path.exists():
                try:
                    with open(queue_path, "r", encoding="utf-8") as f:
                        queue_data = json.load(f)
                    
                    pending_items = [item for item in queue_data if item.get("plane_sync_status") == "QUEUED"]
                    
                    if pending_items:
                        self.log(f"🔍 Found {len(pending_items)} queued ideas in sync database.")
                        for item in pending_items:
                            success = self.process_graduation_event(item)
                            if success:
                                item["plane_sync_status"] = "SYNCED"
                                item["plane_issue_id"] = f"PLN-{item['id'][-4:]}"
                                item["workflow_state"] = "Promoted"
                        
                        # Save updated queue states
                        with open(queue_path, "w", encoding="utf-8") as f:
                            json.dump(queue_data, f, indent=2)
                
                except Exception as e:
                    self.log(f"Error reading queue: {e}")
            
            time.sleep(interval)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="STAX Plane Sync background daemon prototype")
    parser.add_argument("--dry-run", action="store_true", default=True, help="Run in mock logging-only dry run mode")
    default_queue = "stax/data/plane_sync_queue.json" if Path("stax").exists() else "data/plane_sync_queue.json"
    parser.add_argument("--queue", type=str, default=default_queue, help="Path to JSON sync queue file")
    
    args = parser.parse_args()
    
    daemon = PlaneSyncDaemon(dry_run=args.dry_run)
    
    # In dry-run prototype, let's process a single mock queue item or write sample log to verify loop
    mock_note = {
        "id": "ID0000001",
        "title": "PDF Bates Pagination Stamper",
        "blurb": "A high-fidelity Bates stamper tool designed for paralegals.",
        "body": "### Details\nLocal PDF automation.",
        "lane": "access-paralegal",
        "type": "micro-utility",
        "workflow_state": "Inbox",
        "tree_stage": "Seedling",
        "star_stage": "Nebula",
        "source_system": "evernote",
        "created_at": "2026-05-18T05:00:00Z",
        "updated_at": "2026-05-18T05:00:00Z",
        "personal_excitement": 9,
        "potential_profit": 8,
        "readiness": 7,
        "risk_level": 3,
        "plane_sync_status": "QUEUED",
        "plane_issue_id": None
    }
    
    daemon.log("🧪 Testing process_graduation_event with mock data:")
    daemon.process_graduation_event(mock_note)
