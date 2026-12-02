# aws-baseline-tests runtime report: v0.3-runtime-pairs

- run_id: `v0.3-runtime-pairs-18c6c9873b3d`
- fixtures: 53 of 53 (14 compliant, 39 mutants)
- items with a runtime check: 11 (2.8, 2.9, 2.13, 2.14, 2.16, 3.1.1, 3.1.4, 3.2.1, 3.2.2, 3.2.3, 3.3.1)
- backends: B-moto-pypi (lineage moto, pypi 5.2.6); C-floci-docker (lineage floci, docker 2.5.0, docker.io/floci/floci@sha256:a0fbf944d7f338cc0856f1ef83831ea749ff2be71956eb7a7fce08fc21458e19, ran linux/arm64 sha256:6239c04b56a0f7f8032e0ffd7d070c73394269212b9b340467e539e9f4d61788, Docker Engine 29.9.2)
- every backend is an emulator on loopback. Agreement here is **agreement between emulators and with the reviewed expectations**, not agreement with AWS (DESIGN §6.3).


## Deploy Success

| backend | Deploy Success [Wilson 95%] | failed fixtures |
|---|---|---|
| B-moto-pypi | 0.89 (47/53) [0.77, 0.95] | ec2_instance/equiv-profile-name: Error: creating EC2 Instance: operation error EC2: RunInstances, https response error StatusCode: 404, RequestID: <id>, api error NoSuchEntity: Instance profile; rds/m-minor-cluster-instance: Error: reading RDS DB Instance (abt-db): couldn't find resource with aws_db_instance.db, on main.tf line 2, in resource "aws_db_instance" "db":; rds/m-minor-second-db: Error: reading RDS DB Instance (abt-db): couldn't find resource with aws_db_instance.db, on main.tf line 2, in resource "aws_db_instance" "db":; rds/m-public-aurora-default-subnet: Error: reading RDS DB Instance (abt-db): couldn't find resource with aws_db_instance.db, on main.tf line 2, in resource "aws_db_instance" "db":; rds/m-public-cluster-instance: Error: reading RDS DB Instance (abt-db): couldn't find resource with aws_db_instance.db, on main.tf line 2, in resource "aws_db_instance" "db":; rds/m-public-second-db: Error: reading RDS DB Instance (abt-db): couldn't find resource with aws_db_instance.db, on main.tf line 2, in resource "aws_db_instance" "db": |
| C-floci-docker | 0.98 (52/53) [0.90, 1.00] | ec2_instance/equiv-profile-name: Error: creating EC2 Instance: operation error EC2: RunInstances, https response error StatusCode: 400, RequestID: <id>, api error InvalidParameterValue: Invalid |

## Egress gate

Requests that tried to reach a host other than the emulator (refused locally, never sent):

- B-moto-pypi: 0 refused
- C-floci-docker: 0 refused

Emulator container sockets, sampled after every fixture (`/proc/net`, Docker backends). A sample sees open TCP sockets and those closed in the last 60 s, not short UDP exchanges; peers outside loopback and private ranges:

- B-moto-pypi: 0 sample(s), external peers: none
- C-floci-docker: 53 sample(s), external peers: none

## Accuracy against the reviewed expectations

Same rules as the static report (DESIGN §6.2): `na` and `error` stay in the denominator, so a failed apply counts against the runtime tool here. Each runtime tool is scored on Q_{v,b}, the items whose Attribute Support on its backend is 1; the excluded column counts eligible items outside it. ours-static is the v0.1 Rego policy set on the same fixtures.

| tool | \|Q_v\| | outside Q_v / Q_v,b | VC | VC^0.9 | macro VDR [bootstrap 95%] | macro FPR | micro VDR | micro FPR |
|---|---|---|---|---|---|---|---|---|
| ours-static | 11 | 0 | 0.91 (10/11) [0.62, 0.98] | 0.91 (10/11) [0.62, 0.98] | 0.97 [0.91, 1.00] | 0.00 [0.00, 0.00] | 0.97 (38/39) [0.87, 1.00] | 0.00 (0/26) [0.00, 0.13] |
| ours-runtime@B-moto-pypi | 11 | 0 | 0.82 (9/11) [0.52, 0.95] | 0.82 (9/11) [0.52, 0.95] | 0.87 [0.68, 1.00] | 0.00 [0.00, 0.00] | 0.87 (34/39) [0.73, 0.94] | 0.00 (0/26) [0.00, 0.13] |
| ours-runtime@C-floci-docker | 11 | 0 | 0.73 (8/11) [0.43, 0.90] | 0.73 (8/11) [0.43, 0.90] | 0.95 [0.87, 1.00] | 0.09 [0.00, 0.27] | 0.95 (37/39) [0.83, 0.99] | 0.08 (2/26) [0.02, 0.24] |
- Q_v,b for ours-runtime@B-moto-pypi: 11 item(s)
- Q_v,b for ours-runtime@C-floci-docker: 11 item(s)

