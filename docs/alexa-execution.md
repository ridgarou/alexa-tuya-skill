# Local experimental command execution

See [Spanish documentation](es/alexa-execution.md). An explicit, authenticated
and CSRF-protected admin form executes a real thermostat command after typed
confirmation. Policy and live metadata are checked; the provider allowlist
contains only the selected device. The shared catalog lock serializes local
commands and configuration edits. A durable private JSON journal reserves the
request ID before the POST; duplicates never repeat it, even after uncertain
outcomes. Conflicting reuse is rejected. The journal fails closed at 1000
entries, with no automatic pruning. At most three Cloud readbacks confirm
the reported setpoint, not physical actuation. Unconfirmed does not mean
unapplied. There is no automatic write retry. A fresh form creates a new ID.

This is not exactly-once execution across external systems or multiple hosts.
Other clients can change the thermostat concurrently; the local lock may
delay administration. No public Alexa handler, OAuth, distributed journal,
production deadlines or complete auditing are implemented. Keep SSH-only access.
