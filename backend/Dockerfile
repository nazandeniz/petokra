FROM python:3.13-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends gettext \
    && rm -rf /var/lib/apt/lists/*
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements/base.txt .

RUN pip install --no-cache-dir -r base.txt

COPY . .

# Keep the entrypoint outside /app: docker-compose bind-mounts ./backend over
# /app, which otherwise hides /app/entrypoint.sh at container startup.
# Normalize Windows CRLF line endings before installing the Linux entrypoint.
RUN sed -i 's/\r$//' /app/entrypoint.sh \
    && install -m 0755 /app/entrypoint.sh /usr/local/bin/petokra-entrypoint

# Invoke through /bin/sh explicitly; the script stays outside the /app bind mount.
ENTRYPOINT ["/bin/sh", "/usr/local/bin/petokra-entrypoint"]