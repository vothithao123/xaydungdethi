#!/bin/sh
set -eu
umask 077

app_data=${APP_DATA:-/app/data}

if [ "$(id -u)" -eq 0 ]; then
    # A newly attached host volume can arrive owned by root.
    # Change only its top-level directory; the Python process is non-root.
    mkdir -p "$app_data"
    chown appuser:appuser "$app_data"
    chmod 0700 "$app_data"
    exec gosu appuser "$@"
fi

exec "$@"
