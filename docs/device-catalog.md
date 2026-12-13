# Experimental persistent catalog

See [Spanish instructions](es/catalogo.md). Sync creates a private JSON file
inside the existing Docker volume; it contains device IDs and names, not
Cloud credentials or tokens. The file is not encrypted at rest. A project
fingerprint prevents mixing different Cloud projects. No device is selected
by default. Explicit local confirmation selects individual thermostat
capabilities for future publication only. The MVP admits setpoint and ambient
temperature candidates from complete specifications. Code hints are not a
substitute for validating metadata, effective permissions and Alexa contracts.

Selections survive refresh by stable device ID, never by display number.
Missing devices or capabilities lose their selection; no automatic re-enable.
All operations are read-only against Tuya, and nothing is published to Alexa.
Local listing is offline. The shared model is storage-independent; a future
AWS adapter must provide equivalent privacy and concurrency controls.
