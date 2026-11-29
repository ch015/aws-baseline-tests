# CIS 7.0.0 2.9 (own summary): account password policy prevents reuse of the last 24 or more.
# Omitted: AWS default 0, reuse allowed (UpdateAccountPasswordPolicy) -> fail. Review M-03.
package abt.cis_7_0.i2_9

import data.abt.lib.plan

cis_id := "2.9"

attr := "password_reuse_prevention"

targets := plan.of_type("aws_iam_account_password_policy")

undetermined := {r.address | some r in targets; plan.unknown(r.address, attr); plan.configured(r.address, attr)}

compliant(r) if {
	v := r.values[attr]
	is_number(v)
	v >= 24
}

failing := {r.address | some r in targets; not compliant(r); not r.address in undetermined}

result := plan.result(targets, failing, undetermined)
