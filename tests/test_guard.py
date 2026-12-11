import os
import tempfile
import threading
import unittest

from budget_guard import BudgetGuard, BudgetExceeded


class Fake:
    def __init__(self, fail=False):
        self.calls = 0
        self.fail = fail

    def search(self, **kw):
        self.calls += 1
        if self.fail:
            raise RuntimeError("boom")
        return "ok"

    def extract(self, **kw):
        self.calls += 1
        return "ok"


def tmp():
    return os.path.join(tempfile.mkdtemp(), "l.jsonl")


class T(unittest.TestCase):
    def test_blocks_before_call(self):
        c = Fake()
        g = BudgetGuard(c, 0.01, tmp())  # room for 2 advanced ($0.005)
        g.search(objective="a")
        g.search(objective="b")
        with self.assertRaises(BudgetExceeded):
            g.search(objective="c")
        self.assertEqual(c.calls, 2)  # third call never reached the client
        self.assertTrue(g.state()["capped"])

    def test_fast_is_cheaper_than_default(self):
        c = Fake()
        g = BudgetGuard(c, 0.01, tmp())
        for _ in range(10):
            g.search(objective="x", mode="fast")  # $0.001 each
        self.assertAlmostEqual(g.remaining(), 0.0, places=6)
        self.assertEqual(c.calls, 10)

    def test_failed_call_is_refunded(self):
        c = Fake(fail=True)
        g = BudgetGuard(c, 0.01, tmp())
        with self.assertRaises(RuntimeError):
            g.search(objective="x")
        self.assertAlmostEqual(g.remaining(), 0.01, places=6)

    def test_default_mode_note_recorded(self):
        g = BudgetGuard(Fake(), 1.0, tmp())
        g.search(objective="x")
        flags = [c["flag"] for c in g.state()["calls"]]
        self.assertEqual(flags[0], "mode_unset")

    def test_extract_scales_with_urls(self):
        g = BudgetGuard(Fake(), 1.0, tmp())
        g.extract(urls=["a", "b", "c"])
        self.assertAlmostEqual(g.state()["spent_usd"], 0.003, places=6)

    def test_threads_never_overspend(self):
        path = tmp()
        c = Fake()
        g = BudgetGuard(c, 0.05, path)  # 10 advanced calls max
        ok = []

        def w():
            try:
                g.search(objective="x")
                ok.append(1)
            except BudgetExceeded:
                pass

        ts = [threading.Thread(target=w) for _ in range(40)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(len(ok), 10)
        self.assertLessEqual(g.state()["spent_usd"], 0.05 + 1e-9)


if __name__ == "__main__":
    unittest.main()
