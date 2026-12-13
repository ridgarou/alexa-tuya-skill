# Local StateReport preview

See [Spanish documentation](es/alexa-state.md). The authenticated, CSRF-protected
manual preview uses saved Cloud credentials and queries current project inventory,
the selected device specification and status. It returns only advertised
properties, decoding per-property temperature scales. Offline and malformed
responses fail without fabricated values. Catalog revision and credentials are
rechecked before returning. No writes, polling, Alexa calls or public handlers.
The timestamp represents the Cloud read, not the physical measurement; zero
uncertainty is a placeholder for this preview only. Production freshness,
error events, deadlines and OAuth correlation remain open.

Reference: https://developer.amazon.com/docs/alexaplus/device-apis/alexa-statereport
