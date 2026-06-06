# AWS deployment runbook

This document is the exact sequence to take the dairy-farm app from an empty AWS account to a working production deployment. Every command is copy-pasteable; placeholders are wrapped in `<angle-brackets>`.

## What you end up with

```
              ┌─────────────────────────────────────────┐
   browser ──→│  CloudFront                             │
              │   /*      → S3 (Vite SPA)               │
              │   /api/*  → ALB → ECS Fargate (FastAPI) │
              └─────────────────────────────────────────┘
                                  │
                                  ├──→ RDS Postgres (private subnets)
                                  ├──→ Secrets Manager (JWT, DB password)
                                  └──→ Textract (real OCR)
```

Three deploy surfaces:

1. **Infrastructure** — managed by Terraform in `infra/terraform/envs/prod`
2. **Backend image** — built by GitHub Actions, pushed to ECR, rolled onto ECS
3. **Frontend bundle** — built by GitHub Actions, synced to S3, CloudFront invalidated

You do step 1 by hand the first time, then everything else is automated through `main`-branch pushes.

---

## 0. Prerequisites

On your laptop:

- AWS CLI v2, authenticated to the target account (`aws sts get-caller-identity` should work)
- Terraform 1.9+ (`terraform version`)
- Docker (only needed if you want to test image builds locally; CI handles deploy builds)
- `jq`

In the AWS account:

- An IAM user/role with `AdministratorAccess` (or equivalent) for the bootstrap below. Production deploys use a least-privilege role created in step 2.

Decide up front:

| Choice | Default | Notes |
|---|---|---|
| Region | `us-east-1` | If you pick another region, CloudFront still requires the CloudFront ACM cert to live in `us-east-1`. |
| Project name | `dairy` | Becomes the prefix on every resource: `dairy-prod-vpc`, etc. |
| Environment | `prod` | You can stand up `staging` later by copying `envs/prod` to `envs/staging`. |

---

## 1. Bootstrap: remote state + lock table (one-time, per account)

Terraform state holds secrets in plaintext. Store it in S3 with versioning + encryption, and use DynamoDB for state locking so two concurrent applies don't corrupt it.

```bash
REGION=us-east-1
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
STATE_BUCKET="dairy-prod-tfstate-${ACCOUNT_ID}"
LOCK_TABLE="dairy-prod-tflock"

# State bucket
aws s3api create-bucket \
  --bucket "$STATE_BUCKET" \
  --region "$REGION" \
  $( [ "$REGION" != "us-east-1" ] && echo "--create-bucket-configuration LocationConstraint=$REGION" )

aws s3api put-bucket-versioning \
  --bucket "$STATE_BUCKET" \
  --versioning-configuration Status=Enabled

aws s3api put-bucket-encryption \
  --bucket "$STATE_BUCKET" \
  --server-side-encryption-configuration \
  '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'

aws s3api put-public-access-block \
  --bucket "$STATE_BUCKET" \
  --public-access-block-configuration \
  "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true"

# Lock table
aws dynamodb create-table \
  --table-name "$LOCK_TABLE" \
  --attribute-definitions AttributeName=LockID,AttributeType=S \
  --key-schema AttributeName=LockID,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST \
  --region "$REGION"
```

Then uncomment the `backend "s3"` block in `infra/terraform/envs/prod/main.tf` and update its `bucket` value to match `$STATE_BUCKET`.

---

## 2. Create the GitHub Actions OIDC role

This role lets GitHub Actions call AWS without long-lived secrets. It's used by both the deploy workflow and the Terraform workflow.

**One-time per account:** register GitHub's OIDC provider.

```bash
aws iam create-open-id-connect-provider \
  --url https://token.actions.githubusercontent.com \
  --client-id-list sts.amazonaws.com \
  --thumbprint-list 6938fd4d98bab03faadb97b34396831e3780aea1 \
    1c58a3a8518e8759bf075b76b750d4f2df264fcd
```

