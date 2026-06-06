# =============================================================================
# Prod environment — composes all modules into a working deployment.
# =============================================================================
# Run order:
#   1. terraform init    (configure remote backend if you have one)
#   2. terraform apply -target=module.secrets    (first, so DB can reference it)
#   3. terraform apply                            (everything else)
#
# After apply:
#   - Build & push the backend image to the ECR repo URL (CI/CD does this)
#   - Build the frontend with VITE_API_BASE pointing at /api/v1 and sync dist/
#     to the S3 bucket, then invalidate the CloudFront distribution
# =============================================================================

terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 5.70" }
    random = { source = "hashicorp/random", version = "~> 3.6" }
  }

  # Uncomment after running `terraform init` once with local state and you've
  # created the S3 bucket + DynamoDB table for remote state:
  # backend "s3" {
  #   bucket         = "dairy-prod-tfstate"
  #   key            = "prod/terraform.tfstate"
  #   region         = "us-east-1"
  #   dynamodb_table = "dairy-prod-tflock"
  #   encrypt        = true
  # }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "dairy-farm"
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}

locals {
  name_prefix = "${var.project}-${var.environment}"
  common_tags = {
    Project     = var.project
    Environment = var.environment
  }
}

# Random suffix for the globally-unique S3 frontend bucket name
resource "random_id" "bucket_suffix" {
  byte_length = 4
}

# -----------------------------------------------------------------------------
# Modules
# -----------------------------------------------------------------------------
module "secrets" {
  source                  = "../../modules/secrets"
  name_prefix             = local.name_prefix
  recovery_window_in_days = var.environment == "prod" ? 7 : 0
  tags                    = local.common_tags
}

module "network" {
  source             = "../../modules/network"
  name_prefix        = local.name_prefix
  vpc_cidr           = var.vpc_cidr
  single_nat_gateway = var.single_nat_gateway
  app_port           = var.app_port
  tags               = local.common_tags
}

module "database" {
  source = "../../modules/database"

  name_prefix          = local.name_prefix
  private_subnet_ids   = module.network.private_subnet_ids
  db_security_group_id = module.network.rds_security_group_id

  instance_class          = var.db_instance_class
  allocated_storage       = var.db_allocated_storage
  multi_az                = var.db_multi_az
  backup_retention_period = var.db_backup_retention_period
  deletion_protection     = var.db_deletion_protection

  db_password = module.secrets.db_password_value

  tags = local.common_tags
}

module "documents" {
  source = "../../modules/documents"

  name_prefix                        = local.name_prefix
  force_destroy                      = var.environment != "prod"
  noncurrent_version_expiration_days = var.documents_noncurrent_version_expiration_days

  tags = local.common_tags
}

module "ecs" {
  source = "../../modules/ecs"

  name_prefix                 = local.name_prefix
  vpc_id                      = module.network.vpc_id
  public_subnet_ids           = module.network.public_subnet_ids
  private_subnet_ids          = module.network.private_subnet_ids
  alb_security_group_id       = module.network.alb_security_group_id
  ecs_tasks_security_group_id = module.network.ecs_tasks_security_group_id

  image_tag      = var.backend_image_tag
  app_port       = var.app_port
  task_cpu       = var.task_cpu
  task_memory    = var.task_memory
  desired_count  = var.desired_count

  db_host     = module.database.address
  db_port     = module.database.port
  db_name     = module.database.db_name
  db_username = module.database.username

  jwt_secret_arn         = module.secrets.jwt_secret_arn
  db_password_secret_arn = module.secrets.db_password_secret_arn
  secret_arns            = [module.secrets.jwt_secret_arn, module.secrets.db_password_secret_arn]

  ocr_engine          = var.ocr_engine
  seed_default_owner  = var.seed_default_owner
  cors_origins        = var.cors_origins
  acm_certificate_arn = var.alb_acm_certificate_arn

  documents_bucket_name           = module.documents.bucket_name
  documents_bucket_arn            = module.documents.bucket_arn
  documents_s3_key_prefix         = var.documents_s3_key_prefix
  notification_backend            = var.notification_backend
  notification_from_email         = var.notification_from_email
  notification_default_recipients = var.notification_default_recipients

  tags = local.common_tags
}

module "frontend" {
  source = "../../modules/frontend"

  name_prefix         = local.name_prefix
  bucket_suffix       = random_id.bucket_suffix.hex
  alb_domain_name     = module.ecs.alb_dns_name
  alb_https_available = var.alb_acm_certificate_arn != ""
  acm_certificate_arn = var.cloudfront_acm_certificate_arn
  aliases             = var.cloudfront_aliases
  force_destroy       = var.environment != "prod"

  tags = local.common_tags
}
