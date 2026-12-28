#!/bin/sh
set -eu
psql -v ON_ERROR_STOP=1 --username postgres --dbname postgres <<'SQL'
\getenv pwd APP_PASSWORD
CREATE ROLE zabbix LOGIN PASSWORD :'pwd';
CREATE DATABASE zabbix OWNER zabbix;
SQL
