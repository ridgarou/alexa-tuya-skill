"""Local POSIX session storage for the discovery probe, not production OAuth."""
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import fcntl

TOKEN_FIELDS = ("t", "expire_time", "uid", "access_token", "refresh_token")


def token_fields(info):
    result = {key: info[key] for key in TOKEN_FIELDS}
    if not all(isinstance(result[key], str) and result[key]
               for key in ("uid", "access_token", "refresh_token")):
        raise ValueError("Invalid token response")
    if any(type(result[key]) is not int or result[key] <= 0
           for key in ("t", "expire_time")):
        raise ValueError("Invalid token lifetime")
    return result


def make_session(client_id, user_code, info):
    endpoint = info.get("endpoint") or info.get("end_point")
    parsed = urlsplit(endpoint or "")
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username
            or parsed.password or parsed.path not in ("", "/")
            or parsed.query or parsed.fragment):
        raise ValueError("Invalid Tuya HTTPS endpoint")
    terminal_id = info["terminal_id"]
    if not isinstance(terminal_id, str) or not terminal_id:
        raise ValueError("Invalid terminal ID")
    return dict(client_id=client_id, user_code=user_code,
                terminal_id=terminal_id, endpoint=endpoint.rstrip("/"),
                token_info=token_fields(info))


class SessionStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        if self.path.parent.stat().st_mode & 0o077:
            raise PermissionError("Session directory must be private (0700)")

    @contextmanager
    def locked(self):
        fd = os.open(self.path.parent / ".session.lock",
                     os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)

    def load(self):
        fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, "r", encoding="utf-8") as handle:
            if os.fstat(handle.fileno()).st_mode & 0o077:
                raise PermissionError("Session file must be private (0600)")
            return json.load(handle)

    def save(self, data):
        fd, name = tempfile.mkstemp(dir=self.path.parent, prefix=".session-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(name, self.path)
        finally:
            if os.path.exists(name):
                os.unlink(name)