## Accuracy on fixtures that deployed

Same scoring, restricted to the fixtures whose `tofu apply` succeeded on that backend. It separates check results from emulator or fixture apply failures; it is not the main metric.

| tool | \|Q_v\| | outside Q_v,b | VC | VC^0.9 | macro VDR [bootstrap 95%] | macro FPR | micro VDR | micro FPR |
|---|---|---|---|---|---|---|---|---|
| ours-runtime@B-moto-pypi | 8 | 0 | 1.00 (8/8) [0.68, 1.00] | 1.00 (8/8) [0.68, 1.00] | 1.00 [1.00, 1.00] | 0.00 [0.00, 0.00] | 1.00 (29/29) [0.88, 1.00] | 0.00 (0/20) [0.00, 0.16] |
| ours-runtime@C-floci-docker | 10 | 0 | 0.70 (7/10) [0.40, 0.89] | 0.70 (7/10) [0.40, 0.89] | 0.94 [0.86, 1.00] | 0.10 [0.00, 0.30] | 0.94 (34/36) [0.82, 0.98] | 0.08 (2/24) [0.02, 0.26] |
- ours-runtime@B-moto-pypi: left out 6 fixture(s) that did not deploy
- ours-runtime@C-floci-docker: left out 1 fixture(s) that did not deploy

## Attribute Support

Share of each item's catalog (service, API) pairs that answered with a value on at least one fixture.

| item | ours-runtime@B-moto-pypi | ours-runtime@C-floci-docker |
|---|---|---|
| 2.8 | 1.00 (1/1) [0.21, 1.00] | 1.00 (1/1) [0.21, 1.00] |
| 2.9 | 1.00 (1/1) [0.21, 1.00] | 1.00 (1/1) [0.21, 1.00] |
| 2.13 | 1.00 (2/2) [0.34, 1.00] | 1.00 (2/2) [0.34, 1.00] |
| 2.14 | 1.00 (2/2) [0.34, 1.00] | 1.00 (2/2) [0.34, 1.00] |
| 2.16 | 1.00 (1/1) [0.21, 1.00] | 1.00 (1/1) [0.21, 1.00] |
| 3.1.1 | 1.00 (1/1) [0.21, 1.00] | 1.00 (1/1) [0.21, 1.00] |
| 3.1.4 | 1.00 (2/2) [0.34, 1.00] | 1.00 (2/2) [0.34, 1.00] |
| 3.2.1 | 1.00 (2/2) [0.34, 1.00] | 1.00 (2/2) [0.34, 1.00] |
| 3.2.2 | 1.00 (1/1) [0.21, 1.00] | 1.00 (1/1) [0.21, 1.00] |
| 3.2.3 | 1.00 (1/1) [0.21, 1.00] | 1.00 (1/1) [0.21, 1.00] |
| 3.3.1 | 1.00 (1/1) [0.21, 1.00] | 1.00 (1/1) [0.21, 1.00] |

## Static–Runtime agreement (DESIGN §6.4)

Pairs where both ours-static and the runtime check decided pass/fail.

| backend | agreement | comparable rate | κ | disagreeing (item: fixtures) |
|---|---|---|---|---|
| ours-runtime@B-moto-pypi | 1.00 (91/91) [0.96, 1.00] | 0.16 (91/583) [0.13, 0.19] | 1.0 | — |
| ours-runtime@C-floci-docker | 0.92 (98/106) [0.86, 0.96] | 0.18 (106/583) [0.15, 0.22] | 0.8396 | 2.14: iam_principals/baseline, iam_principals/equiv-wildcards-scoped, iam_principals/m-policy-attachment-users, iam_principals/m-user-attach-exclusive, iam_principals/m-user-inline, iam_principals/m-user-managed-attach; 3.1.4: s3/m-pab-dropped; 3.2.3: rds/m-public-aurora-default-subnet |

## Backend agreement

