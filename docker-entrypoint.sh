#!/bin/sh
# Container start: apply migrations, make sure the food library exists, then serve.
set -e
alembic upgrade head
kaizen init
# Inside the container we listen on all interfaces; compose publishes the port on the
# host's 127.0.0.1 only.
exec uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000 \
    --proxy-headers --forwarded-allow-ips=127.0.0.1
