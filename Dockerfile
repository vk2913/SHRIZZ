FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg curl unzip ca-certificates && \
    curl -fsSL https://deno.land/install.sh | DENO_INSTALL=/usr/local sh && \
    rm -rf /var/lib/apt/lists/*

RUN useradd -m -u 1000 shrizz
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir ytmusicapi "yt-dlp[default]" spotdl

COPY . .
RUN chown -R shrizz:shrizz /app
USER shrizz

ENV SONGAPP_PUBLIC=1
ENV PORT=8765
EXPOSE 8765

CMD ["python3", "app.py"]
