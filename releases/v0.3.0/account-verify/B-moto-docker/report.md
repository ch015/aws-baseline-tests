# abt scan account

- target: account 123456789012 (arn:aws:sts::123456789012:user/moto), regions us-east-1 via http://127.0.0.1:32776 (local emulator)
- CIS AWS Foundations Benchmark 7.0.0 (own-words summaries; not the benchmark text)
- abt 0.3.0, 2026-12-02T18:16:59Z
- result: **18 fail**, 1 error, 0 undetermined, 6 pass, 8 not applicable

| status | CIS | level | check | region | detail |
|---|---|---|---|---|---|
| FAIL | 2.5 | L1 | Root user has MFA | - | root user has no MFA device |
| FAIL | 2.8 | L1 | Password policy requires at least 14 characters | - | MinimumPasswordLength=8 |
| FAIL | 2.9 | L1 | Password policy prevents reuse of the last 24 passwords | - | PasswordReusePrevention=5 |
| FAIL | 2.10 | L1 | Console users have MFA | - | console users without MFA: abt-demo-console |
| FAIL | 2.13 | L1 | IAM users get permissions only through groups | - | direct policies on abt-demo-console |
| FAIL | 2.14 | L1 | No attached policy allows "*" on "*" | - | full admin via arn:aws:iam::aws:policy/AdministratorAccess |
| FAIL | 2.16 | L2 | EC2 instances use an instance profile | us-east-1 | no instance profile on i-92ec936e70bfb4d85 |
| FAIL | 3.1.1 | L2 | Bucket policies deny requests without TLS | - | no TLS-only deny on abt-demo-logs, abt-demo-trail |
| FAIL | 3.3.1 | L1 | EFS file systems are encrypted | us-east-1 | unencrypted: fs-9baa178b |
| FAIL | 4.1 | L1 | A multi-region CloudTrail trail is logging | - | no CloudTrail trail visible from us-east-1 |
| FAIL | 4.6 | L2 | Customer managed KMS keys rotate | us-east-1 | rotation off: 4b7c35ee-bcf8-47cc-b4b8-84fd36f67c41 |
| FAIL | 4.7 | L2 | Every VPC has a flow log | us-east-1 | no flow log: vpc-23aad2b482da14847, vpc-f9036c4fc899cc0f9 |
| FAIL | 5.16 | L2 | Security Hub is enabled in each region | us-east-1 | Security Hub not enabled in us-east-1 |
| FAIL | 6.2 | L1 | No network ACL allows SSH or RDP from anywhere | us-east-1 | admin ports open to the internet: acl-6305d7806bb158f3d, acl-6c15ff01a62f249ee, acl-e0be712e92ffbf708 |
| FAIL | 6.3 | L1 | No security group allows SSH or RDP from 0.0.0.0/0 | us-east-1 | 22/3389 open to 0.0.0.0/0: sg-d211387f85c280360 |
| FAIL | 6.4 | L1 | No security group allows SSH or RDP from ::/0 | us-east-1 | 22/3389 open to ::/0: sg-26c04c7d3707a1e56 |
| FAIL | 6.5 | L2 | Default security groups have no rules | us-east-1 | default security group with rules: sg-296d956ccea99b0a7, sg-38ec5c6bd52cb3345 |
| FAIL | 6.7 | L1 | EC2 instances require IMDSv2 | us-east-1 | IMDSv1 allowed on i-92ec936e70bfb4d85 |
| ERROR | 2.18 | L1 | IAM Access Analyzer is enabled in each region | us-east-1 | ListAnalyzers: 500 |
| n/a | 2.12 | L1 | Access keys rotated within 90 days | - | no active access keys |
| n/a | 2.17 | L1 | No expired server certificates in IAM | - | no server certificates in IAM |
| n/a | 3.2.1 | L1 | RDS storage is encrypted | us-east-1 | no DB instances or clusters |
| n/a | 3.2.2 | L1 | RDS minor version upgrades are automatic | us-east-1 | no DB instances |
| n/a | 3.2.3 | L1 | RDS instances are not publicly accessible | us-east-1 | no DB instances |
| n/a | 4.2 | L2 | CloudTrail log file validation is on | - | no CloudTrail trail visible from us-east-1 |
| n/a | 4.4 | L1 | The CloudTrail bucket has access logging | - | no trail visible from us-east-1 delivers to S3 |
| n/a | 4.5 | L2 | CloudTrail logs are encrypted with KMS | - | no CloudTrail trail visible from us-east-1 |
| pass | 2.4 | L1 | Root user has no access keys | - | root user has no access key (GetAccountSummary; the credential report had no root row) |
| pass | 2.11 | L1 | No credentials unused for 45 days | - | 1 user(s), every credential used in the last 45 days |
| pass | 2.15 | L1 | A role exists for AWS Support access | - | AWSSupportAccess on role(s) abt-demo-support |
| pass | 3.1.4 | L1 | S3 Block Public Access is on (bucket or account) | - | account-level public access block on |
| pass | 4.3 | L2 | AWS Config records all resource types in each region | us-east-1 | recording all types: default |
| pass | 6.1.1 | L1 | EBS encryption by default is on | us-east-1 | on in us-east-1 |

