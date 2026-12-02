# Security policy

## Reporting a vulnerability

Please report security problems privately through GitHub's private vulnerability
reporting: open the repository's **Security** tab and choose **Report a vulnerability**
(https://github.com/ch015/aws-baseline-tests/security/advisories/new). Do not open a
public issue for a vulnerability.

Include what you ran (abt version from `abt --version`, command, operating system), what
happened, and what you expected. A minimal reproduction helps most. You can expect a
first answer within 14 days. This is a one-person project; fixes are released as a new
version and described in CHANGELOG.md, with credit if you want it.

## What counts as a vulnerability here

abt is built around a few safety promises. A way to break any of them is a
vulnerability:

- `abt scan account` sends only the read-only calls on its allow list
  (`src/abt/readonly.py`). Any path that makes it send a write call, or a call that is
  not on the list, is a vulnerability.
- `abt scan iac <dir>` plans the code with fake credentials against a throwaway local
  Moto server; the AWS provider's requests go through abt's egress gate to that server
  only. A request from the AWS provider that reaches an AWS endpoint, or credentials from
  the user's environment that reach OpenTofu, is a vulnerability. So is code that gets
  past the checks abt makes before planning without `--trust-code` (a program run by
  `data "external"`, a module downloaded from `s3::`/`gcs::`/amazonaws.com/googleapis.com,
  a provider outside abt's short list in the lock file, a provider binary taken from a
  `terraform.d/` mirror in the scanned tree).

  Not covered: planning runs the scanned code with the user's rights. `tofu init`
  downloads the providers and modules the code names directly (not through the gate),
  and the providers on abt's short list run as OpenTofu starts them. Scan a directory only
  if you would run `terraform plan` on it; for other code, give abt a plan JSON. With
  `--trust-code` abt checks nothing before planning.
- The emulator paths (`abt runtime run`, `abt verify account`, `--endpoint-url`) talk to
  127.0.0.1 only.
- Reports (Markdown, HTML, JSON, SARIF) contain only what the scan read. Script
  injection through resource names into report.html is a vulnerability.

Wrong verdicts (a check that passes a misconfiguration or fails a correct one) are bugs,
not vulnerabilities; please open a normal issue for them.

## Supported versions

Only the latest release gets fixes.
