#!/usr/bin/env bash
# Tell DuckDNS this server's current public IP. Reads DUCKDNS_DOMAIN and DUCKDNS_TOKEN from ~/.duckdns
# (a private file that is never committed).
set -euo pipefail
# shellcheck disable=SC1091
. "$HOME/.duckdns"
# The URL goes in through stdin, so the token never shows up in the process list.
printf 'url = "https://www.duckdns.org/update?domains=%s&token=%s&ip="\n' "$DUCKDNS_DOMAIN" "$DUCKDNS_TOKEN" | curl -fsS -K -
echo