## What to fix

### 2.5 Root user has MFA: fail

root user has no MFA device

- `root`

Why: Without MFA the root user is protected by a password alone, and the root user can do anything in the account, including closing it.

Fix: Sign in as the root user and register an MFA device (a FIDO2 security key is preferred) under Security credentials.

AWS documentation: https://docs.aws.amazon.com/IAM/latest/UserGuide/id_credentials_mfa.html, https://docs.aws.amazon.com/IAM/latest/UserGuide/root-user-best-practices.html

### 2.8 Password policy requires at least 14 characters: fail

MinimumPasswordLength=8

- `account`

Why: Short console passwords are easier to guess or crack; the account default allows 8 characters.

Fix: Terraform: aws_iam_account_password_policy with minimum_password_length = 14 or more. CLI: aws iam update-account-password-policy --minimum-password-length 14 (keep your other settings; the call replaces the whole policy).

AWS documentation: https://docs.aws.amazon.com/IAM/latest/UserGuide/id_credentials_passwords_account-policy.html

### 2.9 Password policy prevents reuse of the last 24 passwords: fail

PasswordReusePrevention=5

- `account`

Why: Without reuse prevention a user can cycle back to an old, possibly exposed password right after a forced change.

Fix: Terraform: aws_iam_account_password_policy with password_reuse_prevention = 24. CLI: aws iam update-account-password-policy --password-reuse-prevention 24 (the call replaces the whole policy).

AWS documentation: https://docs.aws.amazon.com/IAM/latest/UserGuide/id_credentials_passwords_account-policy.html

### 2.10 Console users have MFA: fail

console users without MFA: abt-demo-console

- `abt-demo-console`

Why: A console password without MFA is the most common way into an IAM user; phishing or password reuse is enough.

Fix: Have each listed user register an MFA device, or remove the console password (aws iam delete-login-profile) if the user does not need the console. A policy that denies actions without aws:MultiFactorAuthPresent enforces it.

AWS documentation: https://docs.aws.amazon.com/IAM/latest/UserGuide/id_credentials_mfa.html, https://docs.aws.amazon.com/IAM/latest/UserGuide/id_credentials_getting-report.html

### 2.13 IAM users get permissions only through groups: fail

direct policies on abt-demo-console

- `abt-demo-console`

Why: Policies attached to individual users are hard to review and tend to drift; groups (or roles) keep permissions in a few reviewable places.

Fix: Move user policies to groups: create a group with the policy, add the user, then detach the user policy (Terraform: aws_iam_group_policy_attachment and aws_iam_user_group_membership instead of aws_iam_user_policy*).

AWS documentation: https://docs.aws.amazon.com/IAM/latest/UserGuide/id_groups.html, https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html

### 2.14 No attached policy allows "*" on "*": fail

full admin via arn:aws:iam::aws:policy/AdministratorAccess

- `arn:aws:iam::aws:policy/AdministratorAccess`

Why: A policy that allows every action on every resource makes its holder an administrator; one compromised principal then controls the account.

Fix: Replace the statement with the actions and resources the principal needs. IAM Access Analyzer can generate a policy from CloudTrail activity.

AWS documentation: https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html, https://docs.aws.amazon.com/IAM/latest/UserGuide/access-analyzer-policy-generation.html

### 2.16 EC2 instances use an instance profile (us-east-1): fail

