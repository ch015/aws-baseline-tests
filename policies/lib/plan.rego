# Helpers over OpenTofu/Terraform plan JSON (`tofu show -json`).
# v0.1 limits: root-module configuration only for reference lookups; no count/for_each
# address normalization. Fixtures in this repository follow those limits.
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

config(address) := c if {
	some c in input.configuration.root_module.resources
	c.address == address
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
	some c in input.configuration.root_module.resources
	c.mode == "data"
	c.address == address
}

# Data source address behind a reference like "data.aws_iam_policy_document.x.json".
data_address(ref) := concat(".", array.slice(parts, 0, 3)) if {
	parts := split(ref, ".")
	parts[0] == "data"
	count(parts) >= 3
}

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
	some ref in refs(res.address, attr)
	refers_to(ref, target.address)
}

refers_to(ref, address) if ref == address

refers_to(ref, address) if startswith(ref, concat("", [address, "."]))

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
