# CIS 7.0.0 3.3.1 (own summary): EFS file systems encrypt data at rest.
package abt.cis_7_0.i3_3_1

import data.abt.lib.plan

cis_id := "3.3.1"

targets := plan.of_types({"aws_efs_file_system"})

undetermined := {r.address | some r in targets; plan.unknown(r.address, "encrypted")}

compliant(r) if r.values.encrypted == true

failing := {r.address | some r in targets; not compliant(r); not r.address in undetermined}

result := plan.result(targets, failing, undetermined)
