# CIS 7.0.0 4.2 (own summary): every CloudTrail trail validates its log files.
# Omitted enable_log_file_validation: provider and API default false -> fail.
package abt.cis_7_0.i4_2

import data.abt.lib.plan

cis_id := "4.2"

targets := plan.of_type("aws_cloudtrail")

failing := {t.address | some t in targets; object.get(t.values, "enable_log_file_validation", false) != true}

result := plan.result(targets, failing, set())
