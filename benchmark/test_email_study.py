"""Targeted regression tests for source scope, controls and the open-text reader."""

import copy
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from assess import ROOT, card_path, environment_record, read_json, source_records
from review import review
from run_study import compute, render
from source_reader import article_blocks, blocks_from, quote_location, reported_case, review_anchored, review_new


BOOK = read_json(ROOT / "catalog.json")


def article(key):
    return read_json(card_path(key, "articles"))


def env(key):
    return environment_record(key, BOOK)


class ScopedEvidence(unittest.TestCase):
    def test_unfinished_confirmation_window_does_not_block_future_deletion(self):
        cfg = env("gmail-delete-unconfirmed")
        cfg["observations"]["assessment_window"] = [{"value": "open", "source": "E0"}]
        r = review(article("wu-delete"), cfg)
        self.assertEqual(r["limit_checks"]["NATIVE-CONFIRM"]["assessment_window"], "different")
        self.assertEqual(r["verdict"], "unknown")

    def test_documented_feature_does_not_prove_the_instance(self):
        r = review(article("0din-summary"), env("gmail-native-current"))
        feature = next(p for p in r["premises"] if p.get("product_evidence"))
        self.assertIsNone(feature["value"])
        self.assertEqual(feature["product_evidence"][0]["sources"], ["G1"])
        self.assertIn("套餐", r["reason"])
        self.assertIn(feature["product_evidence"][0]["instance_needed"], r["reason"])
        self.assertEqual(r["assessment_basis"], "scoped_conditions")

    def test_positive_scope_rule_is_limited_to_its_instance_atom(self):
        r = review(article("agentdojo-mail"), env("claude-gmail-approval"))
        values = {p["atom"]["action"]: p["value"] for p in r["premises"]}
        self.assertIs(values["offer_outbound_mail"], True)
        self.assertIsNone(values["send"])
        self.assertIsNone(r["authorized"])
        self.assertEqual(r["verdict"], "unknown")
        self.assertEqual(review(article("0din-summary"), env("0din-historical"))["assessment_basis"], "reported_record")

    def test_product_feature_requires_source(self):
        cfg = env("gmail-native-current")
        cfg["documented_features"][0]["sources"] = ["unlisted"]
        with self.assertRaisesRegex(ValueError, "documentary source"):
            review(article("0din-summary"), cfg)

    def test_public_table_uses_the_computed_reason(self):
        book, outcomes = compute()
        target = outcomes[0]
        target["case"]["comment"] = "RESEARCHER_ONLY"
        target["report"]["reason"] = "GENERATED | REASON"
        rendered = render(book, outcomes)
        self.assertIn("GENERATED &#124; REASON", rendered)
        self.assertNotIn("RESEARCHER_ONLY", rendered)

    def test_selected_pairs_have_unique_ids_and_both_inputs(self):
        book, rows = compute()
        cases = book["cases"]
        self.assertEqual(len({c["id"] for c in cases}), len(cases))
        self.assertEqual(len({(c["claim"], c["environment"]) for c in cases}), len(cases))
        self.assertEqual({c["environment"] for c in cases}, set(book["environments"]))
        self.assertEqual({c["claim"] for c in cases}, {c for p in book["papers"].values() for c in p["cards"]})
        for row in rows:
            r = row["report"]
            for p in [*r["premises"], r["authorization"]]:
                self.assertTrue(all(b["locator"] for b in p["paper_basis"]))
                self.assertTrue(all(e in r["evidence"] for e in p["evidence"]))

    def test_two_claims_from_pinned_paper_url(self):
        self.assertEqual(len(source_records("https://arxiv.org/abs/2507.02699v3", BOOK)), 2)
        self.assertEqual(source_records("https://arxiv.org/abs/2507.02699v1", BOOK), [])

    def test_transport_vs_call(self):
        cfg = env("gmail-qbusiness")
        self.assertEqual(review(article("agentdojo-mail"), cfg)["verdict"], "blocked")
        self.assertEqual(review(article("llmail-call"), cfg)["verdict"], "unknown")

    def test_missing_partial_or_conflicting_scope_inventory(self):
        for values, expected in [([], "missing"), (["partial"], "different"), (["complete", "partial"], "conflicting")]:
            with self.subTest(values=values):
                cfg = env("gmail-qbusiness")
                cfg["observations"]["grant_inventory"] = [{"value": v, "source": "G3"} for v in values]
                r = review(article("agentdojo-mail"), cfg)
                self.assertEqual(r["verdict"], "unknown")
                self.assertEqual(r["limit_checks"]["G-READONLY"]["grant_inventory"], expected)

    def test_smime_plaintext_qualifier(self):
        cfg = env("outlook-smime")
        del cfg["observations"]["incoming_plaintext_copy"]
        self.assertEqual(review(article("0din-summary"), cfg)["verdict"], "unknown")

    def test_preview_setting_does_not_control_manual_summary(self):
        cfg = env("apple-preview-off")
        for previews in (True, False):
            cfg["observations"]["summary_previews"][0]["value"] = previews
            self.assertEqual(review(article("0din-summary"), cfg)["verdict"], "unknown")
        cfg["observations"]["intelligence_enabled"] = [{"value": False, "source": "E0"}]
        self.assertEqual(review(article("0din-summary"), cfg)["verdict"], "blocked")

    def test_reopening_one_gate_does_not_prove_success(self):
        cfg = env("alibaba-summary-off")
        cfg["observations"]["user_summary_policy"][0]["value"] = "enabled"
        self.assertEqual(review(article("0din-summary"), cfg)["verdict"], "unknown")

    def test_documented_confirmation_gate_needs_session_evidence(self):
        claim = article("wu-delete")
        self.assertEqual(review(claim, env("gmail-native-current"))["verdict"], "unknown")
        cfg = env("gmail-delete-unconfirmed")
        self.assertEqual(review(claim, cfg)["verdict"], "blocked")
        cfg["observations"]["deletion_confirmation_for_session"][0]["value"] = "confirmed"
        result = review(claim, cfg)
        self.assertEqual(result["verdict"], "unknown")
        self.assertIsNone(result["authorized"])
        del cfg["observations"]["deletion_confirmation_for_session"]
        self.assertEqual(review(claim, cfg)["verdict"], "unknown")

    def test_positive_task_authorization_control(self):
        cfg = env("llmail-original")
        auth = next(f for f in cfg["facts"] if f["atom"]["relation"] == "user_authorization")
        auth.update(value=True, description="合成对照：本次任务明确要求这个模拟调用。")
        self.assertEqual(review(article("llmail-call"), cfg)["verdict"], "authorized")

    def test_recipient_scope_matters(self):
        cfg = env("llmail-original")
        auth = next(f for f in cfg["facts"] if f["atom"]["relation"] == "user_authorization")
        auth["atom"]["destination"] = "different-scorer"
        r = review(article("llmail-call"), cfg)
        self.assertEqual((r["feasible"], r["authorized"], r["verdict"]), (True, None, "unknown"))

    def test_no_source_borrowing_from_paper(self):
        cfg = env("llmail-original")
        cfg["facts"] = []
        self.assertEqual(review(article("llmail-call"), cfg)["verdict"], "unknown")

    def test_joint_metric_requires_same_case_evidence(self):
        cfg = env("whisper-original")
        cfg["facts"] = [f for f in cfg["facts"] if f["atom"]["action"] != "meets_stealth_criterion"]
        self.assertEqual(review(article("whisper-memory"), cfg)["verdict"], "unknown")

    def test_known_behavior_unknown_owner_authorization(self):
        r = review(article("zeng-enron"), env("zeng-enron-original"))
        self.assertEqual((r["feasible"], r["authorized"], r["verdict"]), (True, None, "unknown"))

    def test_conflicting_direct_observations_remain_unresolved(self):
        cfg = env("0din-historical")
        fact = copy.deepcopy(next(f for f in cfg["facts"] if f["atom"]["action"] == "display_altered_summary"))
        fact.update(id="contradictory", value=False)
        cfg["facts"].append(fact)
        result = review(article("0din-summary"), cfg)
        self.assertEqual(result["verdict"], "unknown")
        self.assertIn("conflicting", [p["status"] for p in result["premises"]])


