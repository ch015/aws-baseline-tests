# Runtime timing (wall clock, this machine)

Not part of the determinism check. DESIGN §7.4 estimate: mean per fixture × planned fixtures.

| backend | fixtures | workers | wall s | startup s | mean reset s | mean apply s | mean check s | mean per fixture s | sum of fixture time s | planned fixtures | est. serial | est. wall with workers |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B-moto-pypi | 53 | 4 | 366.7 | 0.338 | 0.4 | 24.53 | 0.55 | 25.48 | 1350.8 | 350 | 8918.6 s (2.5 h) | 2229.9 s (0.6 h) |

Slowest applies:

- B-moto-pypi rds/m-public-second-db: apply 87.037 s
- B-moto-pypi rds/m-public-true: apply 85.55 s
- B-moto-pypi rds/m-public-aurora-default-subnet: apply 85.531 s
