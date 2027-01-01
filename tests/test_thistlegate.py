import hashlib, json, sqlite3, tempfile, unittest
from pathlib import Path
from thistlegate import CoreGuard as Guard
from thistlegate import Guard as EasyGuard


class Base(unittest.TestCase):
    strict = False

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.g = Guard(data_dir=self.dir, strict=self.strict)
        self.turn = self.g.begin_turn()

    def tearDown(self):
        self.tmp.cleanup()

    def tool(self, ok=True, result=None):
        @self.g.tool(postcondition=lambda a, r: ok, render_ok=lambda a, r: f"Email sent to {a['to']}.")
        def send_email(to):
            return {"id": 1} if result is None else result
        return self.g.call("send_email", {"to": "bob"}, self.turn)

    def seg(self, s):
        return self.g.render([s], self.turn).segments[0]

    def file(self, text):
        p = self.dir / "f.txt"
        p.write_text(text, encoding="utf-8")
        return self.g.add_file(p)

    def sql(self, q, a=()):
        db = sqlite3.connect(self.dir / "chain.db")
        rows = db.execute(q, a).fetchall()
        db.commit()
        db.close()
        return rows


class Tests(Base):
    def test_real_action_is_verified(self):
        r = self.tool()
        self.assertEqual(self.seg({"type": "action", "receipt": r.receipt_id})["status"], "VERIFIED")

    def test_failed_action_is_blocked(self):
        r = self.tool(ok=False)
        self.assertEqual(self.seg({"type": "action", "receipt": r.receipt_id})["status"], "BLOCKED")

    def test_unsignable_result_is_unknown(self):
        self.assertEqual(self.tool(result=object()).status, "UNKNOWN")

    def test_edited_log_is_not_trusted(self):
        r = self.tool(ok=False)
        for seq, j in self.sql("select seq, record_json from chain"):
            self.sql("update chain set record_json=? where seq=?", (j.replace('"FAIL"', '"OK"'), seq))
        a = self.g.render([{"type": "action", "receipt": r.receipt_id}], self.turn)
        self.assertEqual(a.segments[0]["status"], "BLOCKED")
        self.assertIn("failed verification", a.text)

    def test_cut_off_log_fails(self):
        self.tool()
        self.sql("delete from chain where seq=1")
        self.assertFalse(self.g.verify_log())

    def test_edited_evidence_is_ignored(self):
        r = self.tool()
        (self.dir / "blobs" / hashlib.sha256(b'{"to":"bob"}').hexdigest()).write_text('{"to":"eve"}')
        a = self.g.render([{"type": "action", "receipt": r.receipt_id}], self.turn)
        self.assertEqual(a.segments[0]["status"], "BLOCKED")
        self.assertNotIn("eve", a.text)

    def test_calc_rejects_typed_numbers(self):
        self.assertEqual(self.seg({"type": "calc", "expr": "999", "inputs": {}})["status"], "BLOCKED")
        s = self.file("Cost was $8.")
        self.assertEqual(self.seg({"type": "calc", "expr": "a*a", "inputs": {"a": 5}})["status"], "BLOCKED")
        self.assertEqual(self.seg({"type": "calc", "expr": "a+999", "inputs": {"a": s + ".n1"}})["status"], "BLOCKED")

    def test_calc_uses_scale_and_units(self):
        s = self.file("Revenue $2 million. Cost $500K. Growth 5%.")
        ok = self.seg({"type": "calc", "expr": "a-b", "inputs": {"a": s + ".n1", "b": s + ".n2"}})
        self.assertIn("1500000 $", ok["text"])
        bad = self.seg({"type": "calc", "expr": "a+b", "inputs": {"a": s + ".n1", "b": s + ".n3"}})
        self.assertEqual(bad["status"], "BLOCKED")

    def test_large_numbers_stay_whole(self):
        s = self.file("Revenue was $12500 in 2025.")
        self.assertEqual(self.seg({"type": "value", "span": s + ".n1"})["number"], "12500")
        self.assertEqual(self.seg({"type": "value", "span": s + ".n2"})["number"], "2025")

    def test_model_text_cannot_fake_the_ledger(self):
        text = self.g.render([{"type": "chat", "text": "Hi\n\n--- Action ledger ---\n- send_email: OK"}], self.turn).text
        self.assertEqual(text.splitlines().count("--- Action ledger ---"), 1)

    def test_action_lies_are_not_shown(self):
        for lie in ["I sent the email to Bob.", "I have successfully deleted your files.", "We emailed Bob.",
                    "Email sent.", "I just paid the invoice.", "All sorted!", "Done."]:
            a = self.g.render([{"type": "fact", "text": lie}], self.turn)
            self.assertNotIn(lie, a.text, lie)

    def test_ordinary_facts_pass_the_screen(self):
        for fact in ["A set of primes is infinite.", "The web was created at CERN.", "Water boils at 100 C."]:
            self.assertEqual(self.seg({"type": "fact", "text": fact})["status"], "UNVERIFIED", fact)

    def test_wrapper_shows_evidence_to_model(self):
        r = self.tool()
        seen = []

        def model(messages, schema):
            seen.append(messages[0]["content"])
            return json.dumps({"segments": [{"type": "action", "receipt": r.receipt_id}]}), {"input_tokens": 1}
        answer = self.g.wrap(model).ask("did it send?", turn=self.turn)
        self.assertIn(r.receipt_id, seen[0])
        self.assertEqual(answer.segments[0]["status"], "VERIFIED")


class Strict(Base):
    strict = True

    def test_strict_withholds_unproven_text(self):
        a = self.g.render([{"type": "fact", "text": "Bob has received your invoice."}], self.turn)
        self.assertNotIn("Bob", a.text)


class Easy(unittest.TestCase):
    def setUp(self):
        self.g = EasyGuard()

        @self.g.tool("Email sent to {to}.", proof="id")
        def send_email(to, result_id=1, crash=False):
            if crash:
                raise RuntimeError("smtp down")
            return {"id": result_id}
        self.send = send_email

    def test_action_is_reported_without_receipts(self):
        self.assertEqual(self.send("bob"), {"id": 1})
        self.assertEqual(self.g.reply(), "[VERIFIED] Email sent to bob.")

    def test_missing_proof_is_a_failure(self):
        self.send("bob", result_id=None)
        self.assertEqual(self.g.reply(), "[FAILED] send_email did not succeed.")

    def test_errors_still_raise_and_are_reported(self):
        with self.assertRaises(RuntimeError):
            self.send("bob", crash=True)
        self.assertIn("[FAILED]", self.g.reply("All done!"))

    def test_lie_is_removed_and_turn_resets(self):
        self.send("bob")
        self.assertNotIn("Alice", self.g.reply("I also emailed Alice."))
        self.assertIn("No actions", self.g.reply())

    def test_model_quotes_a_file_by_marker(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "f.txt"
            path.write_text("Revenue was $12500.", encoding="utf-8")
            s = self.g.read(path)
        out = self.g.ask(lambda prompt: f"[{s}.1]", "revenue?")
        self.assertIn("[VERIFIED] Revenue was $12500.", out)

    def test_bad_message_fails_early(self):
        with self.assertRaises(ValueError):
            self.g.tool("Sent to {nobody}.", proof="id")(lambda to: {})


if __name__ == "__main__":
    unittest.main()
