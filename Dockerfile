FROM python:3.13-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-ita \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY archive_explorer archive_explorer
COPY scripts scripts
COPY samples samples
# The program does not need administrator rights. The archive is kept in the volume /data.
RUN useradd --create-home archivist && mkdir /data && chown archivist /data
USER archivist
ENV ARCHIVE_DB=/data/archive.db
VOLUME /data
EXPOSE 8000
HEALTHCHECK --start-period=20s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/overview')"]
CMD ["python", "-m", "archive_explorer", "--host", "0.0.0.0"]
