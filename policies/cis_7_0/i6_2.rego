# CIS 7.0.0 6.2 (own summary): no network ACL allows inbound 22 or 3389 from 0.0.0.0/0 or ::/0.
# Only network ACLs in the plan are judged. The default network ACL of a new VPC allows all
# inbound traffic; it is judged only when the plan manages it (aws_default_network_acl).
package abt.cis_7_0.i6_2

import data.abt.lib.net
import data.abt.lib.plan

cis_id := "6.2"

targets := plan.of_types({"aws_network_acl", "aws_default_network_acl", "aws_network_acl_rule"})

failing := net.exposed(net.nacl_rules, "0.0.0.0/0") | net.exposed(net.nacl_rules, "::/0")

undetermined := net.nacl_undetermined - failing

result := plan.result(targets, failing, undetermined)
