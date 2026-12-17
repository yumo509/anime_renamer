"""Bounded BOX-only conversion, provenance and collision regressions."""
import ast
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import anime_renamer as a
import quality_upgrade as q
from upgrade_review import reason_code

DATA = Path(__file__).resolve().parents[1] / 'testdata/traditional_mapping_pre_tc.txt'
OLD_NODE = ast.parse(DATA.read_text()).body[0].value
OLD_PAIRS = [(ast.literal_eval(k), ast.literal_eval(v)) for k, v in zip(OLD_NODE.keys, OLD_NODE.values)]
OLD = dict(OLD_PAIRS)
TITLE_A, TITLE_B = '恰如细语般的戀歌', '恰如细语般的恋歌'

def inventory(root):
    return {str(p.relative_to(root)): p.read_bytes() if p.is_file() else None for p in root.rglob('*')}

def renamer(root):
    r = a.AnimeRenamer(str(root), dry_run=False, data_source='bangumi')
    r.search_chinese_name = lambda name: None
    return r

def setup_collision(root):
    folders = [root / (name + ' (2026)') for name in (TITLE_A, TITLE_B)]
    for folder in folders:
        folder.mkdir()
        (folder / '作品 S01E01.mkv').write_bytes(b'SYNTHETIC')
    return folders

