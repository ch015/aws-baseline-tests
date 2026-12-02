# abt verify account: B-moto-docker

- apply: failed in 19.2 s
- scan: 27.8 s, 28/33 items as expected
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
| 2.16 | fail | fail | no instance profile on i-92ec936e70bfb4d85 |
| 2.17 | na | na | no server certificates in IAM |
| 2.18 | fail | error **≠** | ListAnalyzers: 500 |
| 3.1.1 | fail | fail | no TLS-only deny on abt-demo-logs, abt-demo-trail |
| 3.1.4 | pass | pass | account-level public access block on |
| 3.2.1 | na | na | no DB instances or clusters |
| 3.2.2 | na | na | no DB instances |
| 3.2.3 | na | na | no DB instances |
| 3.3.1 | fail | fail | unencrypted: fs-9baa178b |
| 4.1 | pass | fail **≠** | no CloudTrail trail visible from us-east-1 |
| 4.2 | pass | na **≠** | no CloudTrail trail visible from us-east-1 |
| 4.3 | pass | pass | recording all types: default |
| 4.4 | pass | na **≠** | no trail visible from us-east-1 delivers to S3 |
| 4.5 | pass | na **≠** | no CloudTrail trail visible from us-east-1 |
| 4.6 | fail | fail | rotation off: 4b7c35ee-bcf8-47cc-b4b8-84fd36f67c41 |
| 4.7 | fail | fail | no flow log: vpc-23aad2b482da14847, vpc-f9036c4fc899cc0f9 |
| 5.16 | fail | fail | Security Hub not enabled in us-east-1 |
| 6.1.1 | pass | pass | on in us-east-1 |
| 6.2 | fail | fail | admin ports open to the internet: acl-6305d7806bb158f3d, acl-6c15ff01a62f249ee, acl-e0be712e92ffbf708 |
| 6.3 | fail | fail | 22/3389 open to 0.0.0.0/0: sg-d211387f85c280360 |
| 6.4 | fail | fail | 22/3389 open to ::/0: sg-26c04c7d3707a1e56 |
| 6.5 | fail | fail | default security group with rules: sg-296d956ccea99b0a7, sg-38ec5c6bd52cb3345 |
| 6.7 | fail | fail | IMDSv1 allowed on i-92ec936e70bfb4d85 |

Apply errors:

- Error: creating CloudTrail Trail (abt-demo-trail): operation error CloudTrail: CreateTrail, https response error StatusCode: 404, RequestID: , api error UnknownError: UnknownError
