# ViT Deepfake Detector — Architecture Documentation

Complete technical architecture documentation for the ViT Deepfake Detector system.

---

## Table of Contents

1. [System Architecture Overview](#system-architecture-overview)
2. [Data Flow](#data-flow)
3. [Component Breakdown](#component-breakdown)
4. [Database Design](#database-design)
5. [API Architecture](#api-architecture)
6. [Configuration Design](#configuration-design)
7. [Security Architecture](#security-architecture)
8. [Scalability & Performance](#scalability--performance)
9. [Technology Stack](#technology-stack)
10. [File Organization](#file-organization)

---

## System Architecture Overview

### Layered Architecture

The application follows a **layered architecture pattern** with clear separation of concerns:

```
┌─────────────────────────────────────────────────────────┐
│                    CLIENT LAYER                          │
│  • Web Browser (HTML5/CSS3/JS)                          │
│  • REST API Clients (curl, Postman)                     │
└──────────────────┬──────────────────────────────────────┘
                   │
┌──────────────────▼──────────────────────────────────────┐
│                  FRONTEND LAYER                          │
│  • HTML Templates (index, login, register, dashboard)    │
│  • CSS (Responsive, Dark/Light Mode)                     │
│  • JavaScript (auth.js, dashboard.js, main.js)           │
└──────────────────┬──────────────────────────────────────┘
                   │
┌──────────────────▼──────────────────────────────────────┐
│                   BACKEND LAYER (Flask)                  │
│  ┌────────────────────────────────────────────────────┐  │
│  │ Route Handlers                                     │  │
│  │  • Authentication Routes (/api/auth/*)             │  │
│  │  • Detection API Routes (/api/detection/*)         │  │
│  │  • Page Routes (/, /login, /register, /dashboard)  │  │
│  └────────────────────────────────────────────────────┘  │
│  ┌────────────────────────────────────────────────────┐  │
│  │ Services                                           │  │
│  │  • DeepfakeDetector (ViT + MTCNN + Grad-CAM)      │  │
│  │  • EnsembleDetector (multi-model strategies)       │  │
│  │  • File Management (upload, validation, cleanup)   │  │
│  │  • Auth (password hashing, JWT, sessions)          │  │
│  └────────────────────────────────────────────────────┘  │
│  ┌────────────────────────────────────────────────────┐  │
│  │ Core                                               │  │
│  │  • Configuration (environment-driven)              │  │
│  │  • Decorators (login_required, validate_file)      │  │
│  │  • Utilities (file ops, cleanup scheduler)         │  │
│  │  • Structured Logging (rotating file + console)    │  │
│  └────────────────────────────────────────────────────┘  │
└──────────────────┬──────────────────────────────────────┘
                   │
        ┌──────────┴──────────┐
        │                     │
┌───────▼─────────┐  ┌───────▼──────────┐
│  DATABASE LAYER │  │  ML LAYER         │
│                 │  │                   │
│ • MongoEngine   │  │ • Vision          │
│   Documents     │  │   Transformer     │
│ • MongoDB       │  │ • MTCNN Face      │
│   (Local or     │  │   Detection       │
│    Atlas)       │  │ • Grad-CAM        │
│                 │  │   Explainability  │
└─────────────────┘  └──────────────────┘
        │
┌───────▼──────────────────────────────┐
│       STORAGE LAYER                  │
│ • Uploads Folder (images)            │
│ • Models Folder (ViT .pth weights)   │
└──────────────────────────────────────┘
```

### Architecture Principles

1. **Separation of Concerns** — Clear boundaries between layers
2. **Modular Design** — Independent, reusable components
3. **API-First** — RESTful JSON API foundation
4. **Configuration-Driven** — Environment-based settings via `.env`
5. **Security-Focused** — JWT + session auth, rate limiting, CSRF, input validation
6. **Application Factory** — Flask `create_app()` pattern for testability

---

## Data Flow

### Image Detection Pipeline

```
Input Image (JPG/PNG/BMP/GIF)
    ↓
1. Upload & Validate
   ├─ Check file extension (jpg, jpeg, png, bmp, gif)
   ├─ Check MIME type
   └─ Check size (≤ 16 MB)
    ↓
2. Face Detection (MTCNN)
   ├─ facenet-pytorch MTCNN detector
   ├─ Select largest face by area
   └─ Crop with 40px margin (fallback: full image)
    ↓
3. Preprocess
   ├─ Resize to 224×224
   ├─ Convert to RGB
   ├─ Normalize with ImageNet stats [mean=0.5, std=0.5]
   └─ Convert to PyTorch tensor
    ↓
4. ViT Forward Pass
   ├─ Patch embedding (16×16 patches)
   ├─ 12 transformer encoder layers
   ├─ 768-dim hidden representations
   └─ 2-class classification head
    ↓
5. Post-Processing
   ├─ Apply softmax → [real_prob, deepfake_prob]
   ├─ deepfake_prob ≥ 0.65 → "DEEPFAKE"
   ├─ deepfake_prob ≤ 0.35 → "REAL"
   └─ Between 0.35–0.65  → "UNCERTAIN"
    ↓
6. Grad-CAM (optional)
   ├─ Backpropagate through target class
   ├─ Generate attention heatmap (14×14 grid)
   ├─ Overlay on original image
   └─ Encode as base64 JPEG
    ↓
7. Save & Respond
   ├─ Save Detection record to MongoDB
   └─ Return JSON: prediction, confidence, processing_time, gradcam_image
```

### Authentication Flow

```
Registration:
  POST /api/auth/register → Validate → Hash password (Werkzeug) → Save User to MongoDB → 201

Login:
  POST /api/auth/login → Verify credentials → Create Flask-Login session + Generate JWT → 200

Protected Request:
  Request → Check session (Flask-Login) OR JWT (Bearer token) → Proceed or 401

Logout:
  POST /api/auth/logout → Clear session → 200
```

---

## Component Breakdown

### Backend Modules

| Module | File | Purpose |
|--------|------|---------|
| **Application Factory** | `app.py` | `create_app()`, extension init, route registration, error handlers |
| **Configuration** | `config.py` | Environment-based config classes (Dev/Test/Prod) |
| **Authentication** | `auth.py` | Register, login, logout, JWT generation/validation, password change |
| **Detection API** | `api_routes.py` | Upload, history, details, delete, stats, CSV export |
| **ViT Detector** | `deepfake_detector.py` | Model loading, preprocessing, inference, Grad-CAM, batch detection |
| **Ensemble Detector** | `ensemble_detector.py` | Multi-model majority voting & weighted averaging |
| **Database Models** | `models.py` | MongoEngine `User` and `Detection` documents |
| **Decorators** | `decorators.py` | `login_required` (session+JWT), `validate_file_upload`, `handle_exceptions` |
| **Utilities** | `utils.py` | File size, old upload cleanup, image validation, time formatting |
| **Logger** | `logger.py` | Structured logging with rotating file handler |
| **DB Init** | `init_db.py` | MongoDB initialization with optional demo user |

### ML Components

| Component | Class | Key Features |
|-----------|-------|-------------|
| **DeepfakeDetector** | `deepfake_detector.py` | ViT inference, face detection, Grad-CAM, batch processing |
| **FaceDetector** | `deepfake_detector.py` | MTCNN face detection with configurable margin and min face size |
| **GradCAM** | `deepfake_detector.py` | ViT-specific Grad-CAM heatmap generation |
| **EnsembleDetector** | `ensemble_detector.py` | Multi-model ensemble with voting or weighted average |

### Frontend

| File | Purpose |
|------|---------|
| `index.html` | Landing page |
| `login.html` | Login form |
| `register.html` | Registration form |
| `dashboard.html` | Main detection dashboard (upload, history, stats) |
| `style.css` | Responsive stylesheet with dark/light mode |
| `auth.js` | Client-side authentication logic |
| `dashboard.js` | Dashboard interactions, image upload, results display |
| `main.js` | Shared utilities and page-level logic |

---

## Database Design

### MongoDB Collections

The application uses **MongoEngine** ODM with MongoDB.

#### `users` Collection

```python
class User(Document):
    id           = StringField(primary_key=True, default=uuid4)
    username     = StringField(max_length=80, unique=True, required=True)
    email        = EmailField(unique=True, required=True)
    password_hash = StringField(max_length=255, required=True)
    created_at   = DateTimeField(default=utcnow)
    updated_at   = DateTimeField(default=utcnow)
    is_active    = BooleanField(default=True)

    Indexes: ['username', 'email']
    Methods: set_password(), check_password(), get_id()
```

#### `detections` Collection

```python
class Detection(Document):
    id                = StringField(primary_key=True, default=uuid4)
    user_id           = StringField(required=True)
    filename          = StringField(max_length=255, required=True)
    original_filename = StringField(max_length=255, required=True)
    prediction        = StringField(max_length=20, required=True)  # REAL / DEEPFAKE / UNCERTAIN
    confidence        = FloatField(required=True)
    processing_time   = FloatField()  # seconds
    created_at        = DateTimeField(default=utcnow)

    Indexes: [('user_id', 'created_at'), 'user_id']
    Methods: to_dict()
```

---

## API Architecture

### Endpoint Summary

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `POST` | `/api/auth/register` | No | Register new user |
| `POST` | `/api/auth/login` | No | Login (returns session + JWT) |
| `POST` | `/api/auth/logout` | Session | End session |
| `GET` | `/api/auth/me` | Session/JWT | Get current user info |
| `POST` | `/api/auth/token/refresh` | JWT | Refresh JWT token |
| `POST` | `/api/auth/change-password` | Session | Change password |
| `POST` | `/api/detection/upload` | Session | Upload & detect (with Grad-CAM) |
| `GET` | `/api/detection/history` | Session | Paginated detection history |
| `GET` | `/api/detection/details/<id>` | Session | Single detection details |
| `DELETE` | `/api/detection/delete/<id>` | Session | Delete detection + file |
| `GET` | `/api/detection/stats` | Session | Statistics with timeline & confidence distribution |
| `GET` | `/api/detection/export` | Session | Export history as CSV |
| `GET` | `/api/health` | None | Health check |

### Authentication Methods

1. **Session-based** — Flask-Login manages server-side sessions via cookies
2. **JWT (Bearer token)** — For programmatic API access; returned on login, validated via `Authorization: Bearer <token>` header

### Response Format

All API responses use consistent JSON:

```json
{
  "status": "success|error",
  "message": "Human readable message",
  "data": { ... }
}
```

### Rate Limiting

- **Default:** 1000 requests/hour per IP
- **Auth endpoints:** 10 requests/minute per IP
- **Storage:** In-memory (Flask-Limiter)

---

## Configuration Design

### Environment Variables

```bash
# Flask
FLASK_ENV=development|production
SECRET_KEY=your-secret-key-here

# MongoDB
MONGO_URI=mongodb://localhost:27017/mydatabase
MONGODB_DB=deepfake_detector
MONGO_USER=admin
MONGO_PASSWORD=password

# Model
MODEL_PATH=models/phase2_epoch_3.pth        # Default model path
DEVICE=cpu                                    # cpu or cuda
USE_GPU=false
MAX_CONTENT_LENGTH=16777216                   # 16 MB

# JWT
JWT_SECRET=<defaults to SECRET_KEY>
JWT_EXPIRY_HOURS=24

# Scheduling
CLEANUP_DAYS=7                                # Auto-delete uploads older than N days

# Logging
LOG_LEVEL=INFO
LOG_DIR=                                      # Empty = console only

# CORS
CORS_ORIGINS=http://localhost:5000,http://127.0.0.1:5000
```

### Configuration Classes

```python
# config.py
class Config:          # Base — shared settings
class DevelopmentConfig(Config):   # DEBUG=True
class TestingConfig(Config):       # TESTING=True, separate test DB
class ProductionConfig(Config):    # DEBUG=False
```

---

## Security Architecture

### Authentication & Authorization

```
Password → Werkzeug generate_password_hash (pbkdf2:sha256)
Session  → Flask-Login server-side session + HttpOnly cookie
JWT      → PyJWT HS256 signed tokens (24h expiry)
Access   → @login_required decorator checks session OR JWT
```

### Input Validation

- **File uploads:** Extension whitelist (jpg/jpeg/png/bmp/gif), MIME type check, 16 MB size limit
- **User input:** Username min 3 chars, valid email regex, password min 8 chars + 1 uppercase + 1 digit
- **API:** MongoEngine ODM prevents injection; Flask-WTF CSRF protection

### Security Features

| Feature | Implementation |
|---------|---------------|
| Password hashing | Werkzeug `pbkdf2:sha256` with salt |
| Session management | Flask-Login with configurable cookie settings |
| JWT tokens | PyJWT HS256, 24h expiry, refresh endpoint |
| Rate limiting | Flask-Limiter (10/min on auth, 1000/hr default) |
| CSRF protection | Flask-WTF CSRFProtect |
| CORS | Flask-CORS with configurable origins |
| File validation | Extension + MIME type + magic bytes (PIL verify) |
| Error handling | `@handle_exceptions` decorator, no stack traces in responses |
| Non-root container | Docker runs as `appuser` (UID 1000) |

---

## Scalability & Performance

### Deployment Options

| Setup | Server | Database | Best For |
|-------|--------|----------|----------|
| **Local Dev** | Flask dev server | MongoDB local | Development, prototyping |
| **Docker Compose** | Gunicorn (4 workers) | MongoDB container | Team dev, staging |
| **Production** | Gunicorn + Nginx | MongoDB Atlas | Production deployment |

### Performance Features

- **MTCNN face cropping** — Focuses model on face region for better accuracy
- **Batch inference** — `detect_batch()` stacks tensors for single forward pass
- **APScheduler cleanup** — Auto-deletes old uploads every 6 hours
- **Gzip compression** — Nginx compresses text/JSON responses
- **Static file caching** — Nginx caches CSS/JS/images for 30 days
- **Connection pooling** — MongoEngine manages MongoDB connection pool

---

## Technology Stack

### Core Dependencies

| Technology | Version | Purpose |
|-----------|---------|---------|
| Python | 3.8+ | Runtime |
| Flask | 2.3.2 | Web framework |
| Flask-Login | 0.6.2 | Session authentication |
| Flask-CORS | 4.0.0 | Cross-origin support |
| Flask-WTF | 1.2.1 | CSRF protection |
| Flask-Limiter | 3.5.0 | Rate limiting |
| PyTorch | 2.6.0 | Deep learning framework |
| Transformers | 4.30.2 | HuggingFace ViT model |
| MongoEngine | 0.29.1 | MongoDB ODM |
| PyMongo | 4.5.0 | MongoDB driver |
| facenet-pytorch | 2.5.3 | MTCNN face detection |
| PyJWT | 2.8.0 | JWT authentication |
| OpenCV | 4.8.0 | Image processing |
| Pillow | 10.0.0 | Image manipulation |
| APScheduler | 3.10.4 | Background task scheduling |
| Gunicorn | 21.2.0 | Production WSGI server |

### Frontend

| Technology | Purpose |
|-----------|---------|
| HTML5 | Markup (Jinja2 templates) |
| CSS3 | Responsive styling with dark/light mode |
| JavaScript (ES6+) | Client-side logic |

### DevOps

| Technology | Purpose |
|-----------|---------|
| Docker | Application containerization |
| Docker Compose | Multi-service orchestration (Flask + MongoDB + Nginx) |
| Nginx | Reverse proxy, gzip, static file caching, SSL termination |
| MongoDB 7.0 | Document database (Docker image) |

---

## File Organization

```
deepfake-main/
├── backend/
│   ├── __init__.py                # Package marker
│   ├── app.py                     # Application factory (create_app)
│   ├── config.py                  # Environment-based configuration
│   ├── auth.py                    # Auth routes + JWT utilities
│   ├── api_routes.py              # Detection API endpoints + CSV export
│   ├── deepfake_detector.py       # ViT model + MTCNN + Grad-CAM
│   ├── ensemble_detector.py       # Multi-model ensemble strategies
│   ├── models.py                  # MongoEngine User & Detection documents
│   ├── decorators.py              # Auth, file validation, error handling
│   ├── utils.py                   # File ops, cleanup, image validation
│   ├── logger.py                  # Structured logging with rotation
│   ├── init_db.py                 # MongoDB initialization script
│   └── uploads/                   # User-uploaded images (git-ignored)
│
├── frontend/
│   ├── templates/
│   │   ├── index.html             # Landing page
│   │   ├── login.html             # Login form
│   │   ├── register.html          # Registration form
│   │   └── dashboard.html         # Main dashboard
│   └── static/
│       ├── css/style.css          # Responsive stylesheet
│       └── js/
│           ├── auth.js            # Authentication logic
│           ├── dashboard.js       # Dashboard interactions
│           └── main.js            # Shared utilities
│
├── models/                        # ViT model weights (git-ignored)
│
├── tests/
│   ├── __init__.py
│   ├── test_app.py                # Application integration tests
│   └── test_detector.py           # Model unit tests
│
├── .env.example                   # Environment variable template
├── .gitignore                     # Git ignore rules
├── .dockerignore                  # Docker build ignore rules
├── Dockerfile                     # Container image (Python 3.10-slim)
├── docker-compose.yml             # Flask + MongoDB + Nginx orchestration
├── nginx.conf                     # Nginx reverse proxy configuration
├── requirements.txt               # Python dependencies
├── startup.bat                    # Windows startup script
├── startup.sh                     # Linux/Mac startup script
│
├── README.md                      # Project overview & quick start
├── ARCHITECTURE.md                # This file
├── API_DOCUMENTATION.md           # API reference
└── DEPLOYMENT.md                  # Deployment guide
```

---

## Summary

The ViT Deepfake Detector follows a **layered, modular architecture** that provides:

- ✅ **MongoDB Backend** — MongoEngine ODM with indexed collections
- ✅ **Dual Authentication** — Flask-Login sessions + JWT tokens
- ✅ **Advanced ML Pipeline** — ViT + MTCNN face detection + Grad-CAM explainability
- ✅ **Production Security** — Rate limiting, CSRF, CORS, password hashing, input validation
- ✅ **Docker Ready** — Compose orchestration with MongoDB + Nginx
- ✅ **Structured Logging** — Rotating file handlers with configurable levels
- ✅ **Auto Maintenance** — APScheduler cleans old uploads every 6 hours

---

**See also:**

- [README.md](README.md) — Project overview & quick start
- [API_DOCUMENTATION.md](API_DOCUMENTATION.md) — Full API reference
- [DEPLOYMENT.md](DEPLOYMENT.md) — Deployment guide
