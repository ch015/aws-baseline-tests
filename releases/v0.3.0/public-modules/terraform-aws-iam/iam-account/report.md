# abt scan iac

- target: directory iam-account
- CIS AWS Foundations Benchmark 7.0.0 (own-words summaries; not the benchmark text)
- abt 0.3.0, 2026-12-02T18:13:10Z
- result: **1 fail**, 0 error, 1 undetermined, 0 pass, 21 not applicable

> Planned with tofu 1.13.10 against a throwaway local Moto server in 12s; values that only the real account knows are unknown here.

| status | CIS | level | check | region | detail |
|---|---|---|---|---|---|
| FAIL | 2.8 | L1 | Password policy requires at least 14 characters | - | 1 of 1 resource(s) fail |
| undetermined | 2.9 | L1 | Password policy prevents reuse of the last 24 passwords | - | 1 of 1 resource(s) depend on values known only after apply; not decided, check by hand |
| n/a | 2.13 | L1 | IAM users get permissions only through groups | - | no resource in the plan that this item judges |
| n/a | 2.14 | L1 | No attached policy allows "*" on "*" | - | no resource in the plan that this item judges |
| n/a | 2.16 | L2 | EC2 instances use an instance profile | - | no resource in the plan that this item judges |
| n/a | 3.1.1 | L2 | Bucket policies deny requests without TLS | - | no resource in the plan that this item judges |
| n/a | 3.1.4 | L1 | S3 Block Public Access is on (bucket or account) | - | no resource in the plan that this item judges |
| n/a | 3.2.1 | L1 | RDS storage is encrypted | - | no resource in the plan that this item judges |
| n/a | 3.2.2 | L1 | RDS minor version upgrades are automatic | - | no resource in the plan that this item judges |
| n/a | 3.2.3 | L1 | RDS instances are not publicly accessible | - | no resource in the plan that this item judges |
| n/a | 3.3.1 | L1 | EFS file systems are encrypted | - | no resource in the plan that this item judges |
| n/a | 4.1 | L1 | A multi-region CloudTrail trail is logging | - | no resource in the plan that this item judges |
| n/a | 4.2 | L2 | CloudTrail log file validation is on | - | no resource in the plan that this item judges |
| n/a | 4.3 | L2 | AWS Config records all resource types in each region | - | no resource in the plan that this item judges |
| n/a | 4.5 | L2 | CloudTrail logs are encrypted with KMS | - | no resource in the plan that this item judges |
| n/a | 4.6 | L2 | Customer managed KMS keys rotate | - | no resource in the plan that this item judges |
| n/a | 4.7 | L2 | Every VPC has a flow log | - | no resource in the plan that this item judges |
| n/a | 6.1.1 | L1 | EBS encryption by default is on | - | no resource in the plan that this item judges |
| n/a | 6.2 | L1 | No network ACL allows SSH or RDP from anywhere | - | no resource in the plan that this item judges |
| n/a | 6.3 | L1 | No security group allows SSH or RDP from 0.0.0.0/0 | - | no resource in the plan that this item judges |
| n/a | 6.4 | L1 | No security group allows SSH or RDP from ::/0 | - | no resource in the plan that this item judges |
| n/a | 6.5 | L2 | Default security groups have no rules | - | no resource in the plan that this item judges |
| n/a | 6.7 | L1 | EC2 instances require IMDSv2 | - | no resource in the plan that this item judges |

## What to fix

### 2.8 Password policy requires at least 14 characters: fail

1 of 1 resource(s) fail

- `module.iam_account.aws_iam_account_password_policy.this[0]` (../../modules/iam-account/main.tf:15)

Why: Short console passwords are easier to guess or crack; the account default allows 8 characters.

Fix: Terraform: aws_iam_account_password_policy with minimum_password_length = 14 or more. CLI: aws iam update-account-password-policy --minimum-password-length 14 (keep your other settings; the call replaces the whole policy).

AWS documentation: https://docs.aws.amazon.com/IAM/latest/UserGuide/id_credentials_passwords_account-policy.html


## Check by hand

### 2.9 Password policy prevents reuse of the last 24 passwords: undetermined

1 of 1 resource(s) depend on values known only after apply; not decided, check by hand

- `module.iam_account.aws_iam_account_password_policy.this[0]` (../../modules/iam-account/main.tf:15)

Why: Without reuse prevention a user can cycle back to an old, possibly exposed password right after a forced change.

Fix: Terraform: aws_iam_account_password_policy with password_reuse_prevention = 24. CLI: aws iam update-account-password-policy --password-reuse-prevention 24 (the call replaces the whole policy).

AWS documentation: https://docs.aws.amazon.com/IAM/latest/UserGuide/id_credentials_passwords_account-policy.html


## Run

```
{
 "opa_eval_s": 0.076,
 "resources_in_plan": 2
}
```
