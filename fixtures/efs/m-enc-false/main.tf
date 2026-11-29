# Synthetic fixture for aws-baseline-tests. Planned only, never applied to a real account.
resource "aws_efs_file_system" "data" {
  creation_token = "abt-data"
  encrypted      = false
}
