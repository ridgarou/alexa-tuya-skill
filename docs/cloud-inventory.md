# Cloud inventory probe

See [Spanish instructions](es/inventario-cloud.md). Uses the official paginated
project inventory endpoint GET /v2.0/cloud/thing/device with page size 20,
bounded pagination and duplicate detection. No device ID needs to be entered.
The default output omits device IDs and names; --show-names is for private
inspection only. Optional --details reads device specifications individually,
reports failures without raw payloads and uses additional API quota.
All discovery is read-only. Reported command capabilities are not evidence of
write authorization, and no devices are automatically exposed to Alexa.

Reference: https://developer.tuya.com/en/docs/cloud/734e8088a6?id=Kcspwthd1f5tb

Live endpoint access and offline tests require validation before merging.

## Incomplete specifications

The catalog distinguishes complete, partial and unavailable specifications.
Missing, malformed and empty lists are not interchangeable. Valid codes are
preserved independently; errors contain sanitized field-level diagnostics.
Exit 2 means incomplete details, not necessarily failed device discovery.
Code-based candidate capabilities are hints only: device types, effective
permissions and explicit Alexa publication remain separate validation steps.
Gateway administration is not classified for control.
