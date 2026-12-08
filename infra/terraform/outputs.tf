output "bucket_name" {
  description = "Upload bucket. Put receipts under incoming/ (optional metadata: x-amz-meta-claimed)."
  value       = aws_s3_bucket.uploads.bucket
}

output "queue_url" {
  description = "Ingest SQS queue URL."
  value       = aws_sqs_queue.ingest.url
}

output "dlq_url" {
  description = "Dead-letter queue URL (alarmed when not empty)."
  value       = aws_sqs_queue.dlq.url
}

output "ecr_repository_url" {
  description = "ECR repository URL that `make deploy` pushes the worker image to."
  value       = aws_ecr_repository.worker.repository_url
}

output "function_name" {
  description = "Worker Lambda function name."
  value       = aws_lambda_function.worker.function_name
}
