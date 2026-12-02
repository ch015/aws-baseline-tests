# CIS 7.0.0 6.7 (own summary): EC2 instances require IMDSv2 (session tokens).
# Compliant: metadata_options http_tokens "required", or http_endpoint "disabled", or an
# aws_ec2_instance_metadata_defaults in the plan that requires tokens and the instance does
# not set http_tokens. Omitted or unknown http_tokens: the AWS default depends on the AMI
# and the account default, so the instance is undetermined. Launch templates are judged too.
package abt.cis_7_0.i6_7

import data.abt.lib.plan

cis_id := "6.7"

targets := plan.of_types({"aws_instance", "aws_launch_template"})

opts(r) := o if {
	some o in object.get(r.values, "metadata_options", [])
} else := {}

account_requires if {
	some d in plan.of_type("aws_ec2_instance_metadata_defaults")
	d.values.http_tokens == "required"
}

tokens(r) := object.get(opts(r), "http_tokens", null)

compliant(r) if tokens(r) == "required"

compliant(r) if object.get(opts(r), "http_endpoint", null) == "disabled"

compliant(r) if {
	not is_string(tokens(r))
	account_requires
}

failing := {r.address | some r in targets; tokens(r) == "optional"; not compliant(r)}

undetermined := {r.address | some r in targets; not compliant(r); not r.address in failing}

result := plan.result(targets, failing, undetermined)
