# Path-Doer: Pathfinder 2e (Remaster) companion app
FROM node:22-alpine

ENV NODE_ENV=production \
    PORT=8080

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund && npm cache clean --force

COPY server ./server
COPY public ./public

ARG BUILD_ID=dev
ENV BUILD_ID=$BUILD_ID
LABEL org.opencontainers.image.title="Path-Doer" \
      org.opencontainers.image.description="Pathfinder 2e (Remaster) character sheet, combat tracker and rules library" \
      org.opencontainers.image.source="https://github.com/Stootachtig/pathdo"

USER node
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD wget -qO- http://127.0.0.1:8080/healthz >/dev/null || exit 1

CMD ["node", "server/server.js"]
