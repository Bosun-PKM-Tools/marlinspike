import unittest
from unittest.mock import patch, MagicMock
from marlinspike.utils.syncthing import SyncthingClient

class TestSyncthingClient(unittest.TestCase):
    @patch("marlinspike.utils.syncthing.os.path.exists")
    @patch("marlinspike.utils.syncthing.ET.parse")
    def test_init_load_config(self, mock_parse, mock_exists):
        mock_exists.return_value = True
        mock_gui = MagicMock()
        mock_apikey = MagicMock()
        mock_apikey.text = "test_api_key_123"
        mock_address = MagicMock()
        mock_address.text = "127.0.0.1:8384"
        
        mock_gui.find.side_effect = lambda tag: mock_apikey if tag == "apikey" else mock_address
        mock_parse.return_value.getroot.return_value.find.return_value = mock_gui

        client = SyncthingClient(config_path="/mock/path/config.xml")
        self.assertEqual(client.api_key, "test_api_key_123")
        self.assertEqual(client.gui_address, "127.0.0.1:8384")

    @patch("urllib.request.urlopen")
    def test_get_status(self, mock_urlopen):
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.read.return_value = b'{"myID": "DEVICE_123", "status": "ok"}'
        mock_urlopen.return_value.__enter__.return_value = mock_response

        client = SyncthingClient()
        client.api_key = "mock_key"
        
        status = client.get_status()
        self.assertIsNotNone(status)
        self.assertEqual(status.get("myID"), "DEVICE_123")
        self.assertEqual(client.get_node_id(), "DEVICE_123")
