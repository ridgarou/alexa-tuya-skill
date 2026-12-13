"""Administration application service; no HTTP or Tuya dependencies."""
import hashlib
import json

from .device_catalog import eligible_capabilities, validate_catalog


class StaleCatalogError(RuntimeError):
    pass


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(",", ":")).encode()).hexdigest()


def revision(catalog):
    return _digest(catalog)


def reference(catalog, device):
    return _digest(["admin-device", catalog["project_key"], device["id"]])


def admin_view(catalog):
    validate_catalog(catalog)
    devices = []
    for device in catalog["devices"]:
        entry = {key: device[key] for key in (
            "name", "product_name", "category", "online", "subdevice",
            "specification_state", "candidate_capabilities", "selected_capabilities")}
        entry["eligible_capabilities"] = eligible_capabilities(device)
        entry["ref"] = reference(catalog, device)
        devices.append(entry)
    return {
        "revision": revision(catalog),
        "synced_at": catalog["synced_at"],
        "count": len(devices),
        "online_count": sum(d["online"] is True for d in devices),
        "selected_devices": sum(bool(d["selected_capabilities"]) for d in devices),
        "devices": devices,
    }


def replace_selection(catalog, device_ref, capabilities, expected_revision):
    validate_catalog(catalog)
    if revision(catalog) != expected_revision:
        raise StaleCatalogError("Reload catalog before editing")
    device = next((d for d in catalog["devices"]
                   if reference(catalog, d) == device_ref), None)
    if device is None:
        raise KeyError("Unknown device")
    if (len(capabilities) != len(set(capabilities)) or
            not set(capabilities) <= set(eligible_capabilities(device))):
        raise ValueError("Unsupported capability selection")
    device["selected_capabilities"] = sorted(capabilities)
    return admin_view(catalog)
