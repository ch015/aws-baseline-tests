# Runtime timing (wall clock, this machine)

Not part of the determinism check. DESIGN §7.4 estimate: mean per fixture × planned fixtures.

| backend | fixtures | workers | wall s | startup s | mean reset s | mean apply s | mean check s | mean per fixture s | sum of fixture time s | planned fixtures | est. serial | est. wall with workers |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C-floci-docker | 28 | 1 | 1084.8 | 0.518 | 0.76 | 16.93 | 21.01 | 38.7 | 1084.2 | 350 | 13546.3 s (3.8 h) | 13546.3 s (3.8 h) |

Slowest applies:

- C-floci-docker ec2_instance/equiv-profile-name: apply 144.045 s
- C-floci-docker rds/m-public-aurora-default-subnet: apply 89.273 s
- C-floci-docker ec2_instance/m-second-instance: apply 25.45 s
