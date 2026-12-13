"""Read-only inventory of the authorized project, with optional capabilities."""
import argparse
import getpass
import json
import sys
import warnings

from .cloud_api import CloudApiError, CloudApiProvider, HOSTS


from .capability_catalog import inspect_specification, candidate_capabilities


def catalog(provider, *, details=False, show_names=False):
    output = []
    errors = 0
    partial = 0
    for index, device in enumerate(provider.list_devices(), 1):
        entry = {k: device[k] for k in ("category", "online", "subdevice")}
        entry["number"] = index
        if show_names:
            entry["name"] = device["name"]
            entry["product_name"] = device["product_name"]
        if details:
            try:
                spec = provider.specification(device["id"])
                entry.update(inspect_specification(spec))
                if entry["specification_state"] == "partial":
                    partial += 1
                elif entry["specification_state"] == "unavailable":
                    errors += 1
            except (CloudApiError, OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
                errors += 1
                entry["specification_state"] = "unavailable"
                entry["specification_error"] = (
                    str(exc) if isinstance(exc, CloudApiError) else
                    "missing_result" if isinstance(exc, KeyError) and exc.args == ("result",)
                    else type(exc).__name__)
            entry["candidate_capabilities"] = candidate_capabilities(
                entry["category"], entry.get("function_codes", []),
                entry.get("status_codes", []))
        output.append(entry)
    return {"count": len(output), "specification_errors": errors,
            "specification_partial": partial, "devices": output}


def main():
    parser = argparse.ArgumentParser(description="Discover authorized Tuya Cloud project devices")
    parser.add_argument("--region", choices=HOSTS, required=True)
    parser.add_argument("--details", action="store_true", help="Read each device specification")
    parser.add_argument("--show-names", action="store_true", help="Include private device/product names")
    args = parser.parse_args()
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        print("Private interactive terminal required.", file=sys.stderr)
        return 1
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            client_id = getpass.getpass("Cloud Access ID: ")
            secret = getpass.getpass("Cloud Access Secret: ")
        provider = CloudApiProvider(client_id, secret, args.region)
        result = catalog(provider, details=args.details, show_names=args.show_names)
        print("CLOUD_INVENTORY: PARTIAL" if (result["specification_errors"] or
              result["specification_partial"]) else "CLOUD_INVENTORY: OK")
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2 if (result["specification_errors"] or result["specification_partial"]) else 0
    except CloudApiError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Inventory failed ({type(exc).__name__}). No raw error logged.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
