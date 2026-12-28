#!/bin/sh
# Restaura um backup em um banco VAZIO. Uso: restore.sh arquivo.dump.enc
set -eu
: "${BACKUP_PASSPHRASE:?defina BACKUP_PASSPHRASE}"
: "${RESTORE_DATABASE_URL:?defina RESTORE_DATABASE_URL (papel dono, banco vazio)}"
umask 077
tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT
openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -pass env:BACKUP_PASSPHRASE -in "$1" -out "$tmp"
pg_restore --exit-on-error --no-owner --dbname="$RESTORE_DATABASE_URL" "$tmp"
echo "restauração concluída"
