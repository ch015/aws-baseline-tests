# CIS 7.0.0 2.8 (own summary): account password policy minimum length is at least 14.
# Omitted: provider and AWS default 6 (UpdateAccountPasswordPolicy) -> fail.
package abt.cis_7_0.i2_8

import data.abt.lib.plan

cis_id := "2.8"

attr := "minimum_password_length"

targets := plan.of_type("aws_iam_account_password_policy")

# Only an expression the author wrote can be "unknown"; an omitted value takes the AWS default.
undetermined := {r.address | some r in targets; plan.unknown(r.address, attr); plan.configured(r.address, attr)}

compliant(r) if {
	v := r.values[attr]
	is_number(v)
	v >= 14
}

failing := {r.address | some r in targets; not compliant(r); not r.address in undetermined}

result := plan.result(targets, failing, undetermined)
