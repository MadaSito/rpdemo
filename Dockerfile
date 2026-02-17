FROM python:3.12-slim

# Security: run as non-root
RUN groupadd -r appuser && useradd -r -g appuser -d /app -s /sbin/nologin appuser

WORKDIR /app

# System deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl gcc libpq-dev && \
    rm -rf /var/lib/apt/lists/*

# Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# App code
COPY . .

# Directories
RUN mkdir -p /app/uploads /app/logs /app/backups && \
    chown -R appuser:appuser /app

USER appuser

EXPOSE 5000

# Gunicorn with proper workers
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "3", "--timeout", "120", \
     "--access-logfile", "/app/logs/access.log", "--error-logfile", "/app/logs/error.log", \
     "app:create_app()"]
