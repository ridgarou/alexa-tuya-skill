# In-process Cloud optimization

See [Spanish documentation](es/cloud-runtime.md). Bounded token cache (four
credential-scoped entries, 60s expiry margin) and read-only state-preview
specification cache (32 entries, 60s TTL). No status or inventory caching.
Control preview, writes and inventory sync use fresh specifications. Manual
credential validation bypasses shared tokens; saved sync clears specifications,
credential replacement/deletion clears caches. Explicit token errors
1010/1011/1012 can trigger one GET retry; POST is never retried.
Aggregate authenticated metrics expose no identifiers or secrets.
No polling, external services or distributed cache. Transport timeout and
total directive deadlines are unchanged; measure end-to-end latency and
CPU/RAM on the actual NUC. Reference: https://developer.tuya.com/en/docs/iot/error-code?id=K989ruxx88swc
