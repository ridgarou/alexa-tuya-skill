"""SDK adapter: QR login and read-only inventory, no MQTT or device commands."""
import json
import logging

from .session import make_session, token_fields

# The SDK may log decrypted responses or exception details containing secrets.
logging.getLogger("tuya_sharing").disabled = True


def login(client_id, schema, user_code, store, show_qr, confirm):
    from tuya_sharing import LoginControl

    control = LoginControl()
    try:
        response = control.qr_code(client_id, schema, user_code)
        if not response.get("success"):
            raise RuntimeError("Tuya rejected QR request")
        token = response["result"]["qrcode"]
        show_qr(f"tuyaSmart--qrLogin?token={token}")
        confirm()
        success, info = control.login_result(token, client_id, user_code)
        if not success:
            raise RuntimeError("Login not confirmed or expired")
        store.save(make_session(client_id, user_code, info))
    finally:
        control.session.close()


def describe_device(device, details=False):
    # Explicit projection: never dump SDK objects (local_key, UUID, IP, etc.).
    result = dict(name=device.name, category=device.category,
                  online=device.online, product_id=device.product_id,
                  capabilities=sorted(device.function),
                  status_codes=sorted(device.status))
    if details:
        def spec(value):
            try:
                values = json.loads(value.values)
            except (TypeError, ValueError):
                values = {}
            # Only numeric ranges, units and enum options.
            if not isinstance(values, dict):
                values = {}
            return {"type": value.type, "values": {
                k: v for k, v in values.items()
                if k in {"min", "max", "step", "scale", "unit", "range"}
            }}
        result["functions"] = {k: spec(v) for k, v in device.function.items()}
        result["status_ranges"] = {k: spec(v) for k, v in device.status_range.items()}
    return result


def inventory(store, details=False):
    from tuya_sharing import Manager, SharingTokenListener, logger

    logger.disabled = True
    session = store.load()
    persist_error = []

    class Listener(SharingTokenListener):
        def update_token(self, info):
            try:
                session["token_info"] = token_fields(info)
                store.save(session)
            except Exception:
                # The SDK catches listener exceptions; fail explicitly after request.
                persist_error.append(True)

    manager = Manager(session["client_id"], session["user_code"],
                      session["terminal_id"], session["endpoint"],
                      session["token_info"], Listener())
    try:
        manager.update_device_cache()
        if persist_error:
            raise RuntimeError("Refreshed session could not be persisted")
        return [describe_device(d, details) for d in manager.device_map.values()]
    finally:
        # unload() revokes the terminal, so never call it here.
        manager.customer_api.session.close()
