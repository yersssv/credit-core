FROM python:3.12-slim

# LightGBM needs the OpenMP runtime
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
ENV PYTHONPATH=/app/src PYTHONUNBUFFERED=1 SCP_DATA_DIR=/app/data SCP_MODEL_DIR=/app/models

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
# Train the demo model at build time so the first request is fast
RUN python -m scp.scoring.training

EXPOSE 8000
CMD ["uvicorn", "scp.main:app", "--host", "0.0.0.0", "--port", "8000"]
