import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "conformance"))
from run_conformance import run
class TestConformance(unittest.TestCase):
    def test_corpus_all_cases_match(self):
        self.assertEqual(run(), 0)
if __name__ == "__main__":
    unittest.main()