class TraditionalAuditTests(unittest.TestCase):
    def test_real_title_missing_character(self):
        self.assertEqual(a.traditional_to_simplified('恰如細語般的戀歌'), TITLE_B)
        self.assertEqual(a.clean_name('恰如細語般的戀歌'), TITLE_B)

    def test_literal_duplicates_removed_without_dictionary_api_loss(self):
        tree = ast.parse(Path(a.__file__).read_text())
        node = next(n.value for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'TRADITIONAL_TO_SIMPLIFIED' for t in n.targets))
        keys = [ast.literal_eval(k) for k in node.keys]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(len(keys), 999)
        self.assertEqual(list(a.TRADITIONAL_TO_SIMPLIFIED)[:-1], list(OLD))
        expected = dict(OLD, 戀='恋')
        self.assertEqual(a.TRADITIONAL_TO_SIMPLIFIED, expected)

    def test_original_evidence_counts(self):
        self.assertEqual(hashlib.sha256(DATA.read_bytes()).hexdigest(), 'af50afed00a9fddb8298da100df73c9a0db97638d37bf357504ead9720a757fc')
        from collections import Counter
        counts = Counter(k for k, v in OLD_PAIRS)
        self.assertEqual((len(OLD_PAIRS), len(OLD), sum(n > 1 for n in counts.values())), (2076, 998, 451))
        self.assertEqual(sum(k == v for k, v in OLD.items()), 611)
        for key in counts:
            self.assertEqual(len({v for k, v in OLD_PAIRS if k == key}), 1)

    def test_all_unicode_single_character_semantics_except_evidenced_addition(self):
        for point in range(0x110000):
            char = chr(point)
            expected = '恋' if char == '戀' else OLD.get(char, char)
            actual = a.TRADITIONAL_TO_SIMPLIFIED.get(char, char)
            if actual != expected:
                self.fail(f'unexpected semantic change U+{point:04X}: {actual!r} != {expected!r}')

    def test_multichar_dictionary_keys_stay_inert_not_phrase_conversion(self):
        multi = {k: v for k, v in OLD.items() if len(k) > 1}
        self.assertEqual(len(multi), 25)
        self.assertTrue(all(k == v for k, v in multi.items()))
        for key, value in multi.items():
            self.assertEqual(a.TRADITIONAL_TO_SIMPLIFIED[key], value)
            self.assertEqual(a.traditional_to_simplified(key), ''.join(OLD.get(ch, ch) for ch in key))

    def test_context_risks_are_deferred_compatibility_not_linguistic_approval(self):
        # Deliberately record current limitations; these outputs are NOT correct Chinese assertions.
        for original, known_legacy_output in [('乾杯', '干杯'), ('乾坤', '干坤'), ('著作', '着作'), ('顯著', '显着'), ('反覆', '反复'), ('覆面系NOISE', '复面系NOISE')]:
            with self.subTest(original=original):
                self.assertEqual(a.traditional_to_simplified(original), known_legacy_output)

    def test_baan_existing_compatibility_is_not_blindly_changed(self):
        self.assertEqual(a.traditional_to_simplified('Bâan -大人的彊界-'), 'Bâan -大人的疆界-')
        target = 'Bâan 大人的疆界 (2025)'
        self.assertEqual(q.match_series('Bâan -大人的彊界-', [target])[0], target)

    def test_unknown_unicode_unchanged_and_single_pass(self):
        text = '😀龘𠮷XYZ-2026 戀戀'
        self.assertEqual(a.traditional_to_simplified(text), '😀龘𠮷XYZ-2026 恋恋')
        self.assertEqual(a.traditional_to_simplified(''), '')

    def test_comparison_keys_improve_but_display_paths_not_implicitly_converted(self):
        self.assertEqual(a.normalize_title_for_compare(TITLE_A), a.normalize_title_for_compare(TITLE_B))
        self.assertEqual(q.compare_core_title(TITLE_A), q.compare_core_title(TITLE_B))
        with tempfile.TemporaryDirectory() as t:
            root = Path(t); src = root / 'src'; folder = src / TITLE_A; folder.mkdir(parents=True); dst = root / 'dst'; dst.mkdir()
            video = folder / (TITLE_A + ' S01E01.mkv'); video.write_bytes(b'V')
            before = inventory(root)
            items = q.plan_upgrade(src, dst, compute_hashes=False)
            auto = [i for i in items if i.auto_ok]
            self.assertTrue(auto)
            self.assertTrue(all(i.dst_series.name == TITLE_A and i.src_video == video for i in auto))
            self.assertEqual(inventory(root), before)

    def test_single_existing_conversion_alias_still_matchable(self):
        target = TITLE_B + ' (2026)'
        self.assertEqual(q.match_series(TITLE_A, [target])[0], target)
        with tempfile.TemporaryDirectory() as t:
            root = Path(t); folder = root / target; folder.mkdir()
            self.assertEqual(renamer(root).find_existing_same_work_folder(root, TITLE_A, year=2026), folder)

    def test_legacy_finder_never_picks_first_of_folded_physical_targets(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t); folders = setup_collision(root); before = inventory(root)
            with self.assertRaisesRegex(ValueError, 'conversion_identity_collision'):
                renamer(root).find_existing_same_work_folder(root, TITLE_B, year=2026)
            self.assertEqual(inventory(root), before)

    def test_upgrade_two_folded_targets_review_even_when_one_is_raw_exact(self):
        names = [title + ' (2026)' for title in (TITLE_A, TITLE_B)]
        selected, confidence, reason = q.match_series(TITLE_B, names)
        self.assertIsNone(selected)
        self.assertEqual(confidence, 'ambiguous')
        self.assertIn('conversion_identity_collision', reason)
        self.assertEqual(reason_code('needs_review', reason), 'conversion_identity_collision')
        for name in names:
            self.assertIn(name, reason)

    def test_legacy_process_refusal_cannot_fall_back_to_parent_merge(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t); folders = setup_collision(root); source = root / '[Group] New'; source.mkdir(); (source / '作品 S01E02.mkv').write_bytes(b'V')
            r = renamer(root); r.search_chinese_name = lambda name: dict(name=TITLE_B, year=2026)
            before = inventory(root); r.process_anime_folder(source)
            self.assertEqual(inventory(root), before)
            self.assertIn('conversion_identity_collision', ' '.join(r.changes))
            for folder in folders:
                self.assertIn(str(folder), ' '.join(r.changes))

    def test_root_video_refusal_before_mkdir_or_bundle_move(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t); setup_collision(root); (root / 'Show S01E02.mkv').write_bytes(b'V')
            r = renamer(root); r.search_chinese_name = lambda name: dict(name=TITLE_B, year=2026)
            before = inventory(root); r.process_root_video_files()
            self.assertEqual(inventory(root), before)
            self.assertIn('conversion_identity_collision', ' '.join(r.changes))

    def test_episode_folder_conversion_collision_is_not_merge_permission(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            for n, title in enumerate((TITLE_A, TITLE_B), 1):
                folder = root / f'{title} - {n:02d}'; folder.mkdir(); (folder / f'作品 - {n:02d}.mkv').write_bytes(b'V')
            before = inventory(root); r = renamer(root); r.merge_single_episode_folders()
            self.assertEqual(inventory(root), before)
            self.assertIn('conversion_identity_collision', ' '.join(r.changes))

    def test_upgrade_collision_plan_keeps_source_identity_and_no_mutation(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t); src = root / 'src'; series = src / TITLE_B; series.mkdir(parents=True); (series / (TITLE_B + ' S01E02.mkv')).write_bytes(b'V'); dst = root / 'dst'; dst.mkdir(); setup_collision(dst)
            before = inventory(root); items = q.plan_upgrade(src, dst, compute_hashes=False)
            self.assertTrue(items); self.assertTrue(all(i.action == 'needs_review' for i in items))
            self.assertTrue(any('conversion_identity_collision' in i.reason for i in items))
            self.assertTrue(all(i.src_series == series for i in items))
            self.assertEqual(inventory(root), before)

    def test_upgrade_new_folded_source_variants_keep_existing_identity_reviews(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t); src = root / 'src'; src.mkdir(); dst = root / 'dst'; dst.mkdir()
            for title in (TITLE_A, TITLE_B):
                folder = src / title; folder.mkdir(); (folder / (title + ' S01E01.mkv')).write_bytes(b'V')
            before = inventory(root); items = q.plan_upgrade(src, dst, compute_hashes=False)
            self.assertTrue(items); self.assertTrue(all(i.action == 'needs_review' for i in items))
            self.assertEqual({i.src_series for i in items}, {src / TITLE_A, src / TITLE_B})
            self.assertEqual(inventory(root), before)

    def test_unrelated_folded_target_group_does_not_poison_other_series(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t); setup_collision(root); unrelated = root / '孤独摇滚 (2026)'; unrelated.mkdir()
            self.assertEqual(renamer(root).find_existing_same_work_folder(root, '孤独摇滚', year=2026), unrelated)
            self.assertEqual(q.match_series('孤独摇滚', [p.name for p in root.iterdir()])[0], unrelated.name)

    def test_legacy_fallback_display_write_and_rollback_keep_original_path(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            original = root / '[ANi] 恰如細語般的戀歌 [1080p]'
            original.mkdir()
            video = original / '作品 - 01.mkv'
            video.write_bytes(b'SYNTHETIC')
            r = renamer(root)
            r.process_anime_folder(original)
            target = root / TITLE_B
            self.assertTrue((target / video.name).is_file())
            self.assertEqual((target / video.name).read_bytes(), b'SYNTHETIC')
            self.assertTrue(any(op.get('src') == str(original) and op.get('dst') == str(target) for op in r.recorder.ops))
            result = a.rollback_from_ops(a.load_ops_file(r.recorder.journal_path), False)
            self.assertTrue(result and all(status == 'ok' for _, status, _ in result), result)
            self.assertEqual(video.read_bytes(), b'SYNTHETIC')
            self.assertFalse(target.exists())
            repeat = a.rollback_from_ops(a.load_ops_file(r.recorder.journal_path), False)
            self.assertTrue(all(status == 'skip' for _, status, _ in repeat), repeat)

    def test_context_risk_folded_physical_targets_are_not_identity_authority(self):
        for left, right in [('乾坤', '干坤'), ('著作', '着作'), ('覆面系NOISE', '复面系NOISE')]:
            with self.subTest(left=left):
                target_names = [left + ' (2026)', right + ' (2026)']
                selected, confidence, reason = q.match_series(left, target_names)
                self.assertIsNone(selected)
                self.assertEqual(confidence, 'ambiguous')
                self.assertIn('conversion_identity_collision', reason)
                for name in target_names:
                    self.assertIn(name, reason)

    def test_root_conversion_guard_scan_failure_refuses_not_empty(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            (root / 'Show S01E01.mkv').write_bytes(b'V')
            r = renamer(root)
            r.search_chinese_name = lambda name: dict(name=TITLE_B, year=2026)
            before = inventory(root)
            native = Path.iterdir
            calls = 0
            def fail_second(path):
                nonlocal calls
                if path == root:
                    calls += 1
                    if calls >= 2:
                        raise PermissionError('synthetic preflight denied')
                return native(path)
            with patch.object(Path, 'iterdir', fail_second):
                r.process_root_video_files()
            self.assertEqual(inventory(root), before)
            self.assertIn('conversion_identity_scan_failed', ' '.join(r.changes))

    def test_root_proposed_target_does_not_create_parallel_folded_alias(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            existing = root / (TITLE_A + ' (2026)')
            existing.mkdir()
            (root / 'Show S01E01.mkv').write_bytes(b'V')
            r = renamer(root)
            r.search_chinese_name = lambda name: dict(name=TITLE_B, year=2026)
            before = inventory(root)
            r.process_root_video_files()
            self.assertEqual(inventory(root), before)
            self.assertIn('conversion_identity_collision', ' '.join(r.changes))

    def test_premerge_proposed_target_does_not_create_parallel_folded_alias(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            existing = root / TITLE_A
            existing.mkdir()
            (existing / 'Season 01').mkdir()
            for n in (1, 2):
                folder = root / f'{TITLE_B} - {n:02d}'
                folder.mkdir()
                (folder / f'作品 - {n:02d}.mkv').write_bytes(b'V')
            before = inventory(root)
            r = renamer(root)
            r.merge_single_episode_folders()
            self.assertEqual(inventory(root), before)
            self.assertIn('conversion_identity_collision', ' '.join(r.changes))

    def test_year_distinctions_not_erased_by_conversion_collision_guard(self):
        names = [TITLE_A + ' (2025)', TITLE_B + ' (2026)']
        self.assertEqual(q.match_series(TITLE_B + ' (2026)', names)[0], names[1])
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            for name in names:
                (root / name).mkdir()
            self.assertEqual(renamer(root).find_existing_same_work_folder(root, TITLE_B, year=2026), root / names[1])

if __name__ == '__main__':
    unittest.main()
