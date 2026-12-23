"""An isolated end-to-end weekly screen with synthetic sector data."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

from market_models.cli import load_config
from market_models.sectors import load_sector_config

ROOT = Path(__file__).resolve().parents[1]


class WeeklyIntegrationTests(unittest.TestCase):
    def test_decision_review_and_incomplete_universe(self):
        sector_cfg = load_sector_config(ROOT/"config/sectors.json")
        benchmark = load_config(ROOT/"config/ucits.json")["benchmark"]
        self.assertEqual(benchmark, sector_cfg["benchmark"])
        names = [benchmark, *sector_cfg["sectors"]]
        rng = np.random.default_rng(814)
        raw = rng.normal(.0001, .007, (320, len(names)))
        raw[:, 1] = rng.normal(.002, .001, len(raw))
        idx = pd.bdate_range("2021-01-04", periods=len(raw))
        data = pd.DataFrame(100*np.exp(raw.cumsum(axis=0)), index=idx, columns=names)
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            path = directory/"prices.csv"
            def execute(frame, *args):
                frame.to_csv(path, index_label="date")
                close = frame.index[-1]
                run = subprocess.run([sys.executable, "-m", "market_models.sectors",
                                      "--prices", str(path), "--output", str(directory),
                                      "--config", str(ROOT/"config/sectors.json"),
                                      "--asof", str((close+pd.Timedelta(days=1)).date()),
                                      "--expected-close", str(close.date()), *args],
                                     check=True, capture_output=True, text=True)
                return Path(run.stdout.strip())

            initial = execute(data.iloc[:-3])
            previous = initial/"selection.json"
            original = previous.read_bytes()
            state = json.loads(original)
            self.assertIn(names[1], state["selected"])
            self.assertEqual(len(state["universe"]), 13)
            for frame, flags, reason in [
                (data, ["--review"], "review_only"),
                (data.drop(columns=names[1]), [], "incomplete_coverage"),
            ]:
                out = execute(frame, "--previous", str(previous), *flags)
                metadata = json.loads((out/"metadata.json").read_bytes())
                self.assertEqual(json.loads((out/"selection.json").read_bytes()), state)
                self.assertEqual(previous.read_bytes(), original)
                self.assertFalse(metadata["rotation_allowed"])
                self.assertEqual(metadata["hold_reasons"], [reason])
                self.assertEqual(metadata["last_close"], str(idx[-1].date()))
                self.assertEqual(metadata["decision_close"], str(idx[-4].date()))
