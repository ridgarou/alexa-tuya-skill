"""Persistent device selection model, independent of storage and transport.

Selections are publication intentions only; they grant no write permissions.
"""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from .capability_catalog import inspect_specification, candidate_capabilities

SCHEMA_VERSION = 1


def eligible_capabilities(device):
    # MVP supports thermostat setpoint and ambient temperature only.
    if device.get("blocked", False) or device["category"] != "wk" or device["specification_state"] != "complete":
        return []
    return [c for c in device["candidate_capabilities"]
            if c in ("target_temperature", "ambient_temperature")]


def refresh_catalog(provider, project_key, previous=None):
    if previous is not None:
        validate_catalog(previous)
        if previous["project_key"] != project_key:
            raise ValueError("Catalog belongs to a different Cloud project")
    old_devices = {d["id"]: d for d in previous["devices"]} if previous else {}
    blocked_ids = set(previous.get("blocked_ids", [])) if previous else set()
    devices = []
    for item in provider.list_devices():
        device = {k: item[k] for k in ("id", "name", "category", "online", "subdevice", "product_name")}
        try:
            device.update(inspect_specification(provider.specification(device["id"])))
        except (OSError, RuntimeError, ValueError, TypeError, KeyError):
            device.update(specification_state="unavailable",
                          specification_issues=["specification_request_failed"],
                          function_codes=[], status_codes=[])
        device["candidate_capabilities"] = candidate_capabilities(
            device["category"], device["function_codes"], device["status_codes"])
        device["blocked"] = device["id"] in blocked_ids
        device["eligible_capabilities"] = eligible_capabilities(device)
        old_device = old_devices.get(device["id"], {})
        previous_selection = old_device.get("selected_capabilities", [])
        if old_device.get("alexa_name"):
            device["alexa_name"] = old_device["alexa_name"]
        # Never grant new permissions on refresh; drop stale capabilities.
        device["selected_capabilities"] = [
            c for c in previous_selection if c in device["eligible_capabilities"]]
        if "target_temperature" in device["selected_capabilities"] and old_device.get("temperature_policy"):
            device["temperature_policy"] = dict(old_device["temperature_policy"])
        devices.append(device)
    return {
        "schema_version": SCHEMA_VERSION,
        "blocked_ids": sorted(blocked_ids),
        "project_key": project_key,
        "synced_at": datetime.now(timezone.utc).isoformat(),
        "devices": sorted(devices, key=lambda d: d["id"]),
    }


def validate_catalog(catalog):
    if catalog["schema_version"] != SCHEMA_VERSION:
        raise ValueError("Unsupported catalog schema")
    blocked = catalog.get("blocked_ids", [])
    if not isinstance(blocked, list) or any(not isinstance(i, str) or not i for i in blocked) or len(set(blocked)) != len(blocked):
        raise ValueError("Invalid blocked device list")
    ids = set()
    for device in catalog["devices"]:
        if device["id"] in ids:
            raise ValueError("Duplicate catalog ID")
        ids.add(device["id"])
        if device.get("blocked", False) is not (device["id"] in blocked):
            raise ValueError("Inconsistent device block")
        if "temperature_policy" in device:
            policy = device["temperature_policy"]
            if (not isinstance(policy, dict) or set(policy) != {"min_c", "max_c"}
                    or "target_temperature" not in device["selected_capabilities"]):
                raise ValueError("Invalid temperature policy")
            validate_limits(policy["min_c"], policy["max_c"])
        if not set(device["selected_capabilities"]) <= set(eligible_capabilities(device)):
            raise ValueError("Invalid catalog selection")


def select_capability(catalog, number, capability, *, confirmed=False):
    validate_catalog(catalog)
    if confirmed is not True:
        raise PermissionError("Explicit confirmation required")
    if type(number) is not int or not 1 <= number <= len(catalog["devices"]):
        raise ValueError("Unknown device number")
    device = catalog["devices"][number - 1]
    if capability not in eligible_capabilities(device):
        raise ValueError("Capability not eligible for MVP")
    if capability not in device["selected_capabilities"]:
        device["selected_capabilities"].append(capability)


def clear_selection(catalog, number):
    validate_catalog(catalog)
    if type(number) is not int or not 1 <= number <= len(catalog["devices"]):
        raise ValueError("Unknown device number")
    device = catalog["devices"][number - 1]
    device["selected_capabilities"] = []
    device.pop("temperature_policy", None)


def summary(catalog, *, show_names=False):
    validate_catalog(catalog)
    devices = []
    for number, device in enumerate(catalog["devices"], 1):
        entry = {k: device[k] for k in (
            "category", "online", "specification_state", "candidate_capabilities",
            "eligible_capabilities", "selected_capabilities")}
        entry["number"] = number
        if show_names:
            entry["name"] = device["name"]
            entry["product_name"] = device["product_name"]
        devices.append(entry)
    return {"count": len(devices), "synced_at": catalog["synced_at"],
            "selected_devices": sum(bool(d["selected_capabilities"]) for d in devices),
            "devices": devices}


def validate_limits(min_c, max_c):
    # Conservative application limits; live device metadata must also be validated.
    if type(min_c) is not int or type(max_c) is not int or not 5 <= min_c <= max_c <= 30:
        raise ValueError("Temperature limits must be whole degrees within 5-30 C")


def configure_policy(catalog, device, *, blocked, allow_write, min_c, max_c):
    """Update an explicit local policy; this never calls the Cloud provider."""
    validate_catalog(catalog)
    if type(blocked) is not bool or type(allow_write) is not bool:
        raise ValueError("Invalid policy flags")
    if blocked and allow_write:
        raise ValueError("Blocked devices cannot allow writes")
    if allow_write:
        validate_limits(min_c, max_c)
        if ("target_temperature" not in device["selected_capabilities"]
                or "target_temperature" not in eligible_capabilities(device)):
            raise ValueError("Select the target temperature capability first")
    blocked_ids = set(catalog.get("blocked_ids", []))
    if blocked:
        blocked_ids.add(device["id"])
        device["selected_capabilities"] = []
    else:
        blocked_ids.discard(device["id"])
    catalog["blocked_ids"] = sorted(blocked_ids)
    device["blocked"] = blocked
    device["eligible_capabilities"] = eligible_capabilities(device)
    if allow_write:
        device["temperature_policy"] = {"min_c": min_c, "max_c": max_c}
    else:
        device.pop("temperature_policy", None)
    validate_catalog(catalog)


class SetpointOutOfRange(ValueError):
    def __init__(self, min_c, max_c):
        self.min_c = min_c
        self.max_c = max_c
        super().__init__("Temperature outside configured limits")


def authorize_setpoint(catalog, device_id, celsius):
    """Fail closed for future Alexa commands; no network or device writes."""
    validate_catalog(catalog)
    device = next((d for d in catalog["devices"] if d["id"] == device_id), None)
    if (device is None or device.get("blocked") or device["online"] is not True
            or "target_temperature" not in device["selected_capabilities"]
            or "target_temperature" not in eligible_capabilities(device)
            or "temperature_policy" not in device):
        raise PermissionError("Setpoint control not authorized")
    policy = device["temperature_policy"]
    try:
        target = Decimal(str(celsius))
    except (InvalidOperation, ValueError):
        raise ValueError("Invalid temperature") from None
    if not target.is_finite():
        raise ValueError("Invalid temperature")
    if not policy["min_c"] <= target <= policy["max_c"]:
        raise SetpointOutOfRange(policy["min_c"], policy["max_c"])
    return target
