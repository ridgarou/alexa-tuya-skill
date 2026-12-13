# Thermostat directive planning preview

See [Spanish documentation](es/alexa-control.md). The local admin preview
supports immediate Celsius single-setpoint SetTargetTemperature and
AdjustTargetTemperature requests. Relative adjustment uses the actual Cloud
setpoint, not ambient temperature. It checks selection, write policy, live
product/category/connectivity and actual scale and step. No command is sent:
command_sent is always false and the displayed Tuya payload is a plan only.
No Alexa.Response, production handler, OAuth or actual execution route exists.
Future execution must revalidate the state and policy, handle concurrency,
deduplicate relative directives, verify readback and implement Alexa errors
and mode semantics. A preview is not a reservation or proof of authorization.
