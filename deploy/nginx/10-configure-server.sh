#!/bin/sh
set -eu

if [ -s "/etc/letsencrypt/live/${DOMAIN}/fullchain.pem" ] &&
   [ -s "/etc/letsencrypt/live/${DOMAIN}/privkey.pem" ]; then
    config=https.conf
else
    config=http.conf
fi

envsubst '${DOMAIN}' < "/etc/nginx/configs/${config}" > /etc/nginx/conf.d/default.conf
