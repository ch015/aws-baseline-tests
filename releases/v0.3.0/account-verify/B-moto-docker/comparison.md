# abt verify account: B-moto-docker

- apply: failed in 21.1 s
- scan: 13.9 s, 28/33 items as expected
- egress gate refusals during apply: 0

| item | expected | observed | detail |
|---|---|---|---|
| 2.4 | pass | pass | root user has no access key (GetAccountSummary; the credential report had no root row) |
| 2.5 | fail | fail | root user has no MFA device |
| 2.8 | fail | fail | MinimumPasswordLength=8 |
| 2.9 | fail | fail | PasswordReusePrevention=5 |
| 2.10 | fail | fail | console users without MFA: abt-demo-console |
| 2.11 | pass | pass | 1 user(s), every credential used in the last 45 days |
| 2.12 | na | na | no active access keys |
| 2.13 | fail | fail | direct policies on abt-demo-console |
| 2.14 | fail | fail | full admin via arn:aws:iam::aws:policy/AdministratorAccess |
| 2.15 | pass | pass | AWSSupportAccess on role(s) abt-demo-support |
| 2.16 | fail | fail | no instance profile on i-283c96c6139c05de5 |
| 2.17 | na | na | no server certificates in IAM |
| 2.18 | fail | error **≠** | ListAnalyzers: 500 |
| 3.1.1 | fail | fail | no TLS-only deny on abt-demo-logs, abt-demo-trail |
| 3.1.4 | pass | pass | account-level public access block on |
| 3.2.1 | na | na | no DB instances or clusters |
| 3.2.2 | na | na | no DB instances |
| 3.2.3 | na | na | no DB instances |
| 3.3.1 | fail | fail | unencrypted: fs-c2157ede |
| 4.1 | pass | fail **≠** | no CloudTrail trail |
| 4.2 | pass | na **≠** | no CloudTrail trail |
| 4.3 | pass | pass | recording all types: default |
| 4.4 | pass | na **≠** | no trail delivers to S3 |
| 4.5 | pass | na **≠** | no CloudTrail trail |
| 4.6 | fail | fail | rotation off: 69073411-f0e2-40e4-adf6-2622060010b5 |
| 4.7 | fail | fail | no flow log: vpc-75a2d1067f692d159, vpc-7d966f59c1c6edc8d |
| 5.16 | fail | fail | Security Hub not enabled in us-east-1 |
| 6.1.1 | pass | pass | on in us-east-1 |
| 6.2 | fail | fail | admin ports open to the internet: acl-243c621bafda60ee8, acl-38ff86aee3592656c, acl-51c9e8efca4811858 |
| 6.3 | fail | fail | 22/3389 open to 0.0.0.0/0: sg-e4966f232f15cb6dd |
| 6.4 | fail | fail | 22/3389 open to ::/0: sg-5c38067d8d107bc7f |
| 6.5 | fail | fail | default security group with rules: sg-05828e9ede7e4c83f, sg-3cf0ed87a0bddf3ca |
| 6.7 | fail | fail | IMDSv1 allowed on i-283c96c6139c05de5 |

Apply errors:

- Error: creating CloudTrail Trail (abt-demo-trail): operation error CloudTrail: CreateTrail, https response error StatusCode: 404, RequestID: , api error UnknownError: UnknownError
