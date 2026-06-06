# Quick Start & Deployment

## Run locally

```bash
docker compose up --build
```

That starts three containers:
- **db** — PostgreSQL 15 (port 5432)
- **backend** — FastAPI on http://localhost:8000 (Swagger at /docs)
- **frontend** — Vite dev server on http://localhost:5173

The backend container runs `alembic upgrade head` (creates all tables) and the seed script (creates the default owner user) before starting uvicorn. First boot takes ~30s.

Log in at http://localhost:5173 with:
- **owner@example.com / changeme123**

Change this immediately by adding more users via the UI's Settings → Users (Phase 2) or for now via the `/api/v1/auth/register` endpoint (only owner/manager can call it).

## Tear down

```bash
docker compose down            # stop containers
docker compose down -v         # also wipe the database
```

## Production env vars

For any non-local environment, **set these** (Docker Compose has dev defaults that are not safe for production):

| Variable | Purpose | Example |
|---|---|---|
| `DATABASE_URL` | Postgres connection string | `postgresql+psycopg://user:pass@host:5432/dairy` |
| `JWT_SECRET_KEY` | **Must be a long random string** | `openssl rand -hex 32` |
| `JWT_EXPIRE_MINUTES` | Token lifetime | `1440` (24h) |
| `CORS_ORIGINS` | JSON array of allowed origins | `["https://app.yourfarm.com"]` |
| `SEED_DEFAULT_OWNER` | Set to `false` in prod | `false` |

## Deploying to AWS (high-level plan)

A full IaC + CI/CD setup is the next deliverable. The shape of it:

1. **Database** — RDS PostgreSQL 15, db.t4g.small to start, Multi-AZ, encrypted at rest, automated backups.
2. **Backend** — push `backend/` image to ECR, run on ECS Fargate (1 task to start, autoscaling 1→4 on CPU). Inject `DATABASE_URL` and `JWT_SECRET_KEY` from AWS Secrets Manager. Run `alembic upgrade head` as a one-shot Fargate task on each deploy.
3. **Frontend** — build with `npm run build`, push `dist/` to S3, serve via CloudFront with a custom domain + ACM cert. Set `VITE_API_BASE` to the public ALB URL at build time.
4. **Load balancer** — ALB in front of the Fargate service with TLS via ACM.
5. **CI/CD** — GitHub Actions: on push to `main`, build images, push to ECR, register new task definition, update service.

A separate runbook with Terraform/CDK code and step-by-step screenshots will follow.

## Backend testing

```bash
docker compose exec backend python smoke_test.py
```

(Inside the container, set `DATABASE_URL` to point at a separate test DB if you don't want to pollute dev data.)

## Common ops

### Add a user via the API
```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"owner@example.com","password":"changeme123"}' | jq -r .access_token)

curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"email":"vet@example.com","full_name":"Dr. Vet","password":"vetpass123","role":"veterinarian"}'
```

### Run a fresh migration after model changes
```bash
docker compose exec backend alembic revision --autogenerate -m "add new field"
docker compose exec backend alembic upgrade head
```

## What's deferred to Phase 2

- File uploads (PDFs, receipts) → S3 + presigned URLs
- OCR → Amazon Textract pipeline with human-review queue
- QuickBooks sync (OAuth2)
- Third-party cow-software import
- Service visits, vaccinations, pregnancy checks
- Employee time + payroll
- React Native handheld app
