# CIS 7.0.0 6.3 (own summary): no security group allows inbound 22 or 3389 from 0.0.0.0/0.
# Rules come from inline ingress blocks, aws_security_group_rule and
# aws_vpc_security_group_ingress_rule. Protocol -1 (all) counts as every port. A rule whose
# CIDR (or, for a rule open to the world, port) is only known after apply makes the
# resource undetermined: neither a failure nor a pass is invented.
package abt.cis_7_0.i6_3

import data.abt.lib.net
import data.abt.lib.plan

cis_id := "6.3"

targets := plan.of_types({
	"aws_security_group", "aws_default_security_group", "aws_security_group_rule",
	"aws_vpc_security_group_ingress_rule",
})

failing := net.exposed(net.sg_rules, "0.0.0.0/0")

undetermined := net.sg_undetermined(net.v4_keys) - failing

result := plan.result(targets, failing, undetermined)
