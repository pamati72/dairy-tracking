# Dairy Farm Tracking — Phase 1 Starter

Full-stack starter: React + TypeScript frontend, FastAPI + PostgreSQL backend, JWT auth, Docker Compose for local dev, AWS-deployable.

## What's included (Phase 1 scope)

- **Authentication**: JWT email/password, role-based (owner, manager, vet, worker, accountant)
- **Animals**: master records, lifecycle status, lookups
- **Births**: birth events that also create the calf as an animal
- **Deaths / culls**: mortality recording
- **Sales / purchases**: buy and sell of animals
- **Milk production**: per-shift, per-cow or bulk
- **Inventory**: items + movements (in/out)
- **Audit fields**: every write tracks who/when

## Quick start (local)

```bash
docker compose up --build
```

Then:
- Backend API: http://localhost:8000
- API docs (Swagger): http://localhost:8000/docs
- Frontend: http://localhost:5173

Default seeded user:
- Email: `owner@example.com`
- Password: `changeme123`

## Project layout

```
backend/        FastAPI app
  app/
    api/v1/     versioned REST endpoints
    core/       config, security (JWT, password hashing)
    db/         SQLAlchemy engine + session
    models/     ORM models
    schemas/    Pydantic schemas (request/response)
    services/   business logic (where useful)
  alembic/      DB migrations
frontend/       React + Vite + TypeScript + Tailwind
docker-compose.yml
```

## Deploying to AWS

Full Terraform + GitHub Actions setup is included:

- **`infra/terraform/`** — modules for VPC, RDS, ECS Fargate, ALB, CloudFront, S3, ECR, Secrets Manager, plus a `prod` environment that wires them together.
- **`.github/workflows/`** — CI for backend/frontend on PRs, automated deploy on push to `main` (build → ECR → ECS roll → S3 sync → CloudFront invalidation), and a separate Terraform plan/apply workflow.
- **`docs/aws-deploy.md`** — step-by-step runbook from empty account to working production deployment.

The real OCR engine (`backend/app/services/ocr/textract_engine.py`) uses Amazon Textract's `AnalyzeDocument` with FORMS+TABLES; the ECS task role grants the necessary `textract:AnalyzeDocument` permission automatically.

## What's next (Phase 2+)

- S3 file uploads + Textract OCR for delivery receipts
- QuickBooks sync (OAuth2)
- Third-party cow software import pipeline
- Service visits (vet, nutritionist)
- Vaccinations, pregnancy checks
- Employee time & attendance, payroll integration
- React Native handheld app for in-barn entry
