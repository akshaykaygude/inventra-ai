FROM node:24-bookworm-slim AS build
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build
FROM nginxinc/nginx-unprivileged:stable-alpine
USER root
RUN apk --no-cache upgrade
USER 101
COPY deployment/nginx/nginx.conf /etc/nginx/nginx.conf
COPY --from=build /ui/dist /usr/share/nginx/html
HEALTHCHECK --interval=15s CMD wget -qO /dev/null http://127.0.0.1:8080/ || exit 1
