package abt.test.iam

import data.abt.cis_7_0.i2_13
import data.abt.cis_7_0.i2_14
import data.abt.cis_7_0.i2_8
import data.abt.cis_7_0.i2_9
import data.abt.test.helpers as h

pw(values) := h.plan_of([h.res("aws_iam_account_password_policy", "this", values)])

test_2_8_boundary_pass if i2_8.result.verdict == "pass" with input as pw({"minimum_password_length": 14})

test_2_8_below_fail if i2_8.result.verdict == "fail" with input as pw({"minimum_password_length": 13})

test_2_8_null_fail if i2_8.result.verdict == "fail" with input as pw({"minimum_password_length": null})

test_2_8_absent_na if i2_8.result.verdict == "na" with input as h.plan_of([])

test_2_9_boundary_pass if i2_9.result.verdict == "pass" with input as pw({"password_reuse_prevention": 24})

test_2_9_below_fail if i2_9.result.verdict == "fail" with input as pw({"password_reuse_prevention": 23})

test_2_9_unknown_na if {
	r := h.res("aws_iam_account_password_policy", "this", {})
	inp := h.plan_with([r], [], [h.after_unknown(r.address, "password_reuse_prevention")])
	i2_9.result.verdict == "na" with input as inp
}

user := h.res("aws_iam_user", "alice", {"name": "alice"})

test_2_13_user_only_pass if i2_13.result.verdict == "pass" with input as h.plan_of([user])

test_2_13_direct_attachment_fail if {
	att := h.res("aws_iam_user_policy_attachment", "a", {"user": "alice", "policy_arn": "arn:aws:iam::aws:policy/ReadOnlyAccess"})
	i2_13.result.verdict == "fail" with input as h.plan_of([user, att])
}

test_2_13_policy_attachment_users_fail if {
	att := h.res("aws_iam_policy_attachment", "a", {"users": ["alice"], "groups": [], "roles": []})
	i2_13.result.verdict == "fail" with input as h.plan_of([user, att])
}

test_2_13_group_only_attachment_pass if {
	att := h.res("aws_iam_policy_attachment", "a", {"users": [], "groups": ["dev"], "roles": []})
	i2_13.result.verdict == "pass" with input as h.plan_of([user, att])
}

test_2_13_nothing_na if i2_13.result.verdict == "na" with input as h.plan_of([])

admin := json.marshal({"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": "*", "Resource": "*"}]})

scoped := json.marshal({"Version": "2012-10-17", "Statement": {"Effect": "Allow", "Action": "*", "Resource": "arn:aws:s3:::b/*"}})

test_2_14_inline_admin_fail if {
	r := h.res("aws_iam_role_policy", "p", {"policy": admin})
	i2_14.result.verdict == "fail" with input as h.plan_of([r])
}

test_2_14_scoped_wildcard_pass if {
	r := h.res("aws_iam_role_policy", "p", {"policy": scoped})
	i2_14.result.verdict == "pass" with input as h.plan_of([r])
}

test_2_14_managed_admin_fail if {
	a := h.res("aws_iam_role_policy_attachment", "a", {"policy_arn": "arn:aws:iam::aws:policy/AdministratorAccess"})
	i2_14.result.verdict == "fail" with input as h.plan_of([a])
}

test_2_14_unattached_admin_not_judged if {
	p := h.res("aws_iam_policy", "p", {"policy": admin})
	i2_14.result.verdict == "pass" with input as h.plan_of([p])
}

test_2_14_attached_customer_admin_fail if {
	p := h.res("aws_iam_policy", "p", {"policy": admin})
	a := h.res("aws_iam_group_policy_attachment", "a", {"group": "dev"})
	inp := h.plan_with([p, a], [h.cfg(a.address, "policy_arn", ["aws_iam_policy.p.arn", "aws_iam_policy.p"])], [])
	i2_14.result.verdict == "fail" with input as inp
}
