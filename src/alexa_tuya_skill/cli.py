"""Local interactive probe. Never run with real credentials in CI."""
import argparse
import getpass
import json
import logging
import os
import sys
from pathlib import Path

from .session import SessionStore


def main():
    parser = argparse.ArgumentParser(description="Tuya read-only discovery probe")
    parser.add_argument("--session", default=os.environ.get(
        "TUYA_SESSION_PATH", "data/session.json"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("login")
    devices = commands.add_parser("devices")
    devices.add_argument("--details", action="store_true")
    args = parser.parse_args()
    # Suppress SDK and HTTP logging; never print raw exceptions.
    logging.disable(logging.CRITICAL)
    try:
        from .tuya_probe import inventory, login
        store = SessionStore(Path(args.session))
        with store.locked():
            if args.command == "login":
                if not sys.stdin.isatty() or not sys.stdout.isatty():
                    raise RuntimeError("Login requires a private interactive TTY")
                if store.path.exists():
                    print("Session already exists. Use devices or a new private session path.",
                          file=sys.stderr)
                    return 1
                client_id = os.environ.get("TUYA_CLIENT_ID")
                schema = os.environ.get("TUYA_SCHEMA")
                if not client_id or not schema:
                    print("Authorized TUYA_CLIENT_ID and TUYA_SCHEMA required.", file=sys.stderr)
                    return 1
                import qrcode

                def show_qr(payload):
                    qr = qrcode.QRCode(border=4)
                    qr.add_data(payload)
                    qr.make(fit=True)
                    qr.print_ascii(tty=True, invert=True)

                login(client_id, schema, getpass.getpass("Smart Life user code: "),
                      store, show_qr, lambda: input("Scan and authorize in Smart Life, then press Enter: "))
                print("Session saved privately.")
            else:
                print(json.dumps(inventory(store, args.details),
                                 ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        print(f"Probe failed ({type(exc).__name__}). Check configuration, permissions "
              "and SDK authorization. No raw error logged.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
