# S15B-G2: Guerrero versus G5

**Conditional offline hydrogen-flow reconstruction only.** G5 retains centred pressure/temperature differences. G2 is not a causal or prospective comparison.

All six archived G5 measured-PT parity checks passed. P4 primary, P2 retrospective; P4 excluding 2020 reported because of architecture-development overlap. G1 and S15 model equations unchanged; the G2 train populations differ (Guerrero common-QC native eligibility and full-rate windows versus S15 stride 2). Native start exclusion is not used; first 100 s sensitivity is a scoring subset, not a separately trained model. 2-s cadence only for native Guerrero, fallback elsewhere. Fallback is our extension.

P4 endpoint A uses identical native-covered start rows; B uses >=60% S15 event coverage and paired full-event predictions with PSB fallback. Deficit error is measured minus predicted flow integrated with S15 median-step weights. t90 is first qualifying sampled point, not sustained recovery; no-observed-crossing flags are reported, not imputed.

Paired session-cluster percentile 95% CIs; two primary endpoints use approximate centred-bootstrap p values, Holm adjustment and conservative simultaneous 97.5% intervals. A non-significant result is not equivalence.

{
  "A_E1_RMSE": {
    "decision": "G5_LOWER_ERROR",
    "delta_Guerrero_minus_G5": 0.18674325365062616,
    "holm_p": 0.0014992503748125937,
    "simultaneous_CI": [
      0.08240575864423165,
      0.312446135353429
    ],
    "positive_years": 4,
    "negative_years": 1,
    "delta_without_2020": 0.22502465061422416,
    "scope": "conditional offline reconstruction; unequal temporal information; no equivalence claim"
  },
  "B_E0F_DEFICIT_RMSE": {
    "decision": "G5_LOWER_ERROR",
    "delta_Guerrero_minus_G5": 0.010253002391741869,
    "holm_p": 0.0009995002498750624,
    "simultaneous_CI": [
      0.005070105636351665,
      0.015513601625427847
    ],
    "positive_years": 5,
    "negative_years": 0,
    "delta_without_2020": 0.010191287500589275,
    "scope": "conditional offline reconstruction; unequal temporal information; no equivalence claim"
  }
}

The G1 inferred 100 s rule is post hoc, not author-confirmed. Flow uses recorded V2 volume convention; no independent reference-condition confirmation. P4 was examined during model development; not pristine external confirmation. Intervals are conditional on fitted ensembles, and do not include retraining or cross-fold training dependence. No new wind, hydrogen annual yield, SEC, RUL or safety claims.