(The thumbprints come from GitHub's docs and may have rotated — verify at <https://docs.github.com/en/actions/deployment/security-hardening-your-deployments/configuring-openid-connect-in-amazon-web-services> if creation fails.)

**Per repo:** create a deploy role that the workflows can assume. Replace `<github-org>/<repo>` with yours:

```bash
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
cat > trust.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": {
      "Federated": "arn:aws:iam::${ACCOUNT_ID}:oidc-provider/token.actions.githubusercontent.com"
    },
    "Action": "sts:AssumeRoleWithWebIdentity",
    "Condition": {
      "StringEquals": {
        "token.actions.githubusercontent.com:aud": "sts.amazonaws.com"
      },
      "StringLike": {
        "token.actions.githubusercontent.com:sub": "repo:<github-org>/<repo>:*"
      }
    }
  }]
}
EOF

aws iam create-role \
  --role-name dairy-prod-github-deploy \
  --assume-role-policy-document file://trust.json
```

For the first apply, attach `AdministratorAccess` to get going:

```bash
aws iam attach-role-policy \
  --role-name dairy-prod-github-deploy \
  --policy-arn arn:aws:iam::aws:policy/AdministratorAccess
```

After the first successful apply, **replace** this with a tighter policy — see [Hardening the deploy role](#hardening-the-deploy-role) at the bottom.

---

## 3. First Terraform apply

```bash
cd infra/terraform/envs/prod
cp terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars — at minimum review aws_region, db_instance_class, cors_origins
```

```bash
terraform init
terraform plan -out tfplan
terraform apply tfplan
```

Expect ~10-15 minutes — most of that is RDS provisioning.

Save the outputs; you'll need several of them:

```bash
terraform output
```

Specifically note:

| Output | What you do with it |
|---|---|
| `ecr_repository_url` | Use as `ECR_REPOSITORY` value in GitHub Variables |
| `ecs_cluster_name`, `ecs_service_name`, `task_definition_family` | Same, as `ECS_CLUSTER`, `ECS_SERVICE`, `ECS_TASK_FAMILY` |
| `frontend_bucket_name` | `S3_FRONTEND_BUCKET` |
| `cloudfront_distribution_id` | `CLOUDFRONT_DISTRIBUTION_ID` |
| `cloudfront_domain_name` | The URL users will visit |
| `alb_dns_name` | For initial backend testing before CloudFront is in front |

At this point ECS is running but **the service has no image to pull yet** — `desired_count` tasks are failing to start with `CannotPullContainerError`. That's expected. Continue.

---

## 4. Configure GitHub repo

In repo Settings → Secrets and variables → Actions → **Variables** tab (not Secrets — these aren't sensitive):

| Name | Value |
|---|---|
| `AWS_REGION` | `us-east-1` (or whatever you picked) |
| `AWS_DEPLOY_ROLE_ARN` | `arn:aws:iam::<account-id>:role/dairy-prod-github-deploy` |
| `ECR_REPOSITORY` | from `terraform output ecr_repository_url`, last path segment only (e.g. `dairy-prod-backend`) |
| `ECS_CLUSTER` | from output |
| `ECS_SERVICE` | from output |
| `ECS_TASK_FAMILY` | from output |
| `S3_FRONTEND_BUCKET` | from output |
| `CLOUDFRONT_DISTRIBUTION_ID` | from output |

Also recommended: in Settings → Environments, create a `production` environment and add yourself as a required reviewer. The `terraform apply` workflow and the deploy jobs both reference this environment.

---

## 5. First backend deploy

Push to `main` (or trigger the Deploy workflow manually with `deploy_backend=true`):

```bash
git add . && git commit -m "Initial deploy" && git push origin main
```

The `deploy.yml` workflow will:

1. Build the backend image
2. Push it to ECR with two tags: the 12-char git SHA and `latest`
3. Pull the current task definition, swap in the new image reference, register a new revision
4. Update the ECS service to the new revision and wait until the rolling deploy stabilises
5. Probe `/health` through the ALB

Watch the run in the GitHub Actions tab. First deploy usually takes 8-12 minutes because the container runs `alembic upgrade head` (creating all tables) and the seed script on startup before serving traffic.

**Sanity-check directly via the ALB** while CloudFront is propagating:

```bash
ALB=$(terraform -chdir=infra/terraform/envs/prod output -raw alb_dns_name)
curl "http://$ALB/health"
# {"status":"ok"}

curl -X POST "http://$ALB/api/v1/auth/login" \
  -H "Content-Type: application/json" \
  -d '{"email":"owner@example.com","password":"changeme123"}'
# {"access_token":"...","token_type":"bearer"}
```

If the second one fails, the seed script didn't run (or `SEED_DEFAULT_OWNER=false`). See [Troubleshooting](#troubleshooting).

---

## 6. First frontend deploy

The same `main`-branch push will have also kicked off the frontend job. It:

1. Builds with `VITE_API_BASE=/api/v1` (so the SPA hits same-origin /api/* which CloudFront routes to the ALB)
2. Syncs hashed bundles to S3 with a 1-year `immutable` cache
3. Uploads `index.html` last with `no-cache` (so users get fresh HTML and the new bundle hashes)
4. Invalidates `/*` on CloudFront and waits for completion

Once it finishes, visit the CloudFront URL:

```bash
terraform -chdir=infra/terraform/envs/prod output -raw cloudfront_domain_name
# d111111abcdef8.cloudfront.net
```

Log in with the seeded `owner@example.com` / `changeme123` and **change the password immediately** via the API:

```bash
# TODO: use the UI once a password-change screen exists; for now via API.
```

---

## 7. Lock down the deployment

These should happen on day one, before there's real data in the system.

### Tighten `cors_origins`

In `terraform.tfvars`, change `cors_origins` from `["*"]` to your actual frontend URL:

```hcl
cors_origins = "[\"https://d111111abcdef8.cloudfront.net\"]"
```

Then `terraform apply`. ECS will roll the service to pick up the new env var.

### Disable `SEED_DEFAULT_OWNER`

After your first real owner user exists, set `seed_default_owner = false` in `terraform.tfvars` and `terraform apply`. Future deploys will stop trying to re-create the default account.

### Add HTTPS (recommended before going public)

1. Request an ACM cert in your target region for the ALB domain (or wildcard) AND a separate cert **in `us-east-1`** for CloudFront. The CloudFront cert region is non-negotiable — even if the rest of your stack lives elsewhere.
2. Add both ARNs and any DNS aliases to `terraform.tfvars`:
   ```hcl
   alb_acm_certificate_arn        = "arn:aws:acm:us-east-1:...:certificate/..."
   cloudfront_acm_certificate_arn = "arn:aws:acm:us-east-1:...:certificate/..."
   cloudfront_aliases             = ["app.example.com"]
   ```
3. `terraform apply`. The ALB picks up an HTTPS listener and HTTP→HTTPS redirect; CloudFront switches to your custom domain and certificate.
4. Point your DNS (`app.example.com` CNAME → `cloudfront_domain_name`).

### Switch from `mock` to real Textract

If you didn't already set `ocr_engine = "textract"` in step 3, do it now and `terraform apply`. The task role created by the ECS module already has `textract:AnalyzeDocument` permission, so it just works — but check the **Textract pricing page** first; AnalyzeDocument with FORMS+TABLES is meaningfully more expensive than plain text detection.

### Enable RDS Multi-AZ and longer backups for prod

```hcl
db_multi_az                = true
db_backup_retention_period = 30
```

`terraform apply`. The first Multi-AZ conversion involves a short replication catch-up window — usually no downtime, but expect ~5 min of degraded write performance.

---

## Day 2: routine operations

### Deploy a code change

```bash
git push origin main
```

That's it. The `Deploy` workflow detects whether `backend/` or `frontend/` changed and only deploys the affected surface.

### Manually trigger a deploy

GitHub → Actions → "Deploy" → "Run workflow" — toggle the checkboxes for what to deploy.

### Roll back the backend

```bash
# List recent task definition revisions
aws ecs list-task-definitions --family-prefix dairy-prod-backend --sort DESC --max-items 5

# Roll back to a specific revision
aws ecs update-service \
  --cluster dairy-prod-cluster \
  --service dairy-prod-backend \
  --task-definition dairy-prod-backend:42 \
  --force-new-deployment
```

The image is still in ECR under its SHA tag if you ever need to reproduce a specific build locally.

### Roll back the frontend

S3 versioning is on, so:

```bash
# Find the previous version of index.html
aws s3api list-object-versions \
  --bucket "$S3_FRONTEND_BUCKET" \
  --prefix index.html \
  --max-items 5

# Restore it
aws s3api copy-object \
  --bucket "$S3_FRONTEND_BUCKET" \
  --copy-source "$S3_FRONTEND_BUCKET/index.html?versionId=<prev-version-id>" \
  --key index.html \
  --metadata-directive REPLACE \
  --cache-control "public,max-age=0,must-revalidate"

# Invalidate
aws cloudfront create-invalidation \
  --distribution-id "$CLOUDFRONT_DISTRIBUTION_ID" \
  --paths "/index.html"
```

For asset files (the hashed ones with `*.js`, `*.css` etc), they're never overwritten so old bundles remain reachable — the previous index.html just points at them.

### Open a shell on a running task (for debugging)

`enable_execute_command = true` is set on the service. Find a task ID:

```bash
TASK_ARN=$(aws ecs list-tasks \
  --cluster dairy-prod-cluster \
  --service-name dairy-prod-backend \
  --query 'taskArns[0]' --output text)

aws ecs execute-command \
  --cluster dairy-prod-cluster \
  --task "$TASK_ARN" \
  --container backend \
  --interactive \
  --command "/bin/sh"
```

You'll need the [Session Manager plugin](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-working-with-install-plugin.html) installed locally.

### Connect to RDS

The DB is in private subnets with no public access. Two options:

**EC2 jump host** — spin up a tiny EC2 instance in a public subnet with Session Manager and use `aws ssm start-session --target <instance-id> --document-name AWS-StartPortForwardingSessionToRemoteHost`.

**Run a one-off ECS task with `aws ecs execute-command`** — the ECS task SG can already reach RDS:

```bash
aws ecs execute-command \
  --cluster dairy-prod-cluster --task "$TASK_ARN" \
  --container backend --interactive \
  --command "bash -lc 'apt-get install -y postgresql-client && \
    PGPASSWORD=\"\$DB_PASSWORD\" psql -h $DB_HOST -U dairy dairy'"
```

(`DB_PASSWORD` is already injected into the task as an env var, and `$DB_HOST` comes from the DATABASE_URL the container constructed at startup.)

### View backend logs

```bash
aws logs tail /ecs/dairy-prod-backend --follow
```

Or via the CloudWatch console → Log groups → `/ecs/dairy-prod-backend`.

### Rotate a secret

```bash
# Generate new value (example for JWT)
NEW=$(openssl rand -hex 32)

aws secretsmanager put-secret-value \
  --secret-id dairy-prod/jwt-secret-key \
  --secret-string "$NEW"

# Force ECS to relaunch tasks so they pick it up
aws ecs update-service \
  --cluster dairy-prod-cluster \
  --service dairy-prod-backend \
  --force-new-deployment
```

Rotating the JWT secret invalidates every active session — users will need to log in again.

---

## Troubleshooting

### ECS tasks won't start: `ResourceInitializationError: failed to fetch secret`
The task execution role is missing permission for one of the secret ARNs. Check `aws_iam_role_policy.task_execution_secrets` and confirm `var.secret_arns` in the ECS module includes every secret in the task definition's `secrets` array.

### Tasks come up healthy but `/health` returns 502 through the ALB
Target group health checks failing. Most likely cause: the container started but `alembic upgrade head` is taking too long. The task health check has a 60s `startPeriod`; if your migration runs longer, bump it or run migrations as a separate one-off task.

### Login returns 401 with the seeded credentials
`SEED_DEFAULT_OWNER` was `false` on the first boot, so the seed script didn't insert the owner. Either set it to true and redeploy (it's idempotent — won't duplicate if the user already exists), or create a user manually by execing into a task and running:
```bash
python -c "from app.db.seed import seed; seed()"
```

### Frontend loads but every API call is 403 / CORS-blocked
Your `cors_origins` doesn't include the CloudFront URL. Update `terraform.tfvars` and apply. Remember the value is a JSON-array *string*: `"[\"https://...\"]"`.

### CloudFront serves the SPA but `/api/*` returns S3's NoSuchKey XML
The ordered cache behavior for `/api/*` isn't matching. Confirm the path pattern is exactly `/api/*` (with a leading slash, no trailing slash) and that the ALB origin's `origin_protocol_policy` matches whether the ALB has an HTTPS listener.

### Textract returns "AccessDenied" in CloudWatch logs
The task role is missing `textract:AnalyzeDocument` for the region. The ECS module attaches this by default — confirm with `aws iam list-role-policies --role-name dairy-prod-task` and that the task is running in a region where Textract is available.

### `terraform apply` errors with "InvalidParameterValue: Cannot find version 15.X for postgres"
RDS regularly removes minor versions. Look up the latest available with `aws rds describe-db-engine-versions --engine postgres --query 'DBEngineVersions[].EngineVersion' --output text` and set `db_engine_version` (you'll need to expose it in `envs/prod/variables.tf` if not already).

---

## Hardening the deploy role

The bootstrap `AdministratorAccess` policy is too broad for ongoing use. Once everything works, swap to a scoped policy. A reasonable minimum:

- ECR: `ecr:GetAuthorizationToken`, `ecr:BatchGetImage`, `ecr:BatchCheckLayerAvailability`, `ecr:GetDownloadUrlForLayer`, `ecr:PutImage`, `ecr:InitiateLayerUpload`, `ecr:UploadLayerPart`, `ecr:CompleteLayerUpload` on the backend repo only
- ECS: `ecs:DescribeTaskDefinition`, `ecs:RegisterTaskDefinition`, `ecs:UpdateService`, `ecs:DescribeServices` on the prod cluster only
- IAM: `iam:PassRole` only on the task and execution role ARNs
- S3: `s3:PutObject`, `s3:DeleteObject`, `s3:ListBucket` on the frontend bucket only
- CloudFront: `cloudfront:CreateInvalidation`, `cloudfront:GetInvalidation` on the distribution
- ELB: `elasticloadbalancing:DescribeLoadBalancers` (used by the health probe step)

The Terraform workflow needs broader perms — keep that one scoped to the Terraform state bucket plus full read on everything it manages.

---

## Cost rough order of magnitude

US East prices, fairly conservative defaults; check the current AWS pricing pages before quoting numbers internally.

| Component | Approx. monthly |
|---|---|
| NAT gateways (2× HA) | $66 — set `single_nat_gateway = true` while testing to halve this |
| ALB | $20 |
| ECS Fargate (2× 0.5 vCPU, 1 GB, 24/7) | $30 |
| RDS db.t4g.micro, 20 GB gp3, single-AZ | $15 |
| RDS Multi-AZ (when enabled) | adds ~$15 |
| CloudFront | usage-based, typically <$5 for small traffic |
| S3 + ECR storage | <$2 |
| CloudWatch logs (30-day retention) | $1-3 |
| Secrets Manager (2 secrets) | $0.80 |
| **Textract** | $1.50 per 1000 pages for FORMS+TABLES — budget this against your scan volume separately |

Floor for a 2-AZ HA setup is around **$140-150/mo** before Textract. The cheap-mode (`single_nat_gateway=true`, `db_multi_az=false`) lands closer to $80/mo.
