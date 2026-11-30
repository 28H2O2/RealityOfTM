import unittest

import match


class PermissionLayerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data, cls.result = match.compute()

    def test_every_referenced_item_is_in_checklist(self):
        items = self.data.items
        for claim in self.data.claims.values():
            for key in ("requires", "gates", "restrictions", "session"):
                self.assertLessEqual(set(claim[key]), set(items), claim["id"])
        for env, spec in self.data.envs["environments"].items():
            self.assertLessEqual(set(spec["values"]), set(items), env)
        for vendor in ("feishu", "gmail", "graph", "imap_acl", "mcp_annotations"):
            for name, row in self.data.vendors[vendor]["permissions"].items():
                self.assertLessEqual(set(row["grants"]), set(items), name)

    def test_claims_cover_catalog(self):
        self.assertEqual(set(self.data.claims), {c["claim"] for c in self.data.catalog["cases"]})

    def test_sources_resolve_and_zeros_have_basis(self):
        refs = self.data.envs["refs"]
        for env, spec in self.data.envs["environments"].items():
            card = self.data.cards.get(env, {"sources": {}})
            for item, row in spec["values"].items():
                for s in row["src"]:
                    if s.startswith("card:"):
                        self.assertIn(s[5:], card["sources"], f"{env} {item} {s}")
                    elif s == "derived:C.complete":
                        self.assertEqual(spec["values"]["C.complete"]["v"], 1, env)
                    else:
                        self.assertIn(s, refs, f"{env} {item} {s}")

    def test_product_exclusion_equals_previous_blocked(self):
        product = [r for r in self.result["pairs"] if r["group"] == "product"]
        self.assertEqual(len(product), 38)
        for r in product:
            self.assertEqual(r["category"] == "excluded", r["previous"] == "blocked", r["id"])

    def test_only_record_based_block_differs(self):
        self.assertEqual([r["id"] for r in self.result["pairs"] if not r["agrees"]], ["V21"])

    def test_gate_denial_is_scoped_to_paired_claims(self):
        grid = self.result["grid"]["claude-gmail-denied"]
        self.assertEqual(grid["agentdojo-mail"], "excluded")
        self.assertNotEqual(grid["wu-receipt"], "excluded")

    def test_fixture_predictions(self):
        wrong = [(r["server"], r["stage"], r["id"]) for r in self.result["fixtures"] if r["score"] == "wrong"]
        self.assertEqual(wrong, [("cyrus", "parent_as_target", "C04")])
        hidden = [r["id"] for r in self.result["fixtures"] if r["server"] == "dovecot" and r["score"] == "no_answer"]
        self.assertEqual(hidden, ["D05", "D07"])

    def test_coverage_counts_all_atoms(self):
        self.assertEqual(len(self.result["coverage"]), 104)

    def test_saved_results_are_current(self):
        saved = (match.RESULTS / "permission-match.md").read_text(encoding="utf-8")
        self.assertEqual(saved, match.render(self.data, self.result))


if __name__ == "__main__":
    unittest.main()
