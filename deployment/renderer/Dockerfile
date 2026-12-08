FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    MAPNIK_INPUT_PLUGINS=/usr/lib/mapnik/3.1/input

RUN apt-get update \
 && apt-get install --no-install-recommends -y \
    ca-certificates python3 python3-flask python3-gunicorn \
    python3-mapnik python3-psycopg2 \
 && apt-get clean \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /srv/openmap-renderer
COPY app.py ./app.py

EXPOSE 10000
CMD ["gunicorn", "--bind", "0.0.0.0:10000", "--workers", "1", "--threads", "4", "--timeout", "90", "app:app"]
