# Synthetic fixture for aws-baseline-tests. Planned only, never applied to a real account.
resource "aws_iam_group" "dev" {
  name = "abt-dev"
}

resource "aws_iam_policy" "read_logs" {
  name = "abt-read-logs"
  policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = ["logs:GetLogEvents", "logs:DescribeLogStreams"], Resource = "arn:aws:logs:us-east-1:000000000000:log-group:app:*" }]
  })
}

resource "aws_iam_group_policy_attachment" "dev_read_logs" {
  group      = aws_iam_group.dev.name
  policy_arn = aws_iam_policy.read_logs.arn
}

resource "aws_iam_user" "alice" {
  name = "abt-alice"
}

resource "aws_iam_user_group_membership" "alice" {
  user   = aws_iam_user.alice.name
  groups = [aws_iam_group.dev.name]
}

resource "aws_iam_role" "app" {
  name               = "abt-app"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "ec2.amazonaws.com" } }]
  })
}

resource "aws_iam_role_policy_attachment" "app_readonly" {
  role       = aws_iam_role.app.name
  policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"
}

resource "aws_iam_role" "ops" {
  name               = "abt-ops"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "ec2.amazonaws.com" } }]
  })

  inline_policy {
    name = "abt-ops-admin"
    policy = jsonencode({
      Version   = "2012-10-17"
      Statement = [{ Effect = "Allow", Action = "*", Resource = "*" }]
    })
  }
}
