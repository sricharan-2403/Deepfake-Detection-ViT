# 🛡️ ViT Deepfake Detector

A production-ready deepfake detection web application powered by **Vision Transformers (ViT)**. Upload any image and get instant AI-driven analysis to determine whether it's authentic or synthetically generated.

![Python](https://img.shields.io/badge/Python-3.8+-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-2.3-000000?logo=flask&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-2.6-EE4C2C?logo=pytorch&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB-4.5-47A248?logo=mongodb&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

---

## ✨ Features

- **Vision Transformer Model** — Fine-tuned `google/vit-base-patch16-224-in21k` with two-phase training for robust deepfake detection
- **MTCNN Face Detection** — Automatic face cropping via `facenet-pytorch` before analysis for improved accuracy
- **Grad-CAM Visualization** — Explainable AI heatmaps highlighting regions the model focuses on
- **Ensemble Detection** — Multi-model ensemble with majority voting and weighted averaging strategies
- **JWT + Session Auth** — Secure user registration, login, and session management
- **Rate Limiting** — API rate limiting via `Flask-Limiter` to prevent abuse
- **Detection History & Stats** — Full history tracking with statistical analytics dashboard
- **Responsive Dashboard** — Modern dark/light mode UI with real-time detection results
- **Docker Ready** — Containerized deployment with Docker Compose (Flask + MongoDB + Nginx)

---

## 🏗️ Architecture

```
deepfake-main/
├── backend/                    # Flask REST API
│   ├── app.py                 # Application factory (create_app)
│   ├── config.py              # Environment-based configuration
│   ├── auth.py                # Authentication routes (register/login/logout)
│   ├── api_routes.py          # Detection API endpoints
│   ├── deepfake_detector.py   # ViT model + face detection + Grad-CAM
│   ├── ensemble_detector.py   # Multi-model ensemble strategies
│   ├── models.py              # Database models (User, Detection)
│   ├── decorators.py          # Auth & validation decorators
│   ├── logger.py              # Structured logging
│   ├── utils.py               # Utility functions
│   └── uploads/               # Uploaded images (git-ignored)
├── frontend/
│   ├── templates/             # Jinja2 HTML templates
│   │   ├── index.html         # Landing page
│   │   ├── login.html         # Login page
│   │   ├── register.html      # Registration page
│   │   └── dashboard.html     # Main detection dashboard
│   └── static/
│       ├── css/style.css      # Responsive styles (dark/light mode)
│       └── js/
│           ├── auth.js        # Authentication logic
│           ├── dashboard.js   # Dashboard interactions
│           └── main.js        # Shared utilities
├── models/                    # Model weights directory (git-ignored)
├── tests/                     # Unit & integration tests
│   ├── test_app.py
│   └── test_detector.py
├── Dockerfile                 # Container image definition
├── docker-compose.yml         # Multi-service orchestration
├── nginx.conf                 # Reverse proxy configuration
├── requirements.txt           # Python dependencies
├── startup.bat                # Windows startup script
├── startup.sh                 # Linux/Mac startup script
└── .env.example               # Environment variable template
```

---

## 🧠 Technology Stack

| Layer | Technologies |
|-------|-------------|
| **AI/ML** | PyTorch 2.6, HuggingFace Transformers, Google ViT (`vit-base-patch16-224-in21k`) |
| **Face Detection** | MTCNN via `facenet-pytorch` |
| **Explainability** | Grad-CAM (custom ViT implementation) |
| **Image Processing** | OpenCV, Pillow, NumPy |
| **Backend** | Python 3.8+, Flask 2.3, Gunicorn |
| **Database** | MongoDB (via MongoEngine/PyMongo) |
| **Authentication** | PyJWT, Flask-Login, Werkzeug password hashing |
| **Security** | Flask-Limiter (rate limiting), Flask-CORS, Flask-WTF (CSRF) |
| **Frontend** | HTML5, CSS3, Vanilla JavaScript |
| **DevOps** | Docker, Docker Compose, Nginx |

---

## 🚀 Getting Started

### Prerequisites

- **Python 3.8+**
- **MongoDB** (local or [MongoDB Atlas](https://www.mongodb.com/atlas))
- **CUDA** (optional, for GPU acceleration)

### Installation

1. **Clone the repository**
   ```bash
   git clone https://github.com/KoukuntlaHariharan/deepfake-detection-vit.git
   cd deepfake-detection-vit
   ```

2. **Create and activate a virtual environment**
   ```bash
   python -m venv venv

   # Windows
   venv\Scripts\activate

   # Linux / Mac
   source venv/bin/activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables**
   ```bash
   cp .env.example .env
   # Edit .env with your actual values (MongoDB URI, secret key, etc.)
   ```

5. **Add model weights**

   Place your trained `.pth` model file in the `models/` directory. The default config expects `models/phase2_epoch_3.pth`.

   > **Note:** Model weights are not included in the repository due to file size (~1 GB). Train your own using the training notebooks or contact the maintainer.

6. **Run the application**
   ```bash
   python backend/app.py
   ```
   
   Or use the startup scripts:
   ```bash
   # Windows
   startup.bat

   # Linux / Mac
   chmod +x startup.sh && ./startup.sh
   ```

7. **Open in browser**
   ```
   http://localhost:5000
   ```

---

## 🐳 Docker Deployment

```bash
# Build and start all services (Flask + MongoDB + Nginx)
docker-compose up -d

# View logs
docker-compose logs -f

# Stop services
docker-compose down
```

---

## 📡 API Endpoints

### Authentication

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/auth/register` | Register a new user |
| `POST` | `/api/auth/login` | Authenticate user |
| `POST` | `/api/auth/logout` | End session |
| `GET` | `/api/auth/me` | Get current user info |
| `POST` | `/api/auth/change-password` | Update password |

### Detection

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/detection/upload` | Upload image for deepfake analysis |
| `GET` | `/api/detection/history` | Get detection history (paginated) |
| `GET` | `/api/detection/details/<id>` | Get single detection details |
| `DELETE` | `/api/detection/delete/<id>` | Delete a detection record |
| `GET` | `/api/detection/stats` | Get user statistics |
| `GET` | `/api/health` | Health check |

### Example Usage

```bash
# Register
curl -X POST http://localhost:5000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username": "user1", "email": "user@example.com", "password": "SecurePass123", "confirm_password": "SecurePass123"}'

# Login
curl -X POST http://localhost:5000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "user1", "password": "SecurePass123"}'

# Upload image for detection
curl -X POST http://localhost:5000/api/detection/upload \
  -F "file=@image.jpg"
```

---

## 🧪 Testing

```bash
# Run all tests
python -m pytest tests/ -v

# Run with coverage
pip install pytest-cov
pytest --cov=backend tests/
```

---

## 🔬 Model Details

### Architecture

- **Base Model:** `google/vit-base-patch16-224-in21k` (86M parameters)
- **Input:** 224 × 224 RGB images (16×16 patch embedding)
- **Output:** 2-class classification (`REAL` / `DEEPFAKE`)
- **Encoder:** 12 transformer layers, 768-dim hidden size, 12 attention heads

### Training

The model uses a **two-phase training** strategy:

1. **Phase 1** — Train on an initial deepfake dataset with frozen ViT backbone (only classification head)
2. **Phase 2** — Fine-tune the full model on the combined dataset with lower learning rate

### Inference Pipeline

```
Input Image → MTCNN Face Detection → Crop & Resize (224×224) → ViT Forward Pass → Softmax → Prediction + Confidence
```

- **Confidence ≥ 0.65** → `DEEPFAKE`
- **Confidence ≤ 0.35** → `REAL`  
- **Between 0.35–0.65** → `UNCERTAIN`

---

## 🔒 Security

- **Password Hashing** — Werkzeug `generate_password_hash` / `check_password_hash`
- **JWT Authentication** — Token-based API access via PyJWT
- **Rate Limiting** — Flask-Limiter on all API endpoints
- **Input Validation** — File type, size (≤ 16 MB), and format validation
- **CORS** — Configurable Cross-Origin Resource Sharing
- **CSRF Protection** — Flask-WTF CSRF tokens

---

## 📄 License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.

---

## 👥 Contributors

- **Sricharan Rampelli**
- **Koukuntla Hariharan**
