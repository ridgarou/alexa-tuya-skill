"""Encrypted local Cloud credentials, with an externally supplied master key.

The caller must serialize access with the catalog's SessionStore lock.
The encrypted file contains no plaintext credentials or key.
"""
import base64
import hashlib
import json
import os
import re
from dataclasses import dataclass, field

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .cloud_api import HOSTS
from .session import SessionStore


@dataclass(frozen=True)
class CloudCredentials:
    region: str
    client_id: str = field(repr=False)
    client_secret: str = field(repr=False)

    def __post_init__(self):
        if (self.region not in HOSTS or
                not all(isinstance(v, str) and 1 <= len(v) <= 256
                        and v.isascii() and v.isprintable() and not any(c.isspace() for c in v)
                        for v in (self.client_id, self.client_secret))):
            raise ValueError("Invalid Cloud credentials")

    @property
    def project_key(self):
        return hashlib.sha256((self.region + ":" + self.client_id).encode()).hexdigest()


class CredentialVault:
    def __init__(self, path, key_hex):
        if not isinstance(key_hex, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", key_hex):
            raise ValueError("Credential key must be 32 bytes encoded as hexadecimal")
        self.store = SessionStore(path)
        self.cipher = AESGCM(bytes.fromhex(key_hex))

    def load_record(self):
        try:
            return self.store.load()
        except FileNotFoundError:
            return None

    @staticmethod
    def _aad(project_key):
        return ("alexa-tuya-cloud-credentials:v1:" + project_key).encode()

    def save(self, credentials, project_key):
        if credentials.project_key != project_key:
            raise ValueError("Cloud project mismatch")
        nonce = os.urandom(12)
        plain = json.dumps({"region": credentials.region, "client_id": credentials.client_id,
                            "client_secret": credentials.client_secret}).encode()
        encrypted = self.cipher.encrypt(nonce, plain, self._aad(project_key))
        self.store.save({"version": 1, "nonce": base64.b64encode(nonce).decode(),
                         "ciphertext": base64.b64encode(encrypted).decode()})

    def decrypt(self, record, project_key):
        if record is None or record.get("version") != 1:
            raise ValueError("Credentials missing or unsupported")
        plaintext = self.cipher.decrypt(base64.b64decode(record["nonce"], validate=True),
                                        base64.b64decode(record["ciphertext"], validate=True),
                                        self._aad(project_key))
        credentials = CloudCredentials(**json.loads(plaintext))
        if credentials.project_key != project_key:
            raise ValueError("Cloud project mismatch")
        return credentials

    def delete(self):
        self.store.path.unlink(missing_ok=True)
