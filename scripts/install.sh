#!/bin/sh
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PROJECT_DIR=$(dirname -- "$SCRIPT_DIR")
CONFIG_PATH=${SD_BACKUP_CONFIG:-"$PROJECT_DIR/config/config.toml"}
UNIT_TEMPLATE="$PROJECT_DIR/systemd/sd-backup.service.in"
UNIT_TARGET=/etc/systemd/system/sd-backup.service
JOURNAL_CONFIG_SOURCE="$PROJECT_DIR/systemd/journald-sd-backup.conf"
JOURNAL_CONFIG_TARGET=/etc/systemd/journald.conf.d/sd-backup.conf
UNIT_TEMP=$(mktemp)
trap 'rm -f "$UNIT_TEMP"' EXIT HUP INT TERM

test -x "$PROJECT_DIR/.venv/bin/sd-backup"
test -f "$UNIT_TEMPLATE"
test -f "$CONFIG_PATH"
test -f "$JOURNAL_CONFIG_SOURCE"

case "$PROJECT_DIR$CONFIG_PATH" in
    *'|'*|*'&'*)
        echo "Unsupported character in project or config path" >&2
        exit 1
        ;;
esac

sed \
    -e "s|@PROJECT_DIR@|$PROJECT_DIR|g" \
    -e "s|@CONFIG_PATH@|$CONFIG_PATH|g" \
    "$UNIT_TEMPLATE" > "$UNIT_TEMP"

install -d -m 0755 /run/sdbackup
install -d -m 0750 /var/lib/sdbackup/sessions
install -m 0644 "$UNIT_TEMP" "$UNIT_TARGET"
install -d -m 0755 /etc/systemd/journald.conf.d
install -d -m 2755 /var/log/journal
install -m 0644 "$JOURNAL_CONFIG_SOURCE" "$JOURNAL_CONFIG_TARGET"
systemctl daemon-reload
systemctl restart systemd-journald.service
systemctl enable sd-backup.service

echo "Installed sd-backup.service"
echo "Start with: systemctl start sd-backup.service"
