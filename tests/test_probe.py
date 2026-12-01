import json
from types import SimpleNamespace

import pytest

from alexa_tuya_skill.session import SessionStore, make_session
from alexa_tuya_skill.tuya_probe import describe_device


def fake_info():
    return dict(endpoint="https://example.invalid", terminal_id="fake-terminal",
                t=1000, expire_time=3600, uid="fake-user",
                access_token="fake-access", refresh_token="fake-refresh")


def test_session_roundtrip(tmp_path):
    store = SessionStore(tmp_path / "private" / "session.json")
    original = make_session("fake-client", "fake-code", fake_info())
    with store.locked():
        store.save(original)
        assert store.load() == original
        original["token_info"]["refresh_token"] = "rotated"
        store.save(original)
        assert store.load() == original
    assert store.path.stat().st_mode & 0o777 == 0o600


def test_reject_insecure_endpoint():
    with pytest.raises(ValueError):
        make_session("fake", "fake", dict(fake_info(), endpoint="http://example.invalid"))


def test_projection_does_not_dump_secrets():
    device = SimpleNamespace(name="Synthetic thermostat", category="wk",
                             product_id="fake", online=True, local_key="DO_NOT_PRINT",
                             status={"temp_set": 220}, status_range={},
                             function={"temp_set": SimpleNamespace(
                                 type="Integer", values='{"scale":1,"min":50,"max":350}')})
    result = describe_device(device, True)
    assert "DO_NOT_PRINT" not in json.dumps(result)
    assert result["functions"]["temp_set"]["values"]["scale"] == 1
