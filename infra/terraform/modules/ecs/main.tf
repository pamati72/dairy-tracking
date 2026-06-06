# =============================================================================
# ECS module: cluster, Fargate service, task definition, ALB, ECR repo, IAM
# =============================================================================
# Wiring:
#   ECR repo holds the backend image
#   ECS cluster + Fargate service runs N tasks
#   Each task pulls JWT_SECRET_KEY + DB_PASSWORD from Secrets Manager
#   ALB sits in public subnets, forwards :80/:443 → target group → tasks
#   Optional ACM cert enables HTTPS + automatic HTTP→HTTPS redirect
#   Task role gets textract:AnalyzeDocument (the real OCR engine needs this)
# =============================================================================

terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.70" }
  }
}

data "aws_region" "current" {}
data "aws_caller_identity" "current" {}

# -----------------------------------------------------------------------------
# ECR
# -----------------------------------------------------------------------------
resource "aws_ecr_repository" "backend" {
  name                 = "${var.name_prefix}-backend"
  image_tag_mutability = "MUTABLE"
  image_scanning_configuration { scan_on_push = true }
  encryption_configuration { encryption_type = "AES256" }
  tags = var.tags
}

resource "aws_ecr_lifecycle_policy" "backend" {
  repository = aws_ecr_repository.backend.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep last 20 images"
      selection = {
        tagStatus   = "any"
        countType   = "imageCountMoreThan"
        countNumber = 20
      }
      action = { type = "expire" }
    }]
  })
}

# -----------------------------------------------------------------------------
# CloudWatch log group
# -----------------------------------------------------------------------------
resource "aws_cloudwatch_log_group" "backend" {
  name              = "/ecs/${var.name_prefix}-backend"
  retention_in_days = var.log_retention_days
  tags              = var.tags
}

# -----------------------------------------------------------------------------
# IAM: task execution role (pulls image, writes logs, reads secrets at startup)
# -----------------------------------------------------------------------------
data "aws_iam_policy_document" "ecs_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "task_execution" {
  name               = "${var.name_prefix}-task-execution"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
  tags               = var.tags
}

resource "aws_iam_role_policy_attachment" "task_execution_managed" {
  role       = aws_iam_role.task_execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

# Allow reading our specific secrets
resource "aws_iam_role_policy" "task_execution_secrets" {
  name = "${var.name_prefix}-task-execution-secrets"
  role = aws_iam_role.task_execution.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = var.secret_arns
    }]
  })
}

# -----------------------------------------------------------------------------
# IAM: task role (what the *application* can call at runtime)
# Includes Textract for the real OCR engine.
# -----------------------------------------------------------------------------
resource "aws_iam_role" "task" {
  name               = "${var.name_prefix}-task"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
  tags               = var.tags
}

resource "aws_iam_role_policy" "task_textract" {
  name = "${var.name_prefix}-task-textract"
  role = aws_iam_role.task.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "textract:AnalyzeDocument",
        "textract:DetectDocumentText",
      ]
      Resource = "*" # Textract IAM does not support resource-level restrictions
    }]
  })
}

# Read/write access to the documents bucket, scoped to the configured prefix
# so the same bucket could host other prefixes safely.
resource "aws_iam_role_policy" "task_documents_s3" {
  name = "${var.name_prefix}-task-documents-s3"
  role = aws_iam_role.task.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:PutObject",
          "s3:GetObject",
          "s3:DeleteObject",
        ]
        Resource = "${var.documents_bucket_arn}/${var.documents_s3_key_prefix}*"
      },
      {
        Effect = "Allow"
        Action = [
          "s3:ListBucket",
        ]
        Resource = var.documents_bucket_arn
        Condition = {
          StringLike = {
            "s3:prefix" = ["${var.documents_s3_key_prefix}*"]
          }
        }
      },
    ]
  })
}

# SES for payment-due email notifications. Resource = "*" because SES
# permissions are commonly granted at the identity level (the From: address),
# which we don't manage in this module; tighten further if you want to
# restrict by specific verified identities.
resource "aws_iam_role_policy" "task_ses" {
  count = var.notification_backend == "ses" ? 1 : 0
  name  = "${var.name_prefix}-task-ses"
  role  = aws_iam_role.task.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "ses:SendEmail",
        "ses:SendRawEmail",
      ]
      Resource = "*"
    }]
  })
}

# -----------------------------------------------------------------------------
# ALB
# -----------------------------------------------------------------------------
resource "aws_lb" "this" {
  name               = "${var.name_prefix}-alb"
  internal           = false
  load_balancer_type = "application"
  security_groups    = [var.alb_security_group_id]
  subnets            = var.public_subnet_ids
  idle_timeout       = 60
  tags               = var.tags
}

resource "aws_lb_target_group" "backend" {
  name        = "${var.name_prefix}-backend-tg"
  port        = var.app_port
  protocol    = "HTTP"
  vpc_id      = var.vpc_id
  target_type = "ip"

  health_check {
    path                = "/health"
    healthy_threshold   = 2
    unhealthy_threshold = 3
    interval            = 30
    timeout             = 5
    matcher             = "200"
  }

  deregistration_delay = 30
  tags                 = var.tags
}

