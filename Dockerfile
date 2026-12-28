FROM node:24-slim AS web
WORKDIR /app
COPY package*.json .
RUN npm ci
COPY frontend frontend
RUN npm run build
FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
COPY backend/requirements-dev.txt backend/requirements-dev.txt
RUN pip install --no-cache-dir -r backend/requirements-dev.txt
COPY . .
COPY --from=web /app/frontend/dist frontend/dist
CMD ["sh","-c","alembic upgrade head && uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
