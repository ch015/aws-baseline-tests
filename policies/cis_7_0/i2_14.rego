# CIS 7.0.0 2.14 (own summary): no attached IAM policy allows "*" actions on "*" resources.
# Every policy carrier in specs/provider/aws-6.74.0-iam-policy-carriers.json is judged
# (review M-04). Unattached customer managed policies are not judged. NotAction and
# conditions are not analysed (catalog `partial`).
package abt.cis_7_0.i2_14

import data.abt.lib.plan

cis_id := "2.14"

admin_managed_arn := "arn:aws:iam::aws:policy/AdministratorAccess"

inline_types := {"aws_iam_user_policy", "aws_iam_group_policy", "aws_iam_role_policy"}

# Resource type -> attribute holding one policy ARN or a list of them.
arn_attachments := {
	"aws_iam_user_policy_attachment": "policy_arn",
	"aws_iam_group_policy_attachment": "policy_arn",
	"aws_iam_role_policy_attachment": "policy_arn",
	"aws_iam_policy_attachment": "policy_arn",
	"aws_iam_user_policy_attachments_exclusive": "policy_arns",
	"aws_iam_group_policy_attachments_exclusive": "policy_arns",
	"aws_iam_role_policy_attachments_exclusive": "policy_arns",
}

inline := plan.of_types(inline_types)

customer := plan.of_type("aws_iam_policy")

attachments := {a | some a in plan.managed; arn_attachments[a.type]}

# Roles carry policies themselves through the deprecated but valid inline_policy block
# and managed_policy_arns argument.
role_carriers contains r if {
	some r in plan.of_type("aws_iam_role")
	count(object.get(r.values, "inline_policy", [])) > 0
}

role_carriers contains r if {
	some r in plan.of_type("aws_iam_role")
	plan.configured(r.address, "managed_policy_arns")
}

targets := ((inline | customer) | attachments) | role_carriers

is_admin_doc(d) if {
	some s in plan.statements(d)
	s.Effect == "Allow"
	"*" in plan.as_list(s.Action)
	"*" in plan.as_list(s.Resource)
}

arns(r, attr) := plan.as_list(v) if {
	v := r.values[attr]
	v != null
} else := []

carries_arn(a, arn) if arn in arns(a, arn_attachments[a.type])

carries_arn(r, arn) if {
	r.type == "aws_iam_role"
	arn in arns(r, "managed_policy_arns")
}

attached(p) if {
	some a in attachments
	plan.links_to(a, arn_attachments[a.type], p, "arn")
}

attached(p) if {
	some r in plan.of_type("aws_iam_role")
	plan.links_to(r, "managed_policy_arns", p, "arn")
}

# Inline policies are attached by definition.
failing contains r.address if {
	some r in inline
	is_admin_doc(plan.doc(r.values.policy))
}

failing contains r.address if {
	some r in role_carriers
	some ip in object.get(r.values, "inline_policy", [])
	is_admin_doc(plan.doc(ip.policy))
}

failing contains p.address if {
	some p in customer
	is_admin_doc(plan.doc(p.values.policy))
	attached(p)
}

failing contains a.address if {
	some a in (attachments | role_carriers)
	carries_arn(a, admin_managed_arn)
}

undetermined contains r.address if {
	some r in (inline | customer)
	plan.unknown(r.address, "policy")
}

result := plan.result(targets, failing, undetermined - failing)
