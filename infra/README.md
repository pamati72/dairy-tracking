# Infrastructure

Terraform configuration for the dairy-farm app's AWS deployment.

## Layout

```
terraform/
  modules/
    network/     VPC, subnets, NAT, security groups
    database/    RDS for PostgreSQL
    ecs/         ECR, ECS cluster/service, ALB, IAM (incl. Textract perms)
    frontend/    S3 + CloudFront with /api/* → ALB and /* → S3
    secrets/     Secrets Manager entries (JWT key, DB password)
  envs/
    prod/        Production composition that wires the modules together
```

## Quick start

See [`docs/aws-deploy.md`](../docs/aws-deploy.md) for the full runbook. The short version:

```bash
cd terraform/envs/prod
cp terraform.tfvars.example terraform.tfvars
# edit terraform.tfvars
terraform init
terraform apply
```

## Per-module notes

- **network** — `single_nat_gateway=true` for cost savings during testing. Set false for prod.
- **database** — `db.t4g.micro` is fine to start. `deletion_protection=true` by default; `terraform destroy` will refuse unless you flip it off first.
- **ecs** — Migrations run as part of the container's startup command (`alembic upgrade head && python -m app.db.seed && uvicorn …`). The `lifecycle.ignore_changes = [task_definition, desired_count]` block means GitHub Actions can update the image tag without Terraform fighting it back.
- **frontend** — Uses CloudFront Origin Access Control (the modern replacement for OAI). The CloudFront ACM cert *must* live in `us-east-1` regardless of where the rest of your infra is.
- **secrets** — Recovery window is 0 days for non-prod (so `terraform destroy` actually removes secrets), 7 days for prod. Bump higher manually in production if you want a longer undo window.

## Adding a staging environment

```bash
cp -r terraform/envs/prod terraform/envs/staging
# edit terraform/envs/staging/main.tf — change `environment = "prod"` to `"staging"`
# edit terraform/envs/staging/terraform.tfvars — different sizes, deletion_protection=false, etc.
cd terraform/envs/staging
terraform init
terraform apply
```
