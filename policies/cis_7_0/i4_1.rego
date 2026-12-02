# CIS 7.0.0 4.1 (own summary): at least one multi-region CloudTrail trail that is logging.
# Account requirement: one compliant trail in the plan is enough. Management events are
# recorded unless an event_selector sets include_management_events = false or
# read_write_type other than "All" (advanced selectors are not analysed: catalog partial).
package abt.cis_7_0.i4_1

import data.abt.lib.plan

cis_id := "4.1"

targets := plan.of_type("aws_cloudtrail")

selectors_ok(t) if count(object.get(t.values, "event_selector", [])) == 0

selectors_ok(t) if {
	some s in object.get(t.values, "event_selector", [])
	object.get(s, "include_management_events", true) != false
	object.get(s, "read_write_type", "All") == "All"
}

compliant(t) if {
	t.values.is_multi_region_trail == true
	object.get(t.values, "enable_logging", true) != false
	selectors_ok(t)
}

any_compliant if {
	some t in targets
	compliant(t)
}

failing := set() if any_compliant

else := plan.addresses(targets)

result := plan.result(targets, failing, set())
