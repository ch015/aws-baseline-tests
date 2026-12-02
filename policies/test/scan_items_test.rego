# v0.3 scan items (4.x, 6.x) and child-module support in abt.lib.plan.
package abt.test.scan_items

import data.abt.cis_7_0.i3_1_4
import data.abt.cis_7_0.i4_1
import data.abt.cis_7_0.i4_2
import data.abt.cis_7_0.i4_3
import data.abt.cis_7_0.i4_5
import data.abt.cis_7_0.i4_6
import data.abt.cis_7_0.i4_7
import data.abt.cis_7_0.i6_1_1
import data.abt.cis_7_0.i6_2
import data.abt.cis_7_0.i6_3
import data.abt.cis_7_0.i6_4
import data.abt.cis_7_0.i6_5
import data.abt.cis_7_0.i6_7
import data.abt.lib.plan
import data.abt.test.helpers as h

# ---------------------------------------------------------------- 6.3 / 6.4 security groups
ing(cidrs, v6, from, to, proto) := {
	"cidr_blocks": cidrs, "ipv6_cidr_blocks": v6, "from_port": from,
	"to_port": to, "protocol": proto,
}

test_6_3_ssh_world_fail if {
	sg := h.res("aws_security_group", "s", {"ingress": [ing(["0.0.0.0/0"], [], 22, 22, "tcp")]})
	i6_3.result.verdict == "fail" with input as h.plan_of([sg])
}

test_6_3_range_covering_rdp_fail if {
	sg := h.res("aws_security_group", "s", {"ingress": [ing(["0.0.0.0/0"], [], 3000, 4000, "6")]})
	i6_3.result.verdict == "fail" with input as h.plan_of([sg])
}

test_6_3_all_protocols_fail if {
	sg := h.res("aws_security_group", "s", {"ingress": [ing(["0.0.0.0/0"], [], 0, 0, "-1")]})
	i6_3.result.verdict == "fail" with input as h.plan_of([sg])
}

test_6_3_https_world_pass if {
	sg := h.res("aws_security_group", "s", {"ingress": [ing(["0.0.0.0/0"], [], 443, 443, "tcp")]})
	i6_3.result.verdict == "pass" with input as h.plan_of([sg])
}

test_6_3_ssh_private_pass if {
	sg := h.res("aws_security_group", "s", {"ingress": [ing(["10.0.0.0/8"], [], 22, 22, "tcp")]})
	i6_3.result.verdict == "pass" with input as h.plan_of([sg])
}

test_6_3_udp_3389_pass if {
	sg := h.res("aws_security_group", "s", {"ingress": [ing(["0.0.0.0/0"], [], 3389, 3389, "udp")]})
	i6_3.result.verdict == "pass" with input as h.plan_of([sg])
}

test_6_3_standalone_rule_fail if {
	r := h.res("aws_security_group_rule", "r", {
		"type": "ingress", "cidr_blocks": ["0.0.0.0/0"], "from_port": 22,
		"to_port": 22, "protocol": "tcp",
	})
	i6_3.result.failing == ["aws_security_group_rule.r"] with input as h.plan_of([r])
}

test_6_3_egress_rule_ignored if {
	r := h.res("aws_security_group_rule", "r", {
		"type": "egress", "cidr_blocks": ["0.0.0.0/0"], "from_port": 22,
		"to_port": 22, "protocol": "tcp",
	})
	i6_3.result.verdict == "pass" with input as h.plan_of([r])
}

test_6_3_vpc_ingress_rule_all_fail if {
	r := h.res("aws_vpc_security_group_ingress_rule", "r", {"cidr_ipv4": "0.0.0.0/0", "ip_protocol": "-1"})
	i6_3.result.verdict == "fail" with input as h.plan_of([r])
}

test_6_4_ipv6_world_fail_but_6_3_pass if {
	sg := h.res("aws_security_group", "s", {"ingress": [ing([], ["::/0"], 22, 22, "tcp")]})
	i6_4.result.verdict == "fail" with input as h.plan_of([sg])
	i6_3.result.verdict == "pass" with input as h.plan_of([sg])
}

