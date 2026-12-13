"""Local catalog management using the existing private Docker volume."""
import argparse
import getpass
import hashlib
import json
import sys
import warnings

from .cloud_api import CloudApiProvider, CloudApiError, HOSTS
from .device_catalog import refresh_catalog, summary, select_capability, clear_selection
from .session import SessionStore


def main():
    parser = argparse.ArgumentParser(description="Manage local Alexa publication intentions")
    parser.add_argument("--catalog", default="/data/catalog.json")
    commands = parser.add_subparsers(dest="command", required=True)
    sync = commands.add_parser("sync")
    sync.add_argument("--region", choices=HOSTS, required=True)
    sync.add_argument("--show-names", action="store_true")
    listing = commands.add_parser("list")
    listing.add_argument("--show-names", action="store_true")
    select = commands.add_parser("select")
    select.add_argument("number", type=int)
    select.add_argument("capability", choices=("target_temperature", "ambient_temperature"))
    clear = commands.add_parser("clear")
    clear.add_argument("number", type=int)
    args = parser.parse_args()
    try:
        store = SessionStore(args.catalog)
        with store.locked():
            try:
                data = store.load()
            except FileNotFoundError:
                data = None
            if args.command == "sync":
                if not all(s.isatty() for s in (sys.stdin, sys.stdout, sys.stderr)):
                    raise RuntimeError("Private interactive terminal required")
                with warnings.catch_warnings():
                    warnings.simplefilter("error", getpass.GetPassWarning)
                    client_id = getpass.getpass("Cloud Access ID: ")
                    secret = getpass.getpass("Cloud Access Secret: ")
                project_key = hashlib.sha256(
                    (args.region + ":" + client_id).encode()).hexdigest()
                provider = CloudApiProvider(client_id, secret, args.region)
                data = refresh_catalog(provider, project_key, data)
                store.save(data)
                print("CATALOG_SYNC: OK")
            elif data is None:
                raise RuntimeError("Sync catalog first")
            elif args.command == "select":
                if not all(s.isatty() for s in (sys.stdin, sys.stdout, sys.stderr)):
                    raise RuntimeError("Private interactive terminal required")
                if not 1 <= args.number <= len(data["devices"]):
                    raise ValueError("Unknown device number")
                device = data["devices"][args.number - 1]
                print("Selected device:", json.dumps(device["name"], ensure_ascii=False))
                print("Publication intention only:", args.capability)
                if input("Type CONFIRM: ") != "CONFIRM":
                    print("CANCELLED")
                    return 0
                select_capability(data, args.number, args.capability, confirmed=True)
                store.save(data)
                print("CATALOG_SELECTION: OK")
            elif args.command == "clear":
                clear_selection(data, args.number)
                store.save(data)
                print("CATALOG_SELECTION_CLEARED: OK")
            print(json.dumps(summary(data, show_names=getattr(args, "show_names", False)),
                             indent=2, ensure_ascii=False))
        return 0
    except CloudApiError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except (Exception, KeyboardInterrupt) as exc:
        print(f"Catalog operation failed ({type(exc).__name__}). No raw error logged.",
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
