# Synthetic fixture for aws-baseline-tests. Planned only, never applied to a real account.
resource "aws_kms_key" "efs" {
  description             = "abt fixture key"
  deletion_window_in_days = 7
  enable_key_rotation     = true
}

resource "aws_efs_file_system" "data" {
  creation_token = "abt-data"
  encrypted      = true
  kms_key_id     = aws_kms_key.efs.arn
}
