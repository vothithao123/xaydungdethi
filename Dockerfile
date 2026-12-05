FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 APP_HOST=0.0.0.0 APP_DATA=/app/data
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils tesseract-ocr tesseract-ocr-vie \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --create-home appuser
WORKDIR /app
COPY app.py core.py suggest.py ./
COPY static ./static
RUN mkdir -p /app/data && chown appuser:appuser /app/data
USER appuser
EXPOSE 8080
CMD ["python", "app.py"]
