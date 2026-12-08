# OpenStreetMap's own Rails website/API, pinned to an upstream commit.
# Build this file with the repository root as the Docker context.
FROM ruby:3.3-trixie

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install --no-install-recommends -y \
    build-essential curl default-jre-headless file git-core gpg-agent \
    libarchive-dev libffi-dev libgd-dev libpq-dev libsasl2-dev libvips-dev \
    libxml2-dev libxslt1-dev libyaml-dev locales postgresql-client tzdata \
    unzip nodejs npm ca-certificates \
  && rm -rf /var/lib/apt/lists/*

RUN npm install --global yarn

ARG OSM_WEBSITE_COMMIT=d6dda62f79c81856e6f429b302bbe75c5c9ea00b
WORKDIR /app
RUN git init /app \
  && git -C /app remote add origin https://github.com/openstreetmap/openstreetmap-website.git \
  && git -C /app fetch --depth 1 origin ${OSM_WEBSITE_COMMIT} \
  && git -C /app checkout --detach FETCH_HEAD

# Puma is added as the production HTTP server; the rest of the application
# remains the unmodified upstream Rails application.
RUN printf '\ngem "puma"\n' >> Gemfile \
  && bundle install \
  && bin/yarn install

# Rails' standard DATABASE_URL is supplied by Render. The PostGIS adapter
# is the same adapter used by the upstream OSM website.
RUN cat > config/database.yml <<'YAML'
production:
  adapter: postgis
  encoding: unicode
  url: <%= ENV.fetch("DATABASE_URL", "postgresql://localhost/openmap_build") %>
  pool: <%= ENV.fetch("RAILS_MAX_THREADS", 3) %>
YAML

# Never use OSM's public geocoder, Overpass, routing or tile data for OpenMap.
# Configure an OpenMap-owned tile endpoint when the renderer is deployed.
RUN cat > config/settings.local.yml <<'YAML'
server_protocol: "https"
server_url: <%= ENV.fetch("OPENMAP_PUBLIC_HOST", "openmap.invalid") %>
generator: "OpenMap"
copyright_owner: "OpenMap contributors"
attribution_url: "https://openmap.invalid/copyright"
license_url: "https://opendatacommons.org/licenses/odbl/1-0/"
support_email: "admin@openmap.invalid"
email_from: "OpenMap <no-reply@openmap.invalid>"
email_return_path: "no-reply@openmap.invalid"
nominatim_url: ""
overpass_url: ""
fossgis_osrm_url: ""
fossgis_valhalla_url: ""
graphhopper_url: ""
tile_cdn_url: "https://tiles.openmap.invalid"
YAML

RUN SECRET_KEY_BASE_DUMMY=1 RAILS_ENV=production bundle exec rails assets:precompile

RUN cat > /entrypoint.sh <<'SH'
#!/bin/sh
set -eu

: "${DATABASE_URL:?DATABASE_URL must point to a new, empty OpenMap OSM database}"
: "${SECRET_KEY_BASE:?SECRET_KEY_BASE must be configured}"
: "${OPENMAP_PUBLIC_HOST:?Set OPENMAP_PUBLIC_HOST to the public website hostname}"

if [ "${OPENMAP_DB_BOOTSTRAP:-false}" = "true" ]; then
  existing_tables="$(psql "$DATABASE_URL" -Atqc "SELECT count(*) FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'spatial_ref_sys'")"
  if [ "$existing_tables" != "0" ]; then
    echo "Refusing to initialize: the target database is not empty." >&2
    exit 1
  fi
  RAILS_ENV=production bundle exec rails db:prepare
fi

exec bundle exec puma -C config/puma.rb
SH
RUN chmod +x /entrypoint.sh

ENV RAILS_ENV=production RACK_ENV=production
EXPOSE 3000
CMD ["/entrypoint.sh"]
