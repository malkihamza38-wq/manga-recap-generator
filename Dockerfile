# === Stage 1: Build Next.js static frontend ===
FROM node:20-alpine AS frontend-build

WORKDIR /app/web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build
# Static export goes to web/out/

# === Stage 2: Python backend + static frontend ===
FROM python:3.11-slim

# Install system dependencies (FFmpeg, poppler for pdf2image)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    poppler-utils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend code
COPY colab_server.py ./server.py

# Copy Next.js static export
COPY --from=frontend-build /app/web/out ./static/

# Create required directories
RUN mkdir -p /tmp/manga_jobs

EXPOSE 10000

CMD ["python", "-m", "uvicorn", "server:app", "--host", "0.0.0.0", "--port", "10000"]
