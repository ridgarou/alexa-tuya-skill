"""Persistent device selection model, independent of storage and transport.

Selections are publication intentions only; they grant no write permissions.
"""
from datetime import datetime, timezone

from .capability_catalog import inspect_specification, candidate_capabilities

SCHEMA_VERSION = 1


def eligible_capabilities(device):
    # MVP supports thermostat setpoint and ambient temperature only.
    if device["category"] != "wk" or device["specification_state"] != "complete":
        return []
    return [c for c in device["candidate_capabilities"]
            if c in ("target_temperature", "ambient_temperature")]


def refresh_catalog(provider, project_key, previous=None):
    if previous is not None:
        validate_catalog(previous)
        if previous["project_key"] != project_key:
            raise ValueError("Catalog belongs to a different Cloud project")
    old_devices = {d["id"]: d for d in previous["devices"]} if previous else {}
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
        device["eligible_capabilities"] = eligible_capabilities(device)
        old_device = old_devices.get(device["id"], {})
        previous_selection = old_device.get("selected_capabilities", [])
        if old_device.get("alexa_name"):
            device["alexa_name"] = old_device["alexa_name"]
        # Never grant new permissions on refresh; drop stale capabilities.
        device["selected_capabilities"] = [
            c for c in previous_selection if c in device["eligible_capabilities"]]
        devices.append(device)
    return {
        "schema_version": SCHEMA_VERSION,
        "project_key": project_key,
        "synced_at": datetime.now(timezone.utc).isoformat(),
        "devices": sorted(devices, key=lambda d: d["id"]),
    }


def validate_catalog(catalog):
    if catalog["schema_version"] != SCHEMA_VERSION:
        raise ValueError("Unsupported catalog schema")
    ids = set()
    for device in catalog["devices"]:
        if device["id"] in ids:
            raise ValueError("Duplicate catalog ID")
        ids.add(device["id"])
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
    catalog["devices"][number - 1]["selected_capabilities"] = []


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
