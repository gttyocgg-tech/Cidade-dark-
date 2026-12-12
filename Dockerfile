FROM debian:bookworm-slim AS ffmpeg
RUN apt-get update && apt-get install -y --no-install-recommends curl xz-utils ca-certificates \
 && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz -o /tmp/f.tar.xz \
 && mkdir -p /out && tar -xf /tmp/f.tar.xz -C /tmp \
 && cp /tmp/ffmpeg-*-static/ffmpeg /tmp/ffmpeg-*-static/ffprobe /out/

FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*
COPY --from=ffmpeg /out/ffmpeg /usr/local/bin/ffmpeg
COPY --from=ffmpeg /out/ffprobe /usr/local/bin/ffprobe

ENV PYTHONUNBUFFERED=1 \
    FONT_PATH=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf \
    DB_PATH=/data/farm.db \
    WORK_DIR=/data/work \
    MEDIA_DIR=/data/media \
    FFMPEG_THREADS=2 \
    MAX_JOBS=1 \
    LIMPAR_WORK=1 \
    SEM_NOTIFICAR=1

WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && pip install -q -U yt-dlp
COPY backend/ ./backend/
COPY tools/ ./tools/

EXPOSE 8000
CMD ["sh", "-c", "cd backend && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
