# Proposed architecture

Status: provisional design, not implemented.

Alexa Smart Home directives enter a shared Python application through a Lambda entry point. In Docker mode, a minimal Lambda relay forwards requests to an authenticated HTTPS endpoint hosted behind a reverse proxy. In AWS-only mode, Lambda executes the shared application directly.

| Concern | Docker | AWS-native |
| --- | --- | --- |
| HTTP/admin | FastAPI candidate | Lambda HTTP endpoint if required |
| State | SQLite / protected local storage | DynamoDB candidate |
| OAuth account linking | Standards-compliant identity provider | Cognito candidate |
| Deployment | Compose | SAM |
| Tuya access | Authorized Device Sharing SDK adapter | Same adapter, validated for stateless execution |

Separate domain capabilities, Alexa protocol mapping, Tuya provider adapter, session repository and entry points. Avoid assuming that the Tuya SDK works without a background MQTT process. Validate read/write behavior, token refresh concurrency and persistence across cold starts before choosing AWS implementation.

Account linking and Alexa authentication must be validated end to end. A device allowlist is separate from authentication. Credentials are never stored in repository files or logs.

AWS cost target: no persistent compute, NAT gateway or paid database. Verify eligible quotas and regional pricing before deployment, including logs, data transfer, storage and identity services. Budgets are alerts, not hard spending caps.
