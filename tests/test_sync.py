import copy
import datetime as dt
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import sync


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.app = {"id": "sample", "name": "Sample", "coverage": "ad only",
                    "sources": ["sample.sgmodule"], "select": {"Map Local": ["get_adv"]},
                    "replace": {"accounts|": ""}, "mitm": ["api.example.com"]}
        self.module = ('#!date=2026-12-01\n[General]\ndns-server = 1.1.1.1\n'
                       '[Script]\nlegacy = script-path=https://dead.example.com/a.js\n'
                       '[Map Local]\n^https://api.example.com/(accounts|get_adv) data-type=text data="{}"\n'
                       '^https://api.example.com/getclientconfig data-type=text data="{}"\n')

    def test_preserves_account_and_configuration_endpoints(self):
        chosen = sync.select_app(self.app, [self.module])
        self.assertEqual(chosen['Map Local'], ['^https://api.example.com/(get_adv) data-type=text data="{}"'])
        self.assertNotIn('Script', chosen)
        self.assertNotIn('General', chosen)

    def test_changed_upstream_requires_review(self):
        with self.assertRaisesRegex(ValueError, 'selector no longer matches'):
            sync.select_app(self.app, [self.module.replace('get_adv', 'another_endpoint')])

    def test_unexpected_remote_data_is_rejected(self):
        module = self.module.replace('data-type=text data="{}"', 'data="https://dead.example.com/data"')
        with self.assertRaisesRegex(ValueError, 'remote resource'):
            sync.select_app(self.app, [module])

    def test_stale_and_html_sources_are_rejected(self):
        with self.assertRaisesRegex(ValueError, 'outside'):
            sync.source_date('#!date=2024-01-01', 180, dt.date(2026, 12, 5))
        with self.assertRaises(ValueError):
            sync.parse_module('<html>upstream error</html>')

    def test_validated_profile_has_final_rule_and_concrete_mitm(self):
        selected = sync.select_app(self.app, [self.module])
        rendered = sync.render_module('Test', 'Test', selected, self.app['mitm'], 'owner/repo')
        profile = sync.parse_module(sync.validation_profile(rendered))
        self.assertEqual(profile['Rule'], ['FINAL,DIRECT'])
        self.assertEqual(profile['MITM'], ['hostname = api.example.com'])

    def test_failed_validation_leaves_previous_release_untouched(self):
        config = {'repository': 'owner/repo', 'upstream': 'fmz200/wool_scripts',
                  'branch': 'main', 'max_source_age_days': 180, 'apps': [self.app]}
        commit = {'sha': 'a' * 40, 'commit': {'committer': {'date': '2026-12-01T00:00:00Z'}}}
        def download(url):
            return json.dumps(commit) if '/commits/' in url else self.module
        def reject(module):
            raise ValueError('native parser rejected')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            old = root / 'Personal-Ads.sgmodule'
            old.write_text('previous good version')
            with self.assertRaisesRegex(ValueError, 'native parser rejected'):
                output = sync.build(config, downloader=download, validator=reject, today=dt.date(2026, 12, 5))
                sync.publish(output, root)
            self.assertEqual(old.read_text(), 'previous good version')
            self.assertEqual(list(root.iterdir()), [old])

    def test_failed_download_does_not_reach_validation(self):
        config = {'repository': 'owner/repo', 'upstream': 'fmz200/wool_scripts',
                  'branch': 'main', 'max_source_age_days': 180, 'apps': [self.app]}
        def download(url):
            if '/commits/' in url:
                return json.dumps({'sha': 'a' * 40})
            raise OSError('upstream unavailable')
        with self.assertRaisesRegex(OSError, 'upstream unavailable'):
            sync.build(config, downloader=download,
                       validator=lambda _: self.fail('must not validate incomplete download'),
                       today=dt.date(2026, 12, 5))


if __name__ == '__main__':
    unittest.main()
