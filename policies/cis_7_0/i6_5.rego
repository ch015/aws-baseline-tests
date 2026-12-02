# CIS 7.0.0 6.5 (own summary): the default security group of every VPC has no rules.
# A managed aws_default_security_group passes with no ingress and no egress blocks. A VPC
# whose default group the plan does not manage keeps the AWS default rules (all traffic
# within the group, all outbound) and fails. When a default group's vpc_id is known only
# after apply and cannot be linked, the VPC is undetermined.
package abt.cis_7_0.i6_5

import data.abt.lib.plan

cis_id := "6.5"

vpcs := plan.of_type("aws_vpc")

defaults := plan.of_type("aws_default_security_group")

targets := vpcs | defaults

empty(r) if {
	count(object.get(r.values, "ingress", [])) == 0
	count(object.get(r.values, "egress", [])) == 0
}

linked(vpc) := {d | some d in defaults; plan.links_to(d, "vpc_id", vpc, "id")}

unlinked_unknown if {
	some d in defaults
	plan.unknown(d.address, "vpc_id")
	not d in {x | some v in vpcs; some x in linked(v)}
}

failing contains d.address if {
	some d in defaults
	not empty(d)
}

failing contains v.address if {
	some v in vpcs
	count(linked(v)) == 0
	not unlinked_unknown
}

undetermined contains v.address if {
	some v in vpcs
	count(linked(v)) == 0
	unlinked_unknown
}

result := plan.result(targets, failing, undetermined)
