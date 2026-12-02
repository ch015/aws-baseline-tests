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

# ---------------------------------------------------------------- values known only after apply
# `tofu show -json` leaves an unknown value out of `values` and marks it true in
# change.after_unknown (per element for nested blocks and lists). The rules above then
# see no CIDR and would pass the resource; these sets name the resources whose rule
# could still open an admin port once applied, so the items report them as undetermined.

port_keys := {"from_port", "to_port", "protocol", "ip_protocol", "action", "rule_action", "rule_no", "rule_number", "egress", "type"}

v4_keys := {"cidr_blocks", "cidr_block", "cidr_ipv4"}

v6_keys := {"ipv6_cidr_blocks", "ipv6_cidr_block", "cidr_ipv6"}

change_of(address) := rc.change if {
	some rc in input.resource_changes
	rc.address == address
}

flagged(x) if x == true

flagged(x) if {
	is_array(x)
	some y in x
	y == true
}

# The whole block list is unknown (e.g. a dynamic block over an unknown collection).
whole_block_unknown(address, block) if change_of(address).after_unknown[block] == true

# One element of the block has an unknown CIDR of the family.
block_unknown(address, block, cidr_keys) if whole_block_unknown(address, block)

block_unknown(address, block, cidr_keys) if {
	some el in change_of(address).after_unknown[block]
	some k in cidr_keys
	flagged(el[k])
}

# One element that reaches the world has an unknown port, protocol or action.
block_unknown(address, block, cidr_keys) if {
	ch := change_of(address)
	some i, el in ch.after_unknown[block]
	some k in port_keys
	flagged(el[k])
	world_cidr(ch.after[block][i], cidr_keys)
}

# A resource that is one rule (top-level attributes).
flat_unknown(address, cidr_keys) if {
	some k in cidr_keys
	flagged(change_of(address).after_unknown[k])
}

flat_unknown(address, cidr_keys) if {
	ch := change_of(address)
	some k in port_keys
	flagged(ch.after_unknown[k])
	world_cidr(ch.after, cidr_keys)
}

world_cidr(obj, cidr_keys) if {
	some k in cidr_keys
	some c in arr_or_one(object.get(obj, k, null))
	c in {"0.0.0.0/0", "::/0"}
}

arr_or_one(x) := x if is_array(x)

else := [x]

sg_undetermined(cidr_keys) := {r.address |
	some r in plan.of_types({"aws_security_group", "aws_default_security_group"})
	block_unknown(r.address, "ingress", cidr_keys)
} | {r.address |
	some r in plan.of_type("aws_security_group_rule")
	object.get(r.values, "type", "ingress") == "ingress"
	flat_unknown(r.address, cidr_keys)
} | {r.address |
	some r in plan.of_type("aws_vpc_security_group_ingress_rule")
	flat_unknown(r.address, cidr_keys)
}

nacl_undetermined := {r.address |
	some r in plan.of_types({"aws_network_acl", "aws_default_network_acl"})
	block_unknown(r.address, "ingress", v4_keys | v6_keys)
} | {r.address |
	some r in plan.of_type("aws_network_acl_rule")
	object.get(r.values, "egress", false) != true
	flat_unknown(r.address, v4_keys | v6_keys)
}
