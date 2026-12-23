"""Regression fixtures use generated returns and deliberately missing observations."""
from datetime import timedelta
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from market_models.cli import load_prices, load_config, run_backtest
from market_models.models import (Costs, forward_returns, paired_comparison, risk_budget,
                                  risk_snapshot, signals, simulate, metrics)
from market_models.sectors import decision, screen, explain_changes
from market_models.newsletter import validate_brief, write_newsletter
from test_newsletter import sample
from test_models import synthetic

ROOT = Path(__file__).resolve().parents[1]


class ResearchTests(unittest.TestCase):
    def test_ridge_uses_the_tradable_horizon(self):
        p = pd.Series([50., 100., 105., 110., 132.])
        pred = forward_returns(p, 2)
        self.assertAlmostEqual(pred.iloc[0], .10)
        self.assertAlmostEqual(pred.iloc[1], 132/105-1)
        self.assertTrue(pred.iloc[2:].isna().all())

    def test_ridge_label_purge_is_strict(self):
        p = synthetic(630)[["SPY"]]
        t = 550
        with patch("market_models.models.rebalance_positions", return_value=[t]), \
                patch("market_models.models.make_pipeline") as pipeline:
            pipeline.return_value.predict.return_value = [.03]
            signals(p, kind="ridge")
            x, y = pipeline.return_value.fit.call_args.args
            self.assertEqual(x.index[-1], p.index[t-23])
            self.assertAlmostEqual(y.iloc[-1], p.SPY.iloc[t-1]/p.SPY.iloc[t-22]-1)

    def test_cash_compounds_once_per_interval(self):
        p = synthetic(253)[["SPY"]]
        ledger, _ = simulate(p, p*np.nan, capital=1000, cash_rate=.05)
        result = metrics(ledger, 1000)
        self.assertEqual(result["observations"], 253)
        self.assertEqual(result["intervals"], 252)
        self.assertEqual(ledger.equity.iloc[0], 1000)
        self.assertAlmostEqual(result["cagr"], .05)
        self.assertAlmostEqual(result["final_eur"], 1050)

    def test_no_zero_size_order_or_fee(self):
        p = synthetic(5)
        targets = p*np.nan
        targets.iloc[0] = 1/3
        ledger, trades = simulate(p, targets, 2, Costs(1, 0, 0, 0, 0), min_trade=0)
        self.assertTrue(trades.empty)
        self.assertEqual(ledger.cash.iloc[-1], 2)

    def test_volatility_spike_limits_exposure(self):
        r = pd.DataFrame({"A": [.001, -.001]*26 + [.05, -.05]*5 + [.03]})
        w = risk_budget(r, 252, 1, .10)
        self.assertLess(w.A, .10/(r.A.std()*np.sqrt(252)))
        self.assertLessEqual((r @ w).ewm(halflife=10).std().iloc[-1]*np.sqrt(252), .1000001)

    def test_risk_limits_and_order_invariance(self):
        p = synthetic(610)
        for model in ("ridge", "momentum"):
            a, _ = signals(p, model, cap=.23)
            b, _ = signals(p[p.columns[::-1]], model, cap=.23)
            pd.testing.assert_frame_equal(a, b[a.columns])
            self.assertTrue((a.dropna() <= .23).all().all())

    def test_disjoint_matched_net_returns(self):
        idx = pd.date_range("2021-01-01", periods=6)
        a = pd.DataFrame({"equity": [100, 100, 98, 110, 110, 99]}, index=idx)
        b = pd.DataFrame({"equity": [100]*6}, index=idx)
        d = paired_comparison(a, b, 2)
        self.assertAlmostEqual(d["excess_return"], -.01)
        self.assertEqual((d["complete_blocks"], d["blocks_ahead"]), (2, 1))
        self.assertEqual(d["initial_intervals_omitted"], 1)
        self.assertAlmostEqual(d["median_block_excess"], 0.)
        self.assertAlmostEqual(d["worst_block_excess"], -.1)
        self.assertIsNone(paired_comparison(a, b)["median_block_excess"])
        with self.assertRaises(ValueError):
            paired_comparison(a.iloc[1:], b)

    def test_cost_stress_uses_stressed_benchmark(self):
        cfg = load_config(ROOT/"config/traditional.json")
        with tempfile.TemporaryDirectory() as tmp:
            run_backtest(synthetic(605), cfg, 3000, Path(tmp))
            results = json.loads((Path(tmp)/"metrics.json").read_text())["results"]
            for key in ("momentum", "ridge", "equal_weight"):
                row = results[key]["double_costs"]
                ref = results["buy_hold"]["double_costs"]
                self.assertAlmostEqual(row["vs_benchmark"]["excess_return"],
                                       row["total_return"] - ref["total_return"])

    def test_no_short_windows_disguised_as_full(self):
        risk = risk_snapshot(synthetic(55))
        for key in ("vol63", "distance_sma200", "es95_daily", "return_1year"):
            self.assertTrue(risk[key].isna().all())
        gappy = synthetic(610, True).drop(pd.Timestamp("2021-02-01"))
        for func in (signals, risk_snapshot):
            with self.assertRaises(ValueError):
                func(gappy, annualization=365)

    def test_ignore_unfinished_prices_at_cutoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)/"data.csv"
            target.write_text("date,F\n2026-01-01,3\n2026-01-02,4\n2026-01-03,\n")
            self.assertEqual(len(load_prices(target, "2026-01-03")), 2)
            with self.assertRaises(ValueError):
                load_prices(target, "2026-01-03T15:00:00")


