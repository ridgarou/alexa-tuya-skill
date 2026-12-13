import hashlib
import hmac

import pytest

from alexa_tuya_skill.cloud_api import CloudApiError, CloudApiProvider, signed_headers


def test_signing_uses_exact_path_and_token():
    path = "/v1.0/iot-03/devices/fake/status"
    expected_message = (
        "fake-idfake-token123nonceGET\n"
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855\n\n"
        + path
    )
    expected = hmac.new(b"fake-secret", expected_message.encode(),
                        hashlib.sha256).hexdigest().upper()
    headers = signed_headers("fake-id", "fake-secret", path, "123",
                             "nonce", "fake-token")
    assert headers["sign"] == expected
    assert headers["access_token"] == "fake-token"
    assert "secret" not in headers


def test_token_cached_and_get_only_paths():
    calls = []

    def transport(host, path, headers):
        calls.append((host, path, headers))
        if path.startswith("/v1.0/token?"):
            return {"success": True, "result": {
                "access_token": "fake-token", "expire_time": 7200}}
        return {"success": True, "result": []}

    provider = CloudApiProvider("fake-id", "fake-secret", "central-europe", transport)
    assert provider.specification("fake") == []
    assert provider.status("fake") == []
    assert [c[1] for c in calls] == [
        "/v1.0/token?grant_type=1",
        "/v1.0/iot-03/devices/fake/specification",
        "/v1.0/iot-03/devices/fake/status",
    ]
    assert "access_token" not in calls[0][2]
    assert calls[1][2]["access_token"] == "fake-token"
    assert calls[2][2]["access_token"] == "fake-token"


def test_reject_path_injection_before_network():
    def transport(*args):
        pytest.fail("Unexpected request")
    provider = CloudApiProvider("fake-id", "fake-secret", "central-europe", transport)
    with pytest.raises(ValueError):
        provider.status("../fake")


def test_error_does_not_expose_raw_response():
    def transport(*args):
        return {"success": False, "code": 1010, "msg": "DO_NOT_PRINT"}
    provider = CloudApiProvider("fake-id", "fake-secret", "central-europe", transport)
    with pytest.raises(CloudApiError, match="1010") as err:
        provider.status("fake")
    assert "DO_NOT_PRINT" not in str(err.value)
