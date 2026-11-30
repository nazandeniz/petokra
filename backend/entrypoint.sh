#!/bin/sh

echo "🚀 Starting PetOkra Backend..."
echo "🌍 Compiling Django translations..."
python src/manage.py compilemessages --verbosity 0

exec "$@"