# CIS 7.0.0 2.16 (own summary): EC2 instances use an IAM instance profile.
package abt.cis_7_0.i2_16

import data.abt.lib.plan

cis_id := "2.16"

targets := plan.of_type("aws_instance")

compliant(r) if {
	v := r.values.iam_instance_profile
	is_string(v)
	v != ""
}

# Known only after apply, but the configuration points at an instance profile.
compliant(r) if {
	plan.unknown(r.address, "iam_instance_profile")
	count(plan.refs(r.address, "iam_instance_profile")) > 0
}

failing := {r.address | some r in targets; not compliant(r)}

result := plan.result(targets, failing, set())
