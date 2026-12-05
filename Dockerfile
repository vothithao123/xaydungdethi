FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 APP_HOST=0.0.0.0 APP_DATA=/app/data
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils tesseract-ocr tesseract-ocr-vie gosu \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --create-home appuser
WORKDIR /app
COPY app.py core.py suggest.py ./
COPY static ./static
COPY docker-entrypoint.sh ./
RUN chmod 0755 /app/docker-entrypoint.sh && install -d -m 0700 -o appuser -g appuser /app/data
EXPOSE 8080
ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["python", "app.py"]
