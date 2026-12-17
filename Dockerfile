FROM python:3.12-slim

WORKDIR /srv/bsp
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY app ./app
COPY config ./config
COPY data ./data
COPY tools ./tools

RUN useradd --system --uid 10001 --create-home bsp \
    && mkdir -p /srv/bsp/var \
    && chown -R bsp:bsp /srv/bsp

USER bsp
EXPOSE 8800

CMD ["python3", "app/serve.py", "--host", "0.0.0.0", "--port", "8800", "--public-origin", "https://172.172.232.44.nip.io", "--session-dir", "/srv/bsp/var/sessions", "--session-idle-minutes", "30"]
