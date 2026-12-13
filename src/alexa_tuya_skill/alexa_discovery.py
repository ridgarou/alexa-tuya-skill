"""Offline discovery preview for the private MVP.

This module is not an authenticated Alexa directive handler. It never sends
events, calls Tuya, or authorizes commands.
"""
import hashlib
import json
import unicodedata
import uuid

from .device_catalog import validate_catalog


def endpoint_id(catalog, device):
    value = json.dumps(["alexa-endpoint-v1", catalog["project_key"], device["id"]],
                       separators=(",", ":"), ensure_ascii=False)
    return "ats-" + hashlib.sha256(value.encode()).hexdigest()


def interface(name, property_name=None, configuration=None):
    value = {"type": "AlexaInterface", "interface": name, "version": "3"}
    if property_name:
        value["properties"] = {"supported": [{"name": property_name}],
                               "retrievable": True, "proactivelyReported": False}
    if configuration is not None:
        value["configuration"] = configuration
    return value


def preview_discovery(catalog):
    validate_catalog(catalog)
    endpoints = []
    notices = []
    for device in catalog["devices"]:
        selected = set(device["selected_capabilities"])
        if device.get("blocked") or not selected:
            continue
        ref = endpoint_id(catalog, device)
        name = device.get("alexa_name") or device.get("name")
        if (not isinstance(name, str) or not name.strip() or len(name) > 128
                or any(unicodedata.category(c).startswith("C") for c in name)):
            notices.append({"endpointId": ref, "reason": "invalid_friendly_name"})
            continue
        capabilities = []
        categories = []
        if "target_temperature" in selected:
            if "temperature_policy" not in device:
                notices.append({"endpointId": ref, "reason": "write_policy_required"})
            elif (device.get("product_name") or "").casefold() != "beca_zigbee":
                notices.append({"endpointId": ref, "reason": "heating_profile_not_verified"})
            else:
                # Experimental profile only: a heating-only setpoint. No power,
                # scheduling or switchable HVAC mode is advertised. The actual
                # Alexa integration still needs directive and contract tests.
                capabilities.append(interface("Alexa.ThermostatController",
                                              "targetSetpoint", {"supportedModes": ["HEAT"]}))
                categories.append("THERMOSTAT")
        if "ambient_temperature" in selected:
            capabilities.append(interface("Alexa.TemperatureSensor", "temperature"))
            categories.append("TEMPERATURE_SENSOR")
        if not capabilities:
            continue
        capabilities.extend([interface("Alexa.EndpointHealth", "connectivity"), interface("Alexa")])
        endpoints.append({
            "endpointId": ref,
            "manufacturerName": "Tuya-compatible",
            "friendlyName": name.strip(),
            "description": "Tuya temperature device via Alexa Tuya Skill",
            "displayCategories": categories,
            "cookie": {},
            "capabilities": capabilities,
        })
    return {
        "preview": True,
        "notices": notices,
        "response": {
            "event": {
                "header": {"namespace": "Alexa.Discovery", "name": "Discover.Response",
                           "payloadVersion": "3", "messageId": str(uuid.uuid4())},
                "payload": {"endpoints": endpoints},
            }
        },
    }
