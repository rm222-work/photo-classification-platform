# Demo Script

This script demonstrates the full platform workflow using `curl`. Run all commands after `docker-compose up --build` is complete.

## Prerequisites

```bash
cd infra
docker-compose up --build -d

# Wait for services to be healthy (~30 seconds)
curl -s http://localhost:8001/auth/health | python3 -m json.tool
curl -s http://localhost:8002/submissions/health | python3 -m json.tool
```

---

## Step 1: Register a Regular User

```bash
curl -s -X POST http://localhost:8001/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email": "alice@example.com", "password": "AlicePass123!"}' \
  | python3 -m json.tool
```

**Expected response:**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer"
}
```

Save the token:
```bash
USER_TOKEN="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
```

---

## Step 2: Login (get a fresh token)

```bash
curl -s -X POST http://localhost:8001/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "alice@example.com", "password": "AlicePass123!"}' \
  | python3 -m json.tool
```

---

## Step 3: Check Current User Profile

```bash
curl -s http://localhost:8001/auth/me \
  -H "Authorization: Bearer $USER_TOKEN" \
  | python3 -m json.tool
```

**Expected response:**
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "email": "alice@example.com",
  "role": "user",
  "created_at": "2024-06-01T10:00:00Z"
}
```

---

## Step 4: Submit a Photo

Prepare a sample image (or use any JPEG/PNG under 10MB):
```bash
# Download a sample portrait image
curl -o sample.jpg "https://upload.wikimedia.org/wikipedia/commons/thumb/a/a7/Camponotus_flavomarginatus_ant.jpg/320px-Camponotus_flavomarginatus_ant.jpg"
```

Or create a minimal test image:
```bash
python3 -c "
from PIL import Image
import io
img = Image.new('RGB', (800, 600), color=(100, 150, 200))
img.save('sample.jpg', 'JPEG')
print('Created sample.jpg')
"
```

Submit:
```bash
curl -s -X POST http://localhost:8002/submissions \
  -H "Authorization: Bearer $USER_TOKEN" \
  -F "photo=@sample.jpg;type=image/jpeg" \
  -F "name=Alice Smith" \
  -F "age=28" \
  -F "place_of_living=Amsterdam" \
  -F "gender=female" \
  -F "country_of_origin=Netherlands" \
  -F "description=Experienced software engineer looking for remote positions" \
  | python3 -m json.tool
```

**Expected response:**
```json
{
  "id": "7f3d8c00-1234-5678-abcd-000000000001",
  "user_id": "550e8400-e29b-41d4-a716-446655440000",
  "name": "Alice Smith",
  "age": 28,
  "place_of_living": "Amsterdam",
  "gender": "female",
  "country_of_origin": "Netherlands",
  "description": "Experienced software engineer looking for remote positions",
  "photo_object_key": "photos/a1b2c3d4-e5f6-7890-abcd-ef1234567890.jpg",
  "classification_result": {
    "photo_valid": true,
    "contains_person": false,
    "image_quality": "medium",
    "dominant_colors": ["#6496C8", "#5A8ABF", "#4A7AAF"],
    "category": "landscape"
  },
  "created_at": "2024-06-01T10:05:00Z",
  "updated_at": "2024-06-01T10:05:00Z"
}
```

Save the submission ID:
```bash
SUBMISSION_ID="7f3d8c00-1234-5678-abcd-000000000001"
```

---

## Step 5: View Own Submissions

```bash
curl -s http://localhost:8002/submissions/me \
  -H "Authorization: Bearer $USER_TOKEN" \
  | python3 -m json.tool
```

---

## Step 6: Test Unauthorized Access to Admin Endpoint

```bash
curl -s http://localhost:8002/admin/submissions \
  -H "Authorization: Bearer $USER_TOKEN"
# Expected: 403 Forbidden
```

---

## Step 7: Create an Admin User

Register a second user:
```bash
curl -s -X POST http://localhost:8001/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email": "admin@example.com", "password": "AdminPass123!"}' \
  | python3 -m json.tool
```

Promote to admin via the database:
```bash
docker exec -it infra-auth-postgres-1 psql -U postgres -d auth_db \
  -c "UPDATE users SET role='admin' WHERE email='admin@example.com';"
```

Login as admin:
```bash
ADMIN_TOKEN=$(curl -s -X POST http://localhost:8001/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "admin@example.com", "password": "AdminPass123!"}' \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

echo "Admin token: $ADMIN_TOKEN"
```

---

## Step 8: Admin — List All Submissions

```bash
curl -s "http://localhost:8002/admin/submissions" \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  | python3 -m json.tool
```

---

## Step 9: Admin — Filter Submissions

Filter by age range and gender:
```bash
curl -s "http://localhost:8002/admin/submissions?age_min=25&age_max=35&gender=female" \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  | python3 -m json.tool
```

Filter by country:
```bash
curl -s "http://localhost:8002/admin/submissions?country_of_origin=Netherlands" \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  | python3 -m json.tool
```

Filter by date range:
```bash
curl -s "http://localhost:8002/admin/submissions?created_from=2024-01-01T00:00:00Z&page_size=5" \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  | python3 -m json.tool
```

---

## Step 10: Admin — Get Single Submission

```bash
curl -s "http://localhost:8002/admin/submissions/$SUBMISSION_ID" \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  | python3 -m json.tool
```

---

## Step 11: Test Security Controls

**Invalid file type:**
```bash
curl -s -X POST http://localhost:8002/submissions \
  -H "Authorization: Bearer $USER_TOKEN" \
  -F "photo=@/etc/hostname;type=text/plain" \
  -F "name=Test" -F "age=25" -F "place_of_living=X" \
  -F "gender=X" -F "country_of_origin=X"
# Expected: 415 Unsupported Media Type
```

**Missing auth token:**
```bash
curl -s http://localhost:8002/submissions/me
# Expected: 403 Forbidden
```

**Invalid JWT:**
```bash
curl -s http://localhost:8001/auth/me \
  -H "Authorization: Bearer tampered.token.value"
# Expected: 401 Unauthorized
```

---

## Cleanup

```bash
cd infra
docker-compose down -v
```
