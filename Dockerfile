FROM python:3.12-slim

WORKDIR /app/northwind_analytics

RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir \
    dbt-core==1.11.17 \
    dbt-postgres==1.11.0 \
    dbt-bigquery==1.11.0 \
    'google-cloud-bigquery>=3.0.0,<4.0.0'

ENTRYPOINT ["dbt"]
