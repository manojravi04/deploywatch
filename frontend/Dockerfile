FROM node:24-slim AS dev
RUN mkdir /app && chown node /app
USER node
WORKDIR /app
COPY --chown=node package.json package-lock.json ./
RUN npm ci
COPY --chown=node . .
CMD ["npm", "run", "dev"]

FROM dev AS build
RUN npm run build

FROM caddy:2.11.9-alpine AS prod
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
USER nobody
