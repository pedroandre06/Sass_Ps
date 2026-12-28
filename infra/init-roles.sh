#!/bin/sh
# Roda uma vez, na criação do banco. A API usa um papel sem privilégios de dono.
set -eu
psql -v ON_ERROR_STOP=1 -v owner_pw="$DB_OWNER_PASSWORD" -v app_pw="$DB_APP_PASSWORD" --username "$POSTGRES_USER" --dbname postgres <<'SQL'
create role alento_owner login password :'owner_pw';
create role alento_app login password :'app_pw';
create database alento owner alento_owner;
revoke all on database alento from public;
grant connect on database alento to alento_app;
SQL
