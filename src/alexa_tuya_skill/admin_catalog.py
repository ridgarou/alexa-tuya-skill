"""Administration application service; no HTTP or Tuya dependencies."""
import hashlib
import json
import unicodedata

from .device_catalog import eligible_capabilities, validate_catalog, configure_policy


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
        entry["alexa_name"] = device.get("alexa_name", "")
        entry["effective_alexa_name"] = entry["alexa_name"] or device["name"]
        entry["blocked"] = device.get("blocked", False)
        entry["temperature_policy"] = device.get("temperature_policy")
        entry["ref"] = reference(catalog, device)
        devices.append(entry)
    return {
        "revision": revision(catalog),
        "synced_at": catalog["synced_at"],
        "count": len(devices),
        "online_count": sum(d["online"] is True for d in devices),
        "selected_devices": sum(bool(d["selected_capabilities"]) for d in devices),
        "blocked_devices": sum(d["blocked"] for d in devices),
        "write_enabled_devices": sum(d["temperature_policy"] is not None for d in devices),
        "devices": devices,
    }


def replace_selection(catalog, device_ref, capabilities, expected_revision, *, alexa_name=None):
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
    if alexa_name is not None:
        name = alexa_name.strip()
        if len(name) > 128 or any(unicodedata.category(c).startswith("C") for c in name):
            raise ValueError("Invalid Alexa name")
        if name:
            device["alexa_name"] = name
        else:
            device.pop("alexa_name", None)
    device["selected_capabilities"] = sorted(capabilities)
    if "target_temperature" not in capabilities:
        device.pop("temperature_policy", None)
    return admin_view(catalog)


def filter_devices(devices, query="", category="", availability="", selection=""):
    query = query.strip().casefold()
    return [d for d in devices
            if (not query or query in " ".join(str(d.get(k) or "") for k in
                ("name", "product_name", "category", "alexa_name")).casefold())
            and (not category or d["category"] == category)
            and (not availability or
                 (availability == "online" and d["online"] is True) or
                 (availability == "offline" and d["online"] is False) or
                 (availability == "unknown" and d["online"] is not True and d["online"] is not False))
            and (not selection or
                 (selection == "selected" and d["selected_capabilities"]) or
                 (selection == "eligible" and d["eligible_capabilities"]) or
                 (selection == "unselected" and not d["selected_capabilities"]))]


def ensure_selections_preserved(previous, updated):
    """A web refresh must not silently remove publication intentions."""
    new = {d["id"]: set(d["selected_capabilities"]) for d in updated["devices"]}
    if any(not set(d["selected_capabilities"]) <= new.get(d["id"], set())
           for d in previous["devices"]):
        raise StaleCatalogError("Refresh would remove existing selections")


def replace_policy(catalog, device_ref, expected_revision, *, blocked, allow_write, min_c=10, max_c=28):
    validate_catalog(catalog)
    if revision(catalog) != expected_revision:
        raise StaleCatalogError("Reload catalog before editing")
    device = next((d for d in catalog["devices"] if reference(catalog, d) == device_ref), None)
    if device is None:
        raise KeyError("Unknown device")
    configure_policy(catalog, device, blocked=blocked, allow_write=allow_write,
                     min_c=min_c, max_c=max_c)
    return admin_view(catalog)