class WeeklyTests(unittest.TestCase):
    def setUp(self):
        self.p = synthetic(350)
        self.close = self.p.index[-1]
        self.asof = self.close + timedelta(days=1)
        self.cfg = {"benchmark": "SPY", "sectors": {"SYNTH_B": {}, "SYNTH_C": {}}}
        self.old = {"selected": ["SYNTH_B"], "last_close": str(self.p.index[-5].date()),
                    "universe": ["SYNTH_B", "SYNTH_C"], "extra": "audit"}
        self.table, self.common = screen(self.p, "SPY", self.asof)

    def decide(self, **kw):
        return decision(self.table, self.common, self.cfg, self.asof, self.old, **kw)

    def test_review_only_does_not_rotate_even_if_failing(self):
        self.table.loc["SYNTH_B", "eligible"] = False
        state, changes, meta = self.decide(review=True)
        self.assertEqual(state, self.old)
        self.assertEqual(changes[0]["status"], "watch")
        self.assertFalse(meta["rotation_allowed"])
        self.assertNotEqual(meta["last_close"], meta["decision_close"])
        state, changes, meta = self.decide(expected_close=self.close)
        self.assertTrue(meta["rotation_allowed"])
        self.assertNotIn("SYNTH_B", state["selected"])
        self.assertEqual(changes[0]["status"], "exited")

    def test_same_or_lagged_close_holds_state(self):
        self.old["last_close"] = str(self.close.date())
        self.assertEqual(self.decide()[2]["hold_reasons"], ["unchanged_close"])
        self.asof += timedelta(days=2)
        state, _, meta = self.decide(expected_close=self.asof-timedelta(days=1))
        self.assertIn("pending_close", meta["hold_reasons"])
        self.assertEqual(state, self.old)

    def test_stale_reference_or_invalid_state_rejected(self):
        for change in ({"last_close": str(self.asof.date())}, {"currency": "USD"},
                       {"selected": ["X", "X"]}, {"last_close": "NaT"}):
            with self.assertRaises(ValueError):
                decision(self.table, self.common, self.cfg, self.asof, dict(self.old, **change))
        with self.assertRaises(ValueError):
            decision(self.table, self.common, self.cfg, self.asof, review=True)

    def test_no_exit_on_missing_data(self):
        self.old["selected"] = ["MISSING"]
        state, changes, meta = self.decide()
        self.assertEqual(state, self.old)
        self.assertFalse(meta["rotation_allowed"])
        self.assertEqual(changes[0]["status"], "unavailable")
        self.assertEqual(explain_changes(self.table, [], ["MISSING"])[0]["status"], "unavailable")

    def test_coverage_and_persistence(self):
        self.cfg["sectors"]["EXTRA"] = {}
        self.assertIn("incomplete_coverage", self.decide()[2]["hold_reasons"])
        tests = [screen(self.p.iloc[:i], "SPY", self.p.index[i-1]+timedelta(days=1))[0]
                 for i in range(len(self.p)-4, len(self.p)+1)]
        for t in self.table.index:
            self.assertEqual(self.table.loc[t, "eligible_last_5"], sum(s.loc[t, "eligible"] for s in tests))
            self.assertAlmostEqual(self.table.loc[t, "ma200_gap"], self.p[t].iloc[-1]/self.p[t].tail(200).mean()-1)
        self.assertEqual(self.decide()[2]["window_starts"]["63"], str(self.p.index[-64].date()))


class EditorialTests(unittest.TestCase):
    def test_responsive_tables_and_escaped_leads(self):
        b = sample()
        b["sections"]["summary"][0]["lead"] = "Prueba <a>."
        b["sections"]["sectors"].append({"type": "table", "highlight_rows": [1], "rows": [
            ["Sector", "3m", "6m", "Riesgo", "Puntos"], ["Grupo", "+3,2%", "-5,4%", "1%", "64,2"]]})
        with tempfile.TemporaryDirectory() as tmp:
            out = write_newsletter(b, tmp, tmp)
            doc = (out/"newsletter.html").read_text(encoding="utf-8")
            self.assertIn("<strong>Prueba &lt;a&gt;.</strong>", doc)
            self.assertIn('scope="row"', doc)
            self.assertIn('class="key"', doc)
            self.assertIn("text-align:right", doc)
            self.assertIn("max-width:620px", doc)
            self.assertIn("#FFE7D8", doc)

    def test_validate_breaks_and_highlights(self):
        b = sample()
        b["pdf_break_before"] = ["sectors", "earnings"]
        block = {"type": "table", "rows": [["H"], ["V"]], "highlight_rows": [1]}
        b["sections"]["sectors"].append(block)
        validate_brief(b, ".")
        for value in (0, True, 2):
            block["highlight_rows"] = [value]
            with self.assertRaises(ValueError):
                validate_brief(b, ".")
        block.pop("highlight_rows")
        b["pdf_break_before"] = ["summary"]
        with self.assertRaises(ValueError):
            validate_brief(b, ".")

    def test_no_duplicate_results_or_empty_shared_sections(self):
        b = sample()
        b["earnings"].append(dict(b["earnings"][0], status="provisional"))
        with self.assertRaises(ValueError):
            validate_brief(b, ".")
        b = sample()
        b["sections"]["stocks"][0]["pdf_only"] = True
        with self.assertRaises(ValueError):
            validate_brief(b, ".")
