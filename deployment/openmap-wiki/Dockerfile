ARG NODE_VERSION=22.23.5

FROM node:${NODE_VERSION}-alpine AS build
RUN apk add --no-cache git python3 make g++
ENV NPM_CONFIG_AUDIT=false NPM_CONFIG_FUND=false

WORKDIR /opt/thetree
RUN git clone --depth 1 https://github.com/wjdgustn/thetree.git .
# Accounts without an email must not crash the profile/avatar middleware.
RUN sed -i 's/\.update(email)/.update(email || "")/' /opt/thetree/utils/index.js
RUN git clone --depth 1 https://github.com/wjdgustn/thetree-frontend.git frontend
RUN git clone --depth 1 https://github.com/wjdgustn/thetree-skin-liberty.git frontend/skins/liberty
RUN npm ci --omit=dev

# Generate the IP country database during image build. TheTree only reads
# the country field, and generating it at runtime blocks server.listen().
RUN cd node_modules/ip-location-api \
    && ILA_FIELDS=country npm run updatedb

WORKDIR /opt/thetree/frontend
RUN printf 'SKIN_NAME=liberty\\n' > .env.local \
    && npm ci --include=dev \
    && npm run build
RUN mkdir -p /opt/thetree/skins/liberty \
    && cp -R dist/. /opt/thetree/skins/liberty/

FROM node:${NODE_VERSION}-alpine AS runtime
RUN apk add --no-cache git ffmpeg
ENV NODE_ENV=production \
    NODE_OPTIONS=--no-node-snapshot \
    IS_DOCKER=true \
    ILA_FIELDS=country \
    ILA_AUTO_UPDATE=false

WORKDIR /usr/src/app
COPY --from=build /opt/thetree/ ./
COPY config/ ./config/
COPY bootstrap-admin.cjs ./bootstrap-admin.cjs
COPY entrypoint.sh /usr/local/bin/openmap-wiki-entrypoint
COPY normalize-mongodb-uri.cjs /usr/local/bin/normalize-mongodb-uri.cjs
COPY render-port-fix.cjs /usr/local/lib/render-port-fix.cjs
COPY search-index-bootstrap.cjs /usr/local/lib/search-index-bootstrap.cjs
RUN chmod +x /usr/local/bin/openmap-wiki-entrypoint

EXPOSE 3000
ENTRYPOINT ["/usr/local/bin/openmap-wiki-entrypoint"]
CMD ["node", "--require", "/usr/local/lib/search-index-bootstrap.cjs", "--require", "/usr/local/lib/render-port-fix.cjs", "main.js"]
