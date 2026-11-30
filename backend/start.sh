#!/bin/sh
set -e
python manage.py migrate --noinput
python manage.py seed_demo
exec uvicorn config.asgi:application --host 0.0.0.0 --port "${PORT:-8000}"
