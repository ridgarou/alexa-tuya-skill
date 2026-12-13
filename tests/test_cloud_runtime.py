"""Synthetic transport tests: no network or physical devices."""
import json
import unittest

from alexa_tuya_skill.cloud_api import CloudApiProvider, CloudApiError
from alexa_tuya_skill.cloud_runtime import CloudRuntime


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.runtime = CloudRuntime(clock=lambda: self.now)
        self.calls = []
        self.tokens = 0
        self.reject = None
        self.post_error = False

    def get(self, host, path, headers):
        self.calls.append(("GET", path))
        if path.startswith("/v1.0/token?"):
            self.tokens += 1
            return {"success": True, "result": {"access_token": "fake-token-"+str(self.tokens),
                                               "expire_time": 120}}
        if self.reject == headers.get("access_token"):
            return {"success": False, "code": 1010}
        if path.endswith("/specification"):
            meta = {"code": "temp_set", "type": "Integer",
                    "values": json.dumps({"unit": "C", "min": 0, "max": 45, "scale": 0, "step": 1})}
            return {"success": True, "result": {"category": "wk", "functions": [meta], "status": [meta]}}
        return {"success": True, "result": [{"code": "temp_set", "value": 10}]}

    def post(self, host, path, headers, body):
        self.calls.append(("POST", path))
        if self.post_error:
            return {"success": False, "code": 1011}
        return {"success": True, "result": True}

    def provider(self, secret="fake-secret", **kwargs):
        return CloudApiProvider("fake-id", secret, "central-europe", self.get,
                                post_transport=self.post, runtime=self.runtime, **kwargs)

    def test_token_shared_across_requests_and_expiry(self):
        self.provider().status("fake-device")
        self.provider().status("fake-device")
        self.assertEqual(self.tokens, 1)
        self.now = 60
        self.provider().status("fake-device")
        self.assertEqual(self.tokens, 2)

    def test_credentials_isolation_and_fresh_manual(self):
        self.provider().status("fake-device")
        self.provider(secret="different-secret").status("fake-device")
        self.provider(share_token=False).status("fake-device")
        self.assertEqual(self.tokens, 3)

    def test_spec_cache_copy_and_expiry(self):
        a = self.provider(cache_specifications=True).specification("fake-device")
        a["functions"].clear()
        b = self.provider(cache_specifications=True).specification("fake-device")
        self.assertEqual(len(b["functions"]), 1)
        self.assertEqual(sum(p.endswith("/specification") for _, p in self.calls), 1)
        self.now = 60
        self.provider(cache_specifications=True).specification("fake-device")
        self.assertEqual(sum(p.endswith("/specification") for _, p in self.calls), 2)

    def test_write_never_uses_spec_cache(self):
        self.provider(cache_specifications=True).specification("fake-device")
        self.provider(cache_specifications=True, allowed_write_devices={"fake-device"}).set_target_temperature(
            "fake-device", 11, confirmed=True)
        self.assertEqual(sum(p.endswith("/specification") for _, p in self.calls), 2)
        self.assertEqual(sum(m == "POST" for m, _ in self.calls), 1)

    def test_status_never_cached(self):
        self.provider(cache_specifications=True).status("fake-device")
        self.provider(cache_specifications=True).status("fake-device")
        self.assertEqual(sum(p.endswith("/status") for _, p in self.calls), 2)

    def test_token_rejected_get_retries_once(self):
        self.provider().status("fake-device")
        self.reject = "fake-token-1"
        self.provider().status("fake-device")
        self.assertEqual(self.tokens, 2)
        self.assertEqual(sum(p.endswith("/status") for _, p in self.calls), 3)
        self.assertEqual(self.runtime.snapshot()["failed_requests"], 1)

    def test_token_rejected_post_never_retries(self):
        self.post_error = True
        with self.assertRaises(CloudApiError):
            self.provider(allowed_write_devices={"fake-device"}).set_target_temperature(
                "fake-device", 11, confirmed=True)
        self.assertEqual(sum(m == "POST" for m, _ in self.calls), 1)
        self.provider().status("fake-device")
        self.assertEqual(self.tokens, 2)

    def test_clear_and_metrics_privacy(self):
        self.provider(cache_specifications=True).specification("fake-device")
        self.provider(cache_specifications=True).specification("fake-device")
        metrics = self.runtime.snapshot()
        self.assertEqual(metrics["requests"], 2)
        self.assertEqual(metrics["specification_hits"], 1)
        self.assertEqual(metrics["token_requests"], 1)
        self.assertNotIn("fake", str(metrics))
        self.runtime.clear()
        self.assertEqual(self.runtime.snapshot()["token_entries"], 0)
        self.assertEqual(self.runtime.snapshot()["specification_entries"], 0)
        self.assertEqual(self.runtime.snapshot()["requests"], 2)

    def test_bounded_caches(self):
        self.runtime = CloudRuntime(clock=lambda: self.now, max_tokens=2, max_specs=2)
        for i in range(5):
            self.provider(secret="secret-"+str(i), cache_specifications=True).specification("fake-"+str(i))
        metrics = self.runtime.snapshot()
        self.assertEqual(metrics["token_entries"], 2)
        self.assertEqual(metrics["specification_entries"], 2)
