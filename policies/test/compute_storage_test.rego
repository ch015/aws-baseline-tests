package abt.test.compute_storage

import data.abt.cis_7_0.i2_16
import data.abt.cis_7_0.i3_1_1
import data.abt.cis_7_0.i3_1_4
import data.abt.cis_7_0.i3_2_1
import data.abt.cis_7_0.i3_2_2
import data.abt.cis_7_0.i3_2_3
import data.abt.cis_7_0.i3_3_1
import data.abt.test.helpers as h

test_2_16_profile_pass if {
	i := h.res("aws_instance", "a", {"iam_instance_profile": "p"})
	i2_16.result.verdict == "pass" with input as h.plan_of([i])
}

test_2_16_empty_fail if {
	i := h.res("aws_instance", "a", {"iam_instance_profile": ""})
	i2_16.result.verdict == "fail" with input as h.plan_of([i])
}

test_2_16_unknown_with_reference_pass if {
	i := h.res("aws_instance", "a", {})
	inp := h.plan_with(
		[i],
		[h.cfg(i.address, "iam_instance_profile", ["aws_iam_instance_profile.p.name"])],
		[h.after_unknown(i.address, "iam_instance_profile")],
	)
	i2_16.result.verdict == "pass" with input as inp
}

bucket := h.res("aws_s3_bucket", "b", {"bucket": "abt-b"})

tls_doc(value) := json.marshal({"Version": "2012-10-17", "Statement": [{
	"Effect": "Deny", "Principal": "*", "Action": "s3:*", "Resource": "*",
	"Condition": {"Bool": {"aws:SecureTransport": value}},
}]})

test_3_1_1_deny_http_pass if {
	p := h.res("aws_s3_bucket_policy", "p", {"bucket": "abt-b", "policy": tls_doc("false")})
	i3_1_1.result.verdict == "pass" with input as h.plan_of([bucket, p])
}

test_3_1_1_inverted_fail if {
	p := h.res("aws_s3_bucket_policy", "p", {"bucket": "abt-b", "policy": tls_doc("true")})
	i3_1_1.result.verdict == "fail" with input as h.plan_of([bucket, p])
}

test_3_1_1_no_policy_fail if i3_1_1.result.verdict == "fail" with input as h.plan_of([bucket])

test_3_1_1_linked_by_reference_pass if {
	p := h.res("aws_s3_bucket_policy", "p", {"policy": tls_doc(["false"])})
	inp := h.plan_with([bucket, p], [h.cfg(p.address, "bucket", ["aws_s3_bucket.b.id", "aws_s3_bucket.b"])], [])
	i3_1_1.result.verdict == "pass" with input as inp
}

test_3_1_1_no_bucket_na if i3_1_1.result.verdict == "na" with input as h.plan_of([])

pab(on) := {"block_public_acls": true, "block_public_policy": on, "ignore_public_acls": true, "restrict_public_buckets": true}

test_3_1_4_bucket_pab_pass if {
	p := h.res("aws_s3_bucket_public_access_block", "p", object.union({"bucket": "abt-b"}, pab(true)))
	i3_1_4.result.verdict == "pass" with input as h.plan_of([bucket, p])
}

test_3_1_4_one_flag_off_fail if {
	p := h.res("aws_s3_bucket_public_access_block", "p", object.union({"bucket": "abt-b"}, pab(false)))
	i3_1_4.result.verdict == "fail" with input as h.plan_of([bucket, p])
}

test_3_1_4_account_level_pass if {
	a := h.res("aws_s3_account_public_access_block", "a", pab(true))
	i3_1_4.result.verdict == "pass" with input as h.plan_of([bucket, a])
}

test_3_2_1_encrypted_pass if {
	d := h.res("aws_db_instance", "d", {"storage_encrypted": true})
	i3_2_1.result.verdict == "pass" with input as h.plan_of([d])
}

test_3_2_1_cluster_unencrypted_fail if {
	d := h.res("aws_db_instance", "d", {"storage_encrypted": true})
	c := h.res("aws_rds_cluster", "c", {"storage_encrypted": false})
	i3_2_1.result.verdict == "fail" with input as h.plan_of([d, c])
}

test_3_2_1_unknown_na if {
	d := h.res("aws_db_instance", "d", {})
	inp := h.plan_with([d], [], [h.after_unknown(d.address, "storage_encrypted")])
	i3_2_1.result.verdict == "na" with input as inp
}

test_3_2_2_off_fail if {
	d := h.res("aws_rds_cluster_instance", "d", {"auto_minor_version_upgrade": false})
	i3_2_2.result.verdict == "fail" with input as h.plan_of([d])
}

test_3_2_3_public_fail if {
	d := h.res("aws_db_instance", "d", {"publicly_accessible": true})
	i3_2_3.result.verdict == "fail" with input as h.plan_of([d])
}

