# CIS 7.0.0 3.2.3 (own summary): RDS instances are not publicly accessible.
package abt.cis_7_0.i3_2_3

import data.abt.lib.plan

cis_id := "3.2.3"

targets := plan.of_types({"aws_db_instance", "aws_rds_cluster_instance"})

undetermined := {r.address | some r in targets; plan.unknown(r.address, "publicly_accessible")}

compliant(r) if r.values.publicly_accessible == false

failing := {r.address | some r in targets; not compliant(r); not r.address in undetermined}

result := plan.result(targets, failing, undetermined)
