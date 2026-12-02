# Inbound rules from security groups and network ACLs in a plan, normalised to
# {address, proto, from, to, cidrs}. Used by 6.2, 6.3, 6.4 and 6.5.
package abt.lib.net

import data.abt.lib.plan

admin_ports := [22, 3389]

arr(x) := x if is_array(x)

else := []

str_list(xs) := [x | some x in xs; is_string(x)]

# Inline ingress blocks of aws_security_group and aws_default_security_group.
sg_rules contains {
	"address": r.address, "proto": i.protocol, "from": i.from_port, "to": i.to_port,
	"cidrs": array.concat(str_list(arr(object.get(i, "cidr_blocks", []))), str_list(arr(object.get(i, "ipv6_cidr_blocks", [])))),
} if {
	some r in plan.of_types({"aws_security_group", "aws_default_security_group"})
	some i in arr(object.get(r.values, "ingress", []))
}

sg_rules contains {
	"address": r.address, "proto": v.protocol, "from": v.from_port, "to": v.to_port,
	"cidrs": array.concat(str_list(arr(object.get(v, "cidr_blocks", []))), str_list(arr(object.get(v, "ipv6_cidr_blocks", [])))),
} if {
	some r in plan.of_type("aws_security_group_rule")
	v := r.values
	v.type == "ingress"
}

sg_rules contains {
	"address": r.address, "proto": v.ip_protocol, "from": object.get(v, "from_port", null),
	"to": object.get(v, "to_port", null), "cidrs": str_list([object.get(v, "cidr_ipv4", null), object.get(v, "cidr_ipv6", null)]),
} if {
	some r in plan.of_type("aws_vpc_security_group_ingress_rule")
	v := r.values
}

# Network ACL ingress allow rules (inline blocks and aws_network_acl_rule).
nacl_rules contains {
	"address": r.address, "proto": i.protocol, "from": i.from_port, "to": i.to_port,
	"cidrs": str_list([object.get(i, "cidr_block", null), object.get(i, "ipv6_cidr_block", null)]),
} if {
	some r in plan.of_types({"aws_network_acl", "aws_default_network_acl"})
	some i in arr(object.get(r.values, "ingress", []))
	lower(i.action) == "allow"
}

nacl_rules contains {
	"address": r.address, "proto": v.protocol, "from": object.get(v, "from_port", null),
	"to": object.get(v, "to_port", null), "cidrs": str_list([object.get(v, "cidr_block", null), object.get(v, "ipv6_cidr_block", null)]),
} if {
	some r in plan.of_type("aws_network_acl_rule")
	v := r.values
	v.egress != true
	lower(v.rule_action) == "allow"
}

all_protocols(p) if lower(sprintf("%v", [p])) in {"-1", "all"}

tcp(p) if lower(sprintf("%v", [p])) in {"tcp", "6"}

# The rule reaches port 22 or 3389 over TCP (or all protocols).
admin(rule) if all_protocols(rule.proto)

admin(rule) if {
	tcp(rule.proto)
	not is_number(rule.from)
}

admin(rule) if {
	tcp(rule.proto)
	some p in admin_ports
	rule.from <= p
	p <= rule.to
}

# Rules of `rules` that open an admin port to `world` ("0.0.0.0/0" or "::/0").
exposed(rules, world) := {r.address | some r in rules; world in r.cidrs; admin(r)}
