#!/bin/sh
set -eu

cd "$(dirname "$0")/.."

if [ ! -f .env ]; then
    echo "Missing .env. Copy .env.example to .env and set DOMAIN and CERTBOT_EMAIL." >&2
    exit 1
fi

docker compose up --build -d web
docker compose run --rm certbot
docker compose restart web

echo "Deployment complete. Open the hostname configured in .env over HTTPS."
