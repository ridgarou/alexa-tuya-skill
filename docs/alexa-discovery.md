# Offline discovery preview

See [Spanish documentation](es/alexa-discovery.md). The authenticated local
admin preview generates a candidate Discover.Response without contacting Alexa
or Tuya. Selected ambient temperature is mapped to TemperatureSensor; setpoint
control requires explicit local write policy and the experimental heating-only
beca_zigbee product profile. Other products need validated profiles.
Blocked devices are excluded. Stable opaque endpoint IDs do not change with
names or connectivity. No raw device IDs or credentials are returned.
The preview is not a production Alexa handler. State reporting, directive
handling, mode semantics, authentication and live metadata validation remain
required before publication. No power, scheduling or switchable HVAC modes
are advertised. No new cloud resources are created.