# ---------------------------------------------------------------- 6.2 network ACLs
test_6_2_nacl_allow_ssh_world_fail if {
	n := h.res("aws_network_acl", "n", {"ingress": [{
		"action": "allow", "cidr_block": "0.0.0.0/0", "ipv6_cidr_block": "",
		"from_port": 22, "to_port": 22, "protocol": "tcp",
	}]})
	i6_2.result.verdict == "fail" with input as h.plan_of([n])
}

test_6_2_nacl_deny_pass if {
	n := h.res("aws_network_acl", "n", {"ingress": [{
		"action": "deny", "cidr_block": "0.0.0.0/0", "ipv6_cidr_block": "",
		"from_port": 22, "to_port": 22, "protocol": "tcp",
	}]})
	i6_2.result.verdict == "pass" with input as h.plan_of([n])
}

test_6_2_nacl_rule_ipv6_all_fail if {
	r := h.res("aws_network_acl_rule", "r", {
		"egress": false, "rule_action": "allow", "ipv6_cidr_block": "::/0",
		"protocol": "-1", "from_port": 0, "to_port": 0,
	})
	i6_2.result.verdict == "fail" with input as h.plan_of([r])
}

# ---------------------------------------------------------------- 6.5 default security group
vpc := h.res("aws_vpc", "v", {"cidr_block": "10.0.0.0/16"})

test_6_5_vpc_without_managed_default_fail if i6_5.result.verdict == "fail" with input as h.plan_of([vpc])

test_6_5_managed_empty_default_pass if {
	d := h.res("aws_default_security_group", "d", {"ingress": [], "egress": []})
	inp := h.plan_with([vpc, d], [h.cfg(d.address, "vpc_id", ["aws_vpc.v.id", "aws_vpc.v"])], [h.after_unknown(d.address, "vpc_id")])
	i6_5.result.verdict == "pass" with input as inp
}

test_6_5_default_with_rules_fail if {
	d := h.res("aws_default_security_group", "d", {"ingress": [ing(["10.0.0.0/8"], [], 0, 0, "-1")], "egress": []})
	inp := h.plan_with([vpc, d], [h.cfg(d.address, "vpc_id", ["aws_vpc.v.id"])], [])
	i6_5.result.failing == ["aws_default_security_group.d"] with input as inp
}

test_6_5_unlinkable_default_undetermined if {
	d := h.res("aws_default_security_group", "d", {"ingress": [], "egress": []})
	inp := h.plan_with([vpc, d], [h.cfg(d.address, "vpc_id", ["local.vpc_id"])], [h.after_unknown(d.address, "vpc_id")])
	i6_5.result.verdict == "na" with input as inp
}

# ---------------------------------------------------------------- 6.1.1, 6.7
test_6_1_1 if {
	i6_1_1.result.verdict == "pass" with input as h.plan_of([h.res("aws_ebs_encryption_by_default", "e", {"enabled": true})])
	i6_1_1.result.verdict == "fail" with input as h.plan_of([h.res("aws_ebs_encryption_by_default", "e", {"enabled": false})])
	i6_1_1.result.verdict == "na" with input as h.plan_of([])
}

inst(tokens) := h.res("aws_instance", "i", {"metadata_options": [{"http_tokens": tokens, "http_endpoint": "enabled"}]})

test_6_7_required_pass if i6_7.result.verdict == "pass" with input as h.plan_of([inst("required")])

test_6_7_optional_fail if i6_7.result.verdict == "fail" with input as h.plan_of([inst("optional")])

test_6_7_omitted_undetermined if i6_7.result.verdict == "na" with input as h.plan_of([h.res("aws_instance", "i", {})])

test_6_7_account_default_required_pass if {
	d := h.res("aws_ec2_instance_metadata_defaults", "d", {"http_tokens": "required"})
	i6_7.result.verdict == "pass" with input as h.plan_of([h.res("aws_instance", "i", {}), d])
}

