output "ecr_repository_url" {
  description = "Push backend images here"
  value       = module.ecs.ecr_repository_url
}

output "ecs_cluster_name" {
  value = module.ecs.cluster_name
}

output "ecs_service_name" {
  value = module.ecs.service_name
}

output "task_definition_family" {
  value = module.ecs.task_definition_family
}

output "log_group_name" {
  value = module.ecs.log_group_name
}

output "alb_dns_name" {
  description = "ALB DNS — use this for direct backend testing"
  value       = module.ecs.alb_dns_name
}

output "frontend_bucket_name" {
  description = "S3 bucket to sync the built frontend into"
  value       = module.frontend.bucket_name
}

output "cloudfront_distribution_id" {
  description = "Pass to `aws cloudfront create-invalidation` after deploys"
  value       = module.frontend.distribution_id
}

output "cloudfront_domain_name" {
  description = "Open this in a browser"
  value       = module.frontend.distribution_domain_name
}

output "jwt_secret_arn" {
  value = module.secrets.jwt_secret_arn
}

output "db_password_secret_arn" {
  value = module.secrets.db_password_secret_arn
}

output "db_endpoint" {
  description = "Use with a bastion/session-manager port-forward for psql access"
  value       = module.database.endpoint
}
