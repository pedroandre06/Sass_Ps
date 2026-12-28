#!/bin/sh
# Backup cifrado do banco. Uso: backup.sh (uma vez) | backup.sh loop (diário)
set -eu
: "${BACKUP_PASSPHRASE:?defina BACKUP_PASSPHRASE}"
DIR="${BACKUP_DIR:-/backups}"
KEEP="${BACKUP_KEEP_DAYS:-30}"

run() {
  file="$DIR/alento-$(date -u +%Y%m%dT%H%M%SZ).dump.enc"
  tmp="$file.part"
  # pg_dump grava em arquivo antes de cifrar, para que uma falha não gere um backup pela metade.
  pg_dump --format=custom --file="$tmp.plain" "$BACKUP_DATABASE_URL"
  openssl enc -aes-256-cbc -pbkdf2 -iter 600000 -salt -pass env:BACKUP_PASSPHRASE -in "$tmp.plain" -out "$tmp"
  rm -f "$tmp.plain"
  mv "$tmp" "$file"
  find "$DIR" -name 'alento-*.dump.enc' -mtime "+$KEEP" -delete
  echo "backup concluído: $file"
}

umask 077
if [ "${1:-}" = "loop" ]; then
  while true; do
    run || echo "ERRO: o backup falhou" >&2
    sleep 86400
  done
fi
run
