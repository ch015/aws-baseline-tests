# CIS 7.0.0 2.8 (own summary): account password policy minimum length is at least 14.
package abt.cis_7_0.i2_8

import data.abt.lib.plan

cis_id := "2.8"

targets := plan.of_type("aws_iam_account_password_policy")

undetermined := {r.address | some r in targets; plan.unknown(r.address, "minimum_password_length")}

compliant(r) if {
	v := r.values.minimum_password_length
	is_number(v)
	v >= 14
}

failing := {r.address | some r in targets; not compliant(r); not r.address in undetermined}

result := plan.result(targets, failing, undetermined)
