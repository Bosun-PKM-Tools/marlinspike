import os
import sys
import json
import time
import argparse
from pathlib import Path
from typing import Dict, Any, Optional

# Add source directory to Python path if run directly
sys.path.append(str(Path(__file__).parent.parent))

from marlinspike.canonical.models import CanonicalNote

class PlaneSyncDaemon:
    def __init__(self, dry_run: bool = True, log_file: Optional[Path] = None):
        self.dry_run = dry_run
        if log_file:
            self.log_file = log_file
        else:
            self.log_file = Path("logs/plane_sync_dry_run.log") if self.dry_run else Path("logs/plane_sync.log")
        
        # Ensure log directories exist
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        self._project_id_map = {}

    def log(self, message: str):
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        log_line = f"[{timestamp}] {message}"
        try:
            print(log_line)
        except UnicodeEncodeError:
            print(log_line.encode("ascii", "replace").decode("ascii"))
        
        # Write to log file
        try:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(log_line + "\n")
        except Exception:
            pass

    def validate_credentials(self) -> bool:
        if self.dry_run:
            return True
        self.api_token = os.environ.get("PLANE_API_TOKEN")
        self.workspace_slug = os.environ.get("PLANE_WORKSPACE_SLUG")
        self.api_host = os.environ.get("PLANE_API_HOST", "https://api.plane.so").rstrip("/")
        
        if not self.api_token or not self.workspace_slug:
            missing = []
            if not self.api_token: missing.append("PLANE_API_TOKEN")
            if not self.workspace_slug: missing.append("PLANE_WORKSPACE_SLUG")
            self.log(f"❌ Critical Error: Live synchronization failed. Missing environment variables: {', '.join(missing)}")
            return False
        return True

    def _send_request(self, method: str, path: str, payload: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        import urllib.request
        import urllib.error
        
        if not self.validate_credentials():
            return None
            
        url = f"{self.api_host}{path}"
        headers = {
            "Content-Type": "application/json",
            "x-api-key": self.api_token
        }
        
        data = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        
        try:
            with urllib.request.urlopen(req) as res:
                return json.loads(res.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")
            self.log(f"⚠ Plane API HTTPError {e.code} on {method} {path}: {err_body}")
            raise e
        except Exception as e:
            self.log(f"⚠ Plane API Exception on {method} {path}: {e}")
            raise e

    def fetch_projects(self) -> Dict[str, str]:
        """
        Fetches projects list from Plane workspace and returns a map of project key -> project ID.
        """
        if self.dry_run:
            return {}
        if self._project_id_map:
            return self._project_id_map
            
        self.log(f"🌐 Fetching projects list for workspace '{self.workspace_slug}'...")
        try:
            res = self._send_request("GET", f"/api/v1/workspaces/{self.workspace_slug}/projects/")
            if res and "results" in res:
                self._project_id_map = {p["key"]: p["id"] for p in res["results"] if "key" in p and "id" in p}
                self.log(f"✅ Loaded {len(self._project_id_map)} projects from Plane.")
                return self._project_id_map
        except Exception as e:
            self.log(f"⚠ Failed to fetch projects: {e}. Falling back to Marlinspike project key strings.")
        
        return self._project_id_map

    def find_existing_issue(self, project_id: str, note_id: str) -> Optional[str]:
        """
        Queries Plane issues in the project to check if an issue with the matching [ID#######] prefix already exists.
        """
        if self.dry_run:
            return None
        
        self.log(f"🔍 Checking Plane for existing issues with ID prefix [{note_id}] in project {project_id}...")
        try:
            res = self._send_request("GET", f"/api/v1/workspaces/{self.workspace_slug}/projects/{project_id}/issues/?search={note_id}")
            if res and "results" in res:
                for issue in res["results"]:
                    if issue.get("name", "").startswith(f"[{note_id}]"):
                        return issue.get("id")
        except Exception as e:
            self.log(f"⚠ Failed to search existing issues: {e}. Continuing under assumption of new issue.")
        return None

    def map_to_plane_payload(self, note: CanonicalNote) -> Dict[str, Any]:
        """
        Maps the Marlinspike Canonical Note attributes into Plane-compliant JSON payloads.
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
            "marlinspike": "MARLINSPIKE",
            "podcasting": "POD",
            "software": "SW",
            "branding": "BR"
        }
        project_key = lane_map.get(note.lane, "MARLINSPIKE")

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

    def process_graduation_event(self, note_data: Dict[str, Any]) -> Optional[str]:
        """
        Processes a single graduation event payload. Validates prerequisites,
        generates translations, handles retry/dry-run operations, and writes live issues.
        Returns the Plane issue ID (or mock representation) if successful, otherwise None.
        """
        try:
            note = CanonicalNote.from_dict(note_data)
            self.log(f"📥 Received graduation event for note: {note.id} ({note.title})")

            # Validate sync contract
            if not note.personal_excitement or not note.potential_profit:
                self.log(f"❌ Graduation rejected: Note {note.id} is missing triage excitement/profit ratings.")
                return None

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
                return f"PLN-{note.id[-4:]}"

            # Live API logic
            if not self.validate_credentials():
                self.log("❌ Sync aborted: Credentials not configured.")
                return None

            project_key = payload["project_key"]
            project_id_map = self.fetch_projects()
            project_id = project_id_map.get(project_key, project_key)

            existing_issue_id = self.find_existing_issue(project_id, note.id)

            # Map priority for API compatibility
            api_priority = "medium" if payload["priority"] == "normal" else payload["priority"]
            api_payload = {
                "name": payload["name"],
                "description": payload["description"],
                "priority": api_priority,
            }

            for attempt in range(1, 4):
                try:
                    if existing_issue_id:
                        self.log(f"🌐 [Attempt {attempt}] Updating existing issue {existing_issue_id} in Plane project {project_key}...")
                        self._send_request(
                            "PATCH",
                            f"/api/v1/workspaces/{self.workspace_slug}/projects/{project_id}/issues/{existing_issue_id}/",
                            api_payload
                        )
                        self.log(f"✅ Sync complete! Updated existing issue in Plane: {existing_issue_id}")
                        return existing_issue_id
                    else:
                        self.log(f"🌐 [Attempt {attempt}] Creating new issue in Plane project {project_key}...")
                        res = self._send_request(
                            "POST",
                            f"/api/v1/workspaces/{self.workspace_slug}/projects/{project_id}/issues/",
                            api_payload
                        )
                        if res and "id" in res:
                            issue_id = res["id"]
                            self.log(f"✅ Sync complete! Created new issue in Plane: {issue_id}")
                            return issue_id
                        else:
                            self.log("⚠ Plane response missing issue ID, retrying...")
                except Exception as ex:
                    self.log(f"⚠ API error: {ex}. Retrying...")
                    time.sleep(2 ** attempt)

            return None

        except Exception as e:
            self.log(f"💥 Failed to parse or process graduation: {e}")
            return None

    def start_polling_loop(self, queue_path: Path, interval: int = 5):
        """
        Standard polling loop scanning the Plane promotion queue database.
        """
        self.log(f"⚡ Starting Marlinspike Sync Daemon (dry-run: {self.dry_run}) watching queue: {queue_path}")
        
        while True:
            if queue_path.exists():
                try:
                    with open(queue_path, "r", encoding="utf-8") as f:
                        queue_data = json.load(f)
                    
                    pending_items = [item for item in queue_data if item.get("plane_sync_status") == "QUEUED"]
                    
                    if pending_items:
                        self.log(f"🔍 Found {len(pending_items)} queued ideas in sync database.")
                        for item in pending_items:
                            issue_id = self.process_graduation_event(item)
                            if issue_id:
                                item["plane_sync_status"] = "SYNCED"
                                item["plane_issue_id"] = issue_id
                                item["workflow_state"] = "Promoted"
                        
                        # Save updated queue states
                        with open(queue_path, "w", encoding="utf-8") as f:
                            json.dump(queue_data, f, indent=2)
                
                except Exception as e:
                    self.log(f"Error reading queue: {e}")
            
            time.sleep(interval)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PKM Plane Sync background daemon")
    # Live safety gate: defaults to dry-run=True, requires --live flag to disable dry-run
    parser.add_argument("--live", action="store_true", help="Run sync daemon in LIVE write mode")
    default_queue = "data/plane_sync_queue.json"
    parser.add_argument("--queue", type=str, default=default_queue, help="Path to JSON sync queue file")
    
    args = parser.parse_args()
    
    # dry_run is True if --live is NOT specified
    daemon = PlaneSyncDaemon(dry_run=not args.live)
    
    # In CLI prototype execution, process mock queue item to verify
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
