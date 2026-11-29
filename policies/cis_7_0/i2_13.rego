# CIS 7.0.0 2.13 (own summary): IAM users get permissions only through groups.
package abt.cis_7_0.i2_13

import data.abt.lib.plan

cis_id := "2.13"

users := plan.of_type("aws_iam_user")

direct_user_policies := plan.of_types({"aws_iam_user_policy", "aws_iam_user_policy_attachment"})

# aws_iam_user_policy_attachments_exclusive manages a user's managed policies (review M-04).
user_exclusive contains r if {
	some r in plan.of_type("aws_iam_user_policy_attachments_exclusive")
	count(r.values.policy_arns) > 0
}

# aws_iam_policy_attachment can name users, groups and roles at once.
policy_attachments_with_users contains r if {
	some r in plan.of_type("aws_iam_policy_attachment")
	count(r.values.users) > 0
}

policy_attachments_with_users contains r if {
	some r in plan.of_type("aws_iam_policy_attachment")
	count(plan.refs(r.address, "users")) > 0
}

direct := (direct_user_policies | user_exclusive) | policy_attachments_with_users

targets := users | direct

failing := plan.addresses(direct)

result := plan.result(targets, failing, set())
