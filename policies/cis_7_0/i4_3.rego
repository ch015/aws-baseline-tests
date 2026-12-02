# CIS 7.0.0 4.3 (own summary): AWS Config records all supported resource types and is on.
# A recorder passes when its recording_group does not limit the types (all_supported is
# true or omitted) and an aws_config_configuration_recorder_status with is_enabled = true
# names it. Other regions are outside a single plan; the account scan checks each region.
package abt.cis_7_0.i4_3

import data.abt.lib.plan

cis_id := "4.3"

targets := plan.of_type("aws_config_configuration_recorder")

all_types(r) if count(object.get(r.values, "recording_group", [])) == 0

all_types(r) if {
	some g in r.values.recording_group
	object.get(g, "all_supported", true) != false
}

enabled(r) if {
	some s in plan.of_type("aws_config_configuration_recorder_status")
	s.values.is_enabled == true
	plan.links_to(s, "name", r, "name")
}

failing := {r.address | some r in targets; not all_types(r)} | {r.address | some r in targets; not enabled(r)}

result := plan.result(targets, failing, set())
