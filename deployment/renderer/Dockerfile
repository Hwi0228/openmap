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

# Fail the image build if the system Python bindings or runtime entrypoint are
# missing; this catches native Mapnik ABI and packaging issues before deploy.
RUN python3 -m py_compile app.py \
 && python3 -c "import mapnik, psycopg2, flask; m = mapnik.Map(256, 256); m.srs = 'EPSG:3857'; print('Mapnik Python bindings and EPSG:3857 projection loaded')" \
 && python3 -m gunicorn --version

EXPOSE 10000
CMD ["python3", "-m", "gunicorn", "--bind", "0.0.0.0:10000", "--workers", "1", "--threads", "4", "--timeout", "90", "--log-level", "debug", "--access-logfile", "-", "--error-logfile", "-", "app:app"]
