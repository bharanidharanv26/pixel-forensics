FROM node:24-alpine AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ .
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 STATIC_DIR=/srv/site ENABLE_DIFFUSION=1
WORKDIR /srv
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libglib2.0-0 && rm -rf /var/lib/apt/lists/* && useradd -m pixel
COPY backend/requirements.lock backend/requirements-ml.txt ./
RUN pip install --no-cache-dir -r requirements.lock
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch torchvision && pip install --no-cache-dir -r requirements-ml.txt
COPY backend/app app
COPY --from=ui /ui/dist site
USER pixel
RUN python -c "from app.forensic.diffusion_analysis import load; load()"
EXPOSE 8000
CMD ["sh","-c","exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --limit-concurrency 16 --no-access-log"]