test_3_2_3_private_pass if {
	d := h.res("aws_db_instance", "d", {"publicly_accessible": false})
	i3_2_3.result.verdict == "pass" with input as h.plan_of([d])
}

test_3_3_1_unencrypted_fail if {
	f := h.res("aws_efs_file_system", "f", {"encrypted": false})
	i3_3_1.result.verdict == "fail" with input as h.plan_of([f])
}

test_3_3_1_none_na if i3_3_1.result.verdict == "na" with input as h.plan_of([])

# Review m-02: condition keys are case-insensitive; BoolIfExists also denies when absent.
tls_doc_with(op, key) := json.marshal({"Version": "2012-10-17", "Statement": [{
	"Effect": "Deny", "Principal": "*", "Action": "s3:*", "Resource": "*",
	"Condition": {op: {key: "false"}},
}]})

test_3_1_1_lowercase_key_pass if {
	p := h.res("aws_s3_bucket_policy", "p", {"bucket": "abt-b", "policy": tls_doc_with("Bool", "aws:securetransport")})
	i3_1_1.result.verdict == "pass" with input as h.plan_of([bucket, p])
}

test_3_1_1_boolifexists_pass if {
	p := h.res("aws_s3_bucket_policy", "p", {"bucket": "abt-b", "policy": tls_doc_with("BoolIfExists", "aws:SecureTransport")})
	i3_1_1.result.verdict == "pass" with input as h.plan_of([bucket, p])
}

test_3_1_1_other_operator_fail if {
	p := h.res("aws_s3_bucket_policy", "p", {"bucket": "abt-b", "policy": tls_doc_with("StringEquals", "aws:SecureTransport")})
	i3_1_1.result.verdict == "fail" with input as h.plan_of([bucket, p])
}

# Review M-03: a policy document data source deferred to apply is judged from its configuration.
data_stmt(effect, value) := {
	"address": "data.aws_iam_policy_document.d", "mode": "data", "type": "aws_iam_policy_document",
	"expressions": {"statement": [{
		"effect": {"constant_value": effect}, "actions": {"constant_value": ["s3:*"]},
		"principals": [{"type": {"constant_value": "*"}, "identifiers": {"constant_value": ["*"]}}],
		"condition": [{"test": {"constant_value": "Bool"}, "variable": {"constant_value": "aws:SecureTransport"}, "values": {"constant_value": [value]}}],
	}]},
}

data_plan(effect, value) := h.plan_with(
	[bucket, h.res("aws_s3_bucket_policy", "p", {"bucket": "abt-b"})],
	[h.cfg("aws_s3_bucket_policy.p", "policy", ["data.aws_iam_policy_document.d.json", "data.aws_iam_policy_document.d"]), data_stmt(effect, value)],
	[h.after_unknown("aws_s3_bucket_policy.p", "policy")],
)

test_3_1_1_data_source_deny_pass if i3_1_1.result.verdict == "pass" with input as data_plan("Deny", "false")

# Only a matching deny statement resolves a deferred document; anything else stays na.
test_3_1_1_data_source_without_match_stays_na if i3_1_1.result.verdict == "na" with input as data_plan("Deny", "true")

# Review M-03: omitted publicly_accessible follows the CreateDBInstance defaults.
aurora_inst := h.res("aws_rds_cluster_instance", "i", {"engine": "aurora-postgresql"})

omitted_public(subnet_cfg) := h.plan_with(
	[aurora_inst, h.res("aws_rds_cluster", "c", object.union({"cluster_identifier": "abt-c"}, subnet_cfg))],
	array.concat(
		[h.cfg("aws_rds_cluster_instance.i", "cluster_identifier", ["aws_rds_cluster.c.id", "aws_rds_cluster.c"])],
		[{"address": "aws_rds_cluster.c", "expressions": {k: {"constant_value": v} | some k, v in subnet_cfg}}],
	),
	[h.after_unknown("aws_rds_cluster_instance.i", "publicly_accessible")],
)

test_3_2_3_aurora_omitted_no_subnet_group_pass if i3_2_3.result.verdict == "pass" with input as omitted_public({})

test_3_2_3_aurora_omitted_default_subnet_group_fail if {
	i3_2_3.result.verdict == "fail" with input as omitted_public({"db_subnet_group_name": "default"})
}

test_3_2_3_aurora_omitted_named_subnet_group_pass if {
	i3_2_3.result.verdict == "pass" with input as omitted_public({"db_subnet_group_name": "abt-private"})
}

test_3_2_3_configured_unknown_na if {
	inp := h.plan_with(
		[aurora_inst],
		[h.cfg("aws_rds_cluster_instance.i", "publicly_accessible", ["var.public"])],
		[h.after_unknown("aws_rds_cluster_instance.i", "publicly_accessible")],
	)
	i3_2_3.result.verdict == "na" with input as inp
}
