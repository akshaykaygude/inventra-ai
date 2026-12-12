FROM node:24-bookworm-slim AS build
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build
FROM alpine:3.24
RUN apk --no-cache upgrade && apk add --no-cache "nginx>=1.30.9-r0"
USER nginx
COPY deployment/nginx/nginx.conf /etc/nginx/nginx.conf
COPY --from=build /ui/dist /usr/share/nginx/html
HEALTHCHECK --interval=15s CMD wget -qO /dev/null http://127.0.0.1:8080/ || exit 1
STOPSIGNAL SIGQUIT
CMD ["nginx","-e","stderr","-g","daemon off;"]
