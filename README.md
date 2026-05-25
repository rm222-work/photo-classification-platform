# Photo Classification Platform

Home task for WorkNomads. Two FastAPI services — one for auth, one for submissions — with photo classification, a MinIO-backed file store, Postgres for each service, Kubernetes manifests, and a CI/CD pipeline. There's also a small browser UI that ties it all together.

## What it does

Users register, log in, then upload a photo alongside some personal metadata (name, age, country, etc.). The submission service stores the photo in MinIO, runs a quick classification pass over it (scene category, quality estimate, dominant colors, face presence), and saves the result as JSONB next to the metadata row.

Admins get a separate set of endpoints to browse all submissions with filters: age range, gender, country, date range, and pagination.

## Running locally

You need Docker and Docker Compose. That's it.

```bash
cd infra
docker-compose up --build
```

Give it ~30 seconds for the databases to initialise and migrations to run, then open:

- **UI** → <http://localhost:8080>
- Auth service docs → <http://localhost:8001/auth/docs>
- Submission service docs → <http://localhost:8002/submissions/docs>
- MinIO console → <http://localhost:9001> (`minioadmin` / `minioadmin`)

The first user to register gets the `user` role. To promote them to admin, run:

```bash
docker exec -it infra-auth-postgres-1 psql -U postgres -d auth_db \
  -c "UPDATE users SET role='admin' WHERE email='you@example.com';"
```

Then log out and back in for the new role to take effect in the JWT.

## API at a glance

Auth service (`localhost:8001`):

```
POST /auth/register   { email, password }  → { access_token }
POST /auth/login      { email, password }  → { access_token }
GET  /auth/me         Bearer <token>       → user object
```

Submission service (`localhost:8002`):

```
POST /submissions              Bearer <token>        multipart: photo + fields
GET  /submissions/me           Bearer <token>        your submissions
GET  /admin/submissions        Bearer <admin-token>  all + filters + pagination
GET  /admin/submissions/{id}   Bearer <admin-token>  single submission detail
```

Admin query params: `age_min`, `age_max`, `gender`, `place_of_living`, `country_of_origin`, `created_from`, `created_to`, `page`, `page_size`.

Paginated admin response looks like:

```json
{
  "items": [...],
  "total": 47,
  "page": 1,
  "page_size": 15,
  "pages": 4
}
```

## Architecture decisions worth noting

**Two separate Postgres instances.** Auth owns `auth_db`, submissions own `submission_db`. No shared schema, no cross-service FK constraints. The `user_id` in the submissions table is enforced at the application level — the submission service validates the JWT against the auth service before any write, so a valid token is proof the user exists.

**Auth service as the source of truth for tokens.** The submission service doesn't re-decode JWTs independently. On every request it calls `GET /auth/me` on the auth service and passes the bearer token through. This avoids having to share the JWT signing secret across services. There's a `tenacity` retry (3 attempts, exponential backoff) and a `pybreaker` circuit breaker (opens after 5 failures, resets after 60 s) so a hiccup in the auth service doesn't take down submissions with it.

**Photos go into MinIO, not the database.** Only the object key is stored in Postgres. The bucket is set to public-read so the frontend can load photos directly through the nginx proxy at `/storage/`. In production, swap MinIO for S3 and tighten the bucket policy or use presigned URLs.

**Classification runs in-process.** Pillow handles the image introspection, OpenCV haarcascade handles face detection (binary yes/no — no encoding, no identification, no demographic inference). It's wrapped in `asyncio.to_thread()` so it doesn't block the event loop. For a high-volume system you'd push this to a Celery worker, but for a self-contained demo it's fine.

## Running the tests

The auth service only needs Postgres:

```bash
docker run -d --name auth-test-pg \
  -e POSTGRES_DB=auth_test -e POSTGRES_PASSWORD=testpassword \
  -p 5432:5432 postgres:15-alpine

cd auth-service && pip install -r requirements.txt
DATABASE_URL=postgresql+asyncpg://postgres:testpassword@localhost:5432/auth_test \
  JWT_SECRET=test-secret-key-that-is-long-enough-32chars \
  pytest tests/ -v --cov=app

docker rm -f auth-test-pg
```

The submission service also needs `libmagic` (for file type sniffing):

```bash
# Ubuntu / Debian
sudo apt-get install libmagic1
# macOS
brew install libmagic

docker run -d --name sub-test-pg \
  -e POSTGRES_DB=submission_test -e POSTGRES_PASSWORD=testpassword \
  -p 5433:5432 postgres:15-alpine

cd submission-service && pip install -r requirements.txt
DATABASE_URL=postgresql+asyncpg://postgres:testpassword@localhost:5433/submission_test \
  MINIO_ACCESS_KEY=x MINIO_SECRET_KEY=x AUTH_SERVICE_URL=http://localhost:8001 \
  pytest tests/ -v --cov=app

docker rm -f sub-test-pg
```

Linting:

```bash
ruff check auth-service/ submission-service/
```

## Kubernetes

Manifests are in `infra/k8s/`. The setup is:

- Two `Deployment` objects (2 replicas each) with CPU/memory limits and liveness/readiness probes
- `HorizontalPodAutoscaler` on CPU (70% triggers scale-up, 2–10 replicas)
- `StatefulSet` for Postgres with a PVC — fine for demo, use RDS/Cloud SQL in production
- MinIO `Deployment` — fine for demo, use S3 in production
- nginx `Ingress` with prefix routing: `/auth/` → auth service, `/submissions/` → submission service, `/admin/` → submission service

The CI/CD pipeline (`.github/workflows/ci-cd.yml`) lints, tests, builds Docker images to GHCR, then runs `kubectl set image` + `kubectl apply` on merge to `main`. It needs `KUBE_CONFIG`, `JWT_SECRET`, `AUTH_DATABASE_URL`, `SUBMISSION_DATABASE_URL`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`, and `POSTGRES_PASSWORD` as GitHub Actions secrets.

## Project layout

```
auth-service/
  app/
    config.py       settings via pydantic-settings
    database.py     async SQLAlchemy engine + session factory
    models.py       User ORM model
    schemas.py      Pydantic request/response shapes
    security.py     bcrypt + JWT utilities
    routes.py       /auth/* endpoints
    limiter.py      shared slowapi rate limiter instance
    main.py         app factory, CORS, middleware
  alembic/          migrations
  tests/

submission-service/
  app/
    config.py
    database.py
    models.py       Submission ORM model (JSONB classification result)
    schemas.py
    storage.py      MinIO upload / delete / photo URL
    classifier.py   safe image classification
    auth_client.py  JWT validation via auth service (retry + circuit breaker)
    routes.py       /submissions/* and /admin/* endpoints
    main.py
  alembic/
  tests/

frontend/
  index.html        single-page app
  app.js            vanilla JS — auth, submit form, my submissions, admin panel
  style.css
  nginx.conf        reverse-proxies /auth/, /submissions/, /admin/, /storage/
  Dockerfile

infra/
  docker-compose.yml
  k8s/

docs/
  architecture.md
  api.md
  safety.md         what the classifier does and, importantly, does not do
  deployment.md
  demo-script.md

.github/workflows/ci-cd.yml
```

## Safety note on classification

The classifier returns: scene category (portrait / landscape / document / other), image quality (low / medium / high), dominant colours, and whether a face is present (boolean). That's it. No age estimation, no emotion detection, no ethnicity or gender inference from the image — none of that. The face detection uses OpenCV haarcascade, which outputs a bounding box count, not an embedding or identity. See `docs/safety.md` for the full write-up.