no instance profile on i-92ec936e70bfb4d85

- `i-92ec936e70bfb4d85`

Why: Instances without a role tend to get static access keys on disk, which leak with images, backups and logs.

Fix: Create an instance profile with the permissions the workload needs and attach it (Terraform: iam_instance_profile on aws_instance; CLI: aws ec2 associate-iam-instance-profile).

AWS documentation: https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_switch-role-ec2_instance-profiles.html

### 3.1.1 Bucket policies deny requests without TLS: fail

no TLS-only deny on abt-demo-logs, abt-demo-trail

- `abt-demo-logs`
- `abt-demo-trail`

Why: Without a deny on aws:SecureTransport=false, clients can read and write objects over plain HTTP.

Fix: Add a bucket policy statement: Effect Deny, Principal "*", Action s3:*, Resource the bucket and bucket/*, Condition Bool aws:SecureTransport false (terraform-aws-modules/s3-bucket: attach_deny_insecure_transport_policy = true).

AWS documentation: https://docs.aws.amazon.com/AmazonS3/latest/userguide/security-best-practices.html

### 3.3.1 EFS file systems are encrypted (us-east-1): fail

unencrypted: fs-9baa178b

- `fs-9baa178b`

Why: Unencrypted file systems expose data at rest and in backups.

Fix: Encryption is set at creation: encrypted = true on aws_efs_file_system. Migrate data to a new encrypted file system.

AWS documentation: https://docs.aws.amazon.com/efs/latest/ug/encryption.html

### 4.1 A multi-region CloudTrail trail is logging: fail

no CloudTrail trail visible from us-east-1

- `account`

Why: Without a multi-region trail, API activity in regions nobody watches is not recorded, which is where attackers often go.

Fix: Create one trail with is_multi_region_trail = true that records all management events, and keep logging on (Terraform: aws_cloudtrail).

AWS documentation: https://docs.aws.amazon.com/awscloudtrail/latest/userguide/receive-cloudtrail-log-files-from-multiple-regions.html

### 4.6 Customer managed KMS keys rotate (us-east-1): fail

rotation off: 4b7c35ee-bcf8-47cc-b4b8-84fd36f67c41

- `4b7c35ee-bcf8-47cc-b4b8-84fd36f67c41`

Why: Rotation limits how much data one key version protects and how long a leaked key version stays useful.

Fix: Set enable_key_rotation = true on symmetric customer managed keys (CLI: aws kms enable-key-rotation --key-id <id>).

AWS documentation: https://docs.aws.amazon.com/kms/latest/developerguide/rotate-keys.html

### 4.7 Every VPC has a flow log (us-east-1): fail

no flow log: vpc-23aad2b482da14847, vpc-f9036c4fc899cc0f9

- `vpc-23aad2b482da14847`
- `vpc-f9036c4fc899cc0f9`

Why: Flow logs are the record of which addresses talked to what; without them network investigation has nothing to work with.

Fix: Create a flow log for each VPC (Terraform: aws_flow_log with vpc_id; terraform-aws-modules/vpc: enable_flow_log = true).

AWS documentation: https://docs.aws.amazon.com/vpc/latest/userguide/flow-logs.html

### 5.16 Security Hub is enabled in each region (us-east-1): fail

Security Hub not enabled in us-east-1

- `us-east-1`

Why: Security Hub collects findings from AWS services and runs its own control checks; without it findings stay scattered.

Fix: Enable Security Hub in every region in use (aws securityhub enable-security-hub, Terraform aws_securityhub_account).

AWS documentation: https://docs.aws.amazon.com/securityhub/latest/userguide/what-is-securityhub.html

### 6.2 No network ACL allows SSH or RDP from anywhere (us-east-1): fail

admin ports open to the internet: acl-6305d7806bb158f3d, acl-6c15ff01a62f249ee, acl-e0be712e92ffbf708

- `acl-6305d7806bb158f3d`
- `acl-6c15ff01a62f249ee`
- `acl-e0be712e92ffbf708`

Why: A network ACL that admits 0.0.0.0/0 or ::/0 to port 22 or 3389 removes one layer between the internet and remote administration.

Fix: Remove or narrow the ingress allow rule to known source ranges; reach instances through Session Manager or a bastion instead.

AWS documentation: https://docs.aws.amazon.com/vpc/latest/userguide/vpc-network-acls.html

### 6.3 No security group allows SSH or RDP from 0.0.0.0/0 (us-east-1): fail

22/3389 open to 0.0.0.0/0: sg-d211387f85c280360

- `sg-d211387f85c280360`

Why: Port 22 and 3389 open to the internet are scanned within minutes of exposure and attacked with password guessing and exploits.

Fix: Restrict the source to known ranges or remove the rule; use Session Manager or EC2 Instance Connect Endpoint for administration.

AWS documentation: https://docs.aws.amazon.com/vpc/latest/userguide/security-group-rules.html

### 6.4 No security group allows SSH or RDP from ::/0 (us-east-1): fail

22/3389 open to ::/0: sg-26c04c7d3707a1e56

- `sg-26c04c7d3707a1e56`

Why: The IPv6 equivalent of 6.3: ::/0 is the whole IPv6 internet.

Fix: Restrict the IPv6 source to known ranges or remove the rule.

AWS documentation: https://docs.aws.amazon.com/vpc/latest/userguide/security-group-rules.html

### 6.5 Default security groups have no rules (us-east-1): fail

default security group with rules: sg-296d956ccea99b0a7, sg-38ec5c6bd52cb3345

- `sg-296d956ccea99b0a7`
- `sg-38ec5c6bd52cb3345`

Why: Resources land in the default group when nobody picks one; with its default rules they can talk to each other and to the internet unintentionally.

Fix: Manage the default group and remove all rules (Terraform: aws_default_security_group with no ingress or egress blocks; terraform-aws-modules/vpc: manage_default_security_group = true).

AWS documentation: https://docs.aws.amazon.com/vpc/latest/userguide/default-security-group.html

### 6.7 EC2 instances require IMDSv2 (us-east-1): fail

IMDSv1 allowed on i-92ec936e70bfb4d85

- `i-92ec936e70bfb4d85`

Why: IMDSv1 answers any request from the instance, so a server-side request forgery bug can read the instance role's credentials.

Fix: Set metadata_options { http_tokens = "required" } on instances and launch templates, or require it account-wide with aws_ec2_instance_metadata_defaults (CLI: aws ec2 modify-instance-metadata-options --http-tokens required).

AWS documentation: https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/configuring-instance-metadata-service.html


## Check by hand

### 2.18 IAM Access Analyzer is enabled in each region (us-east-1): error

ListAnalyzers: 500

Why: Access Analyzer reports resources shared outside the account or organisation; without it such sharing goes unnoticed.

Fix: Create an account (or organization) analyzer in every region in use: aws accessanalyzer create-analyzer --analyzer-name default --type ACCOUNT (Terraform: aws_accessanalyzer_analyzer).

AWS documentation: https://docs.aws.amazon.com/IAM/latest/UserGuide/what-is-access-analyzer.html


## Run

```
{
 "per_check_s": {
  "2.10": 0.0,
  "2.11": 0.0,
  "2.12": 0.0,
  "2.13": 0.031,
  "2.14": 0.075,
  "2.15": 0.005,
  "2.16@us-east-1": 0.061,
  "2.17": 0.007,
  "2.18@us-east-1": 22.614,
  "2.4": 2.076,
  "2.5": 0.011,
  "2.8": 0.008,
  "2.9": 0.008,
  "3.1.1": 0.042,
  "3.1.4": 0.029,
  "3.2.1@us-east-1": 0.12,
  "3.2.2@us-east-1": 0.008,
  "3.2.3@us-east-1": 0.007,
  "3.3.1@us-east-1": 0.013,
  "4.1": 0.014,
  "4.2": 0.0,
  "4.3@us-east-1": 0.022,
  "4.4": 0.0,
  "4.5": 0.0,
  "4.6@us-east-1": 0.038,
  "4.7@us-east-1": 0.034,
  "5.16@us-east-1": 0.13,
  "6.1.1@us-east-1": 0.014,
  "6.2@us-east-1": 0.021,
  "6.3@us-east-1": 0.033,
  "6.4@us-east-1": 0.028,
  "6.5@us-east-1": 0.011,
  "6.7@us-east-1": 0.029
 },
 "seconds": 27.617
}
```