test_6_7_launch_template_optional_fail if {
	lt := h.res("aws_launch_template", "t", {"metadata_options": [{"http_tokens": "optional"}]})
	i6_7.result.verdict == "fail" with input as h.plan_of([lt])
}

# ---------------------------------------------------------------- 4.x CloudTrail, Config, KMS, flow logs
trail(multi, validation) := h.res("aws_cloudtrail", "t", {
	"is_multi_region_trail": multi,
	"enable_log_file_validation": validation, "enable_logging": true, "kms_key_id": null,
})

test_4_1_multi_region_pass if i4_1.result.verdict == "pass" with input as h.plan_of([trail(true, false)])

test_4_1_single_region_fail if i4_1.result.verdict == "fail" with input as h.plan_of([trail(false, false)])

test_4_1_management_events_off_fail if {
	t := h.res("aws_cloudtrail", "t", {
		"is_multi_region_trail": true, "enable_logging": true,
		"event_selector": [{"include_management_events": false, "read_write_type": "All"}],
	})
	i4_1.result.verdict == "fail" with input as h.plan_of([t])
}

test_4_2 if {
	i4_2.result.verdict == "pass" with input as h.plan_of([trail(true, true)])
	i4_2.result.verdict == "fail" with input as h.plan_of([trail(true, false)])
}

test_4_5_omitted_fail if i4_5.result.verdict == "fail" with input as h.plan_of([trail(true, true)])

test_4_5_unknown_configured_pass if {
	t := h.res("aws_cloudtrail", "t", {})
	inp := h.plan_with([t], [h.cfg(t.address, "kms_key_id", ["aws_kms_key.k.arn"])], [h.after_unknown(t.address, "kms_key_id")])
	i4_5.result.verdict == "pass" with input as inp
}

test_4_6 if {
	i4_6.result.verdict == "pass" with input as h.plan_of([h.res("aws_kms_key", "k", {"enable_key_rotation": true})])
	i4_6.result.verdict == "fail" with input as h.plan_of([h.res("aws_kms_key", "k", {"enable_key_rotation": false})])
	i4_6.result.verdict == "na" with input as h.plan_of([h.res("aws_kms_key", "k", {
		"enable_key_rotation": false,
		"customer_master_key_spec": "RSA_2048", "key_usage": "SIGN_VERIFY",
	})])
}

test_4_3 if {
	r := h.res("aws_config_configuration_recorder", "r", {"name": "default", "recording_group": [{"all_supported": true}]})
	on := h.res("aws_config_configuration_recorder_status", "s", {"name": "default", "is_enabled": true})
	off := h.res("aws_config_configuration_recorder_status", "s", {"name": "default", "is_enabled": false})
	i4_3.result.verdict == "pass" with input as h.plan_of([r, on])
	i4_3.result.verdict == "fail" with input as h.plan_of([r, off])
	i4_3.result.verdict == "fail" with input as h.plan_of([r])
}

test_4_7_linked_flow_log_pass if {
	f := h.res("aws_flow_log", "f", {})
	inp := h.plan_with([vpc, f], [h.cfg(f.address, "vpc_id", ["aws_vpc.v.id", "aws_vpc.v"])], [h.after_unknown(f.address, "vpc_id")])
	i4_7.result.verdict == "pass" with input as inp
}

test_4_7_no_flow_log_fail if i4_7.result.verdict == "fail" with input as h.plan_of([vpc])

test_4_7_flow_log_through_local_undetermined if {
	f := h.res("aws_flow_log", "f", {})
	inp := h.plan_with([vpc, f], [h.cfg(f.address, "vpc_id", ["local.vpc_id"])], [h.after_unknown(f.address, "vpc_id")])
	i4_7.result.verdict == "na" with input as inp
}

# ---------------------------------------------------------------- child modules (abt.lib.plan)
mres(module, type, name, key, values) := {
	"address": sprintf("%s.%s.%s%s", [module, type, name, key]),
	"mode": "managed", "type": type, "name": name, "values": values,
}

modplan(resources, module_resources) := {
	"planned_values": {"root_module": {"child_modules": [{"address": "module.b", "resources": resources}]}},
	"configuration": {"root_module": {"module_calls": {"b": {"module": {"resources": module_resources}}}}},
	"resource_changes": [],
}

