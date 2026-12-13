import json
import unittest

from alexa_tuya_skill.cloud_api import CloudApiProvider
from alexa_tuya_skill.cloud_inventory_probe import catalog


def item(i):
    return {"id": f"fake-{i}", "name": "Private name", "category": "wk",
            "productName": "Synthetic", "isOnline": True, "sub": True,
            "localKey": "DO_NOT_PRINT"}


class InventoryTests(unittest.TestCase):
    def provider(self, pages):
        calls = []
        def get(host, path, headers):
            calls.append(path)
            if path.startswith("/v1.0/token"):
                result = {"access_token": "fake-token", "expire_time": 7200}
            elif path.endswith("/specification"):
                result = {"functions": [{"code": "temp_set"}],
                          "status": [{"code": "temp_current"}]}
            else:
                result = pages.pop(0)
            return {"success": True, "result": result}
        def post(*args):
            self.fail("Inventory must not write")
        return CloudApiProvider("fake", "secret", "central-europe", get,
                                post_transport=post), calls

    def test_pagination_and_projection(self):
        provider, calls = self.provider([[item(i) for i in range(20)], [item(20)]])
        result = catalog(provider)
        self.assertEqual(result["count"], 21)
        self.assertEqual(calls[1:], [
            "/v2.0/cloud/thing/device?page_size=20",
            "/v2.0/cloud/thing/device?last_id=fake-19&page_size=20"])
        serialized = json.dumps(result)
        for private in ("fake-19", "Private name", "DO_NOT_PRINT"):
            self.assertNotIn(private, serialized)

    def test_details(self):
        provider, calls = self.provider([[item(1)]])
        result = catalog(provider, details=True, show_names=True)
        self.assertEqual(result["devices"][0]["function_codes"], ["temp_set"])
        self.assertEqual(result["devices"][0]["name"], "Private name")
        self.assertEqual(len(calls), 3)

    def test_repeated_page_rejected(self):
        page = [item(i) for i in range(20)]
        provider, _ = self.provider([page, page])
        with self.assertRaises(RuntimeError):
            provider.list_devices()

    def test_empty_project(self):
        provider, _ = self.provider([[]])
        self.assertEqual(catalog(provider)["count"], 0)
