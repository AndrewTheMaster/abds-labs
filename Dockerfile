FROM python:3.12-slim

WORKDIR /app

COPY scripts/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY app/ /app/app/
COPY scripts/generate.py scripts/kafka_admin.py scripts/streamer.py /app/scripts/

ENV PYTHONUNBUFFERED=1

CMD ["python", "-u", "-m", "app.main"]
