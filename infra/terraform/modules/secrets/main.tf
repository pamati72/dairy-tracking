# =============================================================================
# Secrets module: Secrets Manager entries for the backend
# =============================================================================
# Creates two secrets:
#   - <prefix>/jwt-secret-key   : random 64-byte hex, mounted as JWT_SECRET_KEY
#   - <prefix>/db-password      : the master DB password (consumed by the
#                                 database module to set the RDS master_password,
#                                 and by ECS to construct DATABASE_URL)
#
# The DATABASE_URL itself is assembled by the ECS task at runtime using a
# template populated with the DB host (passed in non-sensitively) and the
# password fetched from Secrets Manager. See ecs module.
# =============================================================================

terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 5.70" }
    random = { source = "hashicorp/random", version = "~> 3.6" }
  }
}

resource "random_password" "jwt" {
  length  = 64
  special = false
}

resource "random_password" "db" {
  length  = 32
  special = false # keep simple to avoid URL-encoding pain in DATABASE_URL
}

resource "aws_secretsmanager_secret" "jwt" {
  name        = "${var.name_prefix}/jwt-secret-key"
  description = "JWT signing key for the dairy-farm backend"
  # 0 = delete immediately on destroy; convenient for non-prod. Bump to 7+ in prod.
  recovery_window_in_days = var.recovery_window_in_days
  tags                    = var.tags
}

resource "aws_secretsmanager_secret_version" "jwt" {
  secret_id     = aws_secretsmanager_secret.jwt.id
  secret_string = random_password.jwt.result
}

resource "aws_secretsmanager_secret" "db_password" {
  name                    = "${var.name_prefix}/db-password"
  description             = "RDS master password for the dairy-farm Postgres instance"
  recovery_window_in_days = var.recovery_window_in_days
  tags                    = var.tags
}

resource "aws_secretsmanager_secret_version" "db_password" {
  secret_id     = aws_secretsmanager_secret.db_password.id
  secret_string = random_password.db.result
}
