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
        self.client = TestClient(create_app(self.store.path, PASSWORD),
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
