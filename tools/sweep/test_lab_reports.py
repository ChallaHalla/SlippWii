"""Exercise Lab result validation without accounts, consoles or network access."""

import unittest

from check_lab_reports import verify_reports

MATCH = "mode.ranked-lab-4"
REPORTS = [
    (1317, 1, 0, 0, 31, 2, -1),
    (4988, 2, 0, 1, 31, 2, -1),
    (1210, 3, 0, 0, 2, 2, -1),
]
TRACE = """3.9 lab-report 4 status 10
4.2 lab-report 4 status 20
diagnostic line
lab-report 4 game 1317 1 0 0 31 2 -1
lab-report 4 status 11
lab-report 4 status 21
lab-report 4 game 4988 2 0 1 31 2 -1
lab-report 4 status 12
lab-report 4 status 22
lab-report 4 game 1210 3 0 0 2 2 -1
lab-report 4 end 0
"""


class Reports(unittest.TestCase):
    def test_three_games(self):
        verify_reports(TRACE, MATCH, REPORTS)

    def test_incomplete_or_conflicting(self):
        for old, new in [
            ("4 status 10", "5 status 10"),
            ("status 20", "status 21"),
            ("lab-report 4 status 11", ""),
            ("4988 2 0 1", "4988 2 0 0"),
            ("1317 1 0 0", "1317 1 0 -3"),
            ("1210 3 0 0", "1210 3 0 -2"),
            ("31 2 -1", "31 7 1"),
            ("4 end 0", "4 end 1"),
            ("lab-report 4 end 0", ""),
            ("4 end 0", "4 end 0\nlab-report 4 end 0"),
            ("4 status 12", "4 invalid 196 1"),
        ]:
            with self.subTest(change=new), self.assertRaises(ValueError):
                verify_reports(TRACE.replace(old, new, 1), MATCH, REPORTS)

    def test_missing_all(self):
        with self.assertRaises(ValueError):
            verify_reports("", MATCH, REPORTS)


if __name__ == "__main__":
    unittest.main()
