"""The 2019-25 history shown on the site must be built with the frozen Model line's own ridge penalty (audit 2026-12-12)."""
import yaml

from nflcast.config import ROOT
from nflcast.predict import export_web as EW


def test_displayed_history_uses_the_frozen_penalty():
    frozen = float(yaml.safe_load((ROOT / "configs" / "model_freeze.yaml").read_text(encoding="utf-8"))["alphas"]["fallback"])
    for hist in (EW._band_history(), EW._favourite_size_history()):
        assert hist is not None and hist["retrospective"] is True
        assert float(hist["penalty"]) == frozen


def test_no_gap_band_is_shown_as_reliably_better_than_half():
    bands = EW._band_history()["bands"]
    assert set(bands) == set(EW.GAP_BANDS)
    for b in bands.values():
        lo, hi = b["all"]["ci95"]
        assert lo < 0.5 < hi          # the site text says every all-lines range includes 50%
