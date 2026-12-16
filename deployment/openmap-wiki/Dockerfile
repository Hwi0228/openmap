ARG NODE_VERSION=22.23.5

FROM node:${NODE_VERSION}-alpine AS build
RUN apk add --no-cache git python3 make g++
ENV NPM_CONFIG_AUDIT=false NPM_CONFIG_FUND=false

WORKDIR /opt/thetree
RUN git clone --depth 1 https://github.com/wjdgustn/thetree.git .
RUN git clone --depth 1 https://github.com/wjdgustn/thetree-frontend.git frontend
RUN git clone --depth 1 https://github.com/wjdgustn/thetree-skin-liberty.git frontend/skins/liberty
RUN npm ci --omit=dev

WORKDIR /opt/thetree/frontend
RUN printf 'SKIN_NAME=liberty\n' > .env.local \
    && npm ci --include=dev \
    && npm run build
RUN mkdir -p /opt/thetree/skins/liberty \
    && cp -R dist/. /opt/thetree/skins/liberty/

FROM node:${NODE_VERSION}-alpine AS runtime
RUN apk add --no-cache git ffmpeg
ENV NODE_ENV=production \
    NODE_OPTIONS=--no-node-snapshot \
    IS_DOCKER=true

WORKDIR /usr/src/app
COPY --from=build /opt/thetree/ ./
COPY config/ ./config/
COPY entrypoint.sh /usr/local/bin/openmap-wiki-entrypoint
COPY normalize-mongodb-uri.cjs /usr/local/bin/normalize-mongodb-uri.cjs
COPY startup-trace.cjs /usr/local/bin/openmap-wiki-startup-trace.cjs
RUN chmod +x /usr/local/bin/openmap-wiki-entrypoint

EXPOSE 3000
ENTRYPOINT ["/usr/local/bin/openmap-wiki-entrypoint"]
CMD ["node", "main.js"]
