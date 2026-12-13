"""Tuya Cloud API adapter; no dependency on the Sharing SDK."""

import hashlib
import hmac
import http.client
import json
import re
import time
import uuid
from urllib.parse import urlencode
from decimal import Decimal, InvalidOperation

HOSTS = {
    "central-europe": "openapi.tuyaeu.com",
    "western-europe": "openapi-weaz.tuyaeu.com",
}


class CloudApiError(RuntimeError):
    def __init__(self, code):
        self.code = code if type(code) is int else "unknown"
        super().__init__(f"Tuya API error: {self.code}")


def signed_headers(client_id, secret, path, timestamp, nonce, token="", *, method="GET", body=b""):
    """Sign the exact request target and bytes sent to Tuya."""
    body_hash = hashlib.sha256(body).hexdigest()
    string_to_sign = f"{method}\n{body_hash}\n\n{path}"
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


def https_request(host, path, headers, method, body=None):
    # HTTPSConnection verifies TLS and does not follow redirects.
    conn = http.client.HTTPSConnection(host, timeout=15)
    try:
        conn.request(method, path, body=body, headers=headers)
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status}")
        body = response.read(2_000_001)
        if len(body) > 2_000_000:
            raise RuntimeError("Response exceeds probe size limit")
        return json.loads(body)
    finally:
        conn.close()


def https_get(host, path, headers):
    return https_request(host, path, headers, "GET")


def https_post(host, path, headers, body):
    return https_request(host, path, headers, "POST", body)


