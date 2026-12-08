#!/usr/bin/env bash
# Script de build para el despliegue: dependencias, estáticos, migraciones y datos de ejemplo.
set -o errexit
pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput
python manage.py seed_demo --reset-if-stale