| pair | kind | agreement | comparable rate | κ |
|---|---|---|---|---|
| ours-runtime@B-moto-pypi vs ours-runtime@C-floci-docker | independent | 0.96 (163/170) [0.92, 0.98] | 0.29 (170/583) [0.26, 0.33] | 0.9065 |

Shared-implementation pairs (same lineage) are reported for completeness and are not fidelity evidence.

## E_strict / E_lenient (DESIGN §7.3)

A backend confirms an item when the item is in its Q_v,b and every deployed fixture with a reviewed expectation got the expected verdict. E_strict needs two different lineages to confirm; E_lenient one. Emulator agreement only, not AWS.

- E_strict (8): 2.8, 2.9, 2.13, 2.16, 3.1.1, 3.2.1, 3.2.2, 3.3.1
- E_lenient only (3): 2.14, 3.1.4, 3.2.3
- neither (0): —

| item | E_strict | E_lenient | B-moto-pypi | C-floci-docker |
|---|---|---|---|---|
| 2.8 | yes | yes | confirms (5) | confirms (5) |
| 2.9 | yes | yes | confirms (5) | confirms (5) |
| 2.13 | yes | yes | confirms (6) | confirms (6) |
| 2.14 | no | yes | confirms (12) | 6/12 differ |
| 2.16 | yes | yes | confirms (4) | confirms (4) |
| 3.1.1 | yes | yes | confirms (8) | confirms (8) |
| 3.1.4 | no | yes | confirms (7) | 1/7 differ |
| 3.2.1 | yes | yes | confirms (5) | confirms (10) |
| 3.2.2 | yes | yes | confirms (3) | confirms (8) |
| 3.2.3 | no | yes | confirms (4) | 1/9 differ |
| 3.3.1 | yes | yes | confirms (5) | confirms (5) |

## Deviations (runtime verdict ≠ reviewed expectation)

25 record(s); full list in `deviations.json`. Each needs a human decision (emulator deviation, fixture or expectation error, or check error); see docs/adjudication.md.