# HTTP listener: redirects to HTTPS when a cert is present, otherwise serves directly.
resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.this.arn
  port              = 80
  protocol          = "HTTP"

  dynamic "default_action" {
    for_each = var.acm_certificate_arn == "" ? [1] : []
    content {
      type             = "forward"
      target_group_arn = aws_lb_target_group.backend.arn
    }
  }

  dynamic "default_action" {
    for_each = var.acm_certificate_arn == "" ? [] : [1]
    content {
      type = "redirect"
      redirect {
        port        = "443"
        protocol    = "HTTPS"
        status_code = "HTTP_301"
      }
    }
  }
}

resource "aws_lb_listener" "https" {
  count             = var.acm_certificate_arn == "" ? 0 : 1
  load_balancer_arn = aws_lb.this.arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = var.acm_certificate_arn

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.backend.arn
  }
}

# -----------------------------------------------------------------------------
# ECS cluster + service
# -----------------------------------------------------------------------------
resource "aws_ecs_cluster" "this" {
  name = "${var.name_prefix}-cluster"

  setting {
    name  = "containerInsights"
    value = "enabled"
  }
  tags = var.tags
}

resource "aws_ecs_cluster_capacity_providers" "this" {
  cluster_name       = aws_ecs_cluster.this.name
  capacity_providers = ["FARGATE", "FARGATE_SPOT"]

  default_capacity_provider_strategy {
    capacity_provider = "FARGATE"
    weight            = 1
  }
}

locals {
  # DATABASE_URL is assembled with the password fetched from Secrets Manager
  # via the special ${DB_PASSWORD} placeholder which the container resolves at
  # startup using the SECRETS-injected env var.
  #
  # The container command (below) runs:
  #   1. alembic upgrade head     — migrations
  #   2. python -m app.db.seed    — first-run seed (idempotent)
  #   3. uvicorn ...              — the actual server
  container_command = [
    "sh", "-c",
    "export DATABASE_URL=\"postgresql+psycopg://${var.db_username}:$${DB_PASSWORD}@${var.db_host}:${var.db_port}/${var.db_name}\" && alembic upgrade head && python -m app.db.seed && exec uvicorn app.main:app --host 0.0.0.0 --port ${var.app_port}"
  ]
}

resource "aws_ecs_task_definition" "backend" {
  family                   = "${var.name_prefix}-backend"
  cpu                      = var.task_cpu
  memory                   = var.task_memory
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  execution_role_arn       = aws_iam_role.task_execution.arn
  task_role_arn            = aws_iam_role.task.arn

  container_definitions = jsonencode([{
    name      = "backend"
    image     = "${aws_ecr_repository.backend.repository_url}:${var.image_tag}"
    essential = true
    command   = local.container_command

    portMappings = [{
      containerPort = var.app_port
      protocol      = "tcp"
    }]

    environment = [
      { name = "AWS_REGION", value = data.aws_region.current.name },
      { name = "JWT_ALGORITHM", value = "HS256" },
      { name = "JWT_EXPIRE_MINUTES", value = "1440" },
      { name = "OCR_ENGINE", value = var.ocr_engine },
      { name = "SEED_DEFAULT_OWNER", value = tostring(var.seed_default_owner) },
      { name = "CORS_ORIGINS", value = var.cors_origins },
      { name = "PROJECT_NAME", value = "Dairy Farm Tracking API" },
      # Documents (AP workflow)
      { name = "DOCUMENT_STORAGE_BACKEND", value = "s3" },
      { name = "DOCUMENT_S3_BUCKET", value = var.documents_bucket_name },
      { name = "DOCUMENT_S3_KEY_PREFIX", value = var.documents_s3_key_prefix },
      # Notifications
      { name = "NOTIFICATION_BACKEND", value = var.notification_backend },
      { name = "NOTIFICATION_FROM_EMAIL", value = var.notification_from_email },
      { name = "NOTIFICATION_DEFAULT_RECIPIENTS", value = var.notification_default_recipients },
    ]

    secrets = [
      { name = "JWT_SECRET_KEY", valueFrom = var.jwt_secret_arn },
      { name = "DB_PASSWORD", valueFrom = var.db_password_secret_arn },
    ]

    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.backend.name
        awslogs-region        = data.aws_region.current.name
        awslogs-stream-prefix = "backend"
      }
    }

    healthCheck = {
      command     = ["CMD-SHELL", "curl -fsS http://localhost:${var.app_port}/health || exit 1"]
      interval    = 30
      timeout     = 5
      retries     = 3
      startPeriod = 60
    }
  }])

  tags = var.tags
}

resource "aws_ecs_service" "backend" {
  name            = "${var.name_prefix}-backend"
  cluster         = aws_ecs_cluster.this.id
  task_definition = aws_ecs_task_definition.backend.arn
  desired_count   = var.desired_count
  launch_type     = "FARGATE"

  # Allow CI/CD to update the image tag externally without TF wanting to revert it.
  # If you don't use external deploys, remove the ignore_changes block.
  lifecycle {
    ignore_changes = [task_definition, desired_count]
  }

  network_configuration {
    subnets          = var.private_subnet_ids
    security_groups  = [var.ecs_tasks_security_group_id]
    assign_public_ip = false
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.backend.arn
    container_name   = "backend"
    container_port   = var.app_port
  }

  deployment_minimum_healthy_percent = 50
  deployment_maximum_percent         = 200
  health_check_grace_period_seconds  = 120
  enable_execute_command             = true # allows `aws ecs execute-command` for debugging

  depends_on = [aws_lb_listener.http]
  tags       = var.tags
}
