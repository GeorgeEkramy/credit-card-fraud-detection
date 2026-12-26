from types import SimpleNamespace

import numpy as np

from app.services.monitoring import MIN_SAMPLE, MonitoringService
from fraud_ml.drift import reference_bins
from fraud_ml.features import FEATURE_NAMES, RAW_COLUMNS


def test_drift_leaves_out_time_of_day():
    rng = np.random.default_rng(0)
    reference = {name: reference_bins(rng.random(1000)) for name in FEATURE_NAMES}
    rows = rng.random((MIN_SAMPLE, len(RAW_COLUMNS))).tolist()  # all within one second
    service = MonitoringService(
        SimpleNamespace(card={"drift_reference": reference}),
        SimpleNamespace(recent_transactions=lambda limit: rows),
    )

    names = {entry["feature"] for entry in service.drift()["features"]}

    assert names == set(FEATURE_NAMES) - {"HourOfDay"}
