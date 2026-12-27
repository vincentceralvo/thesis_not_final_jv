FROM python:3.13-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
# Graphics libraries that MediaPipe, the face landmark model, loads even without a screen
RUN apt-get update && apt-get install -y --no-install-recommends libegl1 libgles2 libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Placeholder values: collecting static files reads the settings but connects to nothing
RUN DJANGO_SECRET_KEY=build DATABASE_URL=postgresql://build/build SUPABASE_URL=http://build SUPABASE_SECRET_KEY=build python manage.py collectstatic --noinput \
 && useradd --no-create-home app
USER app
ENV PORT=8000
EXPOSE 8000
# One process with threads: rate limits and the try-on follower live in memory. For more processes, set REDIS_URL first.
CMD ["sh", "-c", "exec gunicorn config.wsgi --bind 0.0.0.0:$PORT --workers 1 --threads 8 --timeout 120 --access-logfile -"]