pab_on := {"block_public_acls": true, "block_public_policy": true, "ignore_public_acls": true, "restrict_public_buckets": true}

test_module_reference_links_inside_the_module if {
	b := mres("module.b", "aws_s3_bucket", "this", "[0]", {})
	p := mres("module.b", "aws_s3_bucket_public_access_block", "this", "[0]", pab_on)
	cfgs := [{"address": "aws_s3_bucket_public_access_block.this", "expressions": {"bucket": {"references": [
		"aws_s3_bucket.this[0].id", "aws_s3_bucket.this[0]", "aws_s3_bucket.this",
	]}}}]
	i3_1_4.result.verdict == "pass" with input as modplan([b, p], cfgs)
}

test_module_reference_does_not_cross_modules if {
	b := mres("module.a", "aws_s3_bucket", "this", "[0]", {})
	p := mres("module.b", "aws_s3_bucket_public_access_block", "this", "[0]", pab_on)
	cfgs := [{"address": "aws_s3_bucket_public_access_block.this", "expressions": {"bucket": {"references": [
		"aws_s3_bucket.this[0].id",
	]}}}]
	inp := {
		"planned_values": {"root_module": {"child_modules": [{"address": "module.a", "resources": [b]}, {"address": "module.b", "resources": [p]}]}},
		"configuration": {"root_module": {"module_calls": {"b": {"module": {"resources": cfgs}}}}},
		"resource_changes": [],
	}
	i3_1_4.result.verdict == "fail" with input as inp
}

test_address_helpers if {
	plan.local_part(`module.a["x.y"].module.c.aws_s3_bucket.b[0]`) == "aws_s3_bucket.b"
	plan.module_path(`module.a["x.y"].module.c.aws_s3_bucket.b[0]`) == "module.a.module.c"
	plan.local_part("module.m.data.aws_iam_policy_document.d") == "data.aws_iam_policy_document.d"
	plan.module_path("aws_s3_bucket.b") == ""
	plan.in_module_of("module.m[0].aws_s3_bucket_policy.p", "data.x.y") == "module.m[0].data.x.y"
}

# ---------------------------------------------------------------- unknown CIDR (review v0.3 M-02)
# Shapes as `tofu show -json` writes them (checked on a real plan): the unknown value is
# missing from values and marked true in after_unknown, per ingress element.
change(address, after, unknown) := {"address": address, "change": {"after": after, "after_unknown": unknown}}

test_6_3_unknown_inline_cidr_is_undetermined if {
	el := {"from_port": 22, "to_port": 22, "protocol": "tcp", "ipv6_cidr_blocks": []}
	sg := h.res("aws_security_group", "s", {"ingress": [el]})
	rc := change(sg.address, {"ingress": [el]}, {"ingress": [{"cidr_blocks": true, "ipv6_cidr_blocks": []}]})
	inp := h.plan_with([sg], [], [rc])
	i6_3.result.verdict == "na" with input as inp
	i6_3.result.undetermined == ["aws_security_group.s"] with input as inp
}

test_6_3_unknown_cidr_list_element_is_undetermined if {
	r := h.res("aws_security_group_rule", "r", {"type": "ingress", "from_port": 22, "to_port": 22, "protocol": "tcp", "cidr_blocks": ["10.0.0.0/8"]})
	rc := change(r.address, r.values, {"cidr_blocks": [false, true]})
	i6_3.result.undetermined == ["aws_security_group_rule.r"] with input as h.plan_with([r], [], [rc])
}

test_6_3_unknown_cidr_on_standalone_rules_is_undetermined if {
	r := h.res("aws_security_group_rule", "r", {"type": "ingress", "from_port": 3389, "to_port": 3389, "protocol": "tcp"})
	v := h.res("aws_vpc_security_group_ingress_rule", "v", {"from_port": 22, "to_port": 22, "ip_protocol": "tcp"})
	inp := h.plan_with([r, v], [], [
		change(r.address, r.values, {"cidr_blocks": true}),
		change(v.address, v.values, {"cidr_ipv4": true}),
	])
	i6_3.result.undetermined == ["aws_security_group_rule.r", "aws_vpc_security_group_ingress_rule.v"] with input as inp
}

