import os
import xml.etree.ElementTree as ET
import urllib.request
import urllib.parse
import json
import logging

logger = logging.getLogger("marlinspike.syncthing")

class SyncthingClient:
    def __init__(self, config_path=None):
        self.config_path = config_path or self._detect_config_path()
        self.api_key = None
        self.gui_address = "127.0.0.1:8384"
        self._load_config()

    def _detect_config_path(self):
        """Detect the config.xml path across common locations on Linux and Windows."""
        paths = []
        if os.name == "nt":
            # Windows paths
            local_appdata = os.environ.get("LOCALAPPDATA")
            appdata = os.environ.get("APPDATA")
            if local_appdata:
                paths.append(os.path.join(local_appdata, "Syncthing", "config.xml"))
            if appdata:
                paths.append(os.path.join(appdata, "Syncthing", "config.xml"))
        else:
            # Linux paths
            home = os.environ.get("HOME", "/root")
            paths.extend([
                os.path.join(home, ".local/state/syncthing/config.xml"),
                os.path.join(home, ".config/syncthing/config.xml"),
                "/root/.local/state/syncthing/config.xml",
                "/root/.config/syncthing/config.xml"
            ])
            
        for path in paths:
            if os.path.exists(path):
                logger.info(f"Detected Syncthing configuration at: {path}")
                return path
        return None

    def _load_config(self):
        """Parse Syncthing config.xml to extract API key and address."""
        if not self.config_path or not os.path.exists(self.config_path):
            logger.warning("Syncthing config.xml not found. Client defaults will be used.")
            return

        try:
            tree = ET.parse(self.config_path)
            root = tree.getroot()
            gui = root.find("gui")
            if gui is not None:
                apikey_el = gui.find("apikey")
                address_el = gui.find("address")
                if apikey_el is not None:
                    self.api_key = apikey_el.text
                if address_el is not None:
                    self.gui_address = address_el.text
                    # Handle binding to all interfaces [::] or 0.0.0.0 for API requests
                    if self.gui_address.startswith("[::]") or self.gui_address.startswith("0.0.0.0"):
                        port = self.gui_address.split(":")[-1]
                        self.gui_address = f"127.0.0.1:{port}"
            logger.info(f"Loaded Syncthing API key from config. Port bound: {self.gui_address}")
        except Exception as e:
            logger.error(f"Failed to parse Syncthing config.xml: {e}")

    def _request(self, endpoint, method="GET", data=None):
        """Execute a request to the Syncthing REST API."""
        if not self.api_key:
            raise ValueError("Syncthing API Key is not set or detected.")

        url = f"http://{self.gui_address}{endpoint}"
        headers = {
            "X-API-Key": self.api_key,
            "Content-Type": "application/json"
        }

        req_data = None
        if data is not None:
            req_data = json.dumps(data).encode("utf-8")

        req = urllib.request.Request(url, data=req_data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as response:
                if response.status in (200, 201):
                    res_body = response.read().decode("utf-8")
                    return json.loads(res_body) if res_body else True
                else:
                    logger.error(f"Syncthing API error {response.status} on {endpoint}")
                    return None
        except Exception as e:
            logger.error(f"Connection failed to Syncthing API at {url}: {e}")
            return None

    def get_status(self):
        """Retrieve local Syncthing status containing the Node ID."""
        return self._request("/rest/system/status")

    def get_node_id(self):
        """Retrieve the local Syncthing Node ID."""
        status = self.get_status()
        if status:
            return status.get("myID")
        return None

    def get_config(self):
        """Retrieve the active configuration block."""
        return self._request("/rest/system/config")

    def save_config(self, config_data):
        """Post updated configuration block back to Syncthing."""
        return self._request("/rest/system/config", method="POST", data=config_data)

    def add_device(self, device_id, name=None):
        """Programmatically add a remote device ID to Syncthing configuration."""
        config = self.get_config()
        if not config:
            return False

        # Check if device already exists
        devices = config.get("devices", [])
        for dev in devices:
            if dev.get("deviceID") == device_id:
                logger.info(f"Device {device_id} already exists in configuration.")
                return True

        new_device = {
            "deviceID": device_id,
            "name": name or f"Node-{device_id[:7]}",
            "addresses": ["dynamic"],
            "compression": "metadata",
            "certName": "",
            "introducedBy": "",
            "paused": False,
            "allowedNetworks": [],
            "autoAcceptFolders": True
        }
        devices.append(new_device)
        config["devices"] = devices
        
        save_status = self.save_config(config)
        if save_status:
            logger.info(f"Successfully added device {device_id} to Syncthing.")
            self.restart()
            return True
        return False

    def share_folder(self, folder_id, device_id):
        """Share a specific folder ID with a paired remote device ID."""
        config = self.get_config()
        if not config:
            return False

        folders = config.get("folders", [])
        folder_found = False
        for folder in folders:
            if folder.get("id") == folder_id:
                folder_found = True
                devices = folder.get("devices", [])
                # Check if already shared
                already_shared = any(d.get("deviceID") == device_id for d in devices)
                if not already_shared:
                    devices.append({"deviceID": device_id})
                    folder["devices"] = devices
                break

        if not folder_found:
            logger.error(f"Folder ID {folder_id} not found in Syncthing configuration.")
            return False

        config["folders"] = folders
        save_status = self.save_config(config)
        if save_status:
            logger.info(f"Successfully shared folder {folder_id} with device {device_id}.")
            self.restart()
            return True
        return False

    def restart(self):
        """Restart Syncthing service to apply changes."""
        return self._request("/rest/system/restart", method="POST")
