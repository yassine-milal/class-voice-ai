#!/bin/sh
# Saves everything the students made: n8n's database, the dashboard's database and the settings needed to read them.
# Run it every night from cron. Keeps the last 14 nights. The class stays on while it runs.
set -eu
umask 077
HERE=$(cd "$(dirname "$0")" && pwd)
TO=${BACKUPS:-$HOME/class-voice-backups}
NAME=night-$(date +%Y-%m-%d)
NEW=$TO/.unfinished
trap 'echo "$(date "+%F %T") FAILED"' EXIT
mkdir -p "$TO"
rm -rf "$NEW"
mkdir "$NEW"
docker run --rm -i --network none --user "$(id -u):$(id -g)" --entrypoint python \
  -v class-voice-platform_n8n_data:/n8n -v class-voice-platform_dashboard_data:/dashboard -v "$NEW":/to class-voice-dashboard:1.0.0 - <<'PY'
import shutil, sqlite3
for name, path in (("n8n", "/n8n/database.sqlite"), ("dashboard", "/dashboard/class.db")):
    source, copy = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30), sqlite3.connect(f"/to/{name}.sqlite")
    source.backup(copy)   # a complete copy, also while somebody is working
    assert copy.execute("pragma integrity_check").fetchone()[0] == "ok", name
    table = "workflow_entity" if name == "n8n" else "students"
    print(name, copy.execute(f"select count(*) from {table}").fetchone()[0], table, end="; ")
    copy.close()
shutil.copy("/n8n/config", "/to/n8n-config")
PY
cp "$HERE/.env" "$NEW/env"
cp "$HERE/docker-compose.yml" "$HERE/Caddyfile" "$NEW/"
chmod 600 "$NEW"/*
rm -rf "${TO:?}/$NAME"
mv "$NEW" "$TO/$NAME"
ls -d "$TO"/night-????-??-?? | sort | head -n -14 | while read -r old; do rm -rf "$old"; done
trap - EXIT
echo "$(date "+%F %T") saved $NAME"
