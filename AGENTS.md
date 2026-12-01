# Development instructions

- Work on feature branches based on develop; review before merging to main.
- Keep domain/application logic independent of FastAPI, AWS and Tuya libraries. Use ports for providers, storage and authentication.
- Prefer small, testable changes and synthetic fixtures. Run pytest before opening PRs.
- Never commit account credentials, client secrets, QR login payloads, tokens, real device IDs or inventories.
- Use only authorized Tuya client registrations and documented SDK/API behavior. Do not copy proprietary credentials or reuse another application's identity without authorization.
- Device discovery is read-only by default. Write commands must require an explicit device allowlist, validated ranges and explicit opt-in during experiments.
- Do not change existing Home Assistant integrations, gateway pairings or routines.
- Design for a low-resource persistent Docker process and short-lived AWS Lambda invocations. Avoid fixed-cost AWS resources unless explicitly approved.
- Do not claim support, zero cost, or successful tests without evidence. Document tradeoffs and security limitations.
- Keep English docs and Spanish getting-started notes in sync.
