# Downside-risk model input eligibility

Pre-freeze input record, 4 December 2026. [D-027]

| Candidate | Eligibility for training and reproducible evaluation |
|---|---|
| Cboe VIX level and daily change | Exclude both. The historical file supplies one local research copy. Permission for model training and subsequent distribution of those features has not been established. Omit VIX from feature selection, fitted inputs, ablations and the distributed dataset. |
| Broad nominal dollar index | Use the Board H.10 series only if the value was publicly available at the decision cutoff. Require a release timestamp or a documented conservative release lag verified against the weekly schedule. Drop it if point-in-time availability cannot be reconstructed. |
| Board USD/INR noon rate | Validation only. The Indian benchmark is the FX feature. |
| Indian benchmark, equity and Brent | Use only with applicable research rights and point-in-time availability. A weekly public release cannot supply an earlier daily decision. Keep model and feature eligibility decisions in the frozen protocol. |

Train and tune within development only. The holdout remains sealed. Model performance and calibration belong to the later evaluation.
