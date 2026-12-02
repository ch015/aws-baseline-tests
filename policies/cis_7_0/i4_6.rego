# CIS 7.0.0 4.6 (own summary): symmetric customer managed KMS keys have rotation on.
# Judged: aws_kms_key with key spec SYMMETRIC_DEFAULT (the default) and usage
# ENCRYPT_DECRYPT (the default). Omitted enable_key_rotation: default false -> fail.
package abt.cis_7_0.i4_6

import data.abt.lib.plan

cis_id := "4.6"

symmetric(k) if {
	object.get(k.values, "customer_master_key_spec", "SYMMETRIC_DEFAULT") in {"SYMMETRIC_DEFAULT", null}
	object.get(k.values, "key_usage", "ENCRYPT_DECRYPT") in {"ENCRYPT_DECRYPT", null}
}

targets := {k | some k in plan.of_type("aws_kms_key"); symmetric(k)}

undetermined := {k.address | some k in targets; plan.unknown(k.address, "enable_key_rotation")}

failing := {k.address |
	some k in targets
	object.get(k.values, "enable_key_rotation", null) != true
	not k.address in undetermined
}

result := plan.result(targets, failing, undetermined)
