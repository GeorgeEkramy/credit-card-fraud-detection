FROM node:24-alpine@sha256:deb5d6677935319519001805859a80efb24b45a7e9e291f574809f3b938eba6f AS build
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend ./
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.30-alpine@sha256:f5116ed4606f3eb015dd4a8e28cb9b351476dc0ad4bc6e9f93b19cec130cdf03
# The template is rendered to /tmp so the root filesystem can stay read-only.
ENV API_UPSTREAM="api:8000 resolve" \
    TRUSTED_PROXY_CIDR=127.0.0.1/32 \
    EDGE_RATE=30r/s \
    NGINX_ENVSUBST_OUTPUT_DIR=/tmp \
    NGINX_ENVSUBST_FILTER="^(API_UPSTREAM|TRUSTED_PROXY_CIDR|EDGE_RATE)\$"
USER root
# Apply fixes released since the base image was built. curl is unused: health checks use busybox wget.
RUN apk upgrade --no-cache \
    && apk del --no-cache curl \
    && echo 'include /tmp/default.conf;' > /etc/nginx/conf.d/default.conf
USER 101:101
COPY deploy/nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY deploy/nginx/security-headers.conf /etc/nginx/snippets/security-headers.conf
COPY --from=build /app/dist /usr/share/nginx/html
VOLUME ["/tmp"]
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=5s --retries=3 CMD ["wget", "-qO-", "http://127.0.0.1:8080/healthz"]
