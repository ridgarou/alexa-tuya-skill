"""Offline unittest coverage for the write path; never touches a real device."""
import hashlib
import hmac
import json
import unittest

from alexa_tuya_skill.cloud_api import CloudApiProvider, encode_temperature


def meta(scale=0, step=1):
    return {"code": "temp_set", "type": "Integer",
            "values": json.dumps({"unit": "℃", "min": 0, "max": 45 * 10**scale,
                                  "scale": scale, "step": step})}


class WriteTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.posts = []

        def get(host, path, headers):
            self.calls.append(path)
            if path.startswith("/v1.0/token"):
                return {"success": True, "result": {"access_token": "fake-token", "expire_time": 7200}}
            return {"success": True, "result": {"category": "wk", "functions": [meta()]}}

        def post(host, path, headers, body):
            self.posts.append((path, headers, body))
            return {"success": True, "result": True}

        self.provider = CloudApiProvider("fake-id", "fake-secret", "central-europe",
                                         get, post_transport=post,
                                         allowed_write_devices={"fake-thermostat"})

    def test_denied_before_network(self):
        with self.assertRaises(PermissionError):
            self.provider.set_target_temperature("fake-thermostat", 11)
        with self.assertRaises(PermissionError):
            self.provider.set_target_temperature("other", 11, confirmed=True)
        with self.assertRaises(ValueError):
            self.provider.set_target_temperature("fake-thermostat", 45, confirmed=True)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.posts, [])

    def test_scale_and_step(self):
        self.assertEqual(encode_temperature("21.5", meta(1, 5)), 215)
        with self.assertRaises(ValueError):
            encode_temperature("21.5", meta())
        with self.assertRaises(ValueError):
            encode_temperature("21.2", meta(1, 5))

    def test_signed_exact_body(self):
        self.assertTrue(self.provider.set_target_temperature("fake-thermostat", 11, confirmed=True))
        self.assertEqual(len(self.posts), 1)
        path, headers, body = self.posts[0]
        self.assertEqual(path, "/v1.0/iot-03/devices/fake-thermostat/commands")
        self.assertEqual(json.loads(body), {"commands": [{"code": "temp_set", "value": 11}]})
        message = ("fake-idfake-token" + headers["t"] + headers["nonce"] +
                   "POST\n" + hashlib.sha256(body).hexdigest() + "\n\n" + path)
        self.assertEqual(headers["sign"], hmac.new(b"fake-secret", message.encode(),
                                                  hashlib.sha256).hexdigest().upper())

    def test_reject_false_ack(self):
        self.provider._post_transport = lambda *args: {"success": True, "result": False}
        with self.assertRaises(RuntimeError):
            self.provider.set_target_temperature("fake-thermostat", 11, confirmed=True)
