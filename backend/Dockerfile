FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

COPY requirements.txt /app/

RUN apt-get update && \
    apt-get install -y \
        build-essential \
        gcc \
        git \
        curl \
        libgdal-dev \
        netcat-openbsd \
        postgresql-client \
    && pip install --upgrade pip \
    && pip install -r requirements.txt \
    && apt-get remove -y build-essential gcc \
    && apt-get autoremove -y \
    && rm -rf /var/lib/apt/lists/*


COPY . /app/

RUN chmod +x ./entrypoint.sh

CMD ["./entrypoint.sh", "runserver 0.0.0.0:8000"]
