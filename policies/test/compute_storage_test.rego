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
