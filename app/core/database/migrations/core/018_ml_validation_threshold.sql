-- T7-FIX: the fixed-threshold alert mode of the T-7 model is the F2-optimal threshold on the out-of-fold validation predictions,
-- stored as 'operating_point_validation_f2' (the name 'operating_point_f2' stays for the T3 models). Existing rows are untouched.
ALTER TABLE ml_prediction DROP CONSTRAINT IF EXISTS ml_prediction_threshold_setting_check;
ALTER TABLE ml_prediction ADD CONSTRAINT ml_prediction_threshold_setting_check
    CHECK (threshold_setting IN ('operating_point_f2', 'operating_point_validation_f2', 'r0_breach', 'top_10pct_per_period'));
