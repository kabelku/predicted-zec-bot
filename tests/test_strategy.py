"""Unit tests: EMA, signal/flip, chunking, stops, guard, tagging, dry-run cycle.
Run: python3 -m unittest discover -s tests -v
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from bot import strategy
from bot.config import Config
from bot.runner import run_cycle


class TestEma(unittest.TestCase):
    def test_ema_seed_and_trend(self):
        rising = [float(i) for i in range(1, 61)]
        fast = strategy.ema_series(rising, 12)
        slow = strategy.ema_series(rising, 26)
        self.assertTrue(fast and slow)
        self.assertGreater(fast[-1], slow[-1])
        self.assertEqual(strategy.trend_signal(rising), 1)

    def test_signal_short_and_insufficient(self):
        falling = [float(i) for i in range(60, 0, -1)]
        self.assertEqual(strategy.trend_signal(falling), -1)
        self.assertEqual(strategy.trend_signal([1.0] * 10), 0)


class TestChunking(unittest.TestCase):
    def test_locked_full_position_chunks(self):
        chunks = strategy.chunk_orders(450_000, 100_000, 0.23)
        self.assertEqual(len(chunks), 20)                 # 19x23k + 13k
        self.assertTrue(all(c <= 23_000 for c in chunks)) # <=23% equity each
        self.assertAlmostEqual(sum(chunks), 450_000, places=2)

    def test_chunk_edge_cases(self):
        self.assertEqual(strategy.chunk_orders(0, 100_000), [])
        self.assertEqual(strategy.chunk_orders(10_000, 100_000), [10_000])


class TestDecideFlip(unittest.TestCase):
    def test_actions(self):
        self.assertEqual(strategy.decide(1, 0), "open")
        self.assertEqual(strategy.decide(-1, 0), "open")
        self.assertEqual(strategy.decide(1, 1), "hold")
        self.assertEqual(strategy.decide(-1, 1), "flip")
        self.assertEqual(strategy.decide(1, -1), "flip")
        self.assertEqual(strategy.decide(0, 1), "hold")
        self.assertEqual(strategy.decide(0, 0), "flat")


class TestRisk(unittest.TestCase):
    def test_stop_loss_long_and_short(self):
        long_pos = strategy.Position(side=1, qty=10, avg_cost=100.0, best_price=100.0)
        self.assertEqual(strategy.stop_triggered(long_pos, 94.9), "stop_loss")
        short_pos = strategy.Position(side=-1, qty=10, avg_cost=100.0, best_price=100.0)
        self.assertEqual(strategy.stop_triggered(short_pos, 105.1), "stop_loss")

    def test_trailing_long(self):
        pos = strategy.Position(side=1, qty=10, avg_cost=100.0, best_price=100.0)
        self.assertIsNone(strategy.stop_triggered(pos, 110.0))   # best -> 110
        self.assertEqual(strategy.stop_triggered(pos, 105.5), "trailing")  # -4.09% from best

    def test_guard(self):
        self.assertTrue(strategy.guard_triggered(64_999))
        self.assertFalse(strategy.guard_triggered(65_000))

    def test_tag_format(self):
        self.assertEqual(strategy.tag("ABCDEF12", 7), "mf1.abcdef12.7")
        self.assertEqual(strategy.tag("xyz", 1), "mf1.00000000.1")


class TestDryRunCycle(unittest.TestCase):
    def _state(self):
        fd, path = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        os.unlink(path)
        return path

    def test_open_then_flip_then_guard(self):
        cfg = Config()  # dry-run default, no key
        self.assertTrue(cfg.dry_run)
        self.assertFalse(cfg.can_trade_live)
        path = self._state()
        rising = [100.0 + i for i in range(60)]
        out = run_cycle(cfg, closes=rising, price=159.0, equity=100_000, state_path=path)
        self.assertTrue(any("OPEN side=1" in l for l in out), out)
        self.assertTrue(all("[dry-run]" in l for l in out if "ORDER" in l), out)
        self.assertEqual(sum("ORDER" in l for l in out), 20)  # full $450k in 20 chunks

        falling = [200.0 - i for i in range(60)]
        out = run_cycle(cfg, closes=falling, price=155.0, equity=100_000, state_path=path)  # within 5% SL
        self.assertTrue(any("FLIP" in l for l in out), out)
        self.assertTrue(any("OPEN side=-1" in l for l in out), out)

        out = run_cycle(cfg, closes=falling, price=155.0, equity=60_000, state_path=path)
        self.assertTrue(any("GUARD" in l for l in out), out)
        out = run_cycle(cfg, closes=falling, price=155.0, equity=100_000, state_path=path)
        self.assertTrue(any("halted" in l for l in out), out)
        os.unlink(path)


if __name__ == "__main__":
    unittest.main()
