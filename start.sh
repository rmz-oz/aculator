#!/bin/sh
# Container start: Render's free plan has no pre-deploy step, so migrations run here.
set -e
python manage.py migrate --noinput
# Demo deployment and docker compose: fake data on an empty database, and the
# three demo accounts (#46). A restored backup keeps its own data.
if [ "$DEMO" = "1" ]; then
  # The site opens with the data it has, even if the demo data cannot be added.
  python manage.py demo_data --if-empty || echo "demo data not loaded"
fi
# Claude can take a minute to read a syllabus: threads keep the other pages answering meanwhile.
exec gunicorn config.wsgi --bind "0.0.0.0:${PORT:-8000}" --workers 2 --threads 4 --timeout 120
