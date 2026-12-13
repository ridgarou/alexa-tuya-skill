"""Read-only planning of Alexa v3 thermostat directives.

A successful plan is not a successful command. This module never sends writes
or returns an Alexa.Response claiming the device was changed.
"""
from decimal import Decimal

from .alexa_state import resolve_endpoint, EndpointUnavailable
from .cloud_api import decimal_temperature, decode_temperature, encode_temperature
from .device_catalog import authorize_setpoint

OPERATIONS = {
    "SetTargetTemperature": "targetSetpoint",
    "AdjustTargetTemperature": "targetSetpointDelta",
}


def control_endpoint(catalog, ref):
    endpoint, device = resolve_endpoint(catalog, ref)
    if not any(c["interface"] == "Alexa.ThermostatController"
               for c in endpoint["capabilities"]):
        raise PermissionError("Thermostat control not authorized")
    if device["online"] is not True:
        raise EndpointUnavailable("Catalog reports device offline; synchronize first")
    return device


def parse_temperature_request(operation, payload):
    if operation not in OPERATIONS or not isinstance(payload, dict):
        raise ValueError("Unsupported thermostat directive")
    key = OPERATIONS[operation]
    if set(payload) != {key}:
        raise ValueError("Only immediate single-setpoint requests are supported")
    value = payload[key]
    if not isinstance(value, dict) or set(value) != {"value", "scale"}:
        raise ValueError("Invalid temperature payload")
    if value["scale"] != "CELSIUS":
        raise ValueError("Only Celsius is supported in the initial profile")
    if type(value["value"]) not in (int, float, Decimal):
        raise ValueError("Temperature must be a number")
    number = decimal_temperature(value["value"])
    if abs(number) > 100:
        raise ValueError("Temperature request outside supported numeric bounds")
    return number


def prepare_temperature_command(catalog, ref, operation, payload, provider):
    device = control_endpoint(catalog, ref)
    requested = parse_temperature_request(operation, payload)
    # Reject absolute requests outside the local policy before any Cloud call.
    if operation == "SetTargetTemperature":
        authorize_setpoint(catalog, device["id"], requested)
    live = next((d for d in provider.list_devices() if d["id"] == device["id"]), None)
    if (live is None or live.get("online") is not True
            or live.get("category") != device["category"]
            or (live.get("product_name") or "").casefold() != "beca_zigbee"):
        raise EndpointUnavailable("Device unavailable or heating profile changed")
    spec = provider.specification(device["id"])
    if spec.get("category") != "wk":
        raise EndpointUnavailable("Thermostat specification changed")
    function = next((f for f in spec["functions"] if f["code"] == "temp_set"), None)
    status_metadata = next((s for s in spec["status"] if s["code"] == "temp_set"), None)
    values = {s["code"]: s["value"] for s in provider.status(device["id"])}
    current = decode_temperature(values["temp_set"], status_metadata)
    target = requested if operation == "SetTargetTemperature" else current + requested
    target = authorize_setpoint(catalog, device["id"], target)
    raw = encode_temperature(target, function)
    return {
        "preview": True,
        "command_sent": False,
        "endpointId": ref,
        "directive": {"namespace": "Alexa.ThermostatController", "name": operation,
                      "payloadVersion": "3",
                      "payload": {OPERATIONS[operation]: {"value": float(requested), "scale": "CELSIUS"}}},
        "current_setpoint_c": float(current),
        "requested_setpoint_c": float(target),
        "policy": dict(device["temperature_policy"]),
        "tuya_command_preview": {"commands": [{"code": "temp_set", "value": raw}]},
        "notices": ["local_policy_and_live_metadata_validated",
                    "no_command_sent", "tuya_write_authorization_not_verified_by_preview"],
    }
