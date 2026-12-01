# Phase 1: Tuya feasibility gate

1. Verify SDK license, supported Python versions, documented login and permitted independent client registration.
2. Authenticate using an authorized test account and a separate session. Do not borrow Home Assistant client credentials.
3. List devices and capabilities read-only. Save only redacted/synthetic examples in Git.
4. Identify thermostat data points, types, scaling, units and allowed values.
5. Test restart persistence, token refresh and coexistence with Home Assistant.
6. Test separate invocations with a persisted session, including concurrent refresh and expired credentials. Measure latency and memory use.
7. Only after explicit approval, test a single allowlisted thermostat command within its documented safe range, verify reported state and restore the original setpoint.
8. Decide whether AWS Lambda is viable without persistent MQTT or other background services. Document limitations and fallback.

No cloud deployment or device changes are part of repository initialization.
