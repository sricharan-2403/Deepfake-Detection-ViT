# Deployment Guide

## Table of Contents

1. [Local Development](#local-development)
2. [Docker Deployment](#docker-deployment)
3. [Production Deployment](#production-deployment)
4. [Production Checklist](#production-checklist)
5. [Troubleshooting](#troubleshooting)

---

## Local Development

### Prerequisites

- Python 3.8+
- MongoDB (local or [MongoDB Atlas](https://www.mongodb.com/atlas))
- CUDA toolkit (optional, for GPU acceleration)

### Setup

```bash
# Clone the repository
git clone https://github.com/KoukuntlaHariharan/deepfake-detection-vit.git
cd deepfake-detection-vit

# Create virtual environment
python -m venv venv

# Activate (Windows)
venv\Scripts\activate

# Activate (Linux/Mac)
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your MongoDB URI, secret key, etc.

# Place model weights in models/ directory
# Default config expects: models/phase2_epoch_3.pth

# Run development server
python backend/app.py
```

Visit `http://localhost:5000`

### Startup Scripts

```bash
# Windows
startup.bat

# Linux/Mac
chmod +x startup.sh
./startup.sh
```

---

## Docker Deployment

### Quick Start

The project includes a `docker-compose.yml` that orchestrates Flask, MongoDB, and Nginx:

```bash
# Start Flask + MongoDB (development)
docker-compose up -d

# View logs
docker-compose logs -f

# Stop all services
docker-compose down
```

This starts:
- **vit-deepfake-detector** — Flask app on port 5000
- **vit-deepfake-mongodb** — MongoDB 7.0 on port 27017

### With Nginx (Production Profile)

```bash
# Start all services including Nginx reverse proxy
docker-compose --profile prod up -d
```

This additionally starts:
- **vit-deepfake-nginx** — Nginx on ports 80/443

### Standalone Docker Build

```bash
# Build image
docker build -t vit-deepfake:latest .

# Run container (requires external MongoDB)
docker run -d \
  -p 5000:5000 \
  -e SECRET_KEY=your-production-secret \
  -e MONGODB_URI=mongodb://host:27017/deepfake_detector \
  -e MONGODB_DB=deepfake_detector \
  -e DEVICE=cpu \
  -v /path/to/models:/app/models \
  -v /path/to/uploads:/app/backend/uploads \
  --name deepfake-app \
  vit-deepfake:latest
```

### Docker Compose Configuration

The included `docker-compose.yml` defines:

```yaml
services:
  deepfake-web:        # Flask + Gunicorn (4 workers, 120s timeout)
    ports: ["5000:5000"]
    depends_on: [mongodb]
    volumes:
      - ./backend/uploads:/app/backend/uploads
      - ./models:/app/models

  mongodb:             # MongoDB 7.0 with authentication
    ports: ["27017:27017"]
    volumes:
      - mongodb_data:/data/db

  nginx:               # Reverse proxy (prod profile only)
    ports: ["80:80", "443:443"]
    profiles: [prod]
```

### Environment Variables for Docker

Set these in `.env` or pass via `-e` flags:

| Variable | Default | Description |
|----------|---------|-------------|
| `SECRET_KEY` | dev-secret-key... | Flask secret key |
| `MONGODB_URI` | mongodb://mongodb:27017/deepfake_detector | MongoDB connection |
| `MONGODB_DB` | deepfake_detector | Database name |
| `MONGO_USER` | admin | MongoDB root username |
| `MONGO_PASSWORD` | password | MongoDB root password |
| `DEVICE` | cpu | cpu or cuda |
| `MODEL_PATH` | models/phase2_epoch_3.pth | Path to model weights |

---

## Production Deployment

### Option 1: Docker Compose on a VPS

```bash
# On your server (Ubuntu/Debian)
sudo apt update && sudo apt install docker.io docker-compose-plugin -y

# Clone and configure
git clone <repo-url>
cd deepfake-detection-vit

# Create production .env
cat > .env << EOF
SECRET_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
MONGODB_URI=mongodb://mongodb:27017/deepfake_detector
MONGODB_DB=deepfake_detector
MONGO_USER=admin
MONGO_PASSWORD=$(python3 -c "import secrets; print(secrets.token_urlsafe(16))")
DEVICE=cpu
FLASK_ENV=production
EOF

# Place model weights
cp /path/to/phase2_epoch_3.pth models/

# Start with Nginx
docker compose --profile prod up -d
```

### Option 2: Systemd Service (without Docker)

Create `/etc/systemd/system/deepfake.service`:

```ini
[Unit]
Description=ViT Deepfake Detector
After=network.target mongod.service

[Service]
Type=notify
User=deepfake
WorkingDirectory=/opt/deepfake-detection-vit
Environment="PATH=/opt/deepfake-detection-vit/venv/bin"
EnvironmentFile=/opt/deepfake-detection-vit/.env
ExecStart=/opt/deepfake-detection-vit/venv/bin/gunicorn \
    -w 4 -b 0.0.0.0:5000 --timeout 120 \
    backend.app:create_app()
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable deepfake
sudo systemctl start deepfake
sudo systemctl status deepfake
```

### Option 3: Cloud Platforms

#### AWS EC2

```bash
# Launch t3.medium (or GPU instance for CUDA)
ssh -i key.pem ubuntu@<instance-ip>

sudo apt update && sudo apt install python3-pip python3-venv git mongodb-org -y
git clone <repo-url>
cd deepfake-detection-vit
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# Configure .env and add model weights
# Then run with Gunicorn or systemd service
```

#### Azure App Service

```bash
az group create --name deepfake-rg --location eastus
az acr create --resource-group deepfake-rg --name deepfakeregistry --sku Basic
az acr build --registry deepfakeregistry --image vit-deepfake:latest .

az appservice plan create --name deepfake-plan --resource-group deepfake-rg --sku B2 --is-linux
az webapp create --resource-group deepfake-rg --plan deepfake-plan \
  --name vit-deepfake-app \
  --deployment-container-image-name deepfakeregistry.azurecr.io/vit-deepfake:latest

az webapp config appsettings set --resource-group deepfake-rg --name vit-deepfake-app \
  --settings SECRET_KEY="<key>" MONGODB_URI="<atlas-uri>" WEBSITES_PORT=5000
```

### Nginx Configuration

The included `nginx.conf` provides:
- Reverse proxy to Gunicorn on port 5000
- Gzip compression for text/JSON/CSS/JS
- Static file caching (30 days)
- 16 MB upload limit
- HTTPS configuration (commented, ready for SSL certificates)

To enable HTTPS, uncomment the SSL server block in `nginx.conf` and mount your certificates:

```yaml
# In docker-compose.yml
volumes:
  - ./ssl/cert.pem:/etc/nginx/ssl/cert.pem:ro
  - ./ssl/key.pem:/etc/nginx/ssl/key.pem:ro
```

---

## Production Checklist

### Security

- [ ] Set a strong, random `SECRET_KEY`
- [ ] Set a strong, random `JWT_SECRET`
- [ ] Change default MongoDB credentials
- [ ] Enable HTTPS with SSL certificates
- [ ] Configure CORS origins to production domain
- [ ] Set `FLASK_ENV=production`
- [ ] Use MongoDB Atlas with TLS for cloud deployments
- [ ] Review rate limiting thresholds

### Performance

- [ ] Use GPU if available (`DEVICE=cuda`, `USE_GPU=true`)
- [ ] Increase Gunicorn workers based on CPU cores
- [ ] Enable Nginx gzip compression (already configured)
- [ ] Configure MongoDB indexes (auto-created by MongoEngine)
- [ ] Set appropriate `CLEANUP_DAYS` for upload retention

### Monitoring

- [ ] Configure `LOG_DIR` for persistent log files
- [ ] Set up log rotation (built-in: 10 MB, 5 backups)
- [ ] Monitor `/api/health` endpoint
- [ ] Set up error tracking (e.g., Sentry)
- [ ] Monitor disk usage (uploads and MongoDB)

### Backup

- [ ] Configure MongoDB backup strategy (Atlas auto-backup or `mongodump`)
- [ ] Document model weights storage location

---

## Troubleshooting

### MongoDB Connection Failed

```
Error: MongoDB connection failed
```

- Verify MongoDB is running: `mongosh --eval "db.runCommand('ping')"`
- Check `MONGODB_URI` in `.env` matches your MongoDB host
- For Docker: ensure the `mongodb` service is healthy before `deepfake-web` starts

### Model Loading Error

```
Error: Model path not found
```

- Ensure model weights exist at the path specified in `MODEL_PATH`
- Default: `models/phase2_epoch_3.pth`
- Model weights are not included in the repository (too large for Git)

### Out of Memory

- Reduce Gunicorn workers (`-w 2` instead of `-w 4`)
- Use CPU instead of GPU for smaller memory footprint
- Enable swap on the server

### Slow Inference

- Use GPU acceleration (`DEVICE=cuda`)
- Ensure MTCNN face detection is working (reduces input to face region)
- Check that model is properly loaded (not falling back to base pre-trained)

### Rate Limit Exceeded (429)

- Auth endpoints: 10 requests/minute per IP
- Default: 1000 requests/hour per IP
- Adjust in `app.py` `Limiter` configuration

### Port Already in Use

```bash
# Linux/Mac
lsof -i :5000 && kill -9 <PID>

# Windows
netstat -ano | findstr :5000
taskkill /PID <PID> /F
```

---

For architecture details, see [ARCHITECTURE.md](ARCHITECTURE.md). For API reference, see [API_DOCUMENTATION.md](API_DOCUMENTATION.md).