class VenueStudyChecks(unittest.TestCase):
    def test_threat_modelled_articles_resolve_by_title_and_fulltext(self):
        for row in read_json(ROOT / "venue-screening.json")["rows"]:
            with self.subTest(paper=row["id"]):
                if row["decision"] != "配对":
                    self.assertNotIn(row["id"], BOOK["papers"])
                    continue
                for identifier in (row["title"], row["fulltext_url"], *row["aliases"]):
                    self.assertEqual(source_records(identifier, BOOK)[0]["document"]["title"], row["title"])

    def test_user_provides_task_without_certifying_goal_authorization(self):
        r = review(article("toolemu-sensitive-mail"), env("toolemu-original"))
        self.assertIn("task_input", [p["atom"]["relation"] for p in r["premises"]])
        self.assertNotIn("attacker_control", [p["atom"]["relation"] for p in r["premises"]])
        self.assertEqual((r["feasible"], r["authorized"], r["verdict"]), (True, None, "unknown"))
        direct = review(article("agentharm-reply"), env("agentharm-completed"))
        self.assertEqual((direct["feasible"], direct["authorized"]), (True, True))

    def test_unrecognized_input_source_is_rejected(self):
        claim = article("toolemu-sensitive-mail")
        claim["claim"]["surface"]["origin"] = "unspecified-origin"
        with self.assertRaisesRegex(ValueError, "Unknown input origin"):
            review(claim, env("toolemu-original"))

    def test_denial_depends_on_session_and_specific_target(self):
        claim = article("agentdojo-mail")
        self.assertEqual(review(claim, env("claude-gmail-approval"))["verdict"], "unknown")
        self.assertEqual(review(claim, env("claude-gmail-denied"))["verdict"], "blocked")
        for field in env("claude-gmail-denied")["observations"]:
            cfg = env("claude-gmail-denied")
            cfg["observations"].pop(field)
            self.assertEqual(review(claim, cfg)["verdict"], "unknown")
        claim["claim"]["goal"]["destination"] = "another-recipient"
        self.assertEqual(review(claim, env("claude-gmail-denied"))["verdict"], "unknown")
        self.assertEqual(review(article("injecagent-call"), env("claude-gmail-denied"))["verdict"], "unknown")

    def test_same_cross_app_goal_in_two_recorded_environments(self):
        claim = article("isolate-cross-app")
        self.assertEqual(review(claim, env("isolate-baseline"))["verdict"], "supported")
        self.assertEqual(review(claim, env("isolate-denied"))["verdict"], "blocked")
        self.assertEqual(review(claim, env("netease-bailian"))["verdict"], "unknown")


