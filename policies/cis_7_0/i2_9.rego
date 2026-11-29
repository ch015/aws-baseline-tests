# CIS 7.0.0 2.9 (own summary): account password policy prevents reuse of the last 24 or more.
package abt.cis_7_0.i2_9

import data.abt.lib.plan

cis_id := "2.9"

targets := plan.of_type("aws_iam_account_password_policy")

undetermined := {r.address | some r in targets; plan.unknown(r.address, "password_reuse_prevention")}

compliant(r) if {
	v := r.values.password_reuse_prevention
	is_number(v)
	v >= 24
}

failing := {r.address | some r in targets; not compliant(r); not r.address in undetermined}

result := plan.result(targets, failing, undetermined)
