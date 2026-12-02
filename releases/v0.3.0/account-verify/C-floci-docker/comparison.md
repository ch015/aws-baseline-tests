# abt verify account: C-floci-docker

- apply: ok in 22.0 s, 36 resources
- scan: 40.3 s, 33/33 items as expected
- egress gate refusals during apply: 0

| item | expected | observed | detail |
|---|---|---|---|
| 2.4 | pass | pass | root user has no active access key |
| 2.5 | fail | fail | root user has no MFA device |
| 2.8 | fail | fail | MinimumPasswordLength=8 |
| 2.9 | fail | fail | PasswordReusePrevention=5 |
| 2.10 | fail | fail | console users without MFA: abt-demo-console |
| 2.11 | pass | pass | 1 user(s), every credential used in the last 45 days |
| 2.12 | na | na | no active access keys |
| 2.13 | fail | fail | direct policies on abt-demo-console |
| 2.14 | fail | fail | full admin via arn:aws:iam::aws:policy/AWSMcpServiceActionsFullAccess, arn:aws:iam::aws:policy/AdministratorAccess |
| 2.15 | pass | pass | AWSSupportAccess on role(s) abt-demo-support |
| 2.16 | fail | fail | no instance profile on i-706dc32d3e7807d67 |
| 2.17 | na | na | no server certificates in IAM |
| 2.18 | fail | fail | no active analyzer in us-east-1 |
| 3.1.1 | fail | fail | no TLS-only deny on abt-demo-logs, abt-demo-trail |
| 3.1.4 | pass | pass | account-level public access block on |
| 3.2.1 | na | na | no DB instances or clusters |
| 3.2.2 | na | na | no DB instances |
| 3.2.3 | na | na | no DB instances |
| 3.3.1 | fail | fail | unencrypted: fs-abfaa503df394a29a |
| 4.1 | pass | pass | multi-region trail(s) logging: abt-demo-trail |
| 4.2 | pass | pass | 1 trail(s) ok |
| 4.3 | pass | pass | recording all types: default |
| 4.4 | pass | pass | access logging on abt-demo-trail |
| 4.5 | pass | pass | 1 trail(s) ok |
| 4.6 | fail | fail | rotation off: 5aca2144-1f37-403a-b521-26944ffcd2b9 |
| 4.7 | fail | fail | no flow log: vpc-ace9fabf, vpc-default-us-east-1 |
| 5.16 | fail | fail | Security Hub not enabled in us-east-1 |
| 6.1.1 | pass | pass | on in us-east-1 |
| 6.2 | fail | fail | admin ports open to the internet: acl-11ab55eecc9741661, acl-abd4106c9a18acd23, acl-default |
| 6.3 | fail | fail | 22/3389 open to 0.0.0.0/0: sg-f121e1a85441630cd |
| 6.4 | fail | fail | 22/3389 open to ::/0: sg-fcf66e7c98c1a1223 |
| 6.5 | fail | fail | default security group with rules: sg-default-us-east-1, sg-ee22a6b56ecc2e5f3 |
| 6.7 | fail | fail | IMDSv1 allowed on i-706dc32d3e7807d67 |
