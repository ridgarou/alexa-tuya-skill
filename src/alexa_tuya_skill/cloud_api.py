"""Read-only Tuya Cloud API adapter; no dependency on the Sharing SDK."""

import hashlib
import hmac
import http.client
import json
import re
import time
import uuid

HOSTS = {
    "central-europe": "openapi.tuyaeu.com",
    "western-europe": "openapi-weaz.tuyaeu.com",
}


class CloudApiError(RuntimeError):
    def __init__(self, code):
        self.code = code if type(code) is int else "unknown"
        super().__init__(f"Tuya API error: {self.code}")


def signed_headers(client_id, secret, path, timestamp, nonce, token=""):
    """Sign an exact GET request target, including its query string."""
    body_hash = hashlib.sha256(b"").hexdigest()
    string_to_sign = f"GET\n{body_hash}\n\n{path}"
    message = client_id + token + timestamp + nonce + string_to_sign
    signature = hmac.new(secret.encode(), message.encode(), hashlib.sha256)
    headers = {
        "client_id": client_id,
        "t": timestamp,
        "nonce": nonce,
        "sign_method": "HMAC-SHA256",
        "sign": signature.hexdigest().upper(),
    }
    if token:
        headers["access_token"] = token
    return headers


def https_get(host, path, headers):
    # HTTPSConnection verifies TLS and does not follow redirects.
    conn = http.client.HTTPSConnection(host, timeout=15)
    try:
        conn.request("GET", path, headers=headers)
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status}")
        body = response.read(2_000_001)
        if len(body) > 2_000_000:
            raise RuntimeError("Response exceeds probe size limit")
        return json.loads(body)
    finally:
        conn.close()


class CloudApiProvider:
    """One short-lived client; access token is cached in memory only."""

    def __init__(self, client_id, secret, region, transport=https_get):
        if not client_id or not secret:
            raise ValueError("Cloud project credentials required")
        self._client_id = client_id
        self._secret = secret
        self._host = HOSTS[region]
        self._transport = transport
        self._token = ""
        self._expires = 0

    def _get(self, path, token=""):
        headers = signed_headers(self._client_id, self._secret, path,
                                 str(time.time_ns() // 1_000_000),
                                 uuid.uuid4().hex, token)
        response = self._transport(self._host, path, headers)
        if not isinstance(response, dict) or response.get("success") is not True:
            raise CloudApiError(response.get("code") if isinstance(response, dict)
                                else None)
        return response["result"]

    def _access_token(self):
        if not self._token or time.monotonic() >= self._expires:
            started = time.monotonic()
            result = self._get("/v1.0/token?grant_type=1")
            token, lifetime = result["access_token"], result["expire_time"]
            if not isinstance(token, str) or not token or type(lifetime) is not int or lifetime <= 0:
                raise ValueError("Invalid token response")
            self._token = token
            self._expires = started + max(0, lifetime - 60)
        return self._token

    def _device_get(self, device_id, suffix):
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", device_id):
            raise ValueError("Invalid device ID")
        path = f"/v1.0/iot-03/devices/{device_id}/{suffix}"
        return self._get(path, self._access_token())

    def specification(self, device_id):
        return self._device_get(device_id, "specification")

    def status(self, device_id):
        return self._device_get(device_id, "status")
