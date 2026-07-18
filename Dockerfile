FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend backend
COPY frontend frontend

WORKDIR /srv/backend
RUN mkdir -p data uploads
RUN chmod +x docker-entrypoint.sh

ENV PORT=8000
EXPOSE 8000
CMD ["./docker-entrypoint.sh"]
