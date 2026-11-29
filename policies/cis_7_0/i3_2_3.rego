# CIS 7.0.0 3.2.3 (own summary): RDS instances are not publicly accessible.
# Omitted publicly_accessible takes the documented AWS default (CreateDBInstance): with no
# DB subnet group, Aurora instances are private and non-Aurora instances public; with a
# subnet group, public only when the group is named "default". Review M-03.
package abt.cis_7_0.i3_2_3

import data.abt.lib.plan

cis_id := "3.2.3"

attr := "publicly_accessible"

targets := plan.of_types({"aws_db_instance", "aws_rds_cluster_instance"})

cluster_of(r) := c if {
	some c in plan.of_type("aws_rds_cluster")
	plan.links_to(r, "cluster_identifier", c, "cluster_identifier")
}

# The resource (instance, else its cluster) that sets the DB subnet group.
subnet_source(r) := r if plan.configured(r.address, "db_subnet_group_name")

else := c if {
	c := cluster_of(r)
	plan.configured(c.address, "db_subnet_group_name")
}

aurora(r) if startswith(r.values.engine, "aurora")

default_public(r) := v == "default" if {
	src := subnet_source(r)
	v := src.values.db_subnet_group_name
	is_string(v)
} else := false if {
	not subnet_source(r)
	aurora(r)
} else if {
	not subnet_source(r)
	is_string(r.values.engine)
	not aurora(r)
}

public(r) := r.values[attr] if not plan.unknown(r.address, attr)

public(r) := default_public(r) if {
	plan.unknown(r.address, attr)
	plan.omitted(r.address, attr)
}

failing := {r.address | some r in targets; public(r) == true}

decided(r) if is_boolean(public(r))

undetermined := {r.address | some r in targets; not decided(r)}

result := plan.result(targets, failing, undetermined)
