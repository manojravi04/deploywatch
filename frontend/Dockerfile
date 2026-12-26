# Development image running the Vite dev server. Release image comes in Phase 5.
FROM node:24-slim
RUN mkdir /app && chown node /app
USER node
WORKDIR /app
COPY --chown=node package.json package-lock.json ./
RUN npm ci
COPY --chown=node . .
CMD ["npm", "run", "dev"]
