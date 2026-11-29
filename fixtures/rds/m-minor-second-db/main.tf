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
resource "aws_db_instance" "db2" {
  identifier                  = "abt-db2"
  engine                      = "postgres"
  engine_version              = "16.4"
  instance_class              = "db.t3.micro"
  allocated_storage           = 20
  username                    = "abtadmin"
  manage_master_user_password = true
  skip_final_snapshot         = true
  storage_encrypted           = true
  auto_minor_version_upgrade  = false
  publicly_accessible         = false
}
