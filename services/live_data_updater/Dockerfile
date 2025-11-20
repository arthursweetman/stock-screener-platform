FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Default for Jobs; Cloud Run Job can override command if needed
ENTRYPOINT ["python", "job_runner.py"]