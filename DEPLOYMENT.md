# Docker and HTTPS deployment

> This guide describes the legacy static prototype. This nginx setup does not serve the Python/SQLite API. Use the separate [local full-stack demo runbook](docs/demo/runbook.md) and `compose.demo.yaml` for synthetic review. These legacy scripts are not the demo configuration and were not run. Production hosting remains a separately reviewed dependency.

This serves the static app at `https://<server-ip>.nip.io` with Nginx and
Let's Encrypt. The server needs Docker Compose, a public IPv4 address, and
inbound TCP ports 80 and 443 allowed by its firewall and hosting provider.
The nip.io hostname resolves to the IP embedded in its name; no DNS record is
needed.

1. Copy `.env.example` to `.env`. Set `DOMAIN` to your public IPv4 followed by
   `.nip.io` (for example, `203.0.113.10.nip.io`) and set `CERTBOT_EMAIL` to
   an address for certificate expiry notices. Do not use the example IP.
2. From the repository root, run:

   ```sh
   sh deploy/deploy.sh
   ```

   On its first run, this starts Nginx over HTTP so Let's Encrypt can validate
   the hostname, obtains the certificate, then restarts Nginx with HTTPS and
   HTTP-to-HTTPS redirection enabled.
3. Visit `https://<your-ip>.nip.io`.

The certificate and ACME challenge files are kept in Docker-managed volumes.
Renew certificates periodically (for example, with a daily cron job running
`sh /absolute/path/to/repository/deploy/renew-certificates.sh`). Certbot only
renews when needed; the script reloads Nginx to apply renewed certificates.

This is a public, unauthenticated design prototype. Its data is synthetic and
changes made in the UI exist only in browser memory. Do not use it to publish
real or confidential data.
