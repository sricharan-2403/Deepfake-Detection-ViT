# API Documentation

## Overview

REST API reference for the ViT Deepfake Detector. All endpoints return JSON responses and are served at `http://localhost:5000`.

## Authentication

The API supports two authentication methods:

1. **Session-based** — Flask-Login session cookies (used by the web UI)
2. **JWT Bearer tokens** — For programmatic API access

```bash
# Session auth: use -c/-b flags with curl to manage cookies
curl -X POST http://localhost:5000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"user1","password":"Pass123"}' \
  -c cookies.txt

# JWT auth: use the token returned from login
curl -X GET http://localhost:5000/api/auth/me \
  -H "Authorization: Bearer <token>"
```

## Response Format

All responses follow a consistent JSON structure:

```json
{
  "message": "Human readable message",
  "field": "value"
}
```

Error responses:

```json
{
  "error": "Error description"
}
```

## Status Codes

| Code | Meaning |
|------|---------|
| 200 | OK — Request successful |
| 201 | Created — Resource created |
| 400 | Bad Request — Invalid input or parameters |
| 401 | Unauthorized — Authentication required or invalid credentials |
| 403 | Forbidden — Account disabled |
| 404 | Not Found — Resource not found |
| 409 | Conflict — Resource already exists (duplicate username/email) |
| 413 | Payload Too Large — File exceeds 16 MB |
| 429 | Too Many Requests — Rate limit exceeded |
| 500 | Internal Server Error |

---

## Authentication Endpoints

### Register User

```http
POST /api/auth/register
Content-Type: application/json
```

**Request Body:**

| Field | Type | Required | Validation |
|-------|------|----------|------------|
| `username` | string | Yes | Min 3 characters |
| `email` | string | Yes | Valid email format |
| `password` | string | Yes | Min 8 chars, 1 uppercase, 1 digit |
| `confirm_password` | string | Yes | Must match password |

**Response (201):**
```json
{
  "message": "Registration successful",
  "user_id": "uuid",
  "username": "user1"
}
```

**Errors:** `400` Invalid input · `409` Username or email already exists

---

### Login

```http
POST /api/auth/login
Content-Type: application/json
```

**Request Body:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `username` | string | Yes | Username or email |
| `password` | string | Yes | Account password |
| `remember` | boolean | No | Persist session (default: false) |

**Response (200):**
```json
{
  "message": "Login successful",
  "user_id": "uuid",
  "username": "user1",
  "email": "user@example.com",
  "token": "eyJhbGciOiJIUzI1NiIs..."
}
```

> The `token` field contains a JWT valid for 24 hours. Use it for programmatic API access via `Authorization: Bearer <token>` header.

**Errors:** `400` Missing credentials · `401` Invalid credentials · `403` Account disabled

---

### Logout

```http
POST /api/auth/logout
```

**Response (200):**
```json
{
  "message": "Logout successful"
}
```

---

### Get Current User

```http
GET /api/auth/me
```

Supports both session and JWT authentication.

**Response (200):**
```json
{
  "user_id": "uuid",
  "username": "user1",
  "email": "user@example.com",
  "created_at": "2026-05-12T10:30:45.123456+00:00"
}
```

**Errors:** `401` Not authenticated

---

### Refresh JWT Token

```http
POST /api/auth/token/refresh
Authorization: Bearer <current_token>
```

**Response (200):**
```json
{
  "token": "eyJhbGciOiJIUzI1NiIs..."
}
```

**Errors:** `401` Invalid or expired token

---

### Change Password

```http
POST /api/auth/change-password
Content-Type: application/json
```

Requires active session authentication.

**Request Body:**

| Field | Type | Required |
|-------|------|----------|
| `old_password` | string | Yes |
| `new_password` | string | Yes |
| `confirm_password` | string | Yes |

**Response (200):**
```json
{
  "message": "Password changed successfully"
}
```

**Errors:** `400` Invalid password · `401` Current password incorrect or not authenticated

---

## Detection Endpoints

### Upload and Detect

```http
POST /api/detection/upload
Content-Type: multipart/form-data
```

Uploads an image and runs deepfake detection with Grad-CAM visualization.

**Request:** `file` field with image (JPEG, PNG, BMP, GIF — max 16 MB)

**Response (200):**
```json
{
  "detection_id": "uuid",
  "prediction": "REAL|DEEPFAKE|UNCERTAIN",
  "confidence": 0.9523,
  "processing_time": 1.23,
  "filename": "photo.jpg",
  "message": "Image classified as DEEPFAKE",
  "gradcam_image": "base64-encoded-jpeg..."
}
```

> `gradcam_image` is a base64-encoded JPEG of the Grad-CAM heatmap overlay. May be absent if Grad-CAM generation fails.

