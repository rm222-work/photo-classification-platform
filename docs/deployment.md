# Deployment Guide

## Prerequisites

| Tool | Version | Purpose |
|---|---|---|
| Docker | 24+ | Build and run containers |
| Docker Compose | v2.20+ | Local multi-container orchestration |
| Python | 3.11+ | Local development / test runs |
| kubectl | 1.28+ | Kubernetes deployment |
| Git | any | Version control |

---

## Local Development (Docker Compose)

### 1. Clone and configure

```bash
git clone https://github.com/YOUR_USERNAME/photo-classification-platform.git
cd photo-classification-platform

# Create environment files (optional — defaults work for local dev)
cp auth-service/.env.example auth-service/.env
cp submission-service/.env.example submission-service/.env
```

### 2. Start all services

```bash
cd infra
docker-compose up --build
```

This starts: `auth-postgres`, `submission-postgres`, `minio`, `auth-service`, `submission-service`.

Each service runs `alembic upgrade head` on startup before serving traffic.

### 3. Verify services are running

```bash
curl http://localhost:8001/auth/health
# {"status":"ok","service":"auth-service","version":"1.0.0"}

curl http://localhost:8002/submissions/health
# {"status":"ok","service":"submission-service","version":"1.0.0"}
```

MinIO console: http://localhost:9001 (credentials: `minioadmin` / `minioadmin`)

### 4. Stop services

```bash
docker-compose down          # stops containers, preserves volumes
docker-compose down -v       # stops containers and removes volumes (clean slate)
```

---

## Environment Variables Reference

### Auth Service

| Variable | Required | Default | Description |
|---|---|---|---|
| `DATABASE_URL` | Yes | — | PostgreSQL asyncpg connection string |
| `JWT_SECRET` | Yes | — | HS256 signing key, minimum 32 characters |
| `JWT_ALGORITHM` | No | `HS256` | JWT signing algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | No | `30` | Token expiry in minutes |
| `CORS_ORIGINS` | No | `http://localhost:3000` | Comma-separated allowed origins |
| `RATE_LIMIT_STORAGE_URI` | No | `memory://` | `memory://` or Redis URL |
| `SENTRY_DSN` | No | — | Sentry error tracking DSN |

### Submission Service

| Variable | Required | Default | Description |
|---|---|---|---|
| `DATABASE_URL` | Yes | — | PostgreSQL asyncpg connection string |
| `AUTH_SERVICE_URL` | No | `http://auth-service:8000` | Auth service base URL |
| `MINIO_ENDPOINT` | No | `minio:9000` | MinIO/S3 endpoint (host:port) |
| `MINIO_ACCESS_KEY` | Yes | — | MinIO/S3 access key |
| `MINIO_SECRET_KEY` | Yes | — | MinIO/S3 secret key |
| `MINIO_BUCKET` | No | `submissions` | Bucket name for photos |
| `MINIO_SECURE` | No | `false` | Use HTTPS for MinIO (`true` for production S3) |
| `MAX_UPLOAD_SIZE_MB` | No | `10` | Maximum upload file size in MB |
| `CORS_ORIGINS` | No | `http://localhost:3000` | Comma-separated allowed origins |
| `SENTRY_DSN` | No | — | Sentry error tracking DSN |

---

## Running Tests Locally

### Auth Service

```bash
# Start a test database first
docker run -d --name auth-test-pg \
  -e POSTGRES_DB=auth_test \
  -e POSTGRES_PASSWORD=testpassword \
  -p 5432:5432 postgres:15-alpine

cd auth-service
pip install -r requirements.txt
DATABASE_URL=postgresql+asyncpg://postgres:testpassword@localhost:5432/auth_test \
  JWT_SECRET=test-secret-key-that-is-long-enough-32chars \
  pytest tests/ -v

docker rm -f auth-test-pg
```

### Submission Service

```bash
docker run -d --name submission-test-pg \
  -e POSTGRES_DB=submission_test \
  -e POSTGRES_PASSWORD=testpassword \
  -p 5433:5432 postgres:15-alpine

# On macOS/Linux — install libmagic:
#   macOS: brew install libmagic
#   Ubuntu: sudo apt-get install libmagic1

cd submission-service
pip install -r requirements.txt
DATABASE_URL=postgresql+asyncpg://postgres:testpassword@localhost:5433/submission_test \
  MINIO_ACCESS_KEY=minioadmin \
  MINIO_SECRET_KEY=minioadmin \
  AUTH_SERVICE_URL=http://localhost:8001 \
  pytest tests/ -v

docker rm -f submission-test-pg
```

---

## Running Alembic Migrations Manually

```bash
# Auth service
cd auth-service
DATABASE_URL=postgresql+asyncpg://postgres:pass@localhost:5432/auth_db \
  JWT_SECRET=some-secret \
  alembic upgrade head

# Submission service
cd submission-service
DATABASE_URL=postgresql+asyncpg://postgres:pass@localhost:5432/submission_db \
  MINIO_ACCESS_KEY=x MINIO_SECRET_KEY=x \
  alembic upgrade head
```

---

## Kubernetes Deployment

### 1. Build and push images

Images are pushed automatically by the CI/CD pipeline on merge to `main`. To push manually:

```bash
docker build -t ghcr.io/YOUR_USERNAME/REPO/auth-service:latest ./auth-service
docker push ghcr.io/YOUR_USERNAME/REPO/auth-service:latest

docker build -t ghcr.io/YOUR_USERNAME/REPO/submission-service:latest ./submission-service
docker push ghcr.io/YOUR_USERNAME/REPO/submission-service:latest
```

### 2. Configure cluster secrets

```bash
kubectl create secret generic app-secrets \
  --from-literal=jwt-secret="your-production-jwt-secret-min-32-chars" \
  --from-literal=auth-db-url="postgresql+asyncpg://user:pass@your-db-host:5432/auth_db" \
  --from-literal=submission-db-url="postgresql+asyncpg://user:pass@your-db-host:5432/submission_db" \
  --from-literal=minio-access-key="your-s3-access-key" \
  --from-literal=minio-secret-key="your-s3-secret-key" \
  --from-literal=postgres-password="your-db-password"
```

### 3. Deploy infrastructure (demo/local k8s only)

```bash
kubectl apply -f infra/k8s/postgres-statefulset.yaml
kubectl apply -f infra/k8s/minio-deployment.yaml
```

> **Production**: skip above and use your cloud provider's managed database and object storage. Update the secret values to point to those services.

### 4. Deploy application services

```bash
kubectl apply -f infra/k8s/auth-deployment.yaml
kubectl apply -f infra/k8s/submission-deployment.yaml
kubectl apply -f infra/k8s/ingress.yaml
kubectl apply -f infra/k8s/hpa.yaml
```

### 5. Verify deployment

```bash
kubectl get pods
kubectl get services
kubectl get ingress

# Test health
kubectl port-forward service/auth-service 8001:8000 &
curl http://localhost:8001/auth/health
```

---

## Creating an Admin User

There is intentionally no admin self-registration endpoint (security best practice). To promote a user to admin:

```bash
# Option 1: directly via psql
psql $AUTH_DATABASE_URL -c "UPDATE users SET role='admin' WHERE email='admin@yourcompany.com';"

# Option 2: via docker-compose
docker exec -it infra-auth-postgres-1 psql -U postgres -d auth_db \
  -c "UPDATE users SET role='admin' WHERE email='admin@yourcompany.com';"
```

Register the user normally via `POST /auth/register` first, then promote.

---

## Production Checklist

- [ ] Replace self-managed PostgreSQL StatefulSets with RDS/Cloud SQL
- [ ] Replace MinIO Deployment with AWS S3 / GCS (update `MINIO_ENDPOINT` and `MINIO_SECURE=true`)
- [ ] Set `JWT_SECRET` to a cryptographically random 64-char string
- [ ] Set `CORS_ORIGINS` to your actual frontend domain
- [ ] Configure TLS on the Ingress (cert-manager recommended)
- [ ] Set `SENTRY_DSN` for error tracking
- [ ] Enable Prometheus metrics scraping (`prometheus-fastapi-instrumentator`)
- [ ] Set `RATE_LIMIT_STORAGE_URI` to a Redis URL for multi-replica consistent rate limiting
- [ ] Review and tighten `resource.limits` based on observed usage
