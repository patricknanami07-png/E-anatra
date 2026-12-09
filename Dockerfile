# Image unique : site React compilé + API Django, servis par Gunicorn/WhiteNoise.
# Utilisée par Render (render.yaml) ; docker-compose garde son propre Dockerfile avec Nginx.
FROM node:22-alpine AS frontend
WORKDIR /web
COPY frontend/package.json ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 SERVE_FRONTEND=1 SERVE_MEDIA=1
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /app/staticfiles /app/media /app/private_media /app/frontend_dist /data \
    && chown -R app:app /app /data
COPY --chown=app:app backend/ .
COPY --from=frontend --chown=app:app /web/dist /app/frontend_dist
RUN chmod +x entrypoint.sh
USER app
EXPOSE 10000
ENTRYPOINT ["./entrypoint.sh"]
