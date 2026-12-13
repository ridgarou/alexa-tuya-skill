"""Offline v3 protocol adapter.

NOT an HTTP/Lambda entrypoint. A future authenticated application boundary
must verify account ownership, acquire the appropriate locks, and supply
the callbacks. No credentials, scope tokens, or arbitrary exception messages
are copied into responses. This module has no network or storage access.
"""
import hashlib
import uuid

from .alexa_control import OPERATIONS, control_endpoint, parse_temperature_request
from .alexa_discovery import preview_discovery
from .alexa_state import resolve_endpoint, EndpointUnavailable
from .cloud_api import CloudApiError
from .command_execution import RequestConflict
from .device_catalog import SetpointOutOfRange


def _text(value, label, maximum=4096):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError("Invalid " + label)
    return value


def _request(event):
    if not isinstance(event, dict) or not isinstance(event.get("directive"), dict):
        raise ValueError("Invalid directive envelope")
    d = event["directive"]
    h = d.get("header")
    if not isinstance(h, dict):
        raise ValueError("Invalid directive header")
    namespace = _text(h.get("namespace"), "namespace", 128)
    name = _text(h.get("name"), "name", 128)
    message_id = _text(h.get("messageId"), "message ID", 256)
    if h.get("payloadVersion") != "3":
        raise ValueError("Unsupported payload version")
    if (namespace, name) == ("Alexa.Discovery", "Discover"):
        return namespace, name, message_id, None, None, d.get("payload", {})
    correlation = _text(h.get("correlationToken"), "correlation token")
    endpoint = d.get("endpoint")
    if not isinstance(endpoint, dict):
        raise ValueError("Invalid endpoint")
    ref = _text(endpoint.get("endpointId"), "endpoint ID", 256)
    return namespace, name, message_id, correlation, ref, d.get("payload", {})


def _response(name, correlation, ref, payload, properties=None):
    header = {"namespace": "Alexa", "name": name, "payloadVersion": "3",
              "messageId": str(uuid.uuid4()), "correlationToken": correlation}
    event = {"header": header, "endpoint": {"endpointId": ref}, "payload": payload}
    result = {"event": event}
    if properties is not None:
        result["context"] = {"properties": properties}
    return result


def error_response(correlation, ref, error_type, message, **extra):
    return _response("ErrorResponse", correlation, ref,
                     {"type": error_type, "message": message, **extra})


def handle_local_directive(event, catalog, *, read_state, execute_control):
    """Build candidate Alexa responses using injected, trusted callbacks.

    Only call in synthetic tests until an authenticated boundary is implemented.
    execute_control(ref, operation, payload, request_id) must enforce live
    policy, durable idempotency, confirmation and readback itself.
    """
    ns, name, message_id, correlation, ref, payload = _request(event)
    if (ns, name) == ("Alexa.Discovery", "Discover"):
        return preview_discovery(catalog)["response"]
    try:
        # Distinguish an unpublished endpoint from an invalid directive.
        resolve_endpoint(catalog, ref)
    except KeyError:
        return error_response(correlation, ref, "NO_SUCH_ENDPOINT", "Endpoint is not published")
    try:
        if (ns, name) == ("Alexa", "ReportState"):
            if payload != {}:
                return error_response(correlation, ref, "INVALID_VALUE", "Invalid state request")
            properties = read_state(ref)["response"]["context"]["properties"]
            return _response("StateReport", correlation, ref, {}, properties)
        if ns != "Alexa.ThermostatController" or name not in OPERATIONS:
            return error_response(correlation, ref, "INVALID_DIRECTIVE", "Directive is not supported")
        try:
            control_endpoint(catalog, ref)
        except PermissionError:
            return error_response(correlation, ref, "INVALID_DIRECTIVE", "Control is not authorized")
        parse_temperature_request(name, payload)
        # Scope the Alexa message ID to this project; do not persist the raw ID.
        request_id = hashlib.sha256(
            ("alexa-v3:" + catalog["project_key"] + ":" + message_id).encode()
        ).hexdigest()[:32]
        outcome = execute_control(ref, name, payload, request_id)
        if outcome.get("status") not in ("confirmed", "already_at_target") or outcome.get("readback_confirmed") is not True:
            return error_response(correlation, ref, "INTERNAL_ERROR",
                                  "Command result could not be confirmed")
        # Use the verified historical result, not a second write or a fabricated
        # measurement. For replay, retain the original sample time.
        target = outcome.get("reported_setpoint_c", outcome["target_setpoint_c"])
        sample = outcome["finished_at"]
        properties = [{"namespace": "Alexa.ThermostatController", "name": "targetSetpoint",
                       "value": {"value": target, "scale": "CELSIUS"},
                       "timeOfSample": sample, "uncertaintyInMilliseconds": 0}]
        return _response("Response", correlation, ref, {}, properties)
    except SetpointOutOfRange as exc:
        return error_response(correlation, ref, "TEMPERATURE_VALUE_OUT_OF_RANGE",
                              "Requested setpoint exceeds the configured range",
                              validRange={"minimumValue": {"value": exc.min_c, "scale": "CELSIUS"},
                                          "maximumValue": {"value": exc.max_c, "scale": "CELSIUS"}})
    except EndpointUnavailable:
        return error_response(correlation, ref, "ENDPOINT_UNREACHABLE", "Endpoint is unavailable")
    except PermissionError:
        return error_response(correlation, ref, "INVALID_DIRECTIVE", "Control is not authorized")
    except RequestConflict:
        return error_response(correlation, ref, "INTERNAL_ERROR", "Request conflicts with stored command")
    except ValueError:
        return error_response(correlation, ref, "INVALID_VALUE", "Invalid or unsupported value")
    except (CloudApiError, OSError, RuntimeError, KeyError, TypeError, AttributeError):
        return error_response(correlation, ref, "INTERNAL_ERROR", "Request could not be completed")
