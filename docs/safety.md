# Safety and Security

## Classification Safety Policy

The classifier in `submission-service/app/classifier.py` is governed by an explicit safety policy: **it infers only technical image properties, never human attributes**.

### What the classifier does

| Property | Type | How it is derived |
|---|---|---|
| `photo_valid` | bool | Pillow `verify()` — checks file integrity |
| `contains_person` | bool | OpenCV haarcascade — detects face-like region presence |
| `image_quality` | enum | Pixel count (width × height) |
| `dominant_colors` | list[str] | Pillow quantize to 5-color palette, top 3 as hex |
| `category` | enum | Aspect ratio + brightness heuristic |

### What the classifier explicitly does NOT do

- **No facial recognition or identification** — `contains_person` is a binary flag only. No face encoding, no face embedding, no matching against any database.
- **No demographic inference** — no race, ethnicity, gender, or age estimation from the image.
- **No attractiveness or body scoring** — no aesthetic or physical attribute inference.
- **No biometric data extraction** — no fingerprint, iris, or facial geometry measurement.
- **No emotion or sentiment analysis** from visual data.

### Face detection technology note

The face detection uses OpenCV's `haarcascade_frontalface_default.xml`, a classical computer vision algorithm (Viola-Jones, 2001). This is:
- **Not a neural network** — it detects rectangular face-like patterns using Haar features and a cascade classifier.
- **Not biometric** — it produces bounding boxes (x, y, w, h), which are discarded. Only the count > 0 boolean is returned.
- **Open source, Apache 2.0 licensed**.

---

## Application Security Controls

### Authentication & Authorization

| Control | Implementation | Location |
|---|---|---|
| Password hashing | `passlib[bcrypt]` with work factor 12 | `auth-service/app/security.py` |
| JWT tokens | `python-jose[cryptography]` HS256, 30-min expiry | `auth-service/app/security.py` |
| Token validation | Auth Service called per request by Submission Service | `submission-service/app/auth_client.py` |
| RBAC | `require_admin` FastAPI dependency checks `role == "admin"` | `submission-service/app/routes.py` |

### File Upload Security

| Control | Implementation |
|---|---|
| File size limit | 10MB maximum, checked on raw bytes before processing |
| Extension whitelist | `.jpg`, `.jpeg`, `.png`, `.webp` only |
| MIME type validation | `python-magic` reads the first 2048 bytes (magic bytes), not just the file extension or declared Content-Type — prevents extension spoofing |
| Storage isolation | Only the `photo_object_key` is stored in the database — raw file paths and internal storage URLs are never exposed |

### Secrets Management

- All secrets (JWT signing key, DB credentials, MinIO credentials) are loaded from environment variables.
- No secrets are hardcoded in source code.
- `.env.example` contains only placeholder values and is safe to commit.
- `.env` is in `.gitignore`.
- In Kubernetes, secrets are injected via `kubectl create secret` from CI/CD secrets — never stored in YAML files committed to the repo.

### Rate Limiting

Registration and login endpoints are rate-limited to 5 requests per minute per IP using `slowapi`. This mitigates:
- Brute-force password attacks
- Account enumeration via timing
- Registration spam

### Input Validation

All request bodies are validated by Pydantic v2 with explicit field constraints:
- Email format validation via `EmailStr`
- Age bounded to 0–150
- String length limits on all text fields
- Password minimum length (8 chars) enforced at the schema layer

### CORS

`allow_origins` is set to explicit domain(s) from the `CORS_ORIGINS` environment variable. The wildcard `*` is never used in non-development configurations.

### Error Responses

Internal errors do not expose stack traces, database queries, or internal file paths to clients. FastAPI returns structured JSON errors with only the message field.

---

## Data Minimization

- Photos are stored in MinIO by a UUID-based key (`photos/{uuid}.{ext}`) with no connection to the user's identity in the path.
- The database stores the object key only — never a presigned URL (which would have a fixed expiry and expose the storage URL structure).
- No analytics or ML training pipelines are applied to user submissions.

---

## Ethical Notes

This platform is designed for a general photo submission workflow (e.g., job applications, profile photos). The classification output provides only technical metadata useful for image quality assurance. It is not suitable for, and explicitly not designed for:

- Biometric surveillance
- Demographic profiling
- Automated hiring decisions based on appearance
- Any use case regulated by GDPR biometric data provisions or similar laws
