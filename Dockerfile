FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY sql ./sql
COPY scripts ./scripts
COPY data/sample ./data/sample

RUN chmod 755 scripts/run_pipeline.sh \
    && mkdir -p data/processed/sql_results logs \
    && chmod 444 data/sample/sample_clean.csv

CMD ["bash", "scripts/run_pipeline.sh"]
