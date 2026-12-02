# abt scan iac

- target: directory complete
- CIS AWS Foundations Benchmark 7.0.0 (own-words summaries; not the benchmark text)
- abt 0.3.0, 2026-12-02T18:13:54Z
- result: **1 fail**, 0 error, 0 undetermined, 0 pass, 22 not applicable

> Planned with tofu 1.13.10 against a throwaway local Moto server in 12s; values that only the real account knows are unknown here.

| status | CIS | level | check | region | detail |
|---|---|---|---|---|---|
| FAIL | 4.6 | L2 | Customer managed KMS keys rotate | - | 2 of 3 resource(s) fail |
| n/a | 2.8 | L1 | Password policy requires at least 14 characters | - | no resource in the plan that this item judges |
| n/a | 2.9 | L1 | Password policy prevents reuse of the last 24 passwords | - | no resource in the plan that this item judges |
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
| n/a | 4.7 | L2 | Every VPC has a flow log | - | no resource in the plan that this item judges |
| n/a | 6.1.1 | L1 | EBS encryption by default is on | - | no resource in the plan that this item judges |
| n/a | 6.2 | L1 | No network ACL allows SSH or RDP from anywhere | - | no resource in the plan that this item judges |
| n/a | 6.3 | L1 | No security group allows SSH or RDP from 0.0.0.0/0 | - | no resource in the plan that this item judges |
| n/a | 6.4 | L1 | No security group allows SSH or RDP from ::/0 | - | no resource in the plan that this item judges |
| n/a | 6.5 | L2 | Default security groups have no rules | - | no resource in the plan that this item judges |
| n/a | 6.7 | L1 | EC2 instances require IMDSv2 | - | no resource in the plan that this item judges |

## What to fix

### 4.6 Customer managed KMS keys rotate: fail

2 of 3 resource(s) fail

- `module.kms_complete.aws_kms_key.this[0]` (../../main.tf:18)
- `module.kms_primary.aws_kms_key.this[0]` (../../main.tf:18)

Why: Rotation limits how much data one key version protects and how long a leaked key version stays useful.

Fix: Set enable_key_rotation = true on symmetric customer managed keys (CLI: aws kms enable-key-rotation --key-id <id>).

AWS documentation: https://docs.aws.amazon.com/kms/latest/developerguide/rotate-keys.html


## Run

```
{
 "opa_eval_s": 0.116,
 "resources_in_plan": 21
}
```