test_6_3_unknown_source_group_is_still_decided if {
	# A rule that names another security group (unknown id) opens nothing to 0.0.0.0/0.
	el := {"from_port": 443, "to_port": 443, "protocol": "tcp", "cidr_blocks": [], "ipv6_cidr_blocks": []}
	sg := h.res("aws_security_group", "s", {"ingress": [el]})
	rc := change(sg.address, {"ingress": [el]}, {"ingress": [{"cidr_blocks": [], "security_groups": true}]})
	i6_3.result.verdict == "pass" with input as h.plan_with([sg], [], [rc])
}

test_6_3_unknown_port_on_world_rule_is_undetermined if {
	el := {"protocol": "tcp", "cidr_blocks": ["0.0.0.0/0"], "ipv6_cidr_blocks": []}
	sg := h.res("aws_security_group", "s", {"ingress": [el]})
	rc := change(sg.address, {"ingress": [el]}, {"ingress": [{"from_port": true, "to_port": true}]})
	i6_3.result.verdict == "na" with input as h.plan_with([sg], [], [rc])
}

test_6_3_unknown_ipv6_does_not_block_6_3_but_blocks_6_4 if {
	el := {"from_port": 22, "to_port": 22, "protocol": "tcp", "cidr_blocks": ["10.0.0.0/8"]}
	sg := h.res("aws_security_group", "s", {"ingress": [el]})
	inp := h.plan_with([sg], [], [change(sg.address, {"ingress": [el]}, {"ingress": [{"ipv6_cidr_blocks": true}]})])
	i6_3.result.verdict == "pass" with input as inp
	i6_4.result.verdict == "na" with input as inp
	i6_4.result.undetermined == ["aws_security_group.s"] with input as inp
}

test_6_3_failure_wins_over_unknown if {
	world := {"from_port": 22, "to_port": 22, "protocol": "tcp", "cidr_blocks": ["0.0.0.0/0"]}
	other := {"from_port": 3389, "to_port": 3389, "protocol": "tcp"}
	sg := h.res("aws_security_group", "s", {"ingress": [world, other]})
	rc := change(sg.address, sg.values, {"ingress": [{}, {"cidr_blocks": true}]})
	i6_3.result.verdict == "fail" with input as h.plan_with([sg], [], [rc])
}

test_6_3_unset_computed_ingress_is_decided if {
	# No inline rules: the provider marks the whole list computed (seen in real plans of
	# terraform-aws-vpc and terraform-aws-security-group). Separate rules are judged themselves.
	sg := h.res("aws_security_group", "s", {})
	i6_3.result.verdict == "pass" with input as h.plan_with([sg], [], [change(sg.address, {"ingress": null}, {"ingress": true})])
}

test_6_3_dynamic_block_of_unknown_length_is_undetermined if {
	el := {"description": "", "ipv6_cidr_blocks": [], "self": false}
	sg := h.res("aws_security_group", "s", {"ingress": [el]})
	unk := {"ingress": [{"cidr_blocks": true, "from_port": true, "protocol": true, "to_port": true}]}
	i6_3.result.verdict == "na" with input as h.plan_with([sg], [], [change(sg.address, {"ingress": [el]}, unk)])
}

test_6_2_unknown_nacl_cidr_is_undetermined if {
	el := {"rule_no": 100, "action": "allow", "protocol": "tcp", "from_port": 22, "to_port": 22, "ipv6_cidr_block": ""}
	n := h.res("aws_network_acl", "n", {"ingress": [el]})
	r := h.res("aws_network_acl_rule", "r", {"egress": false, "rule_action": "allow", "protocol": "-1", "rule_number": 10})
	inp := h.plan_with([n, r], [], [
		change(n.address, n.values, {"ingress": [{"cidr_block": true}]}),
		change(r.address, r.values, {"cidr_block": true}),
	])
	i6_2.result.verdict == "na" with input as inp
	i6_2.result.undetermined == ["aws_network_acl.n", "aws_network_acl_rule.r"] with input as inp
}

