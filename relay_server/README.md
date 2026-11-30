# Personal encrypted relay

This is an opaque HTTPS mailbox for the paired Android/Windows application.
It requires a real hosted endpoint. It is not already deployed by this source.

For a VPS with Docker Compose and a domain pointing to it:

```sh
cd relay_server
python3 setup.py --domain relay.your-domain.example
docker compose up -d --build
```

Import the generated private `desktop-setup.json` into Windows Settings →
Automatic QR pairing. Both generated setup files are ignored by Git. Never
include them in source bundles. The server prints no enrollment credentials.

Caddy terminates HTTPS; the Python broker is reachable only inside the Compose
network. The broker uses only the Python standard library. It routes opaque
AES-GCM envelopes and has no pairing/decryption key. It retains bounded queues
and responses in memory, expiring them after 90 seconds. Run one process/replica;
the desktop reconnects and re-registers after restarts. Keep the enrollment key
stable across restarts. Maximum 32 channels, 32 pending requests per channel,
64 concurrent request threads and 4 MiB encrypted envelopes.

Native Python hosting can start `python relay_server/server.py`, set
`RELAY_BIND=0.0.0.0`, provide `PORT` and a strong secret `RELAY_ENROLLMENT_KEY`, and
use `/health`. HTTPS must be supplied by the hosting provider. Review the
provider's uptime, plan costs and egress allowances before deployment.

See `README_V460_AR.md` for owner setup, Android scanning and limits.

## Revoking a paired phone

The Windows pairing settings can revoke the current pairing channel on the relay before rotating the QR token. The server stores only a SHA-256 hash of the revoked channel in the persistent `relay_state` Docker volume; it does not store the pairing token or encryption key. Keep that volume when updating/recreating the container. If the volume is deleted, the revocation list is lost.

Revocation is per QR pairing token/channel. If multiple phones scanned the same QR, all of them lose access; issue a new QR to pair again. This is not yet separate per-device enrollment.

For a non-Docker deployment, set `RELAY_STATE_PATH` to a private, writable persistent file path (for example `/var/lib/yaa-relay/relay.sqlite3`). The relay runs as an unprivileged UID; the parent directory must be writable by that UID. Without a persistent path, revocations last only until the relay process restarts.
