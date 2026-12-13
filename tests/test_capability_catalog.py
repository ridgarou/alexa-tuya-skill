import unittest

from alexa_tuya_skill.capability_catalog import inspect_specification, candidate_capabilities
from alexa_tuya_skill.cloud_inventory_probe import catalog


class CapabilityTests(unittest.TestCase):
    def test_missing_functions_preserves_sensor(self):
        spec = inspect_specification({"status": [{"code": "doorcontact_state"}]})
        self.assertEqual(spec["specification_state"], "partial")
        self.assertEqual(spec["specification_issues"], ["functions_missing"])
        self.assertEqual(candidate_capabilities("mcs", spec["function_codes"],
                                               spec["status_codes"]), ["contact_sensor"])

    def test_empty_is_not_missing(self):
        spec = inspect_specification({"functions": [], "status": []})
        self.assertEqual(spec["specification_state"], "complete")
        self.assertEqual(spec["specification_issues"], [])

    def test_malformed_preserves_valid_entries(self):
        spec = inspect_specification({"functions": [None, {"code": "switch"}],
                                      "status": [{"code": "switch"}]})
        self.assertEqual(spec["specification_state"], "partial")
        self.assertEqual(spec["function_codes"], ["switch"])
        self.assertEqual(spec["specification_issues"], ["functions_invalid_entry"])

    def test_no_specification(self):
        for raw in (None, {}, {"functions": None}):
            self.assertEqual(inspect_specification(raw)["specification_state"], "unavailable")

    def test_thermostat_without_ambient(self):
        self.assertEqual(candidate_capabilities("wk", ["temp_set", "switch"],
                                               ["temp_set", "switch"]),
                         ["target_temperature", "power"])

    def test_gateway_never_classified_as_power(self):
        self.assertEqual(candidate_capabilities("wg2", ["factory_reset", "switch"],
                                               ["factory_reset", "switch"]), [])

    def test_only_switch_channels(self):
        self.assertEqual(candidate_capabilities("pc", ["switch_1", "switch_2", "child_lock"],
                                               ["switch_1", "switch_2", "child_lock"]),
                         ["power_channel:switch_1", "power_channel:switch_2"])

    def test_catalog_partial_and_error_are_distinct(self):
        class Provider:
            def list_devices(self):
                return [{"id": i, "category": "mcs", "online": True, "subdevice": True}
                        for i in ("fake-one", "fake-two")]
            def specification(self, device_id):
                if device_id == "fake-one":
                    return {"status": [{"code": "doorcontact_state"}]}
                raise KeyError("result")
        result = catalog(Provider(), details=True)
        self.assertEqual(result["count"], 2)
        self.assertEqual(result["specification_partial"], 1)
        self.assertEqual(result["specification_errors"], 1)
        self.assertEqual(result["devices"][1]["specification_error"], "missing_result")
