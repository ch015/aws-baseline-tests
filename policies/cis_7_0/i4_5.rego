# CIS 7.0.0 4.5 (own summary): every CloudTrail trail encrypts logs with a KMS key.
# kms_key_id known and non-empty, or known only after apply but configured -> compliant.
package abt.cis_7_0.i4_5

import data.abt.lib.plan

cis_id := "4.5"

targets := plan.of_type("aws_cloudtrail")

compliant(t) if {
	v := t.values.kms_key_id
	is_string(v)
	v != ""
}

compliant(t) if {
	plan.unknown(t.address, "kms_key_id")
	plan.configured(t.address, "kms_key_id")
}

failing := {t.address | some t in targets; not compliant(t)}

result := plan.result(targets, failing, set())
