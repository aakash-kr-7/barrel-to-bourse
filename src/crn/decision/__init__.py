"""Decision layer: shock study, walk-forward hedge test, downside model, decision
replay, evidence gates, hypothesis scoring and the headline rule. Frozen before the
holdout is read (code hash in build_control/holdout_seal.json); every module reads
data only through crn.decision.data.load, which wraps crn.guard.load_for_decision."""
