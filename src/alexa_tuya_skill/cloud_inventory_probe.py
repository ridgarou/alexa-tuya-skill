"""Read-only inventory of the authorized project, with optional capabilities."""
import argparse
import getpass
import json
import sys
import warnings

from .cloud_api import CloudApiError, CloudApiProvider, HOSTS


def catalog(provider, *, details=False, show_names=False):
    output = []
    errors = 0
    for index, device in enumerate(provider.list_devices(), 1):
        entry = {k: device[k] for k in ("category", "online", "subdevice")}
        entry["number"] = index
        if show_names:
            entry["name"] = device["name"]
            entry["product_name"] = device["product_name"]
        if details:
            try:
                spec = provider.specification(device["id"])
                entry["function_codes"] = sorted(f["code"] for f in spec["functions"])
                entry["status_codes"] = sorted(s["code"] for s in spec["status"])
            except (CloudApiError, OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
                errors += 1
                entry["specification_error"] = str(exc) if isinstance(exc, CloudApiError) else type(exc).__name__
        output.append(entry)
    return {"count": len(output), "specification_errors": errors, "devices": output}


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
        print("CLOUD_INVENTORY: OK")
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2 if result["specification_errors"] else 0
    except CloudApiError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Inventory failed ({type(exc).__name__}). No raw error logged.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
