# CIS 7.0.0 6.1.1 (own summary): EBS encryption by default is on (account and region setting).
# Judged only when the plan manages aws_ebs_encryption_by_default; the provider default
# for `enabled` is true.
package abt.cis_7_0.i6_1_1

import data.abt.lib.plan

cis_id := "6.1.1"

targets := plan.of_type("aws_ebs_encryption_by_default")

failing := {r.address | some r in targets; r.values.enabled == false}

result := plan.result(targets, failing, set())
