"""Synthetic execution tests, with no external connections."""
import json
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from alexa_tuya_skill.admin_web import create_app
from alexa_tuya_skill.alexa_discovery import endpoint_id
from alexa_tuya_skill.cloud_credentials import CloudCredentials, CredentialVault
from alexa_tuya_skill.command_execution import execute_temperature, RequestConflict
from alexa_tuya_skill.session import SessionStore


def payload(n, relative=False):
    return {"targetSetpointDelta" if relative else "targetSetpoint":
            {"value": n, "scale": "CELSIUS"}}


class Provider:
    def __init__(self):
        self.current = 10
        self.writes = []
        self.reads = 0
        self.fail = False
        self.apply = True

    def list_devices(self):
        self.reads += 1
        return [dict(id="fake-thermostat", category="wk", online=True, product_name="beca_zigbee")]

    def specification(self, device_id):
        meta = {"code": "temp_set", "type": "Integer",
                "values": json.dumps({"unit": "℃", "min": 0, "max": 45, "scale": 0, "step": 1})}
        return {"category": "wk", "functions": [meta], "status": [meta]}

    def status(self, device_id):
        return [{"code": "temp_set", "value": self.current}]

    def set_target_temperature(self, device_id, target, *, confirmed=False):
        assert confirmed is True
        self.writes.append((device_id, target))
        if self.apply:
            self.current = int(target)
        if self.fail:
            raise TimeoutError("synthetic uncertain outcome")
        return True


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.journal = SessionStore(self.root / "command-journal.json")
        self.device = dict(id="fake-thermostat", name="Synthetic", product_name="beca_zigbee",
                           category="wk", online=True, subdevice=True,
                           specification_state="complete", candidate_capabilities=["target_temperature"],
                           selected_capabilities=["target_temperature"],
                           temperature_policy={"min_c": 10, "max_c": 28})
        self.credentials = CloudCredentials("central-europe", "fake-id", "fake-secret")
        self.catalog = dict(schema_version=1, project_key=self.credentials.project_key,
                            synced_at="2000-01-01T00:00:00Z", devices=[self.device])
        self.ref = endpoint_id(self.catalog, self.device)
        self.provider = Provider()

    def run_command(self, n=1, relative=True, request_id="a"*32, confirmed=True):
        return execute_temperature(self.catalog, self.ref,
                    "AdjustTargetTemperature" if relative else "SetTargetTemperature",
                    payload(n, relative), request_id, self.provider, self.journal,
                    confirmed=confirmed, sleep=lambda _: None)

    def test_relative_replay_after_restart(self):
        first = self.run_command()
        self.assertEqual(first["status"], "confirmed")
        self.assertEqual(first["reported_setpoint_c"], 11)
        self.journal = SessionStore(self.root / "command-journal.json")
        second = self.run_command()
        self.assertTrue(second["replayed"])
        self.assertEqual(len(self.provider.writes), 1)
        self.assertEqual(self.provider.reads, 1)
        self.assertEqual(self.journal.path.stat().st_mode & 0o777, 0o600)

    def test_id_conflict(self):
        self.run_command()
        with self.assertRaises(RequestConflict):
            self.run_command(n=2)
        self.assertEqual(len(self.provider.writes), 1)

    def test_timeout_does_not_repeat(self):
        self.provider.fail = True
        first = self.run_command()
        self.assertEqual(first["status"], "unconfirmed")
        self.assertIsNone(first["command_sent"])
        self.assertTrue(self.run_command()["replayed"])
        self.assertEqual(len(self.provider.writes), 1)

    def test_ack_without_readback_not_success(self):
        self.provider.apply = False
        first = self.run_command()
        self.assertEqual(first["status"], "unconfirmed")
        self.assertTrue(first["command_sent"])
        self.assertFalse(first["readback_confirmed"])
        self.run_command()
        self.assertEqual(len(self.provider.writes), 1)

    def test_noop_does_not_post(self):
        result = self.run_command(n=10, relative=False)
        self.assertEqual(result["status"], "already_at_target")
        self.assertFalse(result["command_sent"])
        self.assertEqual(self.provider.writes, [])

    def test_confirmation_and_policy(self):
        with self.assertRaises(PermissionError):
            self.run_command(confirmed=False)
        with self.assertRaises(ValueError):
            self.run_command(n=35, relative=False)
        self.device.pop("temperature_policy")
        with self.assertRaises((PermissionError, KeyError)):
            self.run_command()
        self.assertFalse(self.journal.path.exists())
        self.assertEqual(self.provider.writes, [])

    def test_reserved_before_write(self):
        original = self.provider.set_target_temperature
        def verify(*args, **kwargs):
            record = self.journal.load()["commands"]["a"*32]["result"]
            self.assertEqual(record["status"], "unconfirmed")
            self.assertIsNone(record["command_sent"])
            return original(*args, **kwargs)
        self.provider.set_target_temperature = verify
        self.assertEqual(self.run_command()["status"], "confirmed")

    def test_admin_route_security_and_allowlist(self):
        store = SessionStore(self.root / "catalog.json")
        store.save(self.catalog)
        key = "a1"*32
        CredentialVault(self.root / "cloud-credentials.json", key).save(
            self.credentials, self.credentials.project_key)
        password = "synthetic-password-for-execution-tests"
        allowlists = []
        def factory(*args, allowed_write_devices=()):
            allowlists.append(allowed_write_devices)
            return self.provider
        client = TestClient(create_app(store.path, password, credential_key=key,
                           provider_factory=factory), base_url="http://localhost")
        auth = ("admin", password)
        view = client.get("/api/admin/catalog", auth=auth).json()
        page = client.get("/", auth=auth)
        self.assertEqual(page.status_code, 200)
        self.assertIn('name="request_id"', page.text)
        form = dict(endpoint=self.ref, csrf_token=view["csrf_token"], revision=view["revision"],
                    operation="AdjustTargetTemperature", temperature="1", request_id="b"*32,
                    confirmation="CONFIRM")
        path = "/api/admin/alexa/control-execute"
        self.assertEqual(client.post(path, data=form).status_code, 401)
        self.assertEqual(client.post(path, auth=auth, data={**form, "csrf_token": "bad"}).status_code, 403)
        self.assertEqual(client.post(path, auth=auth, data={**form, "confirmation": "NO"}).status_code, 403)
        self.assertEqual(client.post(path, auth=auth, data={**form, "revision": "stale"}).status_code, 409)
        self.assertEqual(allowlists, [])
        response = client.post(path, auth=auth, data=form)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "confirmed")
        self.assertEqual(allowlists, [{"fake-thermostat"}])
        self.assertTrue(client.post(path, auth=auth, data=form).json()["replayed"])
        self.assertEqual(len(self.provider.writes), 1)
