# CIS 7.0.0 3.1.1 (own summary): bucket policies deny requests that do not use HTTPS.
# Recognised: Deny + Principal "*" (or AWS "*") + s3:* or * + Bool/BoolIfExists aws:SecureTransport=false, condition key
# compared case-insensitively (IAM context keys are case-insensitive; review m-02). A policy
# built by aws_iam_policy_document and unknown at plan time is judged from that data
# source's configuration (review M-03). Not recognised: s3:TlsVersion, Null (catalog `partial`).
package abt.cis_7_0.i3_1_1

import data.abt.lib.plan

cis_id := "3.1.1"

targets := plan.of_type("aws_s3_bucket")

operators := {"Bool", "BoolIfExists"}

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
	some op, block in s.Condition
	op in operators
	some key, value in block
	lower(key) == "aws:securetransport"
	insecure_value(value)
}

# --- aws_iam_policy_document configuration (constant values only)
cv(e) := e.constant_value

data_principal_any(st) if {
	some pr in st.principals
	cv(pr.type) == "*"
}

data_principal_any(st) if {
	some pr in st.principals
	cv(pr.type) == "AWS"
	"*" in cv(pr.identifiers)
}

data_denies_insecure(address) if {
	c := plan.data_config(address)
	c.type == "aws_iam_policy_document"
	some st in c.expressions.statement
	cv(st.effect) == "Deny"
	data_principal_any(st)
	some action in cv(st.actions)
	action in {"s3:*", "*"}
	some cond in st.condition
	cv(cond.test) in operators
	lower(cv(cond.variable)) == "aws:securetransport"
	"false" in cv(cond.values)
}

resolved_by_data(p) if {
	plan.unknown(p.address, "policy")
	some ref in plan.refs(p.address, "policy")
	data_denies_insecure(plan.in_module_of(p.address, plan.data_address(ref)))
}

compliant(b) if {
	some p in bucket_policies(b)
	denies_insecure(plan.doc(p.values.policy))
}

compliant(b) if {
	some p in bucket_policies(b)
	resolved_by_data(p)
}

pending(b) if {
	some p in bucket_policies(b)
	plan.unknown(p.address, "policy")
	not resolved_by_data(p)
}

undetermined := {b.address | some b in targets; not compliant(b); pending(b)}

failing := {b.address | some b in targets; not compliant(b); not pending(b)}

result := plan.result(targets, failing, undetermined)
