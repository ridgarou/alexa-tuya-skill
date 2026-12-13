# Local administration prototype

See [Spanish setup](es/admin-web.md). The optional Docker service uses FastAPI,
Jinja2 and server-rendered forms without external assets. It reads the existing
private JSON catalog and saves explicitly chosen thermostat capabilities using
the same locking and atomic file storage as the CLI. A catalog revision prevents
stale edits. The API and forms require HTTP Basic authentication and a CSRF
token for mutations. Names are HTML-escaped. All selections are intentions
only; no Tuya calls, writes, or Alexa publication occur.

The service binds to host loopback only; access remotely through an encrypted
SSH tunnel. Do not expose it directly on the LAN or internet, or through a
public reverse proxy. The temporary password is passed in the container
environment and is visible to privileged Docker administrators. No AWS resources
are created. Production OIDC/OAuth, audit and production deployment remain future work.

Build the synthetic HTTP tests with:

    docker build --target test -f deployment/docker/Dockerfile.admin .

No actual catalog or credentials are required by the tests.

## Administration v2

The feature/admin-web-v2 branch adds server-side search, filters, Alexa aliases
and manual inventory refresh. Cloud credentials are supplied for each refresh,
not persisted or echoed in validation errors. The same project is required.
Optimistic revision checks protect concurrent changes; refresh refuses to drop
existing selections. Aliases survive refresh by device ID. No automatic polling,
actual Alexa publication or new device control is enabled. Keep SSH-only access.

## Administration v3: encrypted Cloud credentials

The optional credential vault uses AES-256-GCM with a random 96-bit nonce and
project-bound authenticated data. See the Spanish setup for generating the
external key in the existing private host environment file. The volume stores
only an encrypted record, not the master key. Host/Docker administrators and
the application can access the key; this does not protect a compromised host.
Back up the key separately. Losing it requires entering credentials again.
Local deletion does not revoke Tuya authorization or purge backups.
Catalog and credential files are individually atomic, not a joint transaction.
A failed credential save may leave the catalog refreshed. Saved credentials
are opt-in, used only for manual sync, never echoed in the API or stored as
tokens. No device control, Alexa publication, polling or AWS services are added.
The future AWS secret adapter is not implemented. Keep SSH-only access.

## Administration v4: per-device policy

Selections and write authorization are separate. Existing catalogs default to
no write permissions or explicit blocks. A selected thermostat setpoint can
receive an explicit local control policy with integer limits within 5–30 C.
Blocking clears selection and write policy, persists by ID across disappearance,
and requires explicit unblocking without restoring permissions. Removing the
setpoint selection revokes control. No actual Alexa or Tuya writes occur.
The local authorize_setpoint function is intended for future directive handling;
it does not restrict independent Tuya clients or the experimental write probe.
Future handlers must enforce it, check live device metadata and availability,
authentication and concurrency. Keep SSH-only access.
