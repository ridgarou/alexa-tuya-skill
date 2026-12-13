"""Local experimental execution and durable duplicate suppression.

The caller must hold the shared catalog lock across this entire operation.
This is not yet a production Alexa handler or distributed idempotency store.
"""
import hashlib
import json
import os
import re
import time

from .alexa_control import control_endpoint, parse_temperature_request, prepare_temperature_command
from .alexa_state import utc_now
from .cloud_api import decode_temperature, decimal_temperature

MAX_RECORDS = 1000


class RequestConflict(RuntimeError):
    pass


def load_journal(store):
    try:
        journal = store.load()
    except FileNotFoundError:
        return {"version": 1, "commands": {}}
    if not isinstance(journal, dict) or journal.get("version") != 1 or not isinstance(journal.get("commands"), dict):
        raise ValueError("Invalid command journal")
    return journal


def durable_save(store, journal):
    store.save(journal)
    # The pending reservation must survive a process/host crash before any POST.
    fd = os.open(store.path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def execute_temperature(catalog, ref, operation, payload, request_id, provider, journal_store,
                        *, confirmed=False, sleep=time.sleep):
    if confirmed is not True:
        raise PermissionError("Explicit confirmation required")
    if not isinstance(request_id, str) or not re.fullmatch(r"[a-f0-9]{32}", request_id):
        raise ValueError("Invalid request ID")
    device = control_endpoint(catalog, ref)
    requested = parse_temperature_request(operation, payload)
    fingerprint = hashlib.sha256(json.dumps(
        [ref, operation, str(requested)], separators=(",", ":")).encode()).hexdigest()
    journal = load_journal(journal_store)
    commands = journal["commands"]
    if request_id in commands:
        record = commands[request_id]
        if record["fingerprint"] != fingerprint:
            raise RequestConflict("Request ID already used for a different order")
        return {**record["result"], "replayed": True}
    if len(commands) >= MAX_RECORDS:
        raise RequestConflict("Command journal full; no further commands allowed")
    plan = prepare_temperature_command(catalog, ref, operation, payload, provider)
    target = decimal_temperature(plan["requested_setpoint_c"])
    current = decimal_temperature(plan["current_setpoint_c"])
    # Persist the exact absolute target before attempting any write. A pending
    # record is never executed again, including after a crash or timeout.
    result = {"request_id": request_id, "endpointId": ref, "operation": operation,
              "previous_setpoint_c": float(current), "target_setpoint_c": float(target),
              "status": "unconfirmed", "command_sent": None,
              "readback_confirmed": False, "started_at": utc_now()}
    record = {"fingerprint": fingerprint, "result": result}
    commands[request_id] = record
    durable_save(journal_store, journal)
    try:
        if current == target:
            result.update(status="already_at_target", command_sent=False, readback_confirmed=True)
        else:
            # The provider validates its device-specific allowlist, range and step again.
            ack = provider.set_target_temperature(device["id"], target, confirmed=True)
            if ack is True:
                result["command_sent"] = True
                spec = provider.specification(device["id"])
                if spec.get("category") != "wk":
                    raise ValueError("Unexpected device specification")
                metadata = next(s for s in spec["status"] if s["code"] == "temp_set")
                for attempt in range(3):
                    if attempt:
                        sleep(1)
                    values = {s["code"]: s["value"] for s in provider.status(device["id"])}
                    actual = decode_temperature(values["temp_set"], metadata)
                    if actual == target:
                        result.update(status="confirmed", readback_confirmed=True,
                                      reported_setpoint_c=float(actual))
                        break
    except Exception:
        # Once the reservation exists, an exception must never lead to a retry.
        # Do not log raw exceptions that might contain credentials or device IDs.
        pass
    result["finished_at"] = utc_now()
    durable_save(journal_store, journal)
    return {**result, "replayed": False}
