import os
import sqlite3
import base64
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

class ConfigStore:
    """Local settings database outside the vault.

    The default path is under the user home directory. It is not a note cache
    and must not be copied into a Git remote.
    """

    def __init__(self, db_path=None, key_path=None):
        home = os.path.expanduser("~")
        self.db_path = db_path or os.path.join(home, ".marlinspike_config.db")
        self.key_path = key_path or os.path.join(home, ".marlinspike_key")
        self.fernet = None
        self._init_db()
        self._init_encryption()

    def _init_db(self):
        """Create the config database and settings table if they do not exist."""
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    is_encrypted INTEGER NOT NULL DEFAULT 0
                )
            """)
            conn.commit()

    def _init_encryption(self):
        """Initialize or load the local Fernet cryptographic key."""
        if os.path.exists(self.key_path):
            try:
                with open(self.key_path, "rb") as f:
                    key = f.read().strip()
                self.fernet = Fernet(key)
                return
            except Exception:
                # Keyfile corrupt, generate a new one
                pass

        # Generate a new safe local key
        key = Fernet.generate_key()
        try:
            os.makedirs(os.path.dirname(self.key_path), exist_ok=True)
            with open(self.key_path, "wb") as f:
                f.write(key)
            # Set owner read-write permissions only (chmod 600) on Unix systems
            if os.name != "nt":
                os.chmod(self.key_path, 0o600)
            self.fernet = Fernet(key)
        except Exception:
            # Fallback to key derived from static machine parameters if file write fails
            salt = b"marlinspike_rigging_salt"
            kdf = PBKDF2HMAC(
                algorithm=hashes.SHA256(),
                length=32,
                salt=salt,
                iterations=100000,
            )
            key = base64.urlsafe_b64encode(kdf.derive(b"marlinspike_static_key_fallback"))
            self.fernet = Fernet(key)

    def set(self, key, value, encrypt=True):
        """Set a configuration value, optionally encrypting it."""
        if not value:
            self.delete(key)
            return

        is_encrypted = 0
        val_to_save = value
        
        if encrypt and self.fernet:
            try:
                encrypted_bytes = self.fernet.encrypt(value.encode("utf-8"))
                val_to_save = encrypted_bytes.decode("utf-8")
                is_encrypted = 1
            except Exception:
                pass

        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value, is_encrypted) VALUES (?, ?, ?)",
                (key, val_to_save, is_encrypted)
            )
            conn.commit()

    def get(self, key, default=None):
        """Retrieve a setting value, auto-decrypting it if encrypted."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT value, is_encrypted FROM settings WHERE key = ?", (key,))
            row = cursor.fetchone()
            if not row:
                return default
            
            value, is_encrypted = row
            if is_encrypted and self.fernet:
                try:
                    decrypted_bytes = self.fernet.decrypt(value.encode("utf-8"))
                    return decrypted_bytes.decode("utf-8")
                except Exception:
                    return default
            return value

    def delete(self, key):
        """Delete a setting key from the store."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM settings WHERE key = ?", (key,))
            conn.commit()

    def list_keys(self):
        """List all configuration keys currently stored."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT key FROM settings")
            return [row[0] for row in cursor.fetchall()]
