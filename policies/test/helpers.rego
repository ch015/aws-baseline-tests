# Builders for small synthetic plan inputs used by `opa test`.
package abt.test.helpers

res(type, name, values) := {
	"address": concat(".", [type, name]),
	"mode": "managed",
	"type": type,
	"name": name,
	"values": values,
}

plan_of(resources) := {
	"planned_values": {"root_module": {"resources": resources}},
	"configuration": {"root_module": {"resources": []}},
	"resource_changes": [],
}

# Plan whose resources carry configuration references and after_unknown flags.
plan_with(resources, configs, unknowns) := {
	"planned_values": {"root_module": {"resources": resources}},
	"configuration": {"root_module": {"resources": configs}},
	"resource_changes": unknowns,
}

cfg(address, attr, references) := {"address": address, "expressions": {attr: {"references": references}}}

after_unknown(address, attr) := {"address": address, "change": {"after_unknown": {attr: true}}}
