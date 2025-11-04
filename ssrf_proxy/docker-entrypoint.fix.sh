#!/bin/sh
set -e

# Prepare squid config from template if present
if [ -f /etc/squid/squid.conf.template ]; then
  cp /etc/squid/squid.conf.template /etc/squid/squid.conf
fi

# Ensure runtime directories exist
mkdir -p /var/spool/squid
chown -R proxy:proxy /var/spool/squid || true

# Start squid in non-daemon mode for Docker
exec squid -N -d 1