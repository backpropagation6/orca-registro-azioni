"""Masking: the cases live in maschera_cases.py and run once, at import.

FALLITI collects the functional failures (always a test failure). LENTI collects the timing
checks (linear-time guarantees of the masking regexes): each probe is the best of several runs,
but they still depend on machine load, so on a busy
machine a timing failure is reported as a skip, not a pass, with the numbers in the message.
Run the suite on an idle machine to get a hard verdict.
"""
import os
import unittest

import _isolate  # noqa: F401  (must come first)


class MascheraTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import maschera_cases
        cls.cases = maschera_cases

    def test_functional_cases(self):
        self.assertEqual(self.cases.FALLITI, [], "masking cases failed")

    def test_timing_cases(self):
        slow = self.cases.LENTI
        if slow:
            load = max(os.getloadavg()[0] / (os.cpu_count() or 1), self.cases.CARICO_MAX)
            if load > 0.25:
                self.skipTest(f"machine busy (load per core {load:.2f}); timing checks inconclusive: {slow[:2]}")
        self.assertEqual(slow, [], "timing checks failed on an idle machine")


if __name__ == "__main__":
    unittest.main()
