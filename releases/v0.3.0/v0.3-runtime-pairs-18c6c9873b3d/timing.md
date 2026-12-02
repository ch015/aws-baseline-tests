# Runtime timing (wall clock, this machine)

Not part of the determinism check. DESIGN §7.4 estimate: mean per fixture × planned fixtures.

| backend | fixtures | workers | wall s | startup s | mean reset s | mean apply s | mean check s | mean per fixture s | sum of fixture time s | planned fixtures | est. serial | est. wall with workers |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B-moto-pypi | 53 | 4 | 453.8 | 0.69 | 0.93 | 29.67 | 1.49 | 32.09 | 1701.7 | 350 | 11233.8 s (3.1 h) | 2809.0 s (0.8 h) |
| C-floci-docker | 53 | 1 | 2964.8 | 0.658 | 0.93 | 29.33 | 25.65 | 55.91 | 2964.0 | 350 | 19570.0 s (5.4 h) | 19570.0 s (5.4 h) |

Slowest applies:

- B-moto-pypi rds/baseline: apply 91.015 s
- B-moto-pypi rds/m-enc-false: apply 90.781 s
- B-moto-pypi rds/m-public-cluster-instance: apply 89.654 s
- C-floci-docker ec2_instance/equiv-profile-name: apply 147.12 s
- C-floci-docker rds/baseline: apply 89.129 s
- C-floci-docker rds/m-enc-cluster: apply 88.451 s
