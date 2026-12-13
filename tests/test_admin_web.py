"""Local-only HTTP tests using a synthetic private catalog."""
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from alexa_tuya_skill.admin_web import create_app
from alexa_tuya_skill.session import SessionStore


PASSWORD = "synthetic-password-for-tests-only"


class AdminTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = SessionStore(Path(self.temp.name) / "catalog.json")
        thermostat = dict(id="fake-thermostat", name="<script>test</script>",
                          product_name="Synthetic thermostat", category="wk",
                          online=True, subdevice=True, specification_state="complete",
                          candidate_capabilities=["target_temperature", "ambient_temperature", "power"],
                          selected_capabilities=[])
        plug = dict(id="fake-plug", name="Synthetic plug", product_name="Synthetic",
                    category="cz", online=True, subdevice=False,
                    specification_state="complete", candidate_capabilities=["power_channel:switch_1"],
                    selected_capabilities=[])
        self.store.save(dict(schema_version=1, project_key="fake-project",
                             synced_at="2000-01-01T00:00:00+00:00",
                             devices=[thermostat, plug]))
        self.client = TestClient(create_app(self.store.path, PASSWORD, credential_key=""),
                                 base_url="http://localhost")
        self.auth = ("admin", PASSWORD)

    def view(self):
        response = self.client.get("/api/admin/catalog", auth=self.auth)
        self.assertEqual(response.status_code, 200)
        return response.json()

    def put(self, view, capabilities, index=0, token=None):
        return self.client.put(
            "/api/admin/devices/" + view["devices"][index]["ref"] + "/selection",
            auth=self.auth, json={"revision": view["revision"], "capabilities": capabilities},
            headers={"X-CSRF-Token": view["csrf_token"] if token is None else token})

    def test_authentication(self):
        self.assertEqual(self.client.get("/").status_code, 401)
        self.assertEqual(self.client.get("/api/admin/catalog", auth=("admin", "bad")).status_code, 401)

    def test_view_and_html_escape(self):
        response = self.client.get("/", auth=self.auth)
        self.assertEqual(response.status_code, 200)
        self.assertIn("&lt;script&gt;test&lt;/script&gt;", response.text)
        self.assertNotIn("<script>test</script>", response.text)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertNotIn("fake-thermostat", self.client.get("/api/admin/catalog", auth=self.auth).text)

    def test_select_and_clear(self):
        view = self.view()
        self.assertEqual(self.put(view, ["target_temperature"]).status_code, 200)
        self.assertEqual(self.store.load()["devices"][0]["selected_capabilities"], ["target_temperature"])
        self.assertEqual(self.put(self.view(), []).status_code, 200)
        self.assertEqual(self.store.load()["devices"][0]["selected_capabilities"], [])

    def test_csrf_required(self):
        self.assertEqual(self.put(self.view(), ["target_temperature"], token="bad").status_code, 403)
        self.assertEqual(self.store.load()["devices"][0]["selected_capabilities"], [])

    def test_stale_revision(self):
        view = self.view()
        self.assertEqual(self.put(view, ["target_temperature"]).status_code, 200)
        self.assertEqual(self.put(view, []).status_code, 409)

    def test_unsupported_selection(self):
        view = self.view()
        self.assertEqual(self.put(view, ["power"]).status_code, 422)
        self.assertEqual(self.put(view, ["power_channel:switch_1"], index=1).status_code, 422)
        self.assertEqual(self.view()["selected_devices"], 0)

    def test_form_roundtrip(self):
        view = self.view()
        url = "/devices/" + view["devices"][0]["ref"] + "/selection"
        response = self.client.post(url, auth=self.auth, data={
            "revision": view["revision"], "csrf_token": view["csrf_token"],
            "capabilities": "ambient_temperature"}, follow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(self.store.load()["devices"][0]["selected_capabilities"], ["ambient_temperature"])
        view = self.view()
        response = self.client.post(url, auth=self.auth, data={
            "revision": view["revision"], "csrf_token": view["csrf_token"]},
            follow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(self.view()["selected_devices"], 0)

    def test_host_and_password_policy(self):
        self.assertEqual(self.client.get("/", auth=self.auth,
                         headers={"Host": "untrusted.example"}).status_code, 400)
        with self.assertRaises(RuntimeError):
            create_app(self.store.path, "short")


    def test_filters(self):
        response = self.client.get("/", auth=self.auth, params={"category": "wk"})
        self.assertIn("Synthetic thermostat", response.text)
        self.assertNotIn("Synthetic plug", response.text)

    def test_alias_roundtrip(self):
        view = self.view()
        url = "/devices/" + view["devices"][0]["ref"] + "/selection"
        response = self.client.post(url, auth=self.auth, data={
            "revision": view["revision"], "csrf_token": view["csrf_token"],
            "alexa_name": "Living room", "capabilities": "target_temperature"},
            follow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(self.view()["devices"][0]["effective_alexa_name"], "Living room")
        view = self.view()
        response = self.client.post(url, auth=self.auth, data={
            "revision": view["revision"], "csrf_token": view["csrf_token"],
            "alexa_name": "", "capabilities": "target_temperature"},
            follow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(self.view()["devices"][0]["alexa_name"], "")

    def test_alias_invalid(self):
        view = self.view()
        response = self.client.put(
            "/api/admin/devices/" + view["devices"][0]["ref"] + "/selection",
            auth=self.auth, json={"revision": view["revision"],
                                  "capabilities": [], "alexa_name": "bad\\nname".replace("\\n", "\n")},
            headers={"X-CSRF-Token": view["csrf_token"]})
        self.assertEqual(response.status_code, 422)

    def test_sync_mismatch_does_not_contact_cloud(self):
        view = self.view()
        response = self.client.post("/catalog/sync", auth=self.auth, data={
            "revision": view["revision"], "csrf_token": view["csrf_token"],
            "region": "central-europe", "client_id": "wrong", "client_secret": "synthetic"})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.view()["revision"], view["revision"])

    def test_sync_preserves_selection_and_alias(self):
        import hashlib
        data = self.store.load()
        data["project_key"] = hashlib.sha256(b"central-europe:fake-id").hexdigest()
        data["devices"][0]["selected_capabilities"] = ["target_temperature"]
        data["devices"][0]["alexa_name"] = "Living room"
        self.store.save(data)
        class Provider:
            def __init__(self, *args):
                pass
            def list_devices(self):
                return [dict(id="fake-thermostat", name="New name", product_name="Synthetic",
                             category="wk", online=True, subdevice=True)]
            def specification(self, device_id):
                return {"functions": [{"code": "temp_set"}],
                        "status": [{"code": "temp_set"}]}
        self.client = TestClient(create_app(self.store.path, PASSWORD, provider_factory=Provider),
                                 base_url="http://localhost")
        view = self.view()
        form = {"revision": view["revision"], "csrf_token": view["csrf_token"],
                "region": "central-europe", "client_id": "fake-id", "client_secret": "DO_NOT_STORE"}
        response = self.client.post("/catalog/sync", auth=self.auth, data=form, follow_redirects=False)
        self.assertEqual(response.status_code, 303)
        saved = self.store.load()
        self.assertEqual(saved["devices"][0]["selected_capabilities"], ["target_temperature"])
        self.assertEqual(saved["devices"][0]["alexa_name"], "Living room")
        self.assertNotIn("DO_NOT_STORE", self.store.path.read_text())
        self.assertEqual(self.client.post("/catalog/sync", auth=self.auth, data=form).status_code, 409)
        class EmptyProvider(Provider):
            def list_devices(self):
                return []
        self.client = TestClient(create_app(self.store.path, PASSWORD, provider_factory=EmptyProvider),
                                 base_url="http://localhost")
        view = self.view()
        form.update(revision=view["revision"], csrf_token=view["csrf_token"])
        self.assertEqual(self.client.post("/catalog/sync", auth=self.auth, data=form).status_code, 409)
        self.assertEqual(self.view()["selected_devices"], 1)

    def test_sync_validation_does_not_echo_credentials(self):
        view = self.view()
        response = self.client.post("/catalog/sync", auth=self.auth, data={
            "revision": view["revision"], "csrf_token": view["csrf_token"],
            "client_secret": "DO_NOT_ECHO"})
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("DO_NOT_ECHO", response.text)


    def test_encrypted_credentials_lifecycle(self):
        import hashlib
        data = self.store.load()
        data["project_key"] = hashlib.sha256(b"central-europe:fake-id").hexdigest()
        self.store.save(data)
        calls = []
        class Provider:
            def __init__(self, client_id, secret, region):
                calls.append((client_id, secret, region))
            def list_devices(self):
                return [dict(id="fake-thermostat", name="Synthetic", product_name="Synthetic",
                             category="wk", online=True, subdevice=True)]
            def specification(self, device_id):
                return {"functions": [{"code": "temp_set"}], "status": [{"code": "temp_set"}]}
        def client(key):
            return TestClient(create_app(self.store.path, PASSWORD, provider_factory=Provider,
                                        credential_key=key), base_url="http://localhost")
        key = "a1" * 32
        self.client = client(key)
        view = self.view()
        form = {"revision": view["revision"], "csrf_token": view["csrf_token"],
                "region": "central-europe", "client_id": "fake-id",
                "client_secret": "SYNTHETIC_SECRET_DO_NOT_STORE", "remember": "true"}
        self.assertEqual(self.client.post("/catalog/sync", auth=self.auth, data=form,
                                         follow_redirects=False).status_code, 303)
        vault_path = self.store.path.with_name("cloud-credentials.json")
        self.assertEqual(vault_path.stat().st_mode & 0o777, 0o600)
        for value in ("fake-id", "SYNTHETIC_SECRET_DO_NOT_STORE", key):
            self.assertNotIn(value, vault_path.read_text())
        self.assertTrue(self.view()["cloud_credentials"]["usable"])
        self.assertNotIn("SYNTHETIC_SECRET_DO_NOT_STORE", self.client.get("/", auth=self.auth).text)
        self.client = client(key)
        view = self.view()
        form = {"revision": view["revision"], "csrf_token": view["csrf_token"]}
        self.assertEqual(self.client.post("/catalog/sync-saved", auth=self.auth, data=form,
                                         follow_redirects=False).status_code, 303)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0], calls[1])
        self.client = client("b2" * 32)
        view = self.view()
        self.assertFalse(view["cloud_credentials"]["usable"])
        form = {"revision": view["revision"], "csrf_token": view["csrf_token"]}
        self.assertEqual(self.client.post("/catalog/sync-saved", auth=self.auth, data=form).status_code, 409)
        self.assertEqual(len(calls), 2)
        self.assertEqual(self.client.post("/cloud/forget", auth=self.auth,
                         data={**form, "csrf_token": "bad"}).status_code, 403)
        self.assertTrue(vault_path.exists())
        self.assertEqual(self.client.post("/cloud/forget", auth=self.auth, data=form,
                                         follow_redirects=False).status_code, 303)
        self.assertFalse(vault_path.exists())
        self.assertFalse(self.view()["cloud_credentials"]["configured"])

    def test_vault_rejects_tampering_and_other_project(self):
        from cryptography.exceptions import InvalidTag
        from alexa_tuya_skill.cloud_credentials import CloudCredentials, CredentialVault
        creds = CloudCredentials("central-europe", "fake-id", "fake-secret")
        vault = CredentialVault(self.store.path.with_name("vault.json"), "c3" * 32)
        vault.save(creds, creds.project_key)
        record = vault.load_record()
        self.assertEqual(vault.decrypt(record, creds.project_key), creds)
        with self.assertRaises(InvalidTag):
            vault.decrypt(record, "other-project")
        import base64
        raw = bytearray(base64.b64decode(record["ciphertext"]))
        raw[0] ^= 1
        record["ciphertext"] = base64.b64encode(raw).decode()
        with self.assertRaises(InvalidTag):
            vault.decrypt(record, creds.project_key)

    def test_remember_requires_master_key(self):
        self.client = TestClient(create_app(self.store.path, PASSWORD, credential_key=""),
                                 base_url="http://localhost")
        view = self.view()
        response = self.client.post("/catalog/sync", auth=self.auth, data={
            "revision": view["revision"], "csrf_token": view["csrf_token"],
            "region": "central-europe", "client_id": "fake-id", "client_secret": "fake-secret",
            "remember": "true"})
        self.assertEqual(response.status_code, 503)
        self.assertFalse(self.store.path.with_name("cloud-credentials.json").exists())


    def policy(self, view, index=0, **kwargs):
        payload = {"revision": view["revision"], "blocked": False, "allow_write": False,
                   "min_c": 10, "max_c": 28, **kwargs}
        return self.client.put("/api/admin/devices/" + view["devices"][index]["ref"] + "/policy",
                               auth=self.auth, json=payload,
                               headers={"X-CSRF-Token": view["csrf_token"]})

    def test_write_default_denied_and_explicit_limits(self):
        from alexa_tuya_skill.device_catalog import authorize_setpoint
        view = self.view()
        self.assertEqual(self.policy(view, allow_write=True).status_code, 422)
        self.assertEqual(self.put(view, ["target_temperature"]).status_code, 200)
        with self.assertRaises(PermissionError):
            authorize_setpoint(self.store.load(), "fake-thermostat", 20)
        view = self.view()
        self.assertEqual(self.policy(view, allow_write=True, min_c=25, max_c=10).status_code, 422)
        self.assertEqual(self.policy(view, allow_write=True, min_c=0).status_code, 422)
        self.assertEqual(self.policy(view, allow_write=True).status_code, 200)
        self.assertEqual(authorize_setpoint(self.store.load(), "fake-thermostat", 20), 20)
        with self.assertRaises(ValueError):
            authorize_setpoint(self.store.load(), "fake-thermostat", 29)
        self.assertEqual(self.put(self.view(), []).status_code, 200)
        with self.assertRaises(PermissionError):
            authorize_setpoint(self.store.load(), "fake-thermostat", 20)

    def test_block_clears_and_unblock_does_not_restore(self):
        self.assertEqual(self.put(self.view(), ["target_temperature"]).status_code, 200)
        self.assertEqual(self.policy(self.view(), allow_write=True).status_code, 200)
        self.assertEqual(self.policy(self.view(), blocked=True).status_code, 200)
        view = self.view()
        self.assertEqual(view["selected_devices"], 0)
        self.assertEqual(view["write_enabled_devices"], 0)
        self.assertTrue(view["devices"][0]["blocked"])
        self.assertEqual(self.put(view, ["target_temperature"]).status_code, 422)
        self.assertEqual(self.policy(view, blocked=False).status_code, 200)
        self.assertEqual(self.view()["selected_devices"], 0)

    def test_block_survives_disappearance_and_refresh(self):
        from alexa_tuya_skill.device_catalog import refresh_catalog
        self.assertEqual(self.policy(self.view(), index=1, blocked=True).status_code, 200)
        class Provider:
            items = []
            def list_devices(self):
                return self.items
            def specification(self, device_id):
                return {"functions": [{"code": "switch_1"}],
                        "status": [{"code": "switch_1"}]}
        provider = Provider()
        before = self.store.load()
        empty = refresh_catalog(provider, before["project_key"], before)
        self.assertEqual(empty["blocked_ids"], ["fake-plug"])
        provider.items = [dict(id="fake-plug", name="New plug", category="cz", online=True,
                               subdevice=False, product_name="Synthetic")]
        back = refresh_catalog(provider, before["project_key"], empty)
        self.assertTrue(back["devices"][0]["blocked"])
        self.assertEqual(back["devices"][0]["selected_capabilities"], [])

    def test_policy_security_and_stale_revision(self):
        view = self.view()
        path = "/api/admin/devices/" + view["devices"][1]["ref"] + "/policy"
        payload = {"revision": view["revision"], "blocked": True, "allow_write": False}
        self.assertEqual(self.client.put(path, json=payload).status_code, 401)
        self.assertEqual(self.client.put(path, auth=self.auth, json=payload).status_code, 403)
        self.assertEqual(self.policy(view, index=1, blocked=True).status_code, 200)
        self.assertEqual(self.policy(view, index=1, blocked=False).status_code, 409)

    def test_policy_form(self):
        self.assertEqual(self.put(self.view(), ["target_temperature"]).status_code, 200)
        view = self.view()
        url = "/devices/" + view["devices"][0]["ref"] + "/policy"
        response = self.client.post(url, auth=self.auth, data={
            "revision": view["revision"], "csrf_token": view["csrf_token"],
            "allow_write": "true", "min_c": "12", "max_c": "25"}, follow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(self.view()["devices"][0]["temperature_policy"], {"min_c": 12, "max_c": 25})

    def test_cli_clear_revokes_and_offline_denies(self):
        from alexa_tuya_skill.device_catalog import authorize_setpoint, clear_selection
        self.assertEqual(self.put(self.view(), ["target_temperature"]).status_code, 200)
        self.assertEqual(self.policy(self.view(), allow_write=True).status_code, 200)
        data = self.store.load()
        data["devices"][0]["online"] = False
        with self.assertRaises(PermissionError):
            authorize_setpoint(data, "fake-thermostat", 20)
        clear_selection(data, 1)
        self.assertNotIn("temperature_policy", data["devices"][0])


    def discovery(self):
        response = self.client.get("/api/admin/alexa/discovery-preview", auth=self.auth)
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertTrue(result["preview"])
        self.assertEqual(result["response"]["event"]["header"]["name"], "Discover.Response")
        return result

    def test_discovery_default_empty_and_authentication(self):
        self.assertEqual(self.client.get("/api/admin/alexa/discovery-preview").status_code, 401)
        self.assertEqual(self.discovery()["response"]["event"]["payload"]["endpoints"], [])

    def test_discovery_without_write_only_sensor(self):
        self.assertEqual(self.put(self.view(), ["target_temperature", "ambient_temperature"]).status_code, 200)
        result = self.discovery()
        endpoints = result["response"]["event"]["payload"]["endpoints"]
        self.assertEqual(len(endpoints), 1)
        self.assertEqual(endpoints[0]["displayCategories"], ["TEMPERATURE_SENSOR"])
        self.assertEqual(result["notices"][0]["reason"], "write_policy_required")
        self.assertNotIn("Alexa.ThermostatController", str(endpoints))
        self.assertNotIn("fake-thermostat", str(result))

    def test_discovery_heating_profile_with_explicit_policy(self):
        data = self.store.load()
        data["devices"][0]["product_name"] = "beca_zigbee"
        self.store.save(data)
        self.assertEqual(self.put(self.view(), ["target_temperature", "ambient_temperature"]).status_code, 200)
        self.assertEqual(self.policy(self.view(), allow_write=True).status_code, 200)
        endpoint = self.discovery()["response"]["event"]["payload"]["endpoints"][0]
        self.assertEqual(endpoint["displayCategories"], ["THERMOSTAT", "TEMPERATURE_SENSOR"])
        controller = next(c for c in endpoint["capabilities"]
                          if c["interface"] == "Alexa.ThermostatController")
        self.assertEqual(controller["configuration"]["supportedModes"], ["HEAT"])
        self.assertEqual(controller["properties"]["supported"], [{"name": "targetSetpoint"}])
        self.assertNotIn("Alexa.PowerController", str(endpoint))
        data = self.store.load()
        data["devices"][0]["alexa_name"] = "New name"
        data["devices"][0]["online"] = False
        self.store.save(data)
        updated = self.discovery()["response"]["event"]["payload"]["endpoints"][0]
        self.assertEqual(updated["endpointId"], endpoint["endpointId"])
        self.assertEqual(updated["friendlyName"], "New name")
        self.assertEqual(self.policy(self.view(), blocked=True).status_code, 200)
        self.assertEqual(self.discovery()["response"]["event"]["payload"]["endpoints"], [])

    def test_discovery_unknown_heating_profile_not_advertised(self):
        self.assertEqual(self.put(self.view(), ["target_temperature"]).status_code, 200)
        self.assertEqual(self.policy(self.view(), allow_write=True).status_code, 200)
        result = self.discovery()
        self.assertEqual(result["response"]["event"]["payload"]["endpoints"], [])
        self.assertEqual(result["notices"][0]["reason"], "heating_profile_not_verified")


    def state_fixture(self, write=False, online=True, invalid=False):
        import hashlib
        import json
        from alexa_tuya_skill.cloud_credentials import CloudCredentials, CredentialVault
        key = "d4" * 32
        credentials = CloudCredentials("central-europe", "fake-id", "fake-secret")
        data = self.store.load()
        data["project_key"] = credentials.project_key
        d = data["devices"][0]
        d["product_name"] = "beca_zigbee"
        d["selected_capabilities"] = ["target_temperature", "ambient_temperature"]
        if write:
            d["temperature_policy"] = {"min_c": 10, "max_c": 28}
        self.store.save(data)
        CredentialVault(self.store.path.with_name("cloud-credentials.json"), key).save(
            credentials, credentials.project_key)
        calls = []
        class Provider:
            def __init__(self, *args):
                pass
            def list_devices(self):
                calls.append("list")
                return [{"id": "fake-thermostat", "category": "wk", "online": online,
                         "product_name": "beca_zigbee"}]
            def specification(self, device_id):
                calls.append("spec")
                def meta(code, scale):
                    return {"code": code, "type": "Integer",
                            "values": json.dumps({"unit": "℃", "min": 0,
                            "max": 70 * 10**scale, "scale": scale, "step": 1})}
                return {"category": "wk", "functions": [meta("temp_set", 0)],
                        "status": [meta("temp_current", 1), meta("temp_set", 0)]}
            def status(self, device_id):
                calls.append("status")
                return [{"code": "temp_current", "value": "bad" if invalid else 193},
                        {"code": "temp_set", "value": 21}]
        self.client = TestClient(create_app(self.store.path, PASSWORD, provider_factory=Provider,
                                            credential_key=key), base_url="http://localhost")
        view = self.view()
        endpoint = self.discovery()["response"]["event"]["payload"]["endpoints"][0]
        return {"endpoint": endpoint["endpointId"], "revision": view["revision"],
                "csrf_token": view["csrf_token"]}, calls

    def test_state_read_only_scaled_and_filtered(self):
        form, calls = self.state_fixture()
        response = self.client.post("/api/admin/alexa/state-preview", auth=self.auth, data=form)
        self.assertEqual(response.status_code, 200)
        result = response.json()
        props = result["response"]["context"]["properties"]
        values = {p["name"]: p["value"] for p in props}
        self.assertEqual(values["temperature"], {"value": 19.3, "scale": "CELSIUS"})
        self.assertEqual(values["connectivity"], {"value": "OK"})
        self.assertNotIn("targetSetpoint", values)
        self.assertEqual(calls, ["list", "spec", "status"])
        self.assertNotIn("fake-secret", response.text)
        self.assertNotIn("fake-thermostat", response.text)
        self.assertTrue(result["preview"])

    def test_state_with_write_policy_reports_setpoint_without_writing(self):
        form, calls = self.state_fixture(write=True)
        response = self.client.post("/api/admin/alexa/state-preview", auth=self.auth, data=form)
        self.assertEqual(response.status_code, 200)
        props = response.json()["response"]["context"]["properties"]
        values = {p["name"]: p["value"] for p in props}
        self.assertEqual(values["targetSetpoint"], {"value": 21.0, "scale": "CELSIUS"})

    def test_state_offline_no_fabricated_values(self):
        form, calls = self.state_fixture(online=False)
        response = self.client.post("/api/admin/alexa/state-preview", auth=self.auth, data=form)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(calls, ["list"])
        self.assertNotIn("StateReport", response.text)

    def test_state_invalid_data_fails_closed(self):
        form, calls = self.state_fixture(invalid=True)
        response = self.client.post("/api/admin/alexa/state-preview", auth=self.auth, data=form)
        self.assertEqual(response.status_code, 503)

    def test_state_security(self):
        form, calls = self.state_fixture()
        path = "/api/admin/alexa/state-preview"
        self.assertEqual(self.client.post(path, data=form).status_code, 401)
        self.assertEqual(self.client.post(path, auth=self.auth,
                         data={**form, "csrf_token": "bad"}).status_code, 403)
        self.assertEqual(self.client.post(path, auth=self.auth,
                         data={**form, "endpoint": "unknown"}).status_code, 404)
        self.assertEqual(self.client.post(path, auth=self.auth,
                         data={**form, "revision": "stale"}).status_code, 409)
        self.assertEqual(calls, [])


    def control_request(self, form, operation, temperature):
        return self.client.post("/api/admin/alexa/control-preview", auth=self.auth,
                                data={**form, "operation": operation, "temperature": temperature})

    def test_control_absolute_preview(self):
        form, calls = self.state_fixture(write=True)
        response = self.control_request(form, "SetTargetTemperature", "22")
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertFalse(result["command_sent"])
        self.assertEqual(result["current_setpoint_c"], 21)
        self.assertEqual(result["requested_setpoint_c"], 22)
        self.assertEqual(result["tuya_command_preview"], {"commands": [{"code": "temp_set", "value": 22}]})
        self.assertEqual(calls, ["list", "spec", "status"])
        self.assertNotIn("fake-thermostat", response.text)

    def test_control_relative_preview(self):
        form, calls = self.state_fixture(write=True)
        response = self.control_request(form, "AdjustTargetTemperature", "-2")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["requested_setpoint_c"], 19)
        self.assertEqual(calls, ["list", "spec", "status"])

    def test_control_absolute_policy_rejected_without_cloud(self):
        form, calls = self.state_fixture(write=True)
        self.assertEqual(self.control_request(form, "SetTargetTemperature", "29").status_code, 422)
        self.assertEqual(calls, [])

    def test_control_relative_policy_and_device_step(self):
        form, calls = self.state_fixture(write=True)
        self.assertEqual(self.control_request(form, "AdjustTargetTemperature", "8").status_code, 422)
        self.assertEqual(self.control_request(form, "SetTargetTemperature", "21.5").status_code, 422)

    def test_control_no_permission(self):
        form, calls = self.state_fixture()
        self.assertEqual(self.control_request(form, "SetTargetTemperature", "22").status_code, 403)
        self.assertEqual(calls, [])

    def test_control_offline(self):
        form, calls = self.state_fixture(write=True, online=False)
        self.assertEqual(self.control_request(form, "SetTargetTemperature", "22").status_code, 409)
        self.assertEqual(calls, ["list"])

    def test_control_malformed_and_csrf(self):
        form, calls = self.state_fixture(write=True)
        self.assertEqual(self.control_request(form, "SetTargetTemperature", "NaN").status_code, 422)
        self.assertEqual(self.control_request(form, "SetThermostatMode", "1").status_code, 422)
        self.assertEqual(self.control_request({**form, "csrf_token": "bad"},
                         "SetTargetTemperature", "22").status_code, 403)
        self.assertEqual(calls, [])

    def test_control_payload_contract(self):
        from alexa_tuya_skill.alexa_control import parse_temperature_request
        self.assertEqual(parse_temperature_request("AdjustTargetTemperature",
                         {"targetSetpointDelta": {"value": -1, "scale": "CELSIUS"}}), -1)
        for payload in (
            {"targetSetpoint": {"value": 72, "scale": "FAHRENHEIT"}},
            {"targetSetpoint": {"value": True, "scale": "CELSIUS"}},
            {"targetSetpoint": {"value": 20, "scale": "CELSIUS"}, "schedule": {}},
        ):
            with self.assertRaises(ValueError):
                parse_temperature_request("SetTargetTemperature", payload)
