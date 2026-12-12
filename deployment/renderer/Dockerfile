FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1

RUN apt-get update \
 && apt-get install --no-install-recommends -y \
    ca-certificates python3 python3-flask python3-gunicorn python3-psycopg2 \
 && apt-get clean \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /srv/openmap-renderer
COPY app.py ./app.py

RUN python3 -m py_compile app.py \
 && python3 -c "import psycopg2, flask; print('PostGIS MVT service dependencies loaded')" \
 && python3 -m gunicorn --version

EXPOSE 10000
CMD ["python3", "-m", "gunicorn", "--bind", "0.0.0.0:10000", "--workers", "1", "--threads", "4", "--timeout", "60", "--log-level", "info", "--access-logfile", "-", "--error-logfile", "-", "app:app"]
