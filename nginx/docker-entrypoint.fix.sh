#!/bin/sh
set -e

# Ensure proxy.conf exists; copy from template or create a sane default
if [ ! -f /etc/nginx/proxy.conf ]; then
  if [ -f /etc/nginx/proxy.conf.template ]; then
    cp /etc/nginx/proxy.conf.template /etc/nginx/proxy.conf
  else
    cat > /etc/nginx/proxy.conf <<'CONF'
proxy_set_header Host $host;
proxy_set_header X-Real-IP $remote_addr;
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
proxy_set_header X-Forwarded-Proto $scheme;
proxy_http_version 1.1;
proxy_set_header Upgrade $http_upgrade;
proxy_set_header Connection "upgrade";
proxy_buffering off;
CONF
  fi
fi

# Generate default server config
cat > /etc/nginx/conf.d/default.conf <<EOF
server {
    listen ${NGINX_PORT};
    server_name ${NGINX_SERVER_NAME};

    location /console/api {
      proxy_pass http://api:5001;
      include /etc/nginx/proxy.conf;
    }

    location /api {
      proxy_pass http://api:5001;
      include /etc/nginx/proxy.conf;
    }

    location /v1 {
      proxy_pass http://api:5001;
      include /etc/nginx/proxy.conf;
    }

    location /files {
      proxy_pass http://api:5001;
      include /etc/nginx/proxy.conf;
    }

    location / {
      proxy_pass http://web:3000;
      include /etc/nginx/proxy.conf;
    }
}
EOF

# Optional Certbot challenge support
if [ "${NGINX_ENABLE_CERTBOT_CHALLENGE}" = "true" ]; then
  sed -i "/server_name/a \\n    location \/.well-known\/acme-challenge\/ {\n      root \/var\/www\/html;\n    }\n" /etc/nginx/conf.d/default.conf || true
fi

# Run nginx in foreground
exec nginx -g 'daemon off;'