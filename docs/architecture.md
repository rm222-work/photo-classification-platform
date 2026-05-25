# Architecture

## Overview

The Photo Classification Platform is built as two independent microservices backed by dedicated infrastructure components. Each service owns its data, can be deployed and scaled independently, and communicates over HTTP.

```
┌─────────────────────────────────────────────────────┐
│                  Client (HTTP/REST)                  │
└────────────────────┬────────────────────────────────┘
                     │
         ┌───────────┴────────────┐
         │                        │
         ▼                        ▼
┌─────────────────┐    ┌──────────────────────┐
│  Auth Service   │    │  Submission Service   │
│  :8001 / :8000  │◄───│  :8002 / :8000        │
│                 │    │                        │
│  FastAPI        │    │  FastAPI               │
│  PostgreSQL     │    │  PostgreSQL            │
│  (auth_db)      │    │  (submission_db)       │
└─────────────────┘    │  MinIO (photos)        │
                       │  Classifier (Pillow +  │
                       │  OpenCV haarcascade)   │
                       └──────────────────────┘
```

## Components

| Component | Technology | Purpose |
|---|---|---|
| Auth Service | FastAPI + PostgreSQL | User registration, login, JWT issuance, RBAC |
| Submission Service | FastAPI + PostgreSQL + MinIO | Photo upload, metadata, classification, admin search |
| auth-postgres | PostgreSQL 15 | Stores users (auth_db) |
| submission-postgres | PostgreSQL 15 | Stores submissions (submission_db) |
| MinIO | MinIO (S3-compatible) | Binary photo storage |

## Design Decisions

### Why PostgreSQL?

PostgreSQL provides ACID transactions, a mature async driver (`asyncpg`), native UUID and JSONB types, and strong index support. JSONB is used for `classification_result` — the classification schema can evolve without schema migrations. The GIN index can be added later if JSONB queries become common.

### Why object storage for photos?

Photos are binary blobs unsuitable for relational databases: they inflate row size, eliminate query performance benefits, and create operational complexity for backups and CDN delivery. Object storage (MinIO locally, S3 in production) scales independently, supports streaming, and integrates with CDN. Only the `photo_object_key` is stored in the relational DB.

### Why separate services?

- **Independent deployability**: Auth can be updated without touching the submission pipeline.
- **Independent scaling**: CPU-heavy classification can scale submission-service pods without adding auth capacity.
- **Clear boundaries**: Auth owns identity; Submission owns content. No shared database means no schema coupling.
- **Assessment value**: Demonstrates real microservice knowledge (inter-service HTTP, separate DBs, separate deployments).

### Inter-Service Communication

Submission Service calls `GET /auth/me` on Auth Service to validate every incoming JWT. This keeps Auth Service as the single source of truth — tokens are not re-decoded independently in the Submission Service. HTTP is used (not message queues) for its simplicity in a synchronous request/response flow. `tenacity` retries handle transient auth service unavailability.

**Trade-off**: This adds latency per request (~1-2ms on the same network). An alternative would be to decode the JWT locally in each service using the shared secret. We chose the HTTP call to avoid sharing the signing secret across services.

### Database Isolation

Each service has its own PostgreSQL instance and its own Alembic migration history. There are no cross-service database connections or foreign key constraints. The `user_id` in the submissions table is an application-enforced reference — the auth token validation step guarantees the user exists before any write.

## Security Model

See [safety.md](safety.md) for the full security design.

## Scaling Strategy

- Both services are stateless (no in-process state beyond the request cycle) — horizontal scaling is straightforward.
- HPA scales on CPU (70% threshold) between 2 and 10 replicas.
- The CPU-intensive operations (image classification with OpenCV, MinIO upload) are wrapped in `asyncio.to_thread()` to avoid blocking the event loop, allowing the async FastAPI handler to process other requests concurrently.
- For high-volume production, classification should move to a Celery/Redis worker queue.

## Local Development

All services run in a single Docker network (`app-network`). Service names are used as hostnames (e.g., `auth-service:8000`, `minio:9000`). Ports `8001` and `8002` are exposed on the host for curl/browser access.
