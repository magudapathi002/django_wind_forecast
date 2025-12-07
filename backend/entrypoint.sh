#!/usr/bin/env bash
set -e

DB_HOST=${DB_HOST:-timescaledb}
DB_PORT=${DB_PORT:-5432}
DB_USER=${DB_USER:-postgres}

function wait_for_postgres(){
  until pg_isready -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER"; do
    echo "Waiting for Postgres..."
    sleep 1
  done
}

if [ "$1" = "runserver" ]; then
  wait_for_postgres
  python manage.py migrate --noinput
  exec python manage.py runserver 0.0.0.0:8000
fi

if [ "$1" = "celery_worker" ]; then
  wait_for_postgres
  celery -A project worker -l INFO
fi

if [ "$1" = "celery_beat" ]; then
  wait_for_postgres
  celery -A project beat -l INFO --pidfile=/tmp/celerybeat.pid
fi

exec "$@"
