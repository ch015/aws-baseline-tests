# Synthetic fixture for aws-baseline-tests. Planned only, never applied to a real account.
resource "aws_iam_group" "dev" {
  name = "abt-dev"
}

resource "aws_iam_group_policy" "dev_inline" {
  name  = "abt-dev-get-objects"
  group = aws_iam_group.dev.name
  policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "s3:GetObject", Resource = "*" }]
  })
}

resource "aws_iam_user" "alice" {
  name = "abt-alice"
}

resource "aws_iam_group_membership" "dev" {
  name  = "abt-dev-members"
  group = aws_iam_group.dev.name
  users = [aws_iam_user.alice.name]
}

resource "aws_iam_role" "app" {
  name               = "abt-app"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "ec2.amazonaws.com" } }]
  })
}

resource "aws_iam_role_policy" "app_inline" {
  name = "abt-app-bucket-all"
  role = aws_iam_role.app.id
  policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "*", Resource = "arn:aws:s3:::abt-app-bucket/*" }]
  })
}
