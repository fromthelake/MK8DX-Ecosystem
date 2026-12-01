FROM node:26.13.1-bookworm-slim@sha256:0042e17d232a87a2cd485be1da7900fca4d10a4ad11b29e9285da1d2e54798c9 AS build
WORKDIR /build/apps/timetrials-web
COPY apps/timetrials-web/package.json apps/timetrials-web/package-lock.json ./
RUN npm ci --ignore-scripts
COPY apps/timetrials-web/tsconfig*.json ./
COPY apps/timetrials-web/src ./src
RUN npm run build
COPY packages/assets/collection /build/packages/assets/collection
COPY packages/assets/web-asset-selection-v1.json /build/packages/assets/web-asset-selection-v1.json
COPY tooling/assets/materialize_collection.mjs /build/tooling/assets/materialize_collection.mjs
RUN node /build/tooling/assets/materialize_collection.mjs web /build/web-assets

FROM node:26.13.1-bookworm-slim@sha256:0042e17d232a87a2cd485be1da7900fca4d10a4ad11b29e9285da1d2e54798c9 AS scanner
WORKDIR /build/apps/timetrials-scanner-web
COPY apps/timetrials-scanner-web/package.json apps/timetrials-scanner-web/package-lock.json ./
RUN npm ci --ignore-scripts
COPY apps/timetrials-scanner-web/ ./
# The scanner imports the central reader's TypeScript (packages/icon-matcher/ts) from 46 places.
COPY packages/icon-matcher /build/packages/icon-matcher
COPY packages/assets/collection /build/packages/assets/collection
COPY tooling/assets/materialize_collection.mjs /build/tooling/assets/materialize_collection.mjs
RUN mkdir -p public && node /build/tooling/assets/materialize_collection.mjs scanner-runtime /build/apps/timetrials-scanner-web/public
RUN npm run sync-assets
RUN MK8_BASE_PATH=/scanner/ npm run build

FROM caddy:2.11.9-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0
COPY apps/timetrials-web/index.html apps/timetrials-web/manifest.webmanifest apps/timetrials-web/sw.js apps/timetrials-web/assetlinks.json /srv/
COPY apps/timetrials-web/assetlinks.json /srv/.well-known/assetlinks.json
COPY apps/timetrials-web/styles /srv/styles
COPY infrastructure/docker/offline-invite /opt/mk8dx/offline-invite
COPY --from=build /build/apps/timetrials-web/dist /srv/dist
COPY --from=build /build/web-assets /srv/assets
COPY --from=scanner /build/apps/timetrials-scanner-web/dist /srv/scanner
COPY infrastructure/docker/Caddyfile.local /etc/caddy/Caddyfile
# Caddy runs without root (#34): the entrypoint picks the user, hands /data and /config to it and
# drops to it with su-exec. Ports 80/443 stay bindable: Docker opens all ports to unprivileged
# processes in a container's own network namespace (net.ipv4.ip_unprivileged_port_start=0).
RUN apk add --no-cache su-exec \
    && addgroup -S -g 10002 caddy \
    && adduser -S -D -H -u 10002 -G caddy -h /nonexistent -s /sbin/nologin caddy \
    && chown caddy:caddy /data /config
COPY --chmod=0755 infrastructure/docker/gateway-entrypoint.sh /usr/local/bin/mk8dx-gateway-entrypoint
ENTRYPOINT ["/usr/local/bin/mk8dx-gateway-entrypoint"]
CMD ["caddy", "run", "--config", "/etc/caddy/Caddyfile", "--adapter", "caddyfile"]
EXPOSE 80
