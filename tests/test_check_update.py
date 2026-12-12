"""Exercise release checks with a fake clock and no network access."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    from check_update import check
finally:
    sys.path.pop(0)


DAY = 24 * 60 * 60


def release(tag="v1.2.0", *, prerelease=False, draft=False):
    return dict(tag_name=tag, prerelease=prerelease, draft=draft, body="Release notes")


class CheckUpdateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cache = Path(temp.name) / "update.json"
        self.fetch = Mock(return_value=release())

    def _check(self, offset=0, *, current="1.1.0", force=False):
        return check(current, self.cache, now=1_750_000_000.0 + offset,
                     fetch=self.fetch, force=force)

    def test_numeric_versions(self):
        self.fetch.return_value = release("v1.10.0")
        result = self._check(current="1.9.0")
        self.assertIs(result["notify"], True)
        self.assertEqual(result["latest"], "1.10.0")

    def test_equal_release_is_silent(self):
        self.assertIs(self._check(current="1.2.0")["notify"], False)

    def test_older_release_is_silent(self):
        self.fetch.return_value = release("v1.9.0")
        self.assertIs(self._check(current="1.10.0")["notify"], False)

    def test_ignores_invalid_and_unpublished_releases(self):
        for i, data in enumerate([release("oops"), release("v2.0.0-rc.1"),
                                  release(prerelease=True), release(draft=True)]):
            with self.subTest(data=data):
                self.cache = self.cache.with_name(f"invalid-{i}.json")
                self.fetch.return_value = data
                result = self._check()
                self.assertIs(result["notify"], False)
                self.assertIsNone(result["latest"])

    def test_offline_backoff_and_recovery(self):
        self.fetch.side_effect = [OSError("offline"), release()]
        result = self._check()
        self.assertIs(result["notify"], False)
        self.assertIsNone(result["latest"])
        self.assertIs(self._check(DAY - 1)["notify"], False)
        self.fetch.assert_called_once_with()
        self.assertIs(self._check(DAY + 1)["notify"], True)

    def test_one_notification_per_version_across_refreshes(self):
        self.assertIs(self._check()["notify"], True)
        self.assertIs(self._check(DAY - 1)["notify"], False)
        self.fetch.assert_called_once_with()
        self.assertIs(self._check(DAY + 1)["notify"], False)
        self.assertEqual(self.fetch.call_count, 2)
        self.fetch.return_value = release("v1.3.0")
        result = self._check(2 * DAY + 2)
        self.assertIs(result["notify"], True)
        self.assertEqual(result["latest"], "1.3.0")

    def test_force_refreshes_before_expiry(self):
        self.assertIs(self._check()["notify"], True)
        self.fetch.return_value = release("v1.3.0")
        result = self._check(1, force=True)
        self.assertEqual(self.fetch.call_count, 2)
        self.assertEqual(result["latest"], "1.3.0")
        self.assertIs(result["notify"], True)

    def test_corrupt_cache_recovers(self):
        self.cache.write_text('{"broken":', encoding="utf-8")
        self.assertIs(self._check()["notify"], True)
        self.assertIs(self._check(1)["notify"], False)
        self.fetch.assert_called_once_with()

    def test_upgrade_confirmation_once(self):
        self.assertTrue(self._check()["notify"])
        self.assertEqual(self._check(1, current="1.2.0")["status"], "upgraded")
        self.assertFalse(self._check(2, current="1.2.0")["notify"])
        self.fetch.assert_called_once_with()

    def test_release_summary_and_canonical_link(self):
        self.fetch.return_value.update(
            html_url="https://example.org",
            body="### 简体中文\n- 试听整段音乐。\n### English\n- Hear the full phrase.\n"
                 "- <a href='javascript:'>test</a>\n### Install\n- ignore this",
        )
        result = self._check()
        self.assertEqual(result["url"], "https://github.com/zyp5511/vlogcut/releases/tag/v1.2.0")
        self.assertEqual(result["highlights"], {"zh": ["试听整段音乐。"], "en": ["Hear the full phrase."]})

    def test_busy_agent_and_opt_out_do_not_fetch(self):
        from contextlib import redirect_stdout
        from io import StringIO
        import json
        import os
        from unittest.mock import patch
        import check_update

        def run(*argv):
            with patch.object(sys, "argv", ["check_update", *argv]), redirect_stdout(StringIO()) as out:
                check_update.main()
                return json.loads(out.getvalue())

        with patch.object(check_update, "latest_release", self.fetch), patch.dict(
            os.environ, XDG_CACHE_HOME=str(self.cache.parent), VLOGCUT_NO_UPDATE_CHECK="1"
        ):
            self.assertEqual(run("--force")["status"], "disabled")
            os.environ.pop("VLOGCUT_NO_UPDATE_CHECK")
            self.assertEqual(run("--offline")["status"], "disabled")
            with check_update.claim(self.cache.parent / "vlogcut" / "updates.json"):
                self.assertFalse(run()["notify"])
            self.fetch.assert_not_called()
            run()
            self.fetch.assert_called_once_with()
