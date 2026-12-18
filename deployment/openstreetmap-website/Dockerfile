# Keep the Rails website source pinned to a reviewed upstream commit.
FROM ruby:3.3-trixie

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
 && apt-get install --no-install-recommends -y \
    build-essential curl default-jre-headless file git-core gpg-agent \
    libarchive-dev libffi-dev libgd-dev libpq-dev libsasl2-dev libvips-dev \
    libxml2-dev libxslt1-dev libyaml-dev locales postgresql-client tzdata \
    unzip nodejs npm ca-certificates \
 && apt-get clean \
 && rm -rf /var/lib/apt/lists/*

RUN npm install --global yarn

ARG OSM_WEBSITE_COMMIT=d6dda62f79c81856e6f429b302bbe75c5c9ea00b
WORKDIR /app
RUN git init /app \
 && git -C /app remote add origin https://github.com/openstreetmap/openstreetmap-website.git \
 && git -C /app fetch --depth 1 origin $OSM_WEBSITE_COMMIT \
 && git -C /app checkout --detach FETCH_HEAD

# Apply the sole OpenMap policy deviation: new accounts become active
# immediately, without sending a signup confirmation email.
COPY deployment/openstreetmap-website/patches/disable-signup-email-confirmation.patch /tmp/disable-signup-email-confirmation.patch
RUN git -C /app apply --check /tmp/disable-signup-email-confirmation.patch \
 && git -C /app apply /tmp/disable-signup-email-confirmation.patch

# Start new visitors with the full extent of the synthetic OpenMap dataset.
# Existing URL map positions and saved map-location cookies remain authoritative.
COPY deployment/openstreetmap-website/patches/default-world-map.patch /tmp/default-world-map.patch
RUN git -C /app apply --check /tmp/default-world-map.patch \
 && git -C /app apply /tmp/default-world-map.patch

# Initialize the Leaflet view before adding the MapLibre GL base layer.
# The adapter reads the current center and zoom during onAdd, so the map must
# already have a valid view. Keep Leaflet at zoom 1 or above to avoid the
# adapter's documented zoom-0 synchronization issue.
COPY deployment/openstreetmap-website/patches/maplibre-initialization.patch /tmp/maplibre-initialization.patch
RUN git -C /app apply --check /tmp/maplibre-initialization.patch \
 && git -C /app apply /tmp/maplibre-initialization.patch
 
# Guard the base-layer pane against missing layer definitions.
COPY deployment/openstreetmap-website/patches/layers-pane-safe-init.patch /tmp/layers-pane-safe-init.patch
RUN git -C /app apply --check /tmp/layers-pane-safe-init.patch \
 && git -C /app apply /tmp/layers-pane-safe-init.patch

# Use the upstream Rails layer switcher and its MapLibre-Leaflet adapter.
# The only base layer is the OpenMap-owned vector style; no public OSM or
# third-party tile providers are configured as fallbacks.
RUN cat > config/layers.yml <<'YAML'
- leafletOsmId: "MaplibreGL"
  code: "O"
  layerId: "openmap"
  nameId: "standard"
  canEmbed: true
  canDownloadImage: true
  maxZoom: 22
  isVectorStyle: true
  canvasContextAttributes:
    preserveDrawingBuffer: true
  styleUrl: "https://openmap-renderer.onrender.com/style.json"
YAML

# The upstream embed script assumes a "mapnik" fallback layer. OpenMap only
# publishes its own "openmap" vector layer, so select that layer (or the first
# configured embeddable layer) when the iframe URL has no explicit layer.
RUN python3 - <<'PY'
from pathlib import Path

path = Path("app/assets/javascripts/embed.js.erb")
source = path.read_text()
old = '  const layerConfig = layers[layerId] || layers.mapnik;'
new = '''  const layerConfig = layers[layerId] || layers.openmap || Object.values(layers)[0];
  if (!layerConfig) {
    document.getElementById("map").textContent = "No embeddable map layer is configured.";
    return;
  }'''
if old not in source:
    raise SystemExit("Expected upstream embed layer fallback was not found; refusing to build.")
source = source.replace(old, new, 1)

old_bbox = '''  const bbox = (args.get("bbox") || "-180,-90,180,90").split(",");
  map.fitBounds([[bbox[0], bbox[1]], [bbox[2], bbox[3]]], { animate: false });'''
new_bbox = '''  const latitude = Number(args.get("lat"));
  const longitude = Number(args.get("lon"));
  if (args.has("lat") && args.has("lon") &&
      Number.isFinite(latitude) && latitude >= -85.051129 && latitude <= 85.051129 &&
      Number.isFinite(longitude) && longitude >= -180 && longitude <= 180) {
    const requestedZoom = Number(args.get("zoom"));
    const zoom = args.has("zoom") && Number.isFinite(requestedZoom)
      ? Math.min(layerConfig.maxZoom || 22, Math.max(1, requestedZoom))
      : 15;
    map.jumpTo({ center: [longitude, latitude], zoom });
  } else {
    const bbox = (args.get("bbox") || "-180,-90,180,90").split(",").map(Number);
    map.fitBounds([[bbox[0], bbox[1]], [bbox[2], bbox[3]]], { animate: false });
  }'''
if old_bbox not in source:
    raise SystemExit("Expected upstream embed bbox initialization was not found; refusing to build.")
source = source.replace(old_bbox, new_bbox, 1)
path.write_text(source)
PY

# The upstream image exporter is Mapnik-specific. OpenMap uses a MapLibre
# vector style, so export its already-rendered canvas in the browser instead.
COPY deployment/openstreetmap-website/patches/openmap-image-export.patch /tmp/openmap-image-export.patch
RUN git -C /app apply --check /tmp/openmap-image-export.patch \
 && git -C /app apply /tmp/openmap-image-export.patch

# Allow the OpenMap website to be embedded in iframes on any origin.
# Remove clickjacking frame restrictions site-wide while retaining all other
# Content-Security-Policy directives.
RUN cat > config/initializers/openmap_embed_headers.rb <<'RUBY'
class OpenMapEmbedHeaders
  def initialize(app)
    @app = app
  end

  def call(env)
    status, headers, body = @app.call(env)

    headers.delete("X-Frame-Options")

    csp_key = headers.keys.find { |key| key.downcase == "content-security-policy" }
    if csp_key
      directives = headers[csp_key].split(";").reject do |directive|
        directive.strip.match?(/\\Aframe-ancestors(?:\\s|\\z)/i)
      end
      if directives.empty?
        headers.delete(csp_key)
      else
        headers[csp_key] = directives.join(";")
      end
    end

    [status, headers, body]
  end
end

Rails.application.config.middleware.insert_before 0, OpenMapEmbedHeaders
RUBY

# Puma is added as the production HTTP server.
RUN printf '\ngem "puma"\n' >> Gemfile \
 && bundle install \
 && bin/yarn install

RUN cat > config/database.yml <<'YAML'
production:
  adapter: postgis
  encoding: unicode
  url: <%= ENV.fetch("DATABASE_URL") %>
  pool: <%= ENV.fetch("RAILS_MAX_THREADS", 3) %>
YAML

RUN cat > config/storage.yml <<'YAML'
local:
  service: Disk
  root: <%= Rails.root.join("storage") %>
YAML

RUN cat > config/settings.local.yml <<'YAML'
server_protocol: "https"
server_url: "openmap.invalid"
generator: "OpenMap"
YAML

# Render currently probes /up. The pinned upstream Rails version does not
# define that route, so provide a lightweight liveness response before Rails
# routing. This deliberately does not depend on the database.
RUN cat > config/initializers/openmap_health_check.rb <<'RUBY'
class OpenMapHealthCheck
  def initialize(app)
    @app = app
  end

  def call(env)
    if env["REQUEST_METHOD"] == "GET" && env["PATH_INFO"] == "/up"
      return [200, { "content-type" => "text/plain; charset=utf-8", "content-length" => "2", "cache-control" => "no-store" }, ["OK"]]
    end

    @app.call(env)
  end
end

Rails.application.config.middleware.insert_before 0, OpenMapHealthCheck
RUBY

# Rails initialization reads database.yml even for asset tasks. A build-only URL
# satisfies configuration loading; it is never used to connect to a database.

# Add the read-only road-name lookup to the upstream OSM-compatible API.
COPY deployment/openstreetmap-website/road_metadata_controller.rb /app/app/controllers/api/roads_controller.rb
RUN python3 - <<'PY'
from pathlib import Path

path = Path("config/routes.rb")
source = path.read_text()
marker = '    resources :ways, :only => [:index, :create]\\n'
route = '    get "roads" => "roads#index", :as => :roads\\n\\n' + marker
if source.count(marker) != 1:
    raise SystemExit("Expected API ways route was not found exactly once.")
if 'get "roads" => "roads#index"' not in source:
    source = source.replace(marker, route, 1)
path.write_text(source)
PY

RUN DATABASE_URL=postgresql://127.0.0.1/openmap_build \
    SECRET_KEY_BASE_DUMMY=1 RAILS_ENV=production bundle exec i18n export \
 && DATABASE_URL=postgresql://127.0.0.1/openmap_build \
    SECRET_KEY_BASE_DUMMY=1 RAILS_ENV=production bundle exec rails assets:precompile

RUN cat > /entrypoint.sh <<'SH'
#!/bin/sh
set -eu

: "$DATABASE_URL"
: "$SECRET_KEY_BASE"
: "$OPENMAP_PUBLIC_HOST"

# settings.local.yml is YAML, not ERB. Generate it from validated environment
# values rather than leaving ERB expressions for the Rails settings loader.
ruby -ryaml -e '
settings = {
  "server_protocol" => "https",
  "server_url" => ENV.fetch("OPENMAP_PUBLIC_HOST"),
  "generator" => "OpenMap",
  "copyright_owner" => "OpenMap contributors",
  "attribution_url" => "https://openmap.invalid/copyright",
  "license_url" => "https://opendatacommons.org/licenses/odbl/1-0/",
  "support_email" => "admin@openmap.invalid",
  "email_from" => "OpenMap <no-reply@openmap.invalid>",
  "email_return_path" => "no-reply@openmap.invalid",
  # These integrations are intentionally disabled until OpenMap operates
  # compatible services. The upstream layout still requires non-nil CSP
  # sources, so use a reserved, non-resolving placeholder origin.
  "nominatim_url" => "https://openmap.invalid",
  "overpass_url" => "https://openmap.invalid",
  "graphhopper_url" => "https://openmap.invalid",
  "fossgis_osrm_url" => "https://openmap.invalid",
  "fossgis_valhalla_url" => "https://openmap.invalid",
  "wikidata_api_url" => "https://openmap.invalid",
  "wikimedia_commons_url" => "https://openmap.invalid",
  "tile_cdn_url" => "https://tiles.openmap.invalid"
}

# The iD OAuth client ID is public configuration, not a client secret.
# Omit the setting entirely until the OAuth application has been registered.
id_application = ENV["OPENMAP_ID_APPLICATION"]
settings["id_application"] = id_application if id_application && !id_application.empty?

File.write("config/settings.local.yml", YAML.dump(settings))
'

if [ "$OPENMAP_DB_BOOTSTRAP" = "true" ]; then
  existing_tables="$(psql "$DATABASE_URL" -Atqc "SELECT count(*) FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'spatial_ref_sys'")"
  if [ "$existing_tables" != "0" ]; then
    echo "Refusing to initialize: target database is not empty." >&2
    exit 1
  fi
  RAILS_ENV=production bundle exec rails db:prepare
fi

exec bundle exec puma -C config/puma.rb -b "tcp://0.0.0.0:$PORT" -t 3:3
SH
RUN chmod +x /entrypoint.sh

ENV RAILS_ENV=production RACK_ENV=production RAILS_MAX_THREADS=3
EXPOSE 3000
CMD ["/entrypoint.sh"]
