# Offline Alexa v3 protocol adapter

See [Spanish documentation](es/alexa-protocol.md). The adapter unifies
Discovery, ReportState and thermostat setpoint directives using trusted
injected callbacks in synthetic tests only. No public HTTP or Lambda route
is added. It does not authenticate tokens or authorize accounts. The future
application boundary must enforce authentication, ownership, local locking,
provider allowlists and production deadlines.

Configured range errors carry validRange; invalid precision maps to
INVALID_VALUE. Missing and offline endpoints are distinct. Unconfirmed
commands never produce success. Correlation is preserved, response IDs are
unique, and the request ID is derived from the Alexa message ID and project.
Upstream errors are sanitized. Full relevant properties, measurement
timestamps, uncertainty, HVAC modes and Cloud error mappings require
further validation before real Alexa integration. The reported ZHT-006-GC-WH-MS
SKU is a reference for the heating device, not a new authorization or proof
of power or scheduling support. No real device changes occur in tests.
