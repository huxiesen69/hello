FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements-web.txt /app/requirements-web.txt
RUN pip install --no-cache-dir -r /app/requirements-web.txt

COPY . /app

ENV SKIN_REVIEW_WEB_DATA_DIR=/data

CMD ["sh", "-c", "python -m uvicorn mobile_web.main:app --host 0.0.0.0 --port ${PORT:-8008}"]
