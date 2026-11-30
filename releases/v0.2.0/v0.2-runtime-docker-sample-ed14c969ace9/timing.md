# Runtime timing (wall clock, this machine)

Not part of the determinism check. DESIGN §7.4 estimate: mean per fixture × planned fixtures.

| backend | fixtures | workers | wall s | startup s | mean reset s | mean apply s | mean check s | mean per fixture s | sum of fixture time s | planned fixtures | est. serial | est. wall with workers |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B-moto-docker | 46 | 1 | 883.7 | 0.911 | 0.47 | 17.73 | 0.98 | 19.18 | 883.1 | 350 | 6713.5 s (1.9 h) | 6713.5 s (1.9 h) |

Slowest applies:

- B-moto-docker rds/m-minor-false: apply 88.981 s
- B-moto-docker rds/m-public-aurora-default-subnet: apply 87.902 s
- B-moto-docker rds/m-public-true: apply 87.264 s
