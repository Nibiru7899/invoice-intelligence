terraform {
  required_version = ">= 1.6"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.73" # GSI key_schema blocks; lock file pins the exact build
    }
  }
  # Local state only (gitignored: *.tfstate*). One human, one dev account, torn down same day.
}

provider "aws" {
  region  = var.region
  profile = var.aws_profile

  default_tags {
    tags = {
      project = var.project
      owner   = var.owner
      ttl     = var.ttl
    }
  }
}

data "aws_caller_identity" "current" {}
