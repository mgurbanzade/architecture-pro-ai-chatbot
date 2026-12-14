FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app/ app/
COPY scripts/ scripts/

# Файлы могли прийти с правами 600: даём всем право чтения,
# затем работаем не от root
RUN chmod -R a+rX /app && useradd --create-home --uid 1000 bot
USER bot

CMD ["python", "-m", "app.telegram_bot"]
