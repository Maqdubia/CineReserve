FROM node:24-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends gcc pkg-config default-libmysqlclient-dev
WORKDIR /app
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt whitenoise
COPY backend/ ./
COPY --from=web /web/dist ./web
ENV DJANGO_SETTINGS_MODULE=config.settings_prod
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py seed_data --refresh-showtimes && gunicorn config.wsgi --bind 0.0.0.0:${PORT:-8000}"]
