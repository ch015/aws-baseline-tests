# CIS 7.0.0 3.2.1 (own summary): RDS instances and Aurora clusters encrypt storage at rest.
package abt.cis_7_0.i3_2_1

import data.abt.lib.plan

cis_id := "3.2.1"

targets := plan.of_types({"aws_db_instance", "aws_rds_cluster"})

undetermined := {r.address | some r in targets; plan.unknown(r.address, "storage_encrypted")}

compliant(r) if r.values.storage_encrypted == true

failing := {r.address | some r in targets; not compliant(r); not r.address in undetermined}

result := plan.result(targets, failing, undetermined)
