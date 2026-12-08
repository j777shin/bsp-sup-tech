# Docker and HTTPS deployment

This deploys the synthetic demo app and its Python/SQLite API behind Nginx and
Let's Encrypt. It is **not a production supervisory system**: there is no
enterprise authentication, and anyone who can reach the site can choose any
demo identity and change synthetic records. Never use real or confidential
data. Production use requires approved authentication and server-side user,
role and institution mapping.

The deployment serves the app at `https://<server-ip>.nip.io` with Nginx and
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

   This starts the backend on a private Docker network, serves the static app
   through Nginx, and persists SQLite data in the `backend-data` Docker volume.
   On its first run, Nginx starts over HTTP so Let's Encrypt can validate the
   hostname, obtains the certificate, then restarts with HTTPS, API proxying
   and HTTP-to-HTTPS redirection enabled. The backend port is not published on
   the host.
3. Visit `https://<your-ip>.nip.io`.

The certificate, ACME challenge files and SQLite database are kept in
Docker-managed volumes. A named volume survives container recreation, but is
not a backup; arrange and verify backups of `backend-data` before relying on
the records. Renew certificates periodically (for example, with a daily cron
job running `sh /absolute/path/to/repository/deploy/renew-certificates.sh`).
Certbot only renews when needed; the script reloads Nginx to apply renewed
certificates.

The browser UI is public and the demo identity switch is intentionally
available. Do not use this deployment to publish real or confidential data.
