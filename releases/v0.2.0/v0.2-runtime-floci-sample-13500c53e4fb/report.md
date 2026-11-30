# aws-baseline-tests runtime report: v0.2-runtime-floci-sample

- run_id: `v0.2-runtime-floci-sample-13500c53e4fb`
- fixtures: 28 of 53 (11 compliant, 17 mutants)
- items with a runtime check: 11 (2.8, 2.9, 2.13, 2.14, 2.16, 3.1.1, 3.1.4, 3.2.1, 3.2.2, 3.2.3, 3.3.1)
- backends: C-floci-docker (lineage floci, docker 2.5.0, docker.io/floci/floci@sha256:a0fbf944d7f338cc0856f1ef83831ea749ff2be71956eb7a7fce08fc21458e19, ran linux/arm64 sha256:6239c04b56a0f7f8032e0ffd7d070c73394269212b9b340467e539e9f4d61788, Docker Engine 29.9.2)
- every backend is an emulator on loopback. Agreement here is **agreement between emulators and with the reviewed expectations**, not agreement with AWS (DESIGN §6.3).


## Deploy Success

| backend | Deploy Success [Wilson 95%] | failed fixtures |
|---|---|---|
| C-floci-docker | 0.96 (27/28) [0.82, 0.99] | ec2_instance/equiv-profile-name: Error: creating EC2 Instance: operation error EC2: RunInstances, https response error StatusCode: 400, RequestID: <id>, api error InvalidParameterValue: Invalid |

## Egress gate

Requests that tried to reach a host other than the emulator (refused locally, never sent):

- C-floci-docker: 0 refused

Emulator container sockets, sampled after every fixture (`/proc/net`, Docker backends). A sample sees open TCP sockets and those closed in the last 60 s, not short UDP exchanges; peers outside loopback and private ranges:

- C-floci-docker: 28 sample(s), external peers: none

## Accuracy against the reviewed expectations

Same rules as the static report (DESIGN §6.2): `na` and `error` stay in the denominator, so a failed apply counts against the runtime tool here. Each runtime tool is scored on Q_{v,b}, the items whose Attribute Support on its backend is 1; the excluded column counts eligible items outside it. ours-static is the v0.1 Rego policy set on the same fixtures.

| tool | \|Q_v\| | outside Q_v / Q_v,b | VC | VC^0.9 | macro VDR [bootstrap 95%] | macro FPR | micro VDR | micro FPR |
|---|---|---|---|---|---|---|---|---|
| ours-static | 4 | 0 | 0.75 (3/4) [0.30, 0.95] | 0.75 (3/4) [0.30, 0.95] | 0.92 [0.75, 1.00] | 0.00 [0.00, 0.00] | 0.92 (12/13) [0.67, 0.99] | 0.00 (0/12) [0.00, 0.24] |
| ours-runtime@C-floci-docker | 4 | 0 | 0.75 (3/4) [0.30, 0.95] | 0.75 (3/4) [0.30, 0.95] | 0.92 [0.75, 1.00] | 0.00 [0.00, 0.00] | 0.92 (12/13) [0.67, 0.99] | 0.00 (0/12) [0.00, 0.24] |
- Q_v,b for ours-runtime@C-floci-docker: 11 item(s)

## Accuracy on fixtures that deployed

Same scoring, restricted to the fixtures whose `tofu apply` succeeded on that backend. It separates check results from emulator or fixture apply failures; it is not the main metric.

| tool | \|Q_v\| | outside Q_v,b | VC | VC^0.9 | macro VDR [bootstrap 95%] | macro FPR | micro VDR | micro FPR |
|---|---|---|---|---|---|---|---|---|
| ours-runtime@C-floci-docker | 3 | 0 | 0.67 (2/3) [0.21, 0.94] | 0.67 (2/3) [0.21, 0.94] | 0.89 [0.67, 1.00] | 0.00 [0.00, 0.00] | 0.90 (9/10) [0.60, 0.98] | 0.00 (0/10) [0.00, 0.28] |
- ours-runtime@C-floci-docker: left out 1 fixture(s) that did not deploy

## Attribute Support

Share of each item's catalog (service, API) pairs that answered with a value on at least one fixture.

| item | ours-runtime@C-floci-docker |
|---|---|
| 2.8 | 1.00 (1/1) [0.21, 1.00] |
| 2.9 | 1.00 (1/1) [0.21, 1.00] |
| 2.13 | 1.00 (2/2) [0.34, 1.00] |
| 2.14 | 1.00 (2/2) [0.34, 1.00] |
| 2.16 | 1.00 (1/1) [0.21, 1.00] |
| 3.1.1 | 1.00 (1/1) [0.21, 1.00] |
| 3.1.4 | 1.00 (2/2) [0.34, 1.00] |
| 3.2.1 | 1.00 (2/2) [0.34, 1.00] |
| 3.2.2 | 1.00 (1/1) [0.21, 1.00] |
| 3.2.3 | 1.00 (1/1) [0.21, 1.00] |
| 3.3.1 | 1.00 (1/1) [0.21, 1.00] |

## Static–Runtime agreement (DESIGN §6.4)

Pairs where both ours-static and the runtime check decided pass/fail.

| backend | agreement | comparable rate | κ | disagreeing (item: fixtures) |
|---|---|---|---|---|
| ours-runtime@C-floci-docker | 0.89 (40/45) [0.77, 0.95] | 0.15 (45/308) [0.11, 0.19] | 0.7609 | 2.14: iam_principals/baseline, iam_principals/equiv-wildcards-scoped, iam_principals/m-user-inline; 3.1.4: s3/m-pab-dropped; 3.2.3: rds/m-public-aurora-default-subnet |

## Deviations (runtime verdict ≠ reviewed expectation)

6 record(s); full list in `deviations.json`. Each needs a human decision (emulator deviation, fixture or expectation error, or check error); see docs/adjudication.md.

| backend | item | fixture | expected | observed | detail |
|---|---|---|---|---|---|
| C-floci-docker | 2.14 | iam_principals/baseline | pass | fail | full admin via arn:aws:iam::aws:policy/AWSMcpServiceActionsFullAccess, arn:aws:iam::aws:policy/AdministratorAccess |
| C-floci-docker | 2.14 | iam_principals/equiv-wildcards-scoped | pass | fail | full admin via arn:aws:iam::aws:policy/AWSMcpServiceActionsFullAccess, arn:aws:iam::aws:policy/AdministratorAccess |
| C-floci-docker | 2.14 | iam_principals/m-user-inline | pass | fail | full admin via arn:aws:iam::aws:policy/AWSMcpServiceActionsFullAccess, arn:aws:iam::aws:policy/AdministratorAccess |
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
