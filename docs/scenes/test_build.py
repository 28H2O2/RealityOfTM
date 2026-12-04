import json
from pathlib import Path
import re
import unittest

import build


class MailDashboardTest(unittest.TestCase):
    def test_every_reference_key_matches(self):
        page = build.build("mail")
        actual = json.loads(re.search(r"^const D = (.*);$", page, re.M)[1])
        reference = build.load(Path(__file__).with_name("fixtures") / "mail-reference-D.json")
        self.assertEqual(actual.keys(), reference.keys())
        for key in reference:
            with self.subTest(key=key):
                self.assertEqual(actual[key], reference[key])

    def test_mail_checks_and_offline_sections(self):
        page = build.build("mail")
        self.assertEqual(page.count("<section>"), 9)
        for expected in ("54<small>/55", "19<small>/26", "31<small>/31", "38<small>/38"):
            self.assertIn(expected, page)
        self.assertNotRegex(page, r"<script[^>]+src\s*=|\{\{[A-Z_]+\}\}")