# ---------------------------------------------------------------- NACL rule order (review v0.3 m-02)
nacl_in(no, action, proto, from, to, cidr) := {
	"rule_no": no, "action": action, "protocol": proto, "from_port": from, "to_port": to,
	"cidr_block": cidr, "ipv6_cidr_block": "",
}

test_6_2_denies_before_allow_all_pass if {
	n := h.res("aws_network_acl", "n", {"ingress": [
		nacl_in(100, "allow", "-1", 0, 0, "0.0.0.0/0"),
		nacl_in(50, "deny", "tcp", 22, 22, "0.0.0.0/0"),
		nacl_in(60, "deny", "6", 3389, 3389, "0.0.0.0/0"),
	]})
	i6_2.result.verdict == "pass" with input as h.plan_of([n])
}

test_6_2_allow_all_before_deny_fail if {
	n := h.res("aws_network_acl", "n", {"ingress": [
		nacl_in(50, "allow", "-1", 0, 0, "0.0.0.0/0"),
		nacl_in(100, "deny", "tcp", 22, 22, "0.0.0.0/0"),
	]})
	i6_2.result.failing == ["aws_network_acl.n"] with input as h.plan_of([n])
}

test_6_2_one_admin_port_left_open_fail if {
	n := h.res("aws_default_network_acl", "d", {"ingress": [
		nacl_in(50, "deny", "tcp", 22, 22, "0.0.0.0/0"),
		nacl_in(100, "allow", "tcp", 0, 65535, "0.0.0.0/0"),
	]})
	i6_2.result.verdict == "fail" with input as h.plan_of([n])
}

test_6_2_narrow_deny_does_not_close_the_port if {
	n := h.res("aws_network_acl", "n", {"ingress": [
		nacl_in(50, "deny", "tcp", 22, 22, "203.0.113.0/24"),
		nacl_in(60, "deny", "tcp", 3389, 3389, "0.0.0.0/0"),
		nacl_in(100, "allow", "-1", 0, 0, "0.0.0.0/0"),
	]})
	i6_2.result.verdict == "fail" with input as h.plan_of([n])
}

test_6_2_standalone_rules_of_one_acl_are_ordered if {
	deny := h.res("aws_network_acl_rule", "deny22", {
		"network_acl_id": "acl-1", "egress": false, "rule_action": "deny", "rule_number": 10,
		"protocol": "-1", "from_port": 0, "to_port": 0, "cidr_block": "0.0.0.0/0",
	})
	allow := h.res("aws_network_acl_rule", "all", {
		"network_acl_id": "acl-1", "egress": false, "rule_action": "allow", "rule_number": 100,
		"protocol": "-1", "from_port": 0, "to_port": 0, "cidr_block": "0.0.0.0/0",
	})
	i6_2.result.verdict == "pass" with input as h.plan_of([deny, allow])
}

test_6_2_standalone_rules_linked_by_reference_are_ordered if {
	n := h.res("aws_network_acl", "n", {})
	deny := h.res("aws_network_acl_rule", "deny", {
		"egress": false, "rule_action": "deny", "rule_number": 10,
		"protocol": "-1", "from_port": 0, "to_port": 0, "cidr_block": "0.0.0.0/0",
	})
	allow := h.res("aws_network_acl_rule", "allow", {
		"egress": false, "rule_action": "allow", "rule_number": 100,
		"protocol": "-1", "from_port": 0, "to_port": 0, "cidr_block": "0.0.0.0/0",
	})
	cfgs := [
		h.cfg(deny.address, "network_acl_id", ["aws_network_acl.n.id", "aws_network_acl.n"]),
		h.cfg(allow.address, "network_acl_id", ["aws_network_acl.n.id", "aws_network_acl.n"]),
	]
	i6_2.result.verdict == "pass" with input as h.plan_with([n, deny, allow], cfgs, [])
}
