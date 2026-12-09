# Imagen del backend: API de FastAPI con el dataset y las clasificaciones ya generadas.
# El LLM solo se llama en vivo desde POST /api/classify; el resto se sirve del JSON.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY data ./data
COPY scripts ./scripts

# Sin privilegios de root.
RUN useradd --create-home --uid 10001 api
USER api

# Render, Railway y similares inyectan PORT; en local se usa 8000.
ENV PORT=8000
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
