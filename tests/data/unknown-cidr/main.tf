# Review v0.3 M-02 reproduction: every ingress CIDR below comes from aws_eip.jump, which
# the plan creates, so the CIDR is known only after apply. Do not apply this.
terraform {
  required_providers {
    aws = { source = "hashicorp/aws", version = "6.74.0" }
  }
}
provider "aws" { region = "us-east-1" }
resource "aws_vpc" "v" { cidr_block = "10.0.0.0/16" }
resource "aws_eip" "jump" { domain = "vpc" }
resource "aws_security_group" "unknown_cidr" {
  vpc_id = aws_vpc.v.id
  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = [aws_eip.jump.public_ip == "" ? "0.0.0.0/0" : "0.0.0.0/0"]
  }
  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    security_groups = [aws_vpc.v.default_security_group_id]
  }
}
resource "aws_security_group_rule" "r" {
  type              = "ingress"
  security_group_id = aws_security_group.unknown_cidr.id
  from_port         = 3389
  to_port           = 3389
  protocol          = "tcp"
  cidr_blocks       = ["${aws_eip.jump.public_ip}/32"]
}
resource "aws_network_acl" "n" {
  vpc_id = aws_vpc.v.id
  ingress {
    rule_no    = 100
    action     = "allow"
    protocol   = "tcp"
    from_port  = 22
    to_port    = 22
    cidr_block = "${aws_eip.jump.public_ip}/32"
  }
}

# No inline rules: the provider plans the ingress list as computed. Not undetermined.
resource "aws_security_group" "no_inline_rules" {
  vpc_id = aws_vpc.v.id
}

# A dynamic block over a collection whose length is known only after apply: undetermined.
resource "aws_security_group" "dynamic_unknown_length" {
  vpc_id = aws_vpc.v.id
  dynamic "ingress" {
    for_each = aws_eip.jump.public_ip == "" ? [] : [1]
    content {
      from_port   = 22
      to_port     = 22
      protocol    = "tcp"
      cidr_blocks = ["0.0.0.0/0"]
    }
  }
}
