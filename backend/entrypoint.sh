#!/bin/sh
set -e
python manage.py migrate --noinput
python manage.py createcachetable
python manage.py collectstatic --noinput
python manage.py ensure_superadmin
python manage.py seed_schools
python manage.py seed_badges
python manage.py seed_community
[ "${SEED_DEMO_COURSES:-0}" = "1" ] && python manage.py seed_demo_courses || true
[ "${SEED_DEMO_COURSES:-0}" = "1" ] && python manage.py seed_online_business_academy || true
[ "${SEED_DEMO_COURSES:-0}" = "1" ] && python manage.py add_lesson_illustrations || true
[ "${SEED_DEMO_COURSES:-0}" = "1" ] && python manage.py add_lesson_videos || true
# 1 processus + threads : peu de mémoire (offres 512 Mo). Augmentez GUNICORN_WORKERS sur un serveur plus gros.
exec gunicorn config.wsgi:application \
  --bind 0.0.0.0:${PORT:-8000} \
  --workers "${GUNICORN_WORKERS:-2}" \
  --threads "${GUNICORN_THREADS:-4}" \
  --timeout 120 \
  --access-logfile -
