# specs

- `cis/VERSION`: target CIS AWS Foundations version and why (DESIGN §4.1).
- `cis/v7.0.0/<id>.yaml`: G0 catalog, one file per item (DESIGN §5.1). Schema: `schema/catalog-entry.schema.json`.
- `tool-maps/`: researcher-made maps from tool check IDs to CIS items (DESIGN §6.2). Committed before the policies they are compared with.
- `schema/expected.schema.json`: per-fixture expectations.

## What the catalog contains, and what it does not

The catalog holds only facts and this project's own words:

- From Prowler's Apache-2.0 mapping `cis_7.0_aws.json@5.53.0`: item id, section number, profile level, CIS assessment status, and Prowler check ids. `abt catalog crosscheck` re-downloads that file (pinned commit, SHA-256 checked) and compares these fields. Nothing else from that file is copied; its CIS text fields are never stored.
- Written by this project: `summary_ko` (short own-words summary), `class`, `condition`, `iac_watch`, `apis`, `impl_lineage`, `rationale_for_class`, `notes`.

No benchmark description, rationale, audit or remediation text is included. Summaries for items whose Prowler entry has no checks are left empty (`review_status: unclassified`) until the CIS PDF is available.

`review_status: draft` means one author wrote the class; it has not been reviewed by a second person (DESIGN §5.1). The `E` class is a draft claim that a runtime check is possible; it is not measured until v0.2.
