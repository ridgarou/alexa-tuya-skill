# Alexa Tuya Skill

Open-source Alexa Smart Home bridge for Tuya and Smart Life devices, without requiring Home Assistant.

**Status:** Experimental. No working Alexa integration or supported devices yet.

[Español](docs/es/README.md) | [Architecture](docs/architecture.md) | [Validation plan](docs/validation.md)

## Goals

- Expose selected Tuya devices, starting with thermostats and temperature sensors.
- Preserve existing Smart Life gateways, device pairings and automations.
- Support Docker self-hosting and AWS Lambda with a shared Python core.
- Target zero recurring AWS costs for personal usage within eligible free allowances; costs are not guaranteed.

## Roadmap

1. Validate authorized Tuya Device Sharing SDK access and session persistence/renewal.
2. Implement device capability mapping and thermostat control.
3. Implement Alexa discovery, directives and state reporting.
4. Implement secure account linking and Docker deployment.
5. Validate AWS-native serverless deployment with durable session storage.
6. Test security, resource consumption and reliability.

Development takes place on `develop`; stable releases belong on `main`.

## Development

Python 3.12+ is the initial target, subject to SDK and Lambda compatibility tests.

```sh
python -m pip install -e ".[dev]"
python -m pytest
```

This independent project is not affiliated with Amazon, Tuya or Home Assistant. Never commit credentials or real device inventories to this public repository.
