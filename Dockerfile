FROM python:3.13.18-slim-trixie
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr-por \
 && ln -s "$(dirname "$(find /usr/share/tesseract-ocr -name por.traineddata | head -1)")" /opt/tessdata && rm -rf /var/lib/apt/lists/*
ENV TESSDATA_PREFIX=/opt/tessdata OMP_THREAD_LIMIT=1
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir --root-user-action=ignore -r requirements.txt
COPY app ./app
RUN useradd -u 10001 -M vinco
USER vinco
ENV PYTHONDONTWRITEBYTECODE=1 HOME=/tmp
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.principal:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--no-server-header"]
