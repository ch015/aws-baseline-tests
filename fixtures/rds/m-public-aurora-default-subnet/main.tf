# Synthetic fixture for aws-baseline-tests. Planned only, never applied to a real account.
resource "aws_db_instance" "db" {
  identifier                  = "abt-db"
  engine                      = "postgres"
  engine_version              = "16.4"
  instance_class              = "db.t3.micro"
  allocated_storage           = 20
  username                    = "abtadmin"
  manage_master_user_password = true
  skip_final_snapshot         = true
  storage_encrypted           = true
  auto_minor_version_upgrade  = true
  publicly_accessible         = false
}

resource "aws_rds_cluster" "aurora" {
  cluster_identifier          = "abt-aurora"
  engine                      = "aurora-postgresql"
  master_username             = "abtadmin"
  manage_master_user_password = true
  skip_final_snapshot         = true
  storage_encrypted           = true
  db_subnet_group_name        = "default"
}

resource "aws_rds_cluster_instance" "aurora_1" {
  identifier         = "abt-aurora-1"
  cluster_identifier = aws_rds_cluster.aurora.id
  engine             = aws_rds_cluster.aurora.engine
  instance_class     = "db.t4g.medium"
}
