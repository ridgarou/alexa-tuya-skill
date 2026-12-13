"""Read-only local StateReport preview. No Alexa tokens or public handler."""
from datetime import datetime, timezone
import uuid

from .alexa_discovery import endpoint_id, preview_discovery
from .cloud_api import decode_temperature


class EndpointUnavailable(RuntimeError):
    pass


def resolve_endpoint(catalog, ref):
    endpoints = preview_discovery(catalog)["response"]["event"]["payload"]["endpoints"]
    endpoint = next((e for e in endpoints if e["endpointId"] == ref), None)
    if endpoint is None:
        raise KeyError("Endpoint not selected")
    device = next(d for d in catalog["devices"] if endpoint_id(catalog, d) == ref)
    return endpoint, device


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def preview_state(catalog, ref, provider):
    endpoint, device = resolve_endpoint(catalog, ref)
    # Do not infer live connectivity from the persisted catalog or a cached status.
    live = next((d for d in provider.list_devices() if d["id"] == device["id"]), None)
    if live is None or live.get("online") is not True:
        raise EndpointUnavailable("Device not currently reported online")
    if live.get("category") != device["category"]:
        raise EndpointUnavailable("Device category changed")
    spec = provider.specification(device["id"])
    if spec.get("category") != device["category"]:
        raise EndpointUnavailable("Device specification changed")
    metadata = {p["code"]: p for p in spec["status"]}
    values = {p["code"]: p["value"] for p in provider.status(device["id"])}
    sampled_at = utc_now()
    properties = []
    for capability in endpoint["capabilities"]:
        namespace = capability["interface"]
        for prop in capability.get("properties", {}).get("supported", []):
            name = prop["name"]
            if namespace == "Alexa.EndpointHealth" and name == "connectivity":
                value = {"value": "OK"}
            elif (namespace, name) in {
                    ("Alexa.TemperatureSensor", "temperature"),
                    ("Alexa.ThermostatController", "targetSetpoint")}:
                code = "temp_current" if name == "temperature" else "temp_set"
                value = {"value": float(decode_temperature(values[code], metadata[code])),
                         "scale": "CELSIUS"}
            else:
                raise ValueError("Unsupported reportable property")
            properties.append({"namespace": namespace, "name": name, "value": value,
                               "timeOfSample": sampled_at, "uncertaintyInMilliseconds": 0})
    # Tuya's status API has no physical measurement timestamp in this response.
    # This is an illustrative envelope, not a production freshness guarantee.
    return {"preview": True,
            "notices": ["sample_time_is_cloud_read_time_not_device_measurement",
                        "uncertainty_is_placeholder_not_verified"],
            "response": {
                "event": {"header": {"namespace": "Alexa", "name": "StateReport",
                                     "payloadVersion": "3", "messageId": str(uuid.uuid4()),
                                     "correlationToken": "local-preview-only"},
                          "endpoint": {"endpointId": ref}, "payload": {}},
                "context": {"properties": properties}}}
