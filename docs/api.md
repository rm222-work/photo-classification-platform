# API Reference

Interactive documentation is available at runtime:
- Auth Service: `http://localhost:8001/auth/docs`
- Submission Service: `http://localhost:8002/submissions/docs`

---

## Auth Service (`http://localhost:8001`)

### POST /auth/register

Create a new user account and receive a JWT.

**Request body (JSON):**
```json
{
  "email": "user@example.com",
  "password": "SecurePass123!"
}
```

**Password rules:** minimum 8 characters.

**Response 201:**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer"
}
```

**Errors:**
- `409 Conflict` — email already registered
- `422 Unprocessable Entity` — invalid email format or weak password
- `429 Too Many Requests` — rate limit exceeded (5/minute per IP)

---

### POST /auth/login

Authenticate and receive a JWT.

**Request body (JSON):**
```json
{
  "email": "user@example.com",
  "password": "SecurePass123!"
}
```

**Response 200:**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer"
}
```

**Errors:**
- `401 Unauthorized` — invalid email or password
- `429 Too Many Requests` — rate limit exceeded

---

### GET /auth/me

Return the currently authenticated user's profile.

**Headers:** `Authorization: Bearer <token>`

**Response 200:**
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "email": "user@example.com",
  "role": "user",
  "created_at": "2024-06-01T10:00:00Z"
}
```

**Errors:**
- `401 Unauthorized` — missing, invalid, or expired token

---

### GET /auth/health

Health check endpoint. Used by Kubernetes readiness/liveness probes.

**Response 200:**
```json
{"status": "ok", "service": "auth-service", "version": "1.0.0"}
```

---

## Submission Service (`http://localhost:8002`)

All endpoints (except health) require `Authorization: Bearer <token>`.

---

### POST /submissions

Upload a photo and metadata. Returns classification results.

**Content-Type:** `multipart/form-data`

**Form fields:**

| Field | Type | Required | Constraints |
|---|---|---|---|
| `photo` | file | Yes | JPEG/PNG/WebP, max 10MB |
| `name` | string | Yes | 1–255 chars |
| `age` | integer | Yes | 0–150 |
| `place_of_living` | string | Yes | 1–255 chars |
| `gender` | string | Yes | 1–50 chars |
| `country_of_origin` | string | Yes | 1–100 chars |
| `description` | string | No | max 5000 chars |

**Response 201:**
```json
{
  "id": "7f3d8c00-1234-5678-abcd-000000000001",
  "user_id": "550e8400-e29b-41d4-a716-446655440000",
  "name": "Jane Doe",
  "age": 28,
  "place_of_living": "Berlin",
  "gender": "female",
  "country_of_origin": "Germany",
  "description": "Looking for remote work",
  "photo_object_key": "photos/a1b2c3d4-e5f6-7890-abcd-ef1234567890.jpg",
  "classification_result": {
    "photo_valid": true,
    "contains_person": true,
    "image_quality": "high",
    "dominant_colors": ["#3A5F8A", "#D4B896", "#2C2C2C"],
    "category": "portrait"
  },
  "created_at": "2024-06-01T10:05:00Z",
  "updated_at": "2024-06-01T10:05:00Z"
}
```

**Errors:**
- `401 Unauthorized` — invalid token
- `413 Payload Too Large` — file exceeds 10MB
- `415 Unsupported Media Type` — invalid file type
- `422 Unprocessable Entity` — missing or invalid form fields

---

### GET /submissions/me

Return all submissions by the currently authenticated user.

**Response 200:** Array of `SubmissionResponse` objects (see above), ordered by `created_at` descending.

---

### GET /admin/submissions

List all submissions with optional filters. **Admin role required.**

**Query parameters:**

| Parameter | Type | Description |
|---|---|---|
| `age_min` | integer | Minimum age (inclusive) |
| `age_max` | integer | Maximum age (inclusive) |
| `gender` | string | Exact match on gender field |
| `place_of_living` | string | Case-insensitive substring match |
| `country_of_origin` | string | Exact match |
| `created_from` | datetime | ISO 8601, inclusive lower bound |
| `created_to` | datetime | ISO 8601, inclusive upper bound |
| `page` | integer | Page number, default 1 |
| `page_size` | integer | Results per page, default 20, max 100 |

**Example:**
```
GET /admin/submissions?age_min=25&age_max=35&gender=female&page=1&page_size=10
```

**Response 200:** Array of `SubmissionResponse` objects.

**Errors:**
- `401 Unauthorized` — invalid token
- `403 Forbidden` — user role (admin required)

---

### GET /admin/submissions/{id}

Retrieve a single submission by UUID. **Admin role required.**

**Response 200:** Single `SubmissionResponse` object.

**Errors:**
- `401 Unauthorized`
- `403 Forbidden`
- `404 Not Found`

---

### GET /submissions/health

Health check endpoint.

**Response 200:**
```json
{"status": "ok", "service": "submission-service", "version": "1.0.0"}
```

---

## Common Response Headers

All responses include:
```
X-Request-ID: <uuid4>
```

Use this for log correlation across services.
