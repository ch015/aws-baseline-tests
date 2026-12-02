# abt verify account: B-moto-pypi

- apply: failed in 20.5 s
- scan: 15.0 s, 28/33 items as expected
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
| 2.16 | fail | fail | no instance profile on i-5dc70b6410f12cf16 |
| 2.17 | na | na | no server certificates in IAM |
| 2.18 | fail | error **≠** | ListAnalyzers: 500 |
| 3.1.1 | fail | fail | no TLS-only deny on abt-demo-logs, abt-demo-trail |
| 3.1.4 | pass | pass | account-level public access block on |
| 3.2.1 | na | na | no DB instances or clusters |
| 3.2.2 | na | na | no DB instances |
| 3.2.3 | na | na | no DB instances |
| 3.3.1 | fail | fail | unencrypted: fs-7295f967 |
| 4.1 | pass | fail **≠** | no CloudTrail trail visible from us-east-1 |
| 4.2 | pass | na **≠** | no CloudTrail trail visible from us-east-1 |
| 4.3 | pass | pass | recording all types: default |
| 4.4 | pass | na **≠** | no trail visible from us-east-1 delivers to S3 |
| 4.5 | pass | na **≠** | no CloudTrail trail visible from us-east-1 |
| 4.6 | fail | fail | rotation off: ef9fd811-3ef5-497e-b6df-c44685352e89 |
| 4.7 | fail | fail | no flow log: vpc-659ecc9c7eddfd025, vpc-778f4265e8c52783e |
| 5.16 | fail | fail | Security Hub not enabled in us-east-1 |
| 6.1.1 | pass | pass | on in us-east-1 |
| 6.2 | fail | fail | admin ports open to the internet: acl-6228a743ca8160f7c, acl-7b38693ccd9f6ed02, acl-a9306e553b05093e3 |
| 6.3 | fail | fail | 22/3389 open to 0.0.0.0/0: sg-f9b020222d6375734 |
| 6.4 | fail | fail | 22/3389 open to ::/0: sg-e1edaf5348adc3313 |
| 6.5 | fail | fail | default security group with rules: sg-1bfab94f6f6e4a022, sg-d410a6aca8f88f961 |
| 6.7 | fail | fail | IMDSv1 allowed on i-5dc70b6410f12cf16 |

Apply errors:

- Error: creating CloudTrail Trail (abt-demo-trail): operation error CloudTrail: CreateTrail, https response error StatusCode: 404, RequestID: , api error UnknownError: UnknownError
