# CIS 7.0.0 2.14 (own summary): no attached IAM policy allows "*" actions on "*" resources.
# Unattached customer managed policies are not judged. NotAction and conditions are not analysed.
package abt.cis_7_0.i2_14

import data.abt.lib.plan

cis_id := "2.14"

admin_managed_arn := "arn:aws:iam::aws:policy/AdministratorAccess"

inline_types := {"aws_iam_user_policy", "aws_iam_group_policy", "aws_iam_role_policy"}

attachment_types := {
	"aws_iam_user_policy_attachment",
	"aws_iam_group_policy_attachment",
	"aws_iam_role_policy_attachment",
	"aws_iam_policy_attachment",
}

inline := plan.of_types(inline_types)

customer := plan.of_type("aws_iam_policy")

attachments := plan.of_types(attachment_types)

targets := (inline | customer) | attachments

is_admin_doc(d) if {
	some s in plan.statements(d)
	s.Effect == "Allow"
	"*" in plan.as_list(s.Action)
	"*" in plan.as_list(s.Resource)
}

attached(p) if {
	some a in attachments
	plan.links_to(a, "policy_arn", p, "arn")
}

# Inline policies are attached by definition.
failing contains r.address if {
	some r in inline
	is_admin_doc(plan.doc(r.values.policy))
}

failing contains p.address if {
	some p in customer
	is_admin_doc(plan.doc(p.values.policy))
	attached(p)
}

failing contains a.address if {
	some a in attachments
	a.values.policy_arn == admin_managed_arn
}

undetermined contains r.address if {
	some r in (inline | customer)
	plan.unknown(r.address, "policy")
}

result := plan.result(targets, failing, undetermined)
