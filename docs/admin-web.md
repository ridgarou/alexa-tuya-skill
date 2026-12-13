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
are created. Production OIDC/OAuth, audit and sync UI remain future work.

Build the synthetic HTTP tests with:

    docker build --target test -f deployment/docker/Dockerfile.admin .

No actual catalog or credentials are required by the tests.
