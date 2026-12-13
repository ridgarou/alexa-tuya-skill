"""Offline Alexa envelope tests using synthetic Cloud callbacks only."""
import tempfile
import unittest
from pathlib import Path

from alexa_tuya_skill.alexa_discovery import endpoint_id
from alexa_tuya_skill.alexa_protocol import handle_local_directive
from alexa_tuya_skill.alexa_state import preview_state, EndpointUnavailable
from alexa_tuya_skill.cloud_api import CloudApiError
from alexa_tuya_skill.command_execution import execute_temperature
from alexa_tuya_skill.session import SessionStore
from test_command_execution import Provider, payload


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.journal = SessionStore(Path(temp.name) / "journal.json")
        self.device = dict(id="synthetic-device", name="Synthetic", product_name="beca_zigbee",
                           category="wk", online=True, subdevice=True,
                           specification_state="complete", candidate_capabilities=["target_temperature"],
                           selected_capabilities=["target_temperature"],
                           temperature_policy={"min_c": 10, "max_c": 28})
        self.catalog = dict(schema_version=1, project_key="synthetic-project",
                            synced_at="2000-01-01T00:00:00Z", devices=[self.device])
        self.ref = endpoint_id(self.catalog, self.device)
        self.provider = Provider()
        self.provider.list_devices = lambda: [
            dict(id="synthetic-device", category="wk", online=True, product_name="beca_zigbee")]
        self.calls = []

    def request(self, name="AdjustTargetTemperature", ns="Alexa.ThermostatController",
                value=None, ref=None, message_id="synthetic-message"):
        return {"directive": {"header": {"namespace": ns, "name": name, "payloadVersion": "3",
                    "messageId": message_id, "correlationToken": "synthetic-correlation"},
                "endpoint": {"endpointId": self.ref if ref is None else ref,
                             "scope": {"type": "BearerToken", "token": "SYNTHETIC_TOKEN"}},
                "payload": payload(1, relative=True) if value is None else value}}

    def execute(self, ref, name, value, request_id):
        self.calls.append(request_id)
        return execute_temperature(self.catalog, ref, name, value, request_id,
                                   self.provider, self.journal, confirmed=True, sleep=lambda _: None)

    def handle(self, event, execute=None, read=None):
        return handle_local_directive(event, self.catalog,
            read_state=read or (lambda ref: preview_state(self.catalog, ref, self.provider)),
            execute_control=execute or self.execute)

    def assert_error(self, result, kind):
        event = result["event"]
        self.assertEqual(event["header"]["name"], "ErrorResponse")
        self.assertEqual(event["header"]["correlationToken"], "synthetic-correlation")
        self.assertEqual(event["payload"]["type"], kind)
        self.assertNotIn("SYNTHETIC_TOKEN", str(result))

    def test_discovery_no_callbacks(self):
        event = self.request("Discover", "Alexa.Discovery", {})
        result = self.handle(event)
        self.assertEqual(result["event"]["header"]["name"], "Discover.Response")
        self.assertEqual(len(result["event"]["payload"]["endpoints"]), 1)
        self.assertEqual(self.calls, [])

    def test_report_state_correlation(self):
        result = self.handle(self.request("ReportState", "Alexa", {}))
        self.assertEqual(result["event"]["header"]["name"], "StateReport")
        self.assertEqual(result["event"]["header"]["correlationToken"], "synthetic-correlation")
        self.assertEqual(result["context"]["properties"][0]["value"]["value"], 10)
        self.assertEqual(self.provider.writes, [])

    def test_confirmed_control_and_duplicate(self):
        event = self.request()
        first = self.handle(event)
        second = self.handle(event)
        self.assertEqual(first["event"]["header"]["name"], "Response")
        self.assertEqual(first["context"]["properties"][0]["value"]["value"], 11)
        self.assertEqual(first["context"], second["context"])
        self.assertNotEqual(first["event"]["header"]["messageId"], second["event"]["header"]["messageId"])
        self.assertEqual(self.calls[0], self.calls[1])
        self.assertEqual(len(self.provider.writes), 1)
        self.assertNotIn("SYNTHETIC_TOKEN", str(first))

    def test_policy_error_range(self):
        result = self.handle(self.request("SetTargetTemperature", value=payload(35)))
        self.assert_error(result, "TEMPERATURE_VALUE_OUT_OF_RANGE")
        self.assertEqual(result["event"]["payload"]["validRange"]["minimumValue"]["value"], 10)
        self.assertEqual(result["event"]["payload"]["validRange"]["maximumValue"]["value"], 28)
        self.assertEqual(self.provider.writes, [])

    def test_invalid_value(self):
        result = self.handle(self.request("SetTargetTemperature", value=payload(21.5)))
        self.assert_error(result, "INVALID_VALUE")
        self.assertEqual(self.provider.writes, [])

    def test_no_endpoint_and_unsupported_directive(self):
        self.assert_error(self.handle(self.request(ref="unknown")), "NO_SUCH_ENDPOINT")
        self.assert_error(self.handle(self.request("SetThermostatMode", value={})), "INVALID_DIRECTIVE")
        self.assertEqual(self.calls, [])

    def test_offline(self):
        self.device["online"] = False
        self.assert_error(self.handle(self.request()), "ENDPOINT_UNREACHABLE")
        self.assertEqual(self.calls, [])

    def test_unconfirmed_not_success_and_no_retry(self):
        self.provider.fail = True
        event = self.request()
        self.assert_error(self.handle(event), "INTERNAL_ERROR")
        self.assert_error(self.handle(event), "INTERNAL_ERROR")
        self.assertEqual(len(self.provider.writes), 1)

    def test_upstream_error_sanitized(self):
        def fail(ref):
            raise CloudApiError(12345)
        result = self.handle(self.request("ReportState", "Alexa", {}), read=fail)
        self.assert_error(result, "INTERNAL_ERROR")
        self.assertNotIn("12345", str(result))

    def test_malformed_header_rejected_before_callbacks(self):
        event = self.request()
        del event["directive"]["header"]["correlationToken"]
        with self.assertRaises(ValueError):
            self.handle(event)
        self.assertEqual(self.calls, [])
