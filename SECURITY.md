# Security

This project is experimental and not ready for Internet exposure or unattended device control.

Report vulnerabilities privately using GitHub private vulnerability reporting if enabled, or contact the maintainer privately. Do not post credentials or exploitable details in public issues.

Secrets must remain outside source control, with least-privilege access and encrypted storage in production. Redact logs, constrain device exposure, validate OAuth tokens and directive parameters, and reject unknown devices or capabilities. Never disable TLS verification.

A discovery-only proof of concept must not modify devices. Live commands require explicit authorization and an allowlist.
