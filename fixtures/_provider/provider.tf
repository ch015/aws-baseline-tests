# Shared provider block for every fixture. `abt fixtures plan` copies it next to each
# fixture's main.tf. Credentials come from the isolated environment (src/abt/guard.py):
# fake values only. Every endpoint points at a closed loopback port, and the provider
# never validates credentials, so planning cannot reach AWS.
terraform {
  required_version = "= 1.13.10"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "= 6.74.0"
    }
  }
}

provider "aws" {
  region                      = "us-east-1"
  skip_credentials_validation = true
  skip_requesting_account_id  = true
  skip_metadata_api_check     = true
  skip_region_validation      = true

  endpoints {
    ec2       = "http://127.0.0.1:9"
    efs       = "http://127.0.0.1:9"
    iam       = "http://127.0.0.1:9"
    kms       = "http://127.0.0.1:9"
    rds       = "http://127.0.0.1:9"
    s3        = "http://127.0.0.1:9"
    s3control = "http://127.0.0.1:9"
    sts       = "http://127.0.0.1:9"
  }
}
