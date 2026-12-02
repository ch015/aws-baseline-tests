# abt scan iac

- target: directory network-acls
- CIS AWS Foundations Benchmark 7.0.0 (own-words summaries; not the benchmark text)
- abt 0.3.0, 2026-12-02T15:48:46Z
- result: **2 fail**, 0 error, 3 pass, 18 not applicable

> Planned with tofu 1.13.10 against a throwaway local Moto server in 14s; values that only the real account knows are unknown here.

| status | CIS | level | check | region | detail |
|---|---|---|---|---|---|
| FAIL | 4.7 | L2 | Every VPC has a flow log | - | 1 of 1 resource(s) fail |
| FAIL | 6.2 | L1 | No network ACL allows SSH or RDP from anywhere | - | 9 of 36 resource(s) fail |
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
| n/a | 4.6 | L2 | Customer managed KMS keys rotate | - | no resource in the plan that this item judges |
| n/a | 6.1.1 | L1 | EBS encryption by default is on | - | no resource in the plan that this item judges |
| n/a | 6.7 | L1 | EC2 instances require IMDSv2 | - | no resource in the plan that this item judges |
| pass | 6.3 | L1 | No security group allows SSH or RDP from 0.0.0.0/0 | - | 1 resource(s) pass |
| pass | 6.4 | L1 | No security group allows SSH or RDP from ::/0 | - | 1 resource(s) pass |
| pass | 6.5 | L2 | Default security groups have no rules | - | 2 resource(s) pass |

## What to fix

### 4.7 Every VPC has a flow log: fail

1 of 1 resource(s) fail

- `module.vpc.aws_vpc.this[0]` (../../main.tf:28)

Why: Flow logs are the record of which addresses talked to what; without them network investigation has nothing to work with.

Fix: Create a flow log for each VPC (Terraform: aws_flow_log with vpc_id; terraform-aws-modules/vpc: enable_flow_log = true).

AWS documentation: https://docs.aws.amazon.com/vpc/latest/userguide/flow-logs.html

### 6.2 No network ACL allows SSH or RDP from anywhere: fail

9 of 36 resource(s) fail

- `module.vpc.aws_default_network_acl.this[0]` (../../main.tf:1457)
- `module.vpc.aws_network_acl_rule.database_inbound[0]` (../../main.tf:582)
- `module.vpc.aws_network_acl_rule.elasticache_inbound[0]` (../../main.tf:879)
- `module.vpc.aws_network_acl_rule.intra_inbound[0]` (../../main.tf:1006)
- `module.vpc.aws_network_acl_rule.private_inbound[0]` (../../main.tf:378)
- `module.vpc.aws_network_acl_rule.public_inbound[0]` (../../main.tf:247)
- `module.vpc.aws_network_acl_rule.public_inbound[3]` (../../main.tf:247)
- `module.vpc.aws_network_acl_rule.public_inbound[4]` (../../main.tf:247)
- `module.vpc.aws_network_acl_rule.redshift_inbound[0]` (../../main.tf:735)

Why: A network ACL that admits 0.0.0.0/0 or ::/0 to port 22 or 3389 removes one layer between the internet and remote administration.

Fix: Remove or narrow the ingress allow rule to known source ranges; reach instances through Session Manager or a bastion instead.

AWS documentation: https://docs.aws.amazon.com/vpc/latest/userguide/vpc-network-acls.html


## Run

```
{
 "opa_eval_s": 0.121,
 "resources_in_plan": 86
}
```
