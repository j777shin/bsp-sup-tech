FROM nginx:stable-alpine

RUN mkdir -p /usr/share/nginx/html/synthetic/output

COPY app/index.html app/styles.css /usr/share/nginx/html/
COPY app/js/ /usr/share/nginx/html/js/
COPY synthetic/output/dsp_synthetic_data.json /usr/share/nginx/html/synthetic/output/dsp_synthetic_data.json
COPY deploy/nginx/http.conf /etc/nginx/configs/http.conf
COPY deploy/nginx/https.conf /etc/nginx/configs/https.conf
COPY deploy/nginx/10-configure-server.sh /docker-entrypoint.d/10-configure-server.sh

RUN chmod +x /docker-entrypoint.d/10-configure-server.sh
