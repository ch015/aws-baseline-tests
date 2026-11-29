# CIS 7.0.0 3.1.4 (own summary): S3 public access is blocked, per bucket or account-wide.
package abt.cis_7_0.i3_1_4

import data.abt.lib.plan

cis_id := "3.1.4"

flags := ["block_public_acls", "block_public_policy", "ignore_public_acls", "restrict_public_buckets"]

targets := plan.of_type("aws_s3_bucket")

all_on(r) if {
	every f in flags {
		r.values[f] == true
	}
}

account_blocked if {
	some a in plan.of_type("aws_s3_account_public_access_block")
	all_on(a)
}

bucket_blocked(b) if {
	some p in plan.of_type("aws_s3_bucket_public_access_block")
	plan.links_to(p, "bucket", b, "bucket")
	all_on(p)
}

compliant(_) if account_blocked

compliant(b) if bucket_blocked(b)

failing := {b.address | some b in targets; not compliant(b)}

result := plan.result(targets, failing, set())
