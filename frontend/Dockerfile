FROM node:22-slim AS build
WORKDIR /srv
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Usado só quando o navegador fala direto com o Next (desenvolvimento).
ARG API_URL=http://api:8000
ENV API_URL=$API_URL NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM node:22-slim
WORKDIR /srv
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
COPY --from=build /srv/.next/standalone ./
COPY --from=build /srv/.next/static ./.next/static
USER node
EXPOSE 3000
CMD ["node", "server.js"]
