# Frontend image — Vite build → nginx static serve.
#
# Stage 1: Node 20 builds the static bundle (vite + tsc).
# Stage 2: nginx:alpine serves dist/ + reverse-proxies /api and /ws to the
#          backend container (configurable via $BACKEND_URL at runtime).
#
# Build with:  docker build -t tutor-frontend:latest frontend/

# ── Stage 1: build ───────────────────────────────────────────────────
FROM node:20-alpine AS build

WORKDIR /src

# Install only what's needed for ``vite build``. Package.json + lockfile
# would be ideal but we don't ship a lockfile yet; copy package.json first
# so npm install layers cache when source-only changes happen.
COPY package.json ./
RUN npm install --no-audit --no-fund

# Now the rest of the source.
COPY tsconfig.json vite.config.ts tailwind.config.js postcss.config.js index.html ./
COPY src ./src
COPY public ./public

RUN npm run build

# ── Stage 2: serve ───────────────────────────────────────────────────
FROM nginx:alpine AS runtime

# Replace the default config with one that:
#   - serves the SPA with history-API fallback (/index.html for unknown paths)
#   - reverse-proxies /api/ and /ws/ to the backend (configured via env at
#     container start — see entrypoint.sh below)
COPY --from=build /src/dist /usr/share/nginx/html

RUN cat > /etc/nginx/templates/default.conf.template <<'EOF'
server {
  listen 80;
  server_name _;
  root /usr/share/nginx/html;
  index index.html;

  # Long-cache the bundle, no-cache the entry point so deploys propagate.
  location ~* \.(?:js|css|woff2?|png|svg|webmanifest)$ {
    expires 1y;
    add_header Cache-Control "public, immutable";
  }
  location = /index.html {
    add_header Cache-Control "no-store";
  }
  location = /sw.js {
    add_header Cache-Control "no-store";
  }

  # API + WebSocket proxy → backend service.
  location /api/ {
    proxy_pass         ${BACKEND_URL};
    proxy_set_header   Host $host;
    proxy_set_header   X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header   X-Forwarded-Proto $scheme;
    proxy_set_header   Authorization $http_authorization;
    client_max_body_size 4m;
  }
  location /ws/ {
    proxy_pass         ${BACKEND_URL};
    proxy_http_version 1.1;
    proxy_set_header   Upgrade $http_upgrade;
    proxy_set_header   Connection "upgrade";
    proxy_set_header   Host $host;
    proxy_read_timeout 3600;
  }

  # SPA fallback — must be LAST.
  location / {
    try_files $uri $uri/ /index.html;
  }
}
EOF

ENV BACKEND_URL=http://backend:8000

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD wget -qO- http://localhost/ >/dev/null || exit 1