**Prediction thresholds:**
- `deepfake_prob ≥ 0.65` → `DEEPFAKE`
- `deepfake_prob ≤ 0.35` → `REAL`
- Between 0.35–0.65 → `UNCERTAIN`

**Errors:** `400` No file or invalid format · `401` Not authenticated · `413` File too large

---

### Get Detection History

```http
GET /api/detection/history?page=1&limit=10
```

**Query Parameters:**

| Param | Type | Default | Constraints |
|-------|------|---------|-------------|
| `page` | int | 1 | ≥ 1 |
| `limit` | int | 10 | 1–100 |

**Response (200):**
```json
{
  "detections": [
    {
      "id": "uuid",
      "filename": "photo.jpg",
      "prediction": "DEEPFAKE",
      "confidence": 0.95,
      "processing_time": 1.23,
      "created_at": "2026-05-12T10:30:45.123456+00:00"
    }
  ],
  "total": 42,
  "pages": 5,
  "current_page": 1
}
```

**Errors:** `400` Invalid pagination · `401` Not authenticated

---

### Get Detection Details

```http
GET /api/detection/details/{detection_id}
```

Returns details of a specific detection. User can only access their own detections.

**Response (200):**
```json
{
  "id": "uuid",
  "filename": "photo.jpg",
  "prediction": "DEEPFAKE",
  "confidence": 0.95,
  "processing_time": 1.23,
  "created_at": "2026-05-12T10:30:45.123456+00:00"
}
```

**Errors:** `401` Not authenticated · `404` Detection not found

---

### Delete Detection

```http
DELETE /api/detection/delete/{detection_id}
```

Deletes the detection record and the uploaded image file. User can only delete their own detections.

**Response (200):**
```json
{
  "message": "Detection deleted successfully"
}
```

**Errors:** `401` Not authenticated · `404` Detection not found

---

### Get Statistics

```http
GET /api/detection/stats
```

Returns aggregate statistics including timeline and confidence distribution data for chart rendering.

**Response (200):**
```json
{
  "total_detections": 42,
  "real_images": 25,
  "deepfake_images": 17,
  "average_confidence": 0.9234,
  "timeline": {
    "dates": ["05-06", "05-07", "05-08"],
    "counts": [3, 5, 2]
  },
  "confidence_dist": [2, 5, 8, 12, 15]
}
```

> `timeline` returns the last 7 days. `confidence_dist` is a 5-bucket histogram (0–0.2, 0.2–0.4, 0.4–0.6, 0.6–0.8, 0.8–1.0).

**Errors:** `401` Not authenticated

---

### Export History (CSV)

```http
GET /api/detection/export
```

Downloads the user's complete detection history as a CSV file.

**Response:** `text/csv` file download with headers:
```
Date, Filename, Prediction, Confidence, ProcessingTime(s)
```

**Errors:** `401` Not authenticated

---

## Health Check

```http
GET /api/health
```

No authentication required.

**Response (200):**
```json
{
  "status": "healthy",
  "database": "MongoDB",
  "version": "2.0.0"
}
```

---

## Example: Complete Workflow

```bash
# 1. Register
curl -X POST http://localhost:5000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username":"john","email":"john@example.com","password":"MyPass123","confirm_password":"MyPass123"}' \
  -c cookies.txt

# 2. Login
curl -X POST http://localhost:5000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"john","password":"MyPass123"}' \
  -c cookies.txt

# 3. Upload image for detection
curl -X POST http://localhost:5000/api/detection/upload \
  -F "file=@suspect_image.jpg" \
  -b cookies.txt

# 4. Get detection history
curl -X GET "http://localhost:5000/api/detection/history?page=1&limit=20" \
  -b cookies.txt

# 5. Get statistics
curl -X GET http://localhost:5000/api/detection/stats \
  -b cookies.txt

# 6. Export history as CSV
curl -X GET http://localhost:5000/api/detection/export \
  -b cookies.txt -o history.csv

# 7. Logout
curl -X POST http://localhost:5000/api/auth/logout \
  -b cookies.txt
```

---

## Rate Limits

| Scope | Limit |
|-------|-------|
| Auth endpoints (`/api/auth/*`) | 10 requests/minute per IP |
| All other endpoints | 1000 requests/hour per IP |

## Pagination

- Pages are **1-indexed**
- Default `limit`: 10
- Maximum `limit`: 100

## Date Format

All timestamps use **ISO 8601** format with timezone:
```
2026-05-12T10:30:45.123456+00:00
```

## CORS

CORS is configured via the `CORS_ORIGINS` environment variable. Default allows `localhost:5000` and `127.0.0.1:5000`.

---

For additional details, see [ARCHITECTURE.md](ARCHITECTURE.md) and [README.md](README.md).
