FROM python:3.11-slim

WORKDIR /workspace
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY apps/api/requirements.txt ./apps/api/requirements.txt
RUN pip install --no-cache-dir -r ./apps/api/requirements.txt

COPY apps/api/app ./apps/api/app
COPY apps/worker/worker.py ./apps/worker/worker.py

RUN useradd -m -u 10001 fsworker && chown -R fsworker:fsworker /workspace
USER fsworker

CMD ["python", "apps/worker/worker.py"]
