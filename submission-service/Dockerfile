FROM python:3.11-slim

WORKDIR /app

# Install system dependencies:
#   libmagic1   — required by python-magic for MIME type detection
#   libpq-dev   — required by psycopg2-binary
#   libgl1      — required by opencv-python-headless
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    libmagic1 \
    libgl1-mesa-glx \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
