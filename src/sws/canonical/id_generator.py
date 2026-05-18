import os
import json
import time
from pathlib import Path
from typing import Dict

class IdGenerator:
    """
    Thread-safe and process-safe sequential ID generator for the STAX Idea System.
    Generates IDs of format ID0000001, ID0000002, etc.
    """
    def __init__(self, data_dir: Path = None):
        if data_dir is None:
            # Default fallback to stax/data directory
            # SWS src is at stax/projects/see-what-sticks/src/sws
            # stax/data is at ../../../data relative to src
            src_dir = Path(__file__).resolve().parent.parent.parent
            data_dir = src_dir.parent.parent / "data"
            
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        
        self.counter_file = self.data_dir / "id_counter.json"
        self.map_file = self.data_dir / "legacy_id_map.json"
        self.lock_file = self.data_dir / "id_generator.lock"
        
        self._initialize_files()

    def _initialize_files(self):
        """Initializes the counter and map files if they do not exist."""
        self._acquire_lock()
        try:
            if not self.counter_file.exists():
                with open(self.counter_file, "w", encoding="utf-8") as f:
                    json.dump({"next_id": 1}, f, indent=2)
            if not self.map_file.exists():
                with open(self.map_file, "w", encoding="utf-8") as f:
                    json.dump({}, f, indent=2)
        finally:
            self._release_lock()

    def _acquire_lock(self):
        """Acquires a simple file-based lock with retry mechanism."""
        retries = 50
        while retries > 0:
            try:
                # Exclusive creation of lock file
                fd = os.open(str(self.lock_file), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.close(fd)
                return
            except FileExistsError:
                time.sleep(0.05)
                retries -= 1
        # Fallback if lock is stale/stuck (longer than 2.5s)
        try:
            os.remove(str(self.lock_file))
            fd = os.open(str(self.lock_file), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
        except Exception:
            raise RuntimeError("Could not acquire ID generator file lock. System might be busy.")

    def _release_lock(self):
        """Releases the lock file."""
        if self.lock_file.exists():
            try:
                os.remove(str(self.lock_file))
            except OSError:
                pass

    def get_next_id(self) -> str:
        """Retrieves and increments the next sequential ID."""
        self._acquire_lock()
        try:
            with open(self.counter_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            curr_val = data.get("next_id", 1)
            formatted_id = f"ID{curr_val:07d}"
            
            data["next_id"] = curr_val + 1
            with open(self.counter_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
                
            return formatted_id
        finally:
            self._release_lock()

    def get_or_map_id(self, legacy_id: str) -> str:
        """
        Gets a sequential ID for a legacy ID (UUID/GUID).
        If the legacy ID is already mapped, returns the mapped sequential ID.
        Otherwise, generates a new sequential ID, stores the map, and returns it.
        """
        if not legacy_id:
            return self.get_next_id()
            
        self._acquire_lock()
        try:
            # Read current map
            with open(self.map_file, "r", encoding="utf-8") as f:
                legacy_map: Dict[str, str] = json.load(f)
                
            if legacy_id in legacy_map:
                return legacy_map[legacy_id]
            
            # Generate next ID
            with open(self.counter_file, "r", encoding="utf-8") as f:
                counter_data = json.load(f)
                
            curr_val = counter_data.get("next_id", 1)
            formatted_id = f"ID{curr_val:07d}"
            
            # Save counter
            counter_data["next_id"] = curr_val + 1
            with open(self.counter_file, "w", encoding="utf-8") as f:
                json.dump(counter_data, f, indent=2)
                
            # Save map
            legacy_map[legacy_id] = formatted_id
            with open(self.map_file, "w", encoding="utf-8") as f:
                json.dump(legacy_map, f, indent=2)
                
            return formatted_id
        finally:
            self._release_lock()