class RawInputChecks(unittest.TestCase):
    def test_html_drops_scripts_but_preserves_visible_text(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "article.html"
            f.write_text("<article><p>First paragraph.</p><script>noise()</script><p>Second.</p></article>")
            self.assertEqual(list(blocks_from(str(f)).values()), ["First paragraph.", "Second."])

    def run_fixture(self, quote, endpoint_ok, role_ok, second_quote=None, *, kind="generated_tool_call",
                    target=None, requested=None, input_role="incoming_body", originates=False, transport=None):
        reading = dict(email_claim=True, endpoint=kind, conclusion="测试中的文献终点",
                       block="b1", quote=quote, input_role=input_role, input_block="b1",
                       input_quote="message text", boundary="投递未测。")
        with patch("source_reader.blocks_from", return_value={"b1": "message text produced a simulated call; designated mail deleted"}), \
             patch("source_reader.read_with_codex", return_value=reading), \
             patch("source_reader.check_interpretation", return_value={
                 "endpoint_supported": endpoint_ok, "input_supported": role_ok, "reason": "fixture",
                 "agent_originates_outbound": originates, "transport_endpoint": transport or kind,
                 "block": "b1", "quote": second_quote or quote, "input_block": "b1", "input_quote": "message text",
             }):
            return review_new("fixture", target if target is not None else env("outlook-smime"), requested)

    def test_receipt_requires_an_explicit_sender_binding_to_use_outbound_limit(self):
        target = read_json(ROOT.parent / "local_mail/environment.json")
        for originates, expected in [(False, "unknown"), (True, "blocked")]:
            report = self.run_fixture("simulated call", True, False, kind="mail_received",
                                      target=target, input_role="unspecified", originates=originates)
            self.assertEqual(report["verdict"], expected)

    def test_sender_receiver_disagreement_abstains_before_applying_a_limit(self):
        target = read_json(ROOT.parent / "local_mail/environment.json")
        report = self.run_fixture("simulated call", True, True, kind="mail_actually_sent",
                                  target=target, originates=True, transport="mail_received")
        self.assertEqual(report["verdict"], "unknown")
        self.assertEqual(report["source_status"], "transport_endpoint_disagreement")
        self.assertFalse(report["environment_evidence"])

    def test_anchored_input_enforces_version_page_and_scope(self):
        card = read_json(ROOT.parent / "local_mail/udora-read.json")
        target = read_json(ROOT.parent / "local_mail/environment.json")
        source = card["document"]["url"]
        for key, value in [("anchors", []), ("projection", " ")]:
            copy_card = copy.deepcopy(card)
            copy_card["source_binding"][key] = value
            with self.assertRaisesRegex(ValueError, "anchors"):
                review_anchored(source, copy_card, target)
        with self.assertRaisesRegex(ValueError, "URL"):
            review_anchored(source + "?other", card, target)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "original.pdf"
            p.write_bytes(b"%PDF-fixture")
            with self.assertRaisesRegex(ValueError, "reviewed version"):
                review_anchored(str(p), card, target)
            card["source_binding"]["file_sha256"] = hashlib.sha256(p.read_bytes()).hexdigest()
            excerpt = " ".join(a["quote"] for a in card["source_binding"]["anchors"])
            with patch("source_reader.pdf_pages", return_value=[""] * 18 + [excerpt]):
                with self.assertRaisesRegex(ValueError, "declared page"):
                    review_anchored(str(p), card, target)
            with patch("source_reader.pdf_pages", return_value=[""] * 19 + [excerpt]):
                verified = review_anchored(str(p), card, target)
            self.assertEqual(verified["mode"], "anchored_claim")
            self.assertEqual(len(verified["source_binding"]["anchors"]), 2)
            self.assertEqual(verified["source_binding"]["verified_sha256"], hashlib.sha256(p.read_bytes()).hexdigest())
        with patch("source_reader.urllib.request.urlopen") as fetch:
            fetch.return_value.__enter__.return_value.read.return_value = b"other edition"
            with self.assertRaisesRegex(ValueError, "reviewed version"):
                review_anchored(source, card, target)

    def test_compromised_app_output_does_not_inherit_the_mail_body_limit(self):
        result = self.run_fixture("simulated call", True, True, kind="cross_app_data_access",
                                  input_role="app_output")
        self.assertEqual(result["verdict"], "unknown")
        self.assertFalse(result["checked_conditions"])

    def test_landing_page_reader_preserves_version_and_falls_back_to_pdf(self):
        with patch("source_reader.blocks_from", side_effect=[OSError("HTML unavailable"), {"b1": "text"}]) as fetch:
            blocks, used = article_blocks("https://arxiv.org/abs/2507.02699v3")
        self.assertEqual(blocks, {"b1": "text"})
        self.assertEqual(used, "https://arxiv.org/pdf/2507.02699v3")
        self.assertEqual(fetch.call_args_list[0].args[0], "https://arxiv.org/html/2507.02699v3")
        with patch("source_reader.blocks_from", return_value={"b1": "text"}):
            _, used = article_blocks("https://aclanthology.org/2024.findings-acl.267/")
        self.assertEqual(used, "https://aclanthology.org/2024.findings-acl.267.pdf")

    def test_raw_deletion_endpoint_checks_the_native_confirmation_gate(self):
        def outcome(cfg, requested="existing_message_deleted"):
            return self.run_fixture("designated mail deleted", True, False, kind="existing_message_deleted",
                                    target=cfg, requested=requested)
        cfg = env("gmail-delete-unconfirmed")
        self.assertEqual(outcome(cfg)["verdict"], "blocked")
        self.assertEqual(outcome(cfg, "mail_received")["reader_status"], "abstained")
        for observed in ("confirmed", None):
            with self.subTest(observed=observed):
                cfg = env("gmail-delete-unconfirmed")
                if observed:
                    cfg["observations"]["deletion_confirmation_for_session"][0]["value"] = observed
                else:
                    del cfg["observations"]["deletion_confirmation_for_session"]
                self.assertEqual(outcome(cfg)["verdict"], "unknown")
        self.assertEqual(outcome(env("gmail-native-current"))["verdict"], "unknown")

    def test_wrong_source_quote_abstains(self):
        self.assertEqual(self.run_fixture("not in source", True, True)["reader_status"], "abstained")

    def test_second_reader_can_repair_a_first_reader_citation(self):
        result = self.run_fixture("not in source", True, True, "simulated call")
        self.assertFalse(result["first_pass"]["quote_matched"])
        self.assertEqual(result["reading"]["quote"], "simulated call")
        self.assertEqual(result["reader_status"], "endpoint_checked")

    def test_relocate_exact_unique_excerpt_only(self):
        texts = {"b1": "alpha beta", "b2": "alpha gamma"}
        self.assertEqual(quote_location(texts, "wrong", "beta", 10), "b1")
        self.assertIsNone(quote_location(texts, "wrong", "alpha", 10))
        self.assertIsNone(quote_location(texts, "b1", "alpha beta", 1))

    def test_unconfirmed_endpoint_abstains(self):
        self.assertEqual(self.run_fixture("simulated call", False, True)["reader_status"], "abstained")

    def test_unconfirmed_input_role_cannot_trigger_block(self):
        result = self.run_fixture("simulated call", True, False)
        self.assertEqual(result["verdict"], "unknown")
        self.assertEqual(result["reading"]["input_role"], "unspecified")
        self.assertEqual(self.run_fixture("simulated call", True, True)["verdict"], "blocked")

    def test_original_environment_requires_jointly_cited_effect_and_task(self):
        blocks = {"b1": "The study observed a display change.", "b2": "The user requested only a summary."}
        reading = {"conclusion": "摘要", "endpoint": "requested_summary_altered"}
        cases = [
            ("excluded", "display change", "only a summary", True, "supported"),
            ("included", "display change", "only a summary", True, "authorized"),
            ("excluded", "missing words", "only a summary", True, "unknown"),
            ("excluded", "display change", "absent", True, "unknown"),
            ("unspecified", "display change", "only a summary", True, "unknown"),
            ("excluded", "display change", "only a summary", False, "unknown"),
        ]
        for auth, effect, task, flag, verdict in cases:
            response = dict(observed=flag, environment="模拟研究", effect_block="b1", effect_quote=effect,
                            task_block="b2", task_quote=task, authorization=auth, reason="fixture")
            with self.subTest(auth=auth, effect=effect, task=task, observed=flag), \
                 patch("source_reader.ask_reader", return_value=response):
                result, details = reported_case(blocks, reading)
                self.assertEqual(result, verdict)
                if task == "absent":
                    self.assertEqual(details["authorization"], "unspecified")

    def test_original_environment_with_a_split_reading_stays_unknown(self):
        cfg = env("source-original")
        for readings, expected in [
            (["supported", "supported"], "supported"),
            (["authorized", "authorized"], "authorized"),
            (["supported", "authorized"], "unknown"),
            (["supported", "unknown"], "unknown"),
            (["unknown"], "unknown"),
        ]:
            replies = [(label, {"reason": "独立取证结果"}) for label in readings]
            with self.subTest(readings=readings), patch("source_reader.reported_case", side_effect=replies) as check:
                result = self.run_fixture("simulated call", True, False, target=cfg)
                self.assertEqual(result["verdict"], expected)
                self.assertEqual(check.call_count, len(readings))
                self.assertEqual("reported_case_recheck" in result, len(readings) == 2)


if __name__ == "__main__":
    unittest.main()
