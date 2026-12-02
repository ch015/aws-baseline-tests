# Helpers over OpenTofu/Terraform plan JSON (`tofu show -json`).
# Resources in child modules (v0.3): configuration lookups follow the module path of the
# resource address, and references are matched inside the same module only. Instances of
# a counted or for_each resource share one configuration block; a reference to the block
# links to every instance. References through module outputs, locals and variables are not
# followed; such links count only when the planned values are known and equal.
package abt.lib.plan

# All managed resources in planned_values, including child modules.
managed contains r if {
	walk(input.planned_values.root_module, [_, r])
	is_object(r)
	r.mode == "managed"
	is_string(r.address)
}

of_type(t) := {r | some r in managed; r.type == t}

of_types(ts) := {r | some r in managed; r.type in ts}

addresses(rs) := {r.address | some r in rs}

# Address without instance keys: module.a["x"].aws_s3_bucket.b[0] -> module.a.aws_s3_bucket.b
bare(address) := regex.replace(address, `\[[^\]]*\]`, "")

# Address relative to its module, with or without instance keys.
local_part(address) := concat(".", array.slice(parts, count(parts) - local_len(parts), count(parts))) if {
	parts := split(bare(address), ".")
}

local_len(parts) := 3 if parts[count(parts) - 3] == "data"

else := 2

# "module.a.module.b" for a resource in module b called from module a; "" at the root.
module_path(address) := trim_suffix(trim_suffix(bare(address), local_part(address)), ".")

local_with_key(address) := substring(address, count(prefix) + 1, -1) if {
	prefix := module_prefix_keyed(address)
	prefix != ""
} else := address

# The module prefix as written in the address, instance keys included.
module_prefix_keyed(address) := "" if module_path(address) == ""

module_prefix_keyed(address) := p if {
	module_path(address) != ""
	n := count(split(module_path(address), "."))
	p := concat(".", array.slice(split_keyed(address), 0, n))
}

# Split on dots that are not inside [...] keys.
split_keyed(address) := [x | some m in regex.find_n(`[^.\[]+(\[[^\]]*\])*`, address, -1); x := m]

module_config(path) := input.configuration.root_module if path == ""

module_config(path) := object.get(input.configuration.root_module, steps, null) if {
	path != ""
	names := [n | some i, n in split(path, "."); i % 2 == 1]
	steps := [s | some n in names; some s in ["module_calls", n, "module"]]
}

config(address) := c if {
	m := module_config(module_path(address))
	some c in m.resources
	c.address == local_part(address)
}

# References recorded for an attribute expression, e.g. ["aws_s3_bucket.data.id", "aws_s3_bucket.data"].
refs(address, attr) := rs if {
	rs := config(address).expressions[attr].references
} else := []

# The attribute has an expression in the configuration (set by the author, maybe unknown).
configured(address, attr) if config(address).expressions[attr]

# The author left the attribute out; its planned value, if any, is a provider default.
# Review M-03: an omitted attribute is judged by the documented AWS default, not as unknown.
omitted(address, attr) if {
	config(address)
	not configured(address, attr)
}

# Configuration block of a data source, e.g. "data.aws_iam_policy_document.x".
data_config(address) := c if {
	c := config(address)
	c.mode == "data"
}

# Data source address behind a reference like "data.aws_iam_policy_document.x.json".
data_address(ref) := concat(".", array.slice(parts, 0, 3)) if {
	parts := split(bare(ref), ".")
	parts[0] == "data"
	count(parts) >= 3
}

# A reference made inside the module of `address`, as a full address.
in_module_of(address, ref) := ref if module_path(address) == ""

else := concat(".", [module_prefix_keyed(address), ref])

# True when the attribute is only known after apply.
unknown(address, attr) if {
	some rc in input.resource_changes
	rc.address == address
	rc.change.after_unknown[attr] == true
}

# Resource `res` points at `target` through attribute `attr`, either by a known value
# equal to target.values[target_attr] or by a configuration reference to target.
links_to(res, attr, target, target_attr) if {
	value := res.values[attr]
	value != null
	value == target.values[target_attr]
}

links_to(res, attr, target, _) if {
	module_path(res.address) == module_path(target.address)
	some ref in refs(res.address, attr)
	refers_to(ref, target.address)
}

# `ref` (relative to the module) names `address` or one of its attributes. A reference
# without an instance key names every instance.
refers_to(ref, address) if names(ref, local_with_key(address))

refers_to(ref, address) if names(ref, local_part(address))

names(ref, local) if ref == local

names(ref, local) if startswith(ref, concat("", [local, "."]))

as_list(x) := x if is_array(x)

else := [x]

# Parse an IAM policy document held as a JSON string. Undefined when not a string.
doc(s) := json.unmarshal(s) if is_string(s)

statements(d) := d.Statement if is_array(d.Statement)

else := [d.Statement]

# Verdict for one item from per-resource sets (DESIGN §6.2 "판정 처리 규칙"):
#   na   : no target resources, or no failure but at least one undetermined resource
#   fail : at least one failing resource
#   pass : every target resource is compliant
verdict(targets, failing, undetermined) := "na" if {
	count(targets) == 0
} else := "fail" if {
	count(failing) > 0
} else := "na" if {
	count(undetermined) > 0
} else := "pass"

result(targets, failing, undetermined) := {
	"verdict": verdict(targets, failing, undetermined),
	"targets": sort(addresses(targets)),
	"failing": sort(failing),
	"undetermined": sort(undetermined),
}
