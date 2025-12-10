FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MPLBACKEND=Agg
WORKDIR /app
# Ensure lib is importable as top-level (so 'from main import ...' works)
ENV PYTHONPATH=/app/lib:$PYTHONPATH

# If you need native builds for some wheels, uncomment:
# RUN apt-get update && apt-get install -y --no-install-recommends gcc build-essential \
#   && rm -rf /var/lib/apt/lists/*

# Requirements live under jobs/stock-analysis/
COPY ./requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy only what the program needs
COPY conf/PROD/my_secrets.cfg ./conf/PROD/my_secrets.cfg
COPY lib/main.py ./lib/main.py
COPY lib/run.py ./lib/run.py
COPY lib/logging_utils/ ./lib/logging_utils/
COPY lib/utils/price_fundamentals.py ./lib/utils/price_fundamentals.py

# Run as non-root (optional)
# RUN useradd -m appuser && chown -R appuser /app
# USER appuser

ENTRYPOINT ["python", "-m", "lib.run"]