class CloudApiProvider:
    """Request-scoped client with optional bounded process-local runtime."""

    def __init__(self, client_id, secret, region, transport=https_get, *,
                 post_transport=https_post, allowed_write_devices=(), runtime=None,
                 share_token=True, cache_specifications=False):
        if not client_id or not secret:
            raise ValueError("Cloud project credentials required")
        self._client_id = client_id
        self._secret = secret
        self._host = HOSTS[region]
        self._transport = transport
        self._post_transport = post_transport
        self._allowed_write_devices = frozenset(allowed_write_devices)
        self._token = ""
        self._expires = 0
        self._runtime = runtime
        self._share_token = share_token
        # Never cache metadata in a provider with any write permissions.
        self._cache_specifications = cache_specifications and not self._allowed_write_devices
        self._cache_key = hashlib.sha256(json.dumps(
            [region, client_id, secret], separators=(",", ":")).encode()).hexdigest()

    def _get(self, path, token=""):
        headers = signed_headers(self._client_id, self._secret, path,
                                 str(time.time_ns() // 1_000_000),
                                 uuid.uuid4().hex, token)
        def call():
            return self._result(self._transport(self._host, path, headers))
        if self._runtime is None:
            return call()
        kind = "token" if path == "/v1.0/token?grant_type=1" else "get"
        return self._runtime.measure(kind, call)

    @staticmethod
    def _result(response):
        if not isinstance(response, dict) or response.get("success") is not True:
            raise CloudApiError(response.get("code") if isinstance(response, dict)
                                else None)
        return response["result"]

    def _fetch_token(self):
        result = self._get("/v1.0/token?grant_type=1")
        token, lifetime = result["access_token"], result["expire_time"]
        if not isinstance(token, str) or not token or type(lifetime) is not int or lifetime <= 0:
            raise ValueError("Invalid token response")
        return token, lifetime

    def _access_token(self):
        if self._runtime is not None and self._share_token:
            return self._runtime.token(self._cache_key, self._fetch_token)
        if not self._token or time.monotonic() >= self._expires:
            started = time.monotonic()
            self._token, lifetime = self._fetch_token()
            self._expires = started + max(0, lifetime - 60)
        return self._token

    def _invalidate_token(self, token):
        if self._token == token:
            self._token = ""
            self._expires = 0
        if self._runtime is not None:
            self._runtime.invalidate_token(self._cache_key, token)

    def _authorized_get(self, path):
        token = self._access_token()
        try:
            return self._get(path, token)
        except CloudApiError as exc:
            if self._runtime is None or exc.code not in (1010, 1011, 1012):
                raise
            self._invalidate_token(token)
            # Exactly one retry on an explicit token error, for GET only.
            token = self._access_token()
            try:
                return self._get(path, token)
            except CloudApiError as retry_error:
                if retry_error.code in (1010, 1011, 1012):
                    self._invalidate_token(token)
                raise

    def _device_get(self, device_id, suffix):
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", device_id):
            raise ValueError("Invalid device ID")
        path = f"/v1.0/iot-03/devices/{device_id}/{suffix}"
        return self._authorized_get(path)

    def list_devices(self):
        """Read all project devices; return only explicit non-secret fields."""
        result = []
        seen = set()
        cursor = None
        page_size = 20
        for _ in range(100):
            params = {"page_size": page_size}
            if cursor is not None:
                params["last_id"] = cursor
            path = "/v2.0/cloud/thing/device?" + urlencode(sorted(params.items()))
            page = self._authorized_get(path)
            if not isinstance(page, list) or len(page) > page_size:
                raise ValueError("Unexpected device list response")
            for item in page:
                device_id = item["id"]
                if not isinstance(device_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", device_id):
                    raise ValueError("Invalid device ID")
                if device_id in seen:
                    raise RuntimeError("Duplicate device in pagination")
                seen.add(device_id)
                result.append({
                    "id": device_id,
                    "name": item.get("customName") or item.get("name"),
                    "category": item.get("category"),
                    "product_name": item.get("productName"),
                    "online": item.get("isOnline"),
                    "subdevice": item.get("sub"),
                })
            if len(page) < page_size:
                return result
            cursor = page[-1]["id"]
        raise RuntimeError("Inventory page limit exceeded")

    def specification(self, device_id):
        if self._runtime is not None and self._cache_specifications:
            return self._runtime.specification(self._cache_key, device_id,
                lambda: self._device_get(device_id, "specification"))
        return self._device_get(device_id, "specification")

    def status(self, device_id):
        return self._device_get(device_id, "status")

    def set_target_temperature(self, device_id, celsius, *, confirmed=False):
        """Experimental, narrowly scoped write: no generic command interface."""
        if confirmed is not True or device_id not in self._allowed_write_devices:
            raise PermissionError("Explicit confirmation and device allowlist required")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", device_id):
            raise ValueError("Invalid device ID")
        # A conservative initial application policy, not the hardware limits.
        target = decimal_temperature(celsius)
        if not Decimal(5) <= target <= Decimal(30):
            raise ValueError("Experimental setpoint policy: 5-30 Celsius")
        spec = self.specification(device_id)
        if spec.get("category") != "wk":
            raise ValueError("Not a supported thermostat category")
        metadata = next((f for f in spec["functions"] if f["code"] == "temp_set"), None)
        raw = encode_temperature(target, metadata)
        path = f"/v1.0/iot-03/devices/{device_id}/commands"
        body = json.dumps({"commands": [{"code": "temp_set", "value": raw}]},
                          separators=(",", ":")).encode("utf-8")
        token = self._access_token()
        headers = signed_headers(self._client_id, self._secret, path,
                                 str(time.time_ns() // 1_000_000),
                                 uuid.uuid4().hex, token,
                                 method="POST", body=body)
        headers["Content-Type"] = "application/json"
        # Never retry a write automatically: a timeout does not imply failure.
        def call():
            return self._result(self._post_transport(self._host, path, headers, body))
        try:
            result = self._runtime.measure("post", call) if self._runtime is not None else call()
        except CloudApiError as exc:
            if exc.code in (1010, 1011, 1012):
                self._invalidate_token(token)
            raise
        if result is not True:
            raise RuntimeError("Tuya did not acknowledge command")
        return True


def decimal_temperature(value):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError("Invalid temperature") from None
    if not number.is_finite():
        raise ValueError("Invalid temperature")
    return number


def temperature_metadata(metadata):
    if not metadata or metadata.get("type") != "Integer":
        raise ValueError("Unsupported temperature metadata")
    values = json.loads(metadata["values"])
    if values.get("unit") not in ("℃", "°C", "C"):
        raise ValueError("Unsupported temperature unit")
    scale, low, high, step = (values[k] for k in ("scale", "min", "max", "step"))
    if (any(type(v) is not int for v in (scale, low, high, step))
            or not 0 <= scale <= 3 or low > high or step <= 0):
        raise ValueError("Invalid temperature specification")
    return scale, low, high, step


def encode_temperature(celsius, metadata):
    scale, low, high, step = temperature_metadata(metadata)
    raw = decimal_temperature(celsius) * (10 ** scale)
    if raw != raw.to_integral_value() or not low <= raw <= high or (raw - low) % step:
        raise ValueError("Temperature outside device range or step")
    return int(raw)


def decode_temperature(raw, metadata):
    scale, low, high, _ = temperature_metadata(metadata)
    if type(raw) is not int or not low <= raw <= high:
        raise ValueError("Invalid reported temperature")
    return Decimal(raw) / (10 ** scale)
