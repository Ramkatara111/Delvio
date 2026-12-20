"""The tests themselves never write into the real data/ or reports/ folders (C-036, C-037).

Twice a new folder setting was missed by the safety net in conftest.py and a test
wrote made-up research into the real data folder. This test lists every path
setting inside data/ or reports/ and fails until a new one is either redirected
by conftest.py or knowingly left alone below.
"""
from pathlib import Path

from research_agent import config

# Left pointing at the real place on purpose:
LEFT_ALONE = {
    "DATA_DIR",      # only the parent of the folders below; nothing writes to it directly
    "EVALS_DIR",     # written only by the evaluation and measuring scripts, not by tests
    "USAGE_FILE",    # fakes record no usage; tests pass their own UsageLedger (D-074)
}


def test_every_data_setting_points_at_the_tests_own_folder(tmp_path) -> None:
    real_data = config.PROJECT_ROOT / "data"
    real_reports = config.PROJECT_ROOT / "reports"
    for name, value in vars(config).items():
        if not (name.isupper() and isinstance(value, Path)) or name in LEFT_ALONE:
            continue
        if value.is_relative_to(real_data) or value.is_relative_to(real_reports):
            raise AssertionError(f"config.{name} still points at the real {value}: redirect it in tests/conftest.py")
