FROM node:24-bookworm-slim AS source
ENV NEXT_TELEMETRY_DISABLED=1
WORKDIR /app
COPY package*.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
COPY . .

FROM source AS production
RUN npm run build
ENV NODE_ENV=production
USER node
CMD ["./node_modules/.bin/next","start","--hostname","0.0.0.0"]

FROM source AS development
CMD ["npm","run","dev"]
