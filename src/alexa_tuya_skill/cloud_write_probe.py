"""Interactive single-thermostat setpoint experiment; no unattended writes."""
import argparse
import getpass
import sys
import time
import warnings
from decimal import Decimal

from .cloud_api import (CloudApiError, CloudApiProvider, HOSTS,
                        decode_temperature, decimal_temperature, encode_temperature)


def snapshot(provider, device_id):
    spec = provider.specification(device_id)
    if spec.get("category") != "wk":
        raise ValueError("Not a supported thermostat")
    function = next(f for f in spec["functions"] if f["code"] == "temp_set")
    status_metadata = {s["code"]: s for s in spec["status"]}
    status = {s["code"]: s["value"] for s in provider.status(device_id)}
    return (decode_temperature(status["temp_set"], status_metadata["temp_set"]),
            decode_temperature(status["temp_current"], status_metadata["temp_current"]),
            function)


def main():
    parser = argparse.ArgumentParser(description="One explicitly confirmed thermostat setpoint change")
    parser.add_argument("--region", choices=HOSTS, required=True)
    args = parser.parse_args()
    if not all(s.isatty() for s in (sys.stdin, sys.stdout, sys.stderr)):
        print("Private interactive terminal required.", file=sys.stderr)
        return 1
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            client_id = getpass.getpass("Cloud Access ID: ")
            secret = getpass.getpass("Cloud Access Secret: ")
            device_id = getpass.getpass("Authorized thermostat Device ID: ")
        provider = CloudApiProvider(client_id, secret, args.region,
                                    allowed_write_devices={device_id})
        original, ambient, metadata = snapshot(provider, device_id)
        print(f"Current setpoint: {original} C; ambient: {ambient} C")
        target = decimal_temperature(input("Temporary setpoint (C): "))
        # Only a one-degree experiment with at least one degree of margin.
        if (abs(target - original) != Decimal(1) or
                max(original, target) > ambient - Decimal(1) or
                not Decimal(5) <= target <= Decimal(30)):
            raise ValueError("Test requires a 1 C change below ambient and within 5-30 C")
        encode_temperature(target, metadata)
        if input(f"Change {original} C to {target} C? Type CONFIRM: ") != "CONFIRM":
            print("CANCELLED: no command sent")
            return 0
        fresh, ambient, _ = snapshot(provider, device_id)
        if fresh != original or max(original, target) > ambient - Decimal(1):
            raise RuntimeError("State changed during confirmation; no command sent")
        provider.set_target_temperature(device_id, target, confirmed=True)
        print("CLOUD_COMMAND: ACKNOWLEDGED")
        for _ in range(5):
            time.sleep(2)
            actual, _, _ = snapshot(provider, device_id)
            if actual == target:
                print(f"CLOUD_READBACK: OK ({actual} C)")
                print(f"Original setpoint: {original} C. Restore manually after checking Smart Life and HA.")
                return 0
        print("CLOUD_READBACK: NOT CONFIRMED. Check device manually; no retry.", file=sys.stderr)
        return 1
    except CloudApiError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except (Exception, KeyboardInterrupt) as exc:
        print(f"Probe stopped ({type(exc).__name__}). Check actual device state before any retry.",
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
