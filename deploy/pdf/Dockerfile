# Extract text and render source pages without opening untrusted PDFs in the browser.
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils && rm -rf /var/lib/apt/lists/*
COPY reader.py /app/reader.py
USER 65534:65534
ENTRYPOINT ["python", "-I", "/app/reader.py"]
