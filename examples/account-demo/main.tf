# Demo account for verifying `abt scan account` on local emulators (v0.3).
# `abt verify account` applies this to Moto or Floci on 127.0.0.1 and then scans the
# emulator with the same read-only code path a real account scan uses. Some settings are
# deliberately weak; expected.yaml lists the verdict each item should get.
# Never apply this to a real account: it creates an administrator role and open ports.

locals {
  account_id = data.aws_caller_identity.me.account_id
}

data "aws_caller_identity" "me" {}

# ---------------------------------------------------------------- IAM
resource "aws_iam_account_password_policy" "weak" {
  minimum_password_length   = 8 # 2.8 fail
  password_reuse_prevention = 5 # 2.9 fail
}

resource "aws_iam_user" "console" {
  name = "abt-demo-console"
}

resource "aws_iam_user_login_profile" "console" { # 2.10 fail: console password, no MFA
  user                    = aws_iam_user.console.name
  password_reset_required = false
}

resource "aws_iam_user_policy_attachment" "direct" { # 2.13 fail: policy on a user
  user       = aws_iam_user.console.name
  policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"
}

data "aws_iam_policy_document" "trust_account" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "AWS"
      identifiers = ["arn:aws:iam::${local.account_id}:root"]
    }
  }
}

resource "aws_iam_role" "support" {
  name               = "abt-demo-support"
  assume_role_policy = data.aws_iam_policy_document.trust_account.json
}

resource "aws_iam_role_policy_attachment" "support" { # 2.15 pass
  role       = aws_iam_role.support.name
  policy_arn = "arn:aws:iam::aws:policy/AWSSupportAccess"
}

resource "aws_iam_role" "ops" {
  name               = "abt-demo-ops"
  assume_role_policy = data.aws_iam_policy_document.trust_account.json
}

resource "aws_iam_role_policy_attachment" "ops_admin" { # 2.14 fail
  role       = aws_iam_role.ops.name
  policy_arn = "arn:aws:iam::aws:policy/AdministratorAccess"
}

# ---------------------------------------------------------------- KMS
resource "aws_kms_key" "rotated" {
  description         = "abt demo, rotation on"
  enable_key_rotation = true
}

resource "aws_kms_key" "static" { # 4.6 fail
  description = "abt demo, rotation off"
}

# ---------------------------------------------------------------- S3
resource "aws_s3_account_public_access_block" "all" { # 3.1.4 pass (account level)
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket" "data" {
  bucket = "abt-demo-data"
}

resource "aws_s3_bucket_policy" "data_tls" {
  bucket = aws_s3_bucket.data.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "DenyInsecureTransport"
      Effect    = "Deny"
      Principal = "*"
      Action    = "s3:*"
      Resource  = [aws_s3_bucket.data.arn, "${aws_s3_bucket.data.arn}/*"]
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
    }]
  })
}

resource "aws_s3_bucket" "trail" { # no TLS deny: 3.1.1 fail
  bucket = "abt-demo-trail"
}

resource "aws_s3_bucket_policy" "trail" {
  bucket = aws_s3_bucket.trail.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Principal = { Service = "cloudtrail.amazonaws.com" }, Action = "s3:GetBucketAcl",
      Resource = aws_s3_bucket.trail.arn },
      { Effect = "Allow", Principal = { Service = "cloudtrail.amazonaws.com" }, Action = "s3:PutObject",
        Resource  = "${aws_s3_bucket.trail.arn}/AWSLogs/${local.account_id}/*",
      Condition = { StringEquals = { "s3:x-amz-acl" = "bucket-owner-full-control" } } },
    ]
  })
}

resource "aws_s3_bucket" "logs" {
  bucket = "abt-demo-logs"
}

resource "aws_s3_bucket_policy" "logs" { # lets S3 server access logging deliver here
  bucket = aws_s3_bucket.logs.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow", Principal = { Service = "logging.s3.amazonaws.com" }, Action = "s3:PutObject",
      Resource  = "${aws_s3_bucket.logs.arn}/*",
      Condition = { StringEquals = { "aws:SourceAccount" = local.account_id } }
    }]
  })
}

resource "aws_s3_bucket_logging" "trail" { # 4.4 pass
  bucket        = aws_s3_bucket.trail.id
  target_bucket = aws_s3_bucket.logs.id
  target_prefix = "trail/"
  depends_on    = [aws_s3_bucket_policy.logs]
}

# ---------------------------------------------------------------- CloudTrail and Config
resource "aws_cloudtrail" "main" { # 4.1, 4.2, 4.5 pass
  name                       = "abt-demo-trail"
  s3_bucket_name             = aws_s3_bucket.trail.id
  is_multi_region_trail      = true
  enable_log_file_validation = true
  kms_key_id                 = aws_kms_key.rotated.arn
  depends_on                 = [aws_s3_bucket_policy.trail]
}

resource "aws_iam_role" "config" {
  name = "abt-demo-config"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "config.amazonaws.com" } }]
  })
}

resource "aws_config_configuration_recorder" "main" {
  name     = "default"
  role_arn = aws_iam_role.config.arn
  recording_group {
    all_supported                 = true
    include_global_resource_types = true
  }
}

resource "aws_config_delivery_channel" "main" {
  name           = "default"
  s3_bucket_name = aws_s3_bucket.logs.id
  depends_on     = [aws_config_configuration_recorder.main]
}

resource "aws_config_configuration_recorder_status" "main" { # 4.3 pass
  name       = aws_config_configuration_recorder.main.name
  is_enabled = true
  depends_on = [aws_config_delivery_channel.main]
}

# ---------------------------------------------------------------- EC2, VPC
resource "aws_ebs_encryption_by_default" "on" { # 6.1.1 pass
  enabled = true
}

resource "aws_vpc" "logged" {
  cidr_block = "10.10.0.0/16"
}

resource "aws_flow_log" "logged" {
  vpc_id               = aws_vpc.logged.id
  traffic_type         = "ALL"
  log_destination_type = "s3"
  log_destination      = aws_s3_bucket.logs.arn
}

resource "aws_vpc" "unlogged" { # 4.7 fail
  cidr_block = "10.20.0.0/16"
}

resource "aws_security_group" "ssh_open" { # 6.3 fail
  name   = "abt-demo-ssh-open"
  vpc_id = aws_vpc.unlogged.id
  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_security_group" "rdp_v6" { # 6.4 fail
  name   = "abt-demo-rdp-v6"
  vpc_id = aws_vpc.unlogged.id
  ingress {
    from_port        = 3389
    to_port          = 3389
    protocol         = "tcp"
    ipv6_cidr_blocks = ["::/0"]
  }
}

resource "aws_security_group" "web" {
  name   = "abt-demo-web"
  vpc_id = aws_vpc.logged.id
  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_default_security_group" "logged" { # rules removed in this VPC; others keep theirs (6.5 fail)
  vpc_id = aws_vpc.logged.id
}

resource "aws_subnet" "logged" {
  vpc_id     = aws_vpc.logged.id
  cidr_block = "10.10.1.0/24"
}

resource "aws_instance" "legacy" { # 2.16 fail (no profile), 6.7 fail (IMDSv1 allowed)
  ami           = "ami-0abcdef1234567890"
  instance_type = "t3.micro"
  subnet_id     = aws_subnet.logged.id
  metadata_options {
    http_tokens = "optional"
  }
}

# ---------------------------------------------------------------- EFS
resource "aws_efs_file_system" "plain" { # 3.3.1 fail
  creation_token = "abt-demo-plain"
  encrypted      = false
}
