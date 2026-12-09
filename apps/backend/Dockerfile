FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml ./
COPY src ./src
RUN python -m pip install --no-cache-dir .

USER 10001:10001

CMD ["uvicorn", "log_anomaly_service.main:app", "--host", "0.0.0.0", "--port", "8000"]
