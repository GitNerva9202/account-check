import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_account import check, load_usernames  # noqa: E402


def fake(responses):
    calls = []

    def fetch(url, accept):
        calls.append(url)
        item = responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return fetch, calls


class LoadUsernamesTest(unittest.TestCase):
    def test_reads_username_list(self):
        self.assertEqual(load_usernames(json.dumps([" a ", "b"])), ["a", "b"])

    def test_rejects_invalid_entries_so_indexes_never_shift(self):
        for raw in ('["a", ""]', '["a", 1]', '{"a": 1}'):
            with self.assertRaises(RuntimeError):
                load_usernames(raw)

    def test_rejects_empty_list(self):
        with self.assertRaises(RuntimeError):
            load_usernames("[]")


class CheckTest(unittest.TestCase):
    def test_ok(self):
        fetch, calls = fake([(200, {})])
        self.assertEqual(check("a", fetch, lambda _: None), ("ok", "API HTTP 200"))
        self.assertEqual(calls, ["https://api.github.com/users/a"])

    def test_missing_means_banned_or_flagged(self):
        fetch, _ = fake([(404, {})])
        self.assertEqual(check("a", fetch, lambda _: None)[0], "missing")

    def test_falls_back_to_profile_page_when_rate_limited(self):
        fetch, calls = fake([(403, {"X-RateLimit-Remaining": "0"}), (404, {})])
        self.assertEqual(check("a", fetch, lambda _: None), ("missing", "主页 HTTP 404"))
        self.assertEqual(calls[1], "https://github.com/a")

    def test_retries_server_errors_then_reports_unknown(self):
        fetch, _ = fake([(502, {}), OSError("x"), (500, {}), (429, {})])
        result, detail = check("a", fetch, lambda _: None)
        self.assertEqual(result, "unknown")
        self.assertIn("429", detail)

    def test_non_rate_limit_403_is_unknown_not_banned(self):
        fetch, _ = fake([(403, {})] * 3 + [(403, {})] * 3)
        self.assertEqual(check("a", fetch, lambda _: None)[0], "unknown")


if __name__ == "__main__":
    unittest.main()
