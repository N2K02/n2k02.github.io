import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sync_legacy_updates import (
    VREC_MARKER, manifest, select, sync, sync_download_catalog, update, vrec_unified_manifest,
)

class LegacyBridgeTest(unittest.TestCase):
    def release(self, tag, code=None, pre=False):
        return {'draft':False,'prerelease':pre,'tag_name':tag,
                'body':f'Version code: {code}' if code else '',
                'assets':[{'name':'a.apk','browser_download_url':f'https://github.com/N2K02/BCam/releases/download/{tag}/a.apk',
                           'digest':'sha256:'+'a'*64,'size':12}]}
    def test_stable_requires_actual_code_and_signed_asset(self):
        self.assertIsNone(manifest('BCam', self.release('v1.0'), 'stable'))
        r = self.release('v1.0', 100123)
        self.assertEqual(100123, manifest('BCam', r, 'stable')['versionCode'])
        r['assets'][0]['digest'] = None
        self.assertIsNone(manifest('BCam', r, 'stable'))
    def test_experimental_fallback_and_latest(self):
        old = self.release('experimental-pr-2-run-3', pre=True)
        new = self.release('experimental-pr-2-run-5', pre=True)
        self.assertEqual(100005, select('BCam', [old,new], 'experimental')['versionCode'])
        self.assertIsNone(manifest('BCam', new, 'stable'))
    def test_reject_wrong_repo_and_regression(self):
        r = self.release('v1.0', 100123)
        self.assertIsNone(manifest('Other', r, 'stable'))
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'stable.json'; p.write_text(json.dumps({'versionCode':100124}))
            self.assertFalse(update(p, manifest('BCam', r, 'stable')))
            self.assertEqual(100124, json.loads(p.read_text())['versionCode'])
    def test_safe_write_and_equal_code(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'updates'/'stable.json'; value = manifest('BCam', self.release('v1.0', 100123), 'stable')
            self.assertTrue(update(p, value)); self.assertFalse(update(p, value))
            self.assertEqual('a'*64, json.loads(p.read_text())['sha256'])

    def test_legacy_adb_endpoints_ignore_other_architectures_and_bad_name(self):
        def variant(track, code, experimental=False):
            tag = f'experimental-{track}-pr-4-run-12' if experimental else f'{track}-v1.0'
            release = self.release(tag, code, experimental)
            suffix = '-experimental.1' if experimental else ''
            name = f'VREC-{track.upper()}-1.0{suffix}.apk'
            release['assets'][0].update(
                name=name,
                browser_download_url=f'https://github.com/N2K02/VREC/releases/download/{tag}/{name}',
            )
            return release

        for channel in ('stable', 'experimental'):
            experimental = channel == 'experimental'
            adb = variant('adb', 100122, experimental)
            shizuku = variant('shizuku', 100123, experimental)
            self.assertEqual(100122, select('VREC', [shizuku, adb], channel)['versionCode'])
            self.assertIsNone(select('VREC', [shizuku], channel))
            adb['assets'][0]['name'] += '.apk'
            self.assertIsNone(select('VREC', [adb], channel))

    def test_fix_wrong_track_even_when_adb_download_has_lower_code(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'experimental.json'
            p.write_text(json.dumps({'tag': 'experimental-shizuku-pr-4-run-12', 'versionCode': 100124}))
            adb = {'tag': 'experimental-adb-pr-5-run-11', 'versionCode': 100123}
            self.assertTrue(update(p, adb, adb_bridge=True))
            self.assertEqual(adb, json.loads(p.read_text()))
            self.assertFalse(update(p, dict(adb, versionCode=100122), adb_bridge=True))

    def test_download_catalog_clears_removed_assets_without_changing_legacy_selection(self):
        stable_adb = self.release('adb-v0.9', 100307)
        stable_shizuku = self.release('shizuku-v1.0', 100315)
        experimental_adb = self.release('experimental-adb-pr-7-run-327', 200000327, True)
        for release, name in (
            (stable_adb, 'SEQ-ADB-0.9.apk'),
            (stable_shizuku, 'SEQ-SHIZUKU-1.0.apk'),
            (experimental_adb, 'SEQ-ADB-0.8-experimental.10.apk'),
        ):
            release['assets'][0].update(
                name=name,
                browser_download_url=f"https://github.com/N2K02/SEQ/releases/download/{release['tag_name']}/{name}",
            )

        with tempfile.TemporaryDirectory() as d, patch('sync_legacy_updates.ROOT', Path(d)):
            path = Path(d) / 'seq' / 'download' / 'apks.json'
            path.parent.mkdir(parents=True)
            self.assertTrue(sync_download_catalog('SEQ', [stable_adb, stable_shizuku, experimental_adb]))
            catalog = json.loads(path.read_text())
            self.assertEqual('SEQ-ADB-0.9.apk', catalog['stable']['adb']['apkName'])
            self.assertEqual('SEQ-SHIZUKU-1.0.apk', catalog['stable']['shizuku']['apkName'])
            self.assertEqual('SEQ-ADB-0.8-experimental.10.apk', catalog['experimental']['adb']['apkName'])
            self.assertIsNone(catalog['experimental']['shizuku'])
            self.assertTrue(sync_download_catalog('SEQ', [stable_shizuku]))
            self.assertIsNone(json.loads(path.read_text())['stable']['adb'])
            self.assertFalse(sync_download_catalog('SEQ', [stable_shizuku]))
        self.assertEqual('adb-v0.9', select('SEQ', [stable_shizuku, stable_adb], 'stable')['tag'])


class VrecCutoverTest(unittest.TestCase):
    def release(self, tag, name, code, experimental=False, marked=False):
        return {
            'draft': False,
            'prerelease': experimental,
            'tag_name': tag,
            'body': f'Version code: {code}\n' + (f'{VREC_MARKER}\n' if marked else ''),
            'assets': [{
                'name': name, 'state': 'uploaded',
                'browser_download_url': f'https://github.com/N2K02/VREC/releases/download/{tag}/{name}',
                'digest': 'sha256:' + 'a' * 64, 'size': 12,
            }],
        }

    def test_unified_selector_requires_unique_code_marker_and_exact_uploaded_asset(self):
        def stable():
            return self.release('v8.9', 'VREC-8.9.apk', 101456, marked=True)
        self.assertEqual('VREC-8.9.apk', vrec_unified_manifest(stable(), 'stable')['apkName'])
        for mutate in (
            lambda r: r.update(body='Version code: 101456'),
            lambda r: r.update(body=r['body'] + 'Version code: 101457\n'),
            lambda r: r.update(body=r['body'] + VREC_MARKER + '\n'),
            lambda r: r.update(draft=True),
            lambda r: r.update(prerelease=True),
            lambda r: r.update(tag_name='adb-v8.9'),
            lambda r: r['assets'][0].update(state='new'),
            lambda r: r['assets'][0].update(name='VREC-ADB-8.9.apk'),
            lambda r: r['assets'][0].update(digest=None),
            lambda r: r['assets'][0].update(browser_download_url='https://other.example/VREC-8.9.apk'),
            lambda r: r['assets'].append(dict(r['assets'][0])),
        ):
            release = stable()
            mutate(release)
            self.assertIsNone(vrec_unified_manifest(release, 'stable'))
        self.assertIsNone(vrec_unified_manifest(stable(), 'experimental'))

    def test_cutover_preserves_legacy_until_marked_stable_latest_clears_both_variant_codes(self):
        adb = self.release('adb-v8.7', 'VREC-ADB-8.7.apk', 101432)
        shizuku = self.release('shizuku-v8.8', 'VREC-SHIZUKU-8.8.apk', 101434)
        legacy_exp = self.release('experimental-adb-pr-1-run-430', 'VREC-ADB-8.3-experimental.1.apk', 101430, True)
        stable_old = self.release('v8.3', 'VREC-8.3.apk', 101449)
        canonical_exp = self.release('experimental-pr-107-run-1455', 'VREC-8.4-experimental.3.apk', 101455, True, True)
        insufficient = self.release('v8.4', 'VREC-8.4.apk', 101434, marked=True)
        stable = self.release('v8.9', 'VREC-8.9.apk', 101456, marked=True)
        with tempfile.TemporaryDirectory() as d, patch('sync_legacy_updates.ROOT', Path(d)):
            root = Path(d) / 'vrec'
            catalog = root / 'download' / 'apks.json'
            catalog.parent.mkdir(parents=True)
            updates = root / 'updates'
            def content_for(channel):
                return json.loads((updates / (channel + '.json')).read_text())
            def run(latest, *additional):
                releases = [canonical_exp, legacy_exp, shizuku, adb, *additional]
                with patch('sync_legacy_updates.api', side_effect=[latest, releases]):
                    return sync('VREC', '')
            run(stable_old, stable)  # A marked stable that is not Latest cannot cut over.
            self.assertEqual('v8.3', content_for('main')['tag'])
            self.assertNotIn('backends', content_for('main'))
            self.assertEqual('adb-v8.7', content_for('stable')['tag'])
            self.assertEqual(101430, content_for('experimental')['versionCode'])
            saved_catalog = catalog.read_bytes()
            self.assertEqual([], run(insufficient))
            self.assertEqual(['main-download', 'stable', 'experimental'], run(stable))
            self.assertEqual('v8.9', content_for('main')['tag'])
            self.assertEqual(['adb', 'shizuku'], content_for('stable')['backends'])
            self.assertEqual('8.9', content_for('stable')['versionName'])
            self.assertEqual('experimental-pr-107-run-1455', content_for('experimental')['tag'])
            self.assertEqual(saved_catalog, catalog.read_bytes())
            # Reverting Latest or losing its API response must not restore legacy feeds.
            self.assertEqual([], run(stable_old))
            self.assertEqual([], run(None))
            self.assertEqual([], run(shizuku))
            self.assertEqual('v8.9', content_for('main')['tag'])
            self.assertEqual('v8.9', content_for('stable')['tag'])

if __name__ == '__main__': unittest.main()
