"""Interactive read-only Cloud API probe; secrets never passed as arguments."""
import argparse
import getpass
import json
import sys
import warnings

from .cloud_api import CloudApiError, CloudApiProvider, HOSTS


def main():
    parser = argparse.ArgumentParser(description="Inspect one Tuya Cloud device")
    parser.add_argument("--region", choices=HOSTS, required=True)
    args = parser.parse_args()
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        print("Private interactive terminal required.", file=sys.stderr)
        return 1
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            client_id = getpass.getpass("Cloud Access ID: ")
            secret = getpass.getpass("Cloud Access Secret: ")
            device_id = getpass.getpass("Device ID: ")
        provider = CloudApiProvider(client_id, secret, args.region)
        spec = provider.specification(device_id)
        print("CLOUD_SPECIFICATION: OK")
        status = provider.status(device_id)
        print("CLOUD_STATUS: OK")
        # No identifiers, raw schedules, or token responses in output.
        supported = {"switch", "mode", "temp_set", "temp_current",
                     "work_state", "valve_state"}
        print(json.dumps({
            "category": spec["category"],
            "function_codes": [f["code"] for f in spec["functions"]],
            "status": [s for s in status if s["code"] in supported],
        }, indent=2, ensure_ascii=False))
        return 0
    except CloudApiError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Probe failed ({type(exc).__name__}). No raw error logged.",
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