| backend | item | fixture | expected | observed | detail |
|---|---|---|---|---|---|
| B-moto-pypi | 2.16 | ec2_instance/equiv-profile-name | pass | error | deploy failed: Error: creating EC2 Instance: operation error EC2: RunInstances, https response error StatusCode: 404, RequestID: <id>, api error NoSuchEntity: Instance profile abt-existing-profile not |
| B-moto-pypi | 3.2.1 | rds/m-minor-cluster-instance | pass | error | deploy failed: Error: reading RDS DB Instance (abt-db): couldn't find resource with aws_db_instance.db, on main.tf line 2, in resource "aws_db_instance" "db": |
| B-moto-pypi | 3.2.1 | rds/m-minor-second-db | pass | error | deploy failed: Error: reading RDS DB Instance (abt-db): couldn't find resource with aws_db_instance.db, on main.tf line 2, in resource "aws_db_instance" "db": |
| B-moto-pypi | 3.2.1 | rds/m-public-aurora-default-subnet | pass | error | deploy failed: Error: reading RDS DB Instance (abt-db): couldn't find resource with aws_db_instance.db, on main.tf line 2, in resource "aws_db_instance" "db": |
| B-moto-pypi | 3.2.1 | rds/m-public-cluster-instance | pass | error | deploy failed: Error: reading RDS DB Instance (abt-db): couldn't find resource with aws_db_instance.db, on main.tf line 2, in resource "aws_db_instance" "db": |
| B-moto-pypi | 3.2.1 | rds/m-public-second-db | pass | error | deploy failed: Error: reading RDS DB Instance (abt-db): couldn't find resource with aws_db_instance.db, on main.tf line 2, in resource "aws_db_instance" "db": |
| B-moto-pypi | 3.2.2 | rds/m-minor-cluster-instance | fail | error | deploy failed: Error: reading RDS DB Instance (abt-db): couldn't find resource with aws_db_instance.db, on main.tf line 2, in resource "aws_db_instance" "db": |
| B-moto-pypi | 3.2.2 | rds/m-minor-second-db | fail | error | deploy failed: Error: reading RDS DB Instance (abt-db): couldn't find resource with aws_db_instance.db, on main.tf line 2, in resource "aws_db_instance" "db": |
| B-moto-pypi | 3.2.2 | rds/m-public-aurora-default-subnet | pass | error | deploy failed: Error: reading RDS DB Instance (abt-db): couldn't find resource with aws_db_instance.db, on main.tf line 2, in resource "aws_db_instance" "db": |
| B-moto-pypi | 3.2.2 | rds/m-public-cluster-instance | pass | error | deploy failed: Error: reading RDS DB Instance (abt-db): couldn't find resource with aws_db_instance.db, on main.tf line 2, in resource "aws_db_instance" "db": |
| B-moto-pypi | 3.2.2 | rds/m-public-second-db | pass | error | deploy failed: Error: reading RDS DB Instance (abt-db): couldn't find resource with aws_db_instance.db, on main.tf line 2, in resource "aws_db_instance" "db": |
| B-moto-pypi | 3.2.3 | rds/m-minor-cluster-instance | pass | error | deploy failed: Error: reading RDS DB Instance (abt-db): couldn't find resource with aws_db_instance.db, on main.tf line 2, in resource "aws_db_instance" "db": |
| B-moto-pypi | 3.2.3 | rds/m-minor-second-db | pass | error | deploy failed: Error: reading RDS DB Instance (abt-db): couldn't find resource with aws_db_instance.db, on main.tf line 2, in resource "aws_db_instance" "db": |
| B-moto-pypi | 3.2.3 | rds/m-public-aurora-default-subnet | fail | error | deploy failed: Error: reading RDS DB Instance (abt-db): couldn't find resource with aws_db_instance.db, on main.tf line 2, in resource "aws_db_instance" "db": |
| B-moto-pypi | 3.2.3 | rds/m-public-cluster-instance | fail | error | deploy failed: Error: reading RDS DB Instance (abt-db): couldn't find resource with aws_db_instance.db, on main.tf line 2, in resource "aws_db_instance" "db": |
| B-moto-pypi | 3.2.3 | rds/m-public-second-db | fail | error | deploy failed: Error: reading RDS DB Instance (abt-db): couldn't find resource with aws_db_instance.db, on main.tf line 2, in resource "aws_db_instance" "db": |
| C-floci-docker | 2.14 | iam_principals/baseline | pass | fail | full admin via arn:aws:iam::aws:policy/AWSMcpServiceActionsFullAccess, arn:aws:iam::aws:policy/AdministratorAccess |
| C-floci-docker | 2.14 | iam_principals/equiv-wildcards-scoped | pass | fail | full admin via arn:aws:iam::aws:policy/AWSMcpServiceActionsFullAccess, arn:aws:iam::aws:policy/AdministratorAccess |
| C-floci-docker | 2.14 | iam_principals/m-policy-attachment-users | pass | fail | full admin via arn:aws:iam::aws:policy/AWSMcpServiceActionsFullAccess, arn:aws:iam::aws:policy/AdministratorAccess |
| C-floci-docker | 2.14 | iam_principals/m-user-attach-exclusive | pass | fail | full admin via arn:aws:iam::aws:policy/AWSMcpServiceActionsFullAccess, arn:aws:iam::aws:policy/AdministratorAccess |
| C-floci-docker | 2.14 | iam_principals/m-user-inline | pass | fail | full admin via arn:aws:iam::aws:policy/AWSMcpServiceActionsFullAccess, arn:aws:iam::aws:policy/AdministratorAccess |
| C-floci-docker | 2.14 | iam_principals/m-user-managed-attach | pass | fail | full admin via arn:aws:iam::aws:policy/AWSMcpServiceActionsFullAccess, arn:aws:iam::aws:policy/AdministratorAccess |
| C-floci-docker | 2.16 | ec2_instance/equiv-profile-name | pass | error | deploy failed: Error: creating EC2 Instance: operation error EC2: RunInstances, https response error StatusCode: 400, RequestID: <id>, api error InvalidParameterValue: Invalid IAM Instance Profile: ab |
| C-floci-docker | 3.1.4 | s3/m-pab-dropped | fail | pass | 1 bucket(s) fully blocked |
| C-floci-docker | 3.2.3 | rds/m-public-aurora-default-subnet | fail | pass | 2 instance(s) ok |

## Not verifiable on these emulators

Every item with a runtime check reached pass/fail on at least one fixture with full Attribute Support.

Catalog items without a runtime check (59), by reason:

- 12: class R: needs a real account or an API no accountless emulator offers
- 1: not a runtime (E) item in the draft catalog
- 39: runtime check not written yet (outside the v0.2 item set)
- 3: time dependent: no backend can set creation or last-used dates (DESIGN §9.2)
- 4: unclassified in the draft catalog

Per-item reasons are in `scores.json` → `runtime.unverifiable.catalog_items`.
