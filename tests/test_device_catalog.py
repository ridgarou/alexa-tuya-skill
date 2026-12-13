import json
import tempfile
import unittest
from pathlib import Path

from alexa_tuya_skill.device_catalog import (
    refresh_catalog, select_capability, clear_selection, summary)
from alexa_tuya_skill.session import SessionStore


class Provider:
    def __init__(self):
        self.items = ["fake-thermostat", "fake-plug"]
        self.specs = {
            "fake-thermostat": {"functions": [{"code": "temp_set"}, {"code": "switch"}],
                                "status": [{"code": "temp_set"}, {"code": "temp_current"}, {"code": "switch"}]},
            "fake-plug": {"functions": [{"code": "switch_1"}],
                          "status": [{"code": "switch_1"}]},
        }

    def list_devices(self):
        return [dict(id=i, name="Private " + i, product_name="Synthetic",
                     category="wk" if i.endswith("thermostat") else "cz",
                     online=True, subdevice=True) for i in self.items]

    def specification(self, device_id):
        return self.specs[device_id]


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.provider = Provider()
        self.data = refresh_catalog(self.provider, "fake-project")

    def test_default_no_selections(self):
        self.assertEqual(summary(self.data)["selected_devices"], 0)

    def test_explicit_mvp_selection(self):
        with self.assertRaises(PermissionError):
            select_capability(self.data, 2, "target_temperature")
        with self.assertRaises(ValueError):
            select_capability(self.data, 1, "power_channel:switch_1", confirmed=True)
        with self.assertRaises(ValueError):
            select_capability(self.data, 2, "power", confirmed=True)
        select_capability(self.data, 2, "target_temperature", confirmed=True)
        self.assertEqual(summary(self.data)["selected_devices"], 1)
        clear_selection(self.data, 2)
        self.assertEqual(summary(self.data)["selected_devices"], 0)

    def test_refresh_preserves_only_existing_selection(self):
        select_capability(self.data, 2, "target_temperature", confirmed=True)
        self.provider.items.reverse()
        new = refresh_catalog(self.provider, "fake-project", self.data)
        self.assertEqual(new["devices"][1]["selected_capabilities"], ["target_temperature"])
        self.provider.specs["fake-thermostat"] = {"status": [{"code": "temp_set"}]}
        new = refresh_catalog(self.provider, "fake-project", new)
        self.assertEqual(summary(new)["selected_devices"], 0)

    def test_removed_device_drops_selection(self):
        select_capability(self.data, 2, "target_temperature", confirmed=True)
        self.provider.items.remove("fake-thermostat")
        new = refresh_catalog(self.provider, "fake-project", self.data)
        self.assertEqual(summary(new)["selected_devices"], 0)

    def test_project_mismatch(self):
        with self.assertRaises(ValueError):
            refresh_catalog(self.provider, "other-project", self.data)

    def test_private_summary(self):
        output = json.dumps(summary(self.data))
        for value in ("fake-thermostat", "Private", "fake-project"):
            self.assertNotIn(value, output)

    def test_persistence(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "catalog.json"
            store = SessionStore(path)
            select_capability(self.data, 2, "ambient_temperature", confirmed=True)
            with store.locked():
                store.save(self.data)
            second = SessionStore(path)
            with second.locked():
                self.assertEqual(second.load(), self.data)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
