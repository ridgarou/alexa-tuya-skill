"""Conservative capability hints from Tuya specification codes.

These are inventory hints, not Alexa endpoint declarations or write permissions.
No device is authorized for control by this module.
"""
import re


def _codes(spec, key):
    if key not in spec:
        return [], [f"{key}_missing"], False
    values = spec[key]
    if not isinstance(values, list):
        return [], [f"{key}_not_list"], False
    codes = set()
    invalid = False
    for item in values:
        code = item.get("code") if isinstance(item, dict) else None
        if not isinstance(code, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", code):
            invalid = True
        else:
            codes.add(code)
    return sorted(codes), [f"{key}_invalid_entry"] if invalid else [], not invalid or bool(codes)


def inspect_specification(spec):
    if not isinstance(spec, dict):
        return {"specification_state": "unavailable",
                "specification_issues": ["result_not_object"],
                "function_codes": [], "status_codes": []}
    functions, fi, fv = _codes(spec, "functions")
    status, si, sv = _codes(spec, "status")
    issues = fi + si
    state = "complete" if not issues else "partial" if fv or sv else "unavailable"
    return {"specification_state": state, "specification_issues": issues,
            "function_codes": functions, "status_codes": status}


def candidate_capabilities(category, functions, status):
    """Code-based candidates only; actual types, scaling and permissions need validation."""
    functions, status = set(functions), set(status)
    result = []
    if category == "wk":
        if "temp_set" in functions and "temp_set" in status:
            result.append("target_temperature")
        if "temp_current" in status:
            result.append("ambient_temperature")
        if "switch" in functions and "switch" in status:
            result.append("power")
    elif category in {"kg", "cz", "pc"}:
        for code in sorted(functions & status):
            if re.fullmatch(r"switch(?:_[1-9][0-9]*)?", code):
                result.append(f"power_channel:{code}")
    elif category == "mcs" and "doorcontact_state" in status:
        result.append("contact_sensor")
    return result
