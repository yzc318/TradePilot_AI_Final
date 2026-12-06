FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 APP_ENV=cloud_demo HOST=0.0.0.0 PORT=10000 SEED_DEMO_DATA=true SERVE_FRONTEND=true AI_ENABLED=false AI_PROVIDER=zhida AI_MODEL=zhida-fast-1p5 ZHIDA_LOCAL_24H_LIMIT=1
WORKDIR /app
COPY backend/requirements-tested.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt && groupadd -r tradepilot && useradd -r -g tradepilot -d /app tradepilot
COPY backend /app/backend
COPY dist /app/dist
RUN mkdir -p /app/backend/data && chown -R tradepilot:tradepilot /app/backend/data
USER tradepilot
WORKDIR /app/backend
EXPOSE 10000
CMD ["python", "run.py"]
