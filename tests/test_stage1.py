import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "data" / "scripts"))

from validate_dataset import validate_dataset  # noqa: E402


def test_dataset_integrity_and_counts():
    report, errors = validate_dataset()
    assert errors == [], f"Unexpected dataset errors: {errors}"
    assert report["counts"]["restaurants_json"] == 120
    assert report["counts"]["restaurants_csv"] == 120
    assert report["counts"]["dishes_json"] == 3000
    assert report["counts"]["dishes_csv"] == 3000
    assert report["counts"]["intents"] == 40
    assert report["counts"]["dishes_per_restaurant_min"] == 25
    assert report["counts"]["dishes_per_restaurant_max"] == 25


def test_dataset_prompt_injections_detected():
    report, _ = validate_dataset()
    injected_ids = {item["id"] for item in report["prompt_injections_detected"]}
    expected_ids = {"R023", "R041", "R058", "R096", "R111", "R118"}
    assert expected_ids.issubset(injected_ids)


def test_dataset_spice_level_includes_zero():
    report, _ = validate_dataset()
    assert report["spice_level"][0] == 430
