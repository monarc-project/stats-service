#! /usr/bin/env bash

#
# Install the Stats service with its dependencies and enable a new systemd service.
# Requires Ubuntu 26.04, whose default Python is 3.14.
#

set -euo pipefail
umask 0077

RED='\033[0;31m'
GREEN='\033[0;32m'
NC='\033[0m' # No Color

ME="$(id -un)"

STATS_PATH="/home/$ME/stats-service"
STATS_HOST='0.0.0.0'
STATS_PORT='5005'
STATS_DB_NAME='statsservice'
STATS_DB_USER='dbstatsuser'
STATS_DB_PASSWORD="$(openssl rand -hex 32)"
STATS_SECRET_KEY="$(openssl rand -hex 32)"


# Installation of dependencies
sudo apt-get update
sudo apt-get -y install postgresql python3.14 python3.14-venv python3-poetry git npm
sudo -u postgres psql -c "CREATE USER $STATS_DB_USER WITH PASSWORD '$STATS_DB_PASSWORD';"
sudo -u postgres psql -c "CREATE DATABASE $STATS_DB_NAME OWNER $STATS_DB_USER;"


# Retrieve source code of stats-service
git clone https://github.com/monarc-project/stats-service "$STATS_PATH"
cd "$STATS_PATH"
npm ci
poetry env use /usr/bin/python3.14
poetry install --only main --no-interaction
poetry run pybabel compile -d statsservice/translations


# Create the configuration file
bash -c "cat << EOF > $STATS_PATH/instance/production.py
HOST = '$STATS_HOST'
PORT = $STATS_PORT
DEBUG = False
TESTING = False
INSTANCE_URL = 'http://127.0.0.1:$STATS_PORT'

ADMIN_EMAIL = 'opensource@nc3.lu'
ADMIN_URL = 'https://www.nc3.lu'

REMOTE_STATS_SERVER = 'https://dashboard.monarc.lu'

DB_CONFIG_DICT = {
    'user': '$STATS_DB_USER',
    'password': '$STATS_DB_PASSWORD',
    'host': 'localhost',
    'port': 5432,
}
DATABASE_NAME = '$STATS_DB_NAME'
SQLALCHEMY_DATABASE_URI = 'postgresql://{user}:{password}@{host}:{port}/{name}'.format(
    name=DATABASE_NAME, **DB_CONFIG_DICT
)
SQLALCHEMY_TRACK_MODIFICATIONS = False

SECRET_KEY = '$STATS_SECRET_KEY'

LOG_PATH = './var/stats.log'

MOSP_URL = 'https://objects.monarc.lu'
EOF"


# Initializes the database
export STATS_CONFIG=production.py
export FLASK_APP=app.py

poetry run flask db_init
poetry run flask db stamp head
poetry run flask client_create --name ADMIN --role admin


# Create a systemd service
sudo bash -c "cat << EOF > /etc/systemd/system/statsservice.service
[Unit]
Description=MONARC Stats service
After=network.target

[Service]
User=$ME
Environment=LANG=en_US.UTF-8
Environment=LC_ALL=en_US.UTF-8
Environment=FLASK_DEBUG=0
Environment=STATS_CONFIG=production.py
Environment=FLASK_APP=app.py
Environment=FLASK_RUN_HOST=$STATS_HOST
Environment=FLASK_RUN_PORT=$STATS_PORT
WorkingDirectory=$STATS_PATH
ExecStart=/usr/bin/poetry run gunicorn --bind $STATS_HOST:$STATS_PORT app:application
Restart=always

[Install]
WantedBy=multi-user.target
EOF"

sudo systemctl daemon-reload > /dev/null
sleep 1
sudo systemctl enable statsservice.service > /dev/null
sleep 3
sudo systemctl restart statsservice > /dev/null



echo -e "Stats service is ready and available at http://127.0.0.1:$STATS_PORT"
