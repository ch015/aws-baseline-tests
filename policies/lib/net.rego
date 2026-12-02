# Inbound rules from security groups and network ACLs in a plan, normalised to
# {address, proto, from, to, cidrs} (security groups) and ordered entries (network ACLs).
# Used by 6.2, 6.3, 6.4 and 6.5.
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

# Network ACL ingress entries (inline blocks and aws_network_acl_rule), allow and deny,
# with the rule number and the ACL they belong to. AWS evaluates the entries of one ACL in
# rule-number order and the first match decides (review v0.3 m-02).
nacl_entries contains {
	"group": r.address, "address": r.address, "no": object.get(i, "rule_no", null),
	"action": lower(object.get(i, "action", "")), "proto": i.protocol,
	"from": object.get(i, "from_port", null), "to": object.get(i, "to_port", null),
	"cidrs": str_list([object.get(i, "cidr_block", null), object.get(i, "ipv6_cidr_block", null)]),
} if {
	some r in plan.of_types({"aws_network_acl", "aws_default_network_acl"})
	some i in arr(object.get(r.values, "ingress", []))
}

nacl_entries contains {
	"group": acl_of(r), "address": r.address, "no": object.get(v, "rule_number", null),
	"action": lower(object.get(v, "rule_action", "")), "proto": v.protocol,
	"from": object.get(v, "from_port", null), "to": object.get(v, "to_port", null),
	"cidrs": str_list([object.get(v, "cidr_block", null), object.get(v, "ipv6_cidr_block", null)]),
} if {
	some r in plan.of_type("aws_network_acl_rule")
	v := r.values
	v.egress != true
}

# The ACL of a standalone rule: its known id, else the resource its configuration
# references (same module), else the rule alone.
acl_of(r) := r.values.network_acl_id if {
	is_string(r.values.network_acl_id)
	r.values.network_acl_id != ""
} else := plan.in_module_of(r.address, min({x | some x in plan.refs(r.address, "network_acl_id")})) if {
	count(plan.refs(r.address, "network_acl_id")) > 0
} else := r.address

covers_port(e, _) if all_protocols(e.proto)

covers_port(e, _) if {
	tcp(e.proto)
	not is_number(e.from)
}

covers_port(e, p) if {
	tcp(e.proto)
	e.from <= p
	p <= e.to
}

# Entries whose action decides admin port p for traffic from `world`: among the entries
# of one ACL that name `world` exactly and cover p, the lowest rule number. A narrower
# deny (for example one /24) does not close the port to the rest of the internet.
nacl_deciders(world, p) := {e |
	some g in {x.group | some x in nacl_entries}
	cands := {x | some x in nacl_entries; x.group == g; world in x.cidrs; orderable(x); covers_port(x, p)}
	count(cands) > 0
	first := min({rank(x) | some x in cands})
	some e in cands
	rank(e) == first
}

# Plans always carry rule numbers; without one (hand-written input) an allow is taken to
# come first and a deny is not trusted to close anything.
orderable(x) if is_number(x.no)

orderable(x) if x.action == "allow"

rank(x) := x.no if is_number(x.no)

else := -1

# Addresses that let `world` reach 22 or 3389: the ACL (inline entries) or the deciding
# allow rule (standalone entries).
nacl_exposed(world) := {e.address |
	some p in admin_ports
	some e in nacl_deciders(world, p)
	e.action == "allow"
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

# A block list that is unknown as a whole ("ingress": true, after null) is not counted: in
# real plans that is a resource with no inline rules, whose provider computes the list from
# separate rule resources (judged on their own). A dynamic block over a collection of
# unknown length still yields elements with unknown fields, which the rules below catch.

# One element of the block has an unknown CIDR of the family.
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
