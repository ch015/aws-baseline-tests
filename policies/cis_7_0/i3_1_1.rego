# CIS 7.0.0 3.1.1 (own summary): bucket policies deny requests that do not use HTTPS.
# Only the aws:SecureTransport form is recognised (catalog `partial`).
package abt.cis_7_0.i3_1_1

import data.abt.lib.plan

cis_id := "3.1.1"

targets := plan.of_type("aws_s3_bucket")

bucket_policies(b) := {p |
	some p in plan.of_type("aws_s3_bucket_policy")
	plan.links_to(p, "bucket", b, "bucket")
}

any_principal("*")

any_principal(p) if "*" in plan.as_list(p.AWS)

insecure_value(v) if v in {"false", false}

insecure_value(v) if {
	is_array(v)
	some x in v
	x in {"false", false}
}

denies_insecure(d) if {
	some s in plan.statements(d)
	s.Effect == "Deny"
	any_principal(s.Principal)
	some action in plan.as_list(s.Action)
	action in {"s3:*", "*"}
	insecure_value(s.Condition.Bool["aws:SecureTransport"])
}

compliant(b) if {
	some p in bucket_policies(b)
	denies_insecure(plan.doc(p.values.policy))
}

pending(b) if {
	some p in bucket_policies(b)
	plan.unknown(p.address, "policy")
}

undetermined := {b.address | some b in targets; not compliant(b); pending(b)}

failing := {b.address | some b in targets; not compliant(b); not pending(b)}

result := plan.result(targets, failing, undetermined)
