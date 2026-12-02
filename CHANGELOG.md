# Changelog

All notable changes. Versions follow the project roadmap (DESIGN.md §13); the
benchmark is not frozen before v1.0, so numbers may change between versions.

## 0.3.0 — 2026-12-03

Usable on your own code and account. Research results from v0.1/v0.2 are unchanged.

### Added
- `abt scan iac PATH`: checks a Terraform/OpenTofu directory, a plan JSON
  (`terraform show -json <planfile>`) or a state JSON against 23 CIS AWS Foundations
  7.0.0 items. A directory is planned in a throwaway copy against a local Moto server
  with fake credentials, and the user's tree is not written to. Findings point at
  `file:line`.
- `abt scan account`: read-only runtime check of an AWS account with the user's
  credentials, 33 items (IAM credential report, root user, password policy,
  CloudTrail, Config, KMS, VPC flow logs, security groups, network ACLs, EBS, IMDSv2,
  S3, RDS, EFS, Security Hub, Access Analyzer). Shows account id, principal and regions
  and asks before it starts. An allow list enforced inside every boto3 client refuses
  any other call before it is sent. `--print-iam-policy` prints the least-privilege
  policy (also docs/iam-policy.json).
- Outputs for both: Markdown, single-file HTML, JSON and SARIF 2.1.0; exit codes 0
  (nothing failed, every item decided), 1 (an item failed), 2 (could not run),
  3 (nothing failed but some items not decided: `error` or `undetermined`).
- Each scanned item has an English title, why it matters, how to fix it and AWS
  documentation links in the catalog.
- Twelve new Rego policies (4.1, 4.2, 4.3, 4.5, 4.6, 4.7, 6.1.1, 6.2, 6.3, 6.4, 6.5,
  6.7); the plan library now follows child modules and instance keys.
- `abt verify account`: applies a demo account to Moto or Floci and checks the account
  scan end to end against expected verdicts.
- `abt scan list-checks`.
- `abt cache info` and `abt cache clean [--tools]`: the size of the scan work directory
  and its provider cache (about 0.75 GB per AWS provider version), and a way to remove
  it. The README lists the disk use.
- Research: E_strict / E_lenient item judgments; `abt runtime run --resume` and
  `--time-cap`; experiment `v0.3-runtime-pairs` (all fixtures on Moto and Floci).
- `scripts/scan-public-modules.py` with pinned terraform-aws-modules examples, and
  `scripts/scale-plan.py` for throughput measurements.
- SECURITY.md (private vulnerability reporting) and this changelog.

### Changed
- Installable as a tool (`uv tool install git+https://github.com/ch015/aws-baseline-tests`):
  policies, catalog and lock files ship in the package; fetched tools and work files go
  to `~/.cache/abt` outside a clone.
- boto3 and the Moto server are core dependencies; the `runtime` extra stays, empty.

### Fixed before release (independent implementation review)
- Directory scans said nothing would leave 127.0.0.1, but `tofu init` and `tofu plan`
  run the scanned code (providers, `data "external"` programs, module downloads), which
  the HTTP egress gate cannot contain. abt now refuses, before init, `data "external"`
  and module sources on storage services, and after init (before any provider runs) any
  provider outside a short hashicorp list; `--trust-code` skips these checks. A
  `terraform.d/` provider mirror in the scanned tree is no longer copied. README,
  `--help`, SECURITY.md and DESIGN say what runs.
- Exit codes keep their contract: every failure to run (unknown `--only` id, unwritable
  `--out`, unexpected exception) exits 2 with one line on stderr instead of a traceback
  and exit 1. A plan JSON without `root_module`, or with resources that are not a list
  of objects, is an input error (2). A plan with no resources warns; `--fail-on-empty`
  makes it exit 2. One account item whose response cannot be parsed ends in `error`
  instead of stopping the scan.
- IaC items that depend on values known only after apply get their own status,
  `undetermined` (exit 3, listed under "Check by hand"), instead of `n/a`, which now
  means only "nothing to judge".
- IaC 6.2, 6.3 and 6.4 no longer pass a rule whose CIDR is known only after apply (for
  example built from a resource the same plan creates): such resources are
  `undetermined`, as the catalog condition says. The same holds for an unknown port or
  protocol on a rule open to the world.
- 6.2 (IaC and account) reads network ACL entries in rule-number order, as AWS does:
  the first entry for 0.0.0.0/0 (or ::/0) that covers port 22 or 3389 decides. A lower
  numbered deny now closes the port instead of the ACL failing on any allow rule.
- The CloudTrail items (4.1, 4.2, 4.4, 4.5) read the trails of every scanned region and
  merge them by ARN. A single-region trail outside the first `--region` was reported as
  "no CloudTrail trail" (4.1) or not applicable (4.2, 4.4, 4.5). Reasons now name the
  regions that were asked.
- Account 4.6 and 3.1.1 judge the keys and buckets they can read when one key policy
  or bucket refuses the scanning principal; the refused ones are named in the reason
  (a failure elsewhere still fails the item, otherwise it is an error, not a pass).
- Directory scans read `*.tf.json` (JSON syntax) as well: local module calls, `aws`
  provider aliases and `file:line` locations. A directory with only `*.tf.json` was
  refused, and aliases declared in JSON did not get the local override.
- SARIF file paths are relative to the git work tree that holds the scanned directory
  (or `--sarif-root`), with `uriBaseId: %SRCROOT%`, so GitHub code scanning finds the
  file. They were relative to the scanned directory (`main.tf` for `infra/main.tf`).
- `constraints.txt` (exported from uv.lock, checked by a test) pins every transitive
  dependency for `uv tool install --constraints ...`, which does not read uv.lock; the
  README install commands and the CI install job use it.

### Not verified
- Nothing in this release was run against a real AWS account. The account scan was
  checked on Moto and Floci only (README, "실사용 검증").

## 0.2.0 — 2026-11-30

Emulator runtime: fixtures applied to Moto 5.2.6 and Floci 2.5.0 on loopback, checked
with boto3 for 11 items; Deploy Success, Attribute Support, Q_v,b, Static–Runtime and
backend agreement, deviation catalogue; egress gate and loopback guards. Results in
releases/v0.2.0/.

## 0.1.0 — 2026-11-29

Catalog of all 70 CIS AWS Foundations 7.0.0 items, 11 static Rego policies, 52
synthetic fixtures with reviewed expectations, scoring with bootstrap intervals, B0 and
Checkov baselines.
