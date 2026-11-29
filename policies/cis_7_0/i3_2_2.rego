# CIS 7.0.0 3.2.2 (own summary): RDS instances get minor version upgrades automatically.
package abt.cis_7_0.i3_2_2

import data.abt.lib.plan

cis_id := "3.2.2"

targets := plan.of_types({"aws_db_instance", "aws_rds_cluster_instance"})

undetermined := {r.address | some r in targets; plan.unknown(r.address, "auto_minor_version_upgrade")}

compliant(r) if r.values.auto_minor_version_upgrade == true

failing := {r.address | some r in targets; not compliant(r); not r.address in undetermined}

result := plan.result(targets, failing, undetermined)
