#!/bin/sh

if [ "${DEBUG:-0}" = "1" ]; then
	set -x
fi
set -eu

FLASK_DEBUG="$DEBUG"
FLASK_RUN_HOST="$HOST"
FLASK_RUN_PORT="$PORT"

export FLASK_DEBUG FLASK_RUN_HOST FLASK_RUN_PORT

prepare_db() {
	flask db_create || true
	# create_all() builds the current schema. Only a genuinely empty database
	# can be initialized and stamped; existing databases must run migrations.
	if [ "$(python -c 'from sqlalchemy import inspect; from statsservice.bootstrap import db, application
with application.app_context():
    print(len(inspect(db.engine).get_table_names()))')" = "0" ]; then
		flask db_init || return
		flask db stamp head || return
	else
		flask db upgrade || return
	fi
	if [ "$ADMIN_TOKEN" ]; then
		flask client_create --name admin --role admin --token "$ADMIN_TOKEN" || true
	fi
}

# waiting for DB to come up
for try in 1 2 3 4 5 6; do
	echo >&2 "migration - attempt $try"
	prepare_db && break || true
	sleep 5
	[ "$try" = "6" ] && exit 1
done

exec gunicorn --chdir /app --workers 2 --bind "${HOST}:${PORT}" app:application
