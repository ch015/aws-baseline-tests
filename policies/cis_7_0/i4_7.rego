# CIS 7.0.0 4.7 (own summary): every VPC has a flow log.
# A VPC passes when an aws_flow_log points at it (vpc_id, by value or reference). When a
# flow log's vpc_id is known only after apply and cannot be linked (for example it goes
# through a local value), VPCs without a linked flow log are undetermined, not failed.
package abt.cis_7_0.i4_7

import data.abt.lib.plan

cis_id := "4.7"

vpcs := plan.of_type("aws_vpc")

logs := plan.of_type("aws_flow_log")

targets := vpcs

covered(v) if {
	some f in logs
	plan.links_to(f, "vpc_id", v, "id")
}

unlinked_unknown if {
	some f in logs
	plan.unknown(f.address, "vpc_id")
	not linked_somewhere(f)
}

linked_somewhere(f) if {
	some v in vpcs
	plan.links_to(f, "vpc_id", v, "id")
}

failing := {v.address | some v in vpcs; not covered(v); not unlinked_unknown}

undetermined := {v.address | some v in vpcs; not covered(v); unlinked_unknown}

result := plan.result(targets, failing, undetermined)
