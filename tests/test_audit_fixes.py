# -*- coding: utf-8 -*-
"""全量审计修复回归测试（引擎 / 宿主 / 整理 / 章节解析）。"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE_DIR = ROOT / 'engine'
for _p in (str(ROOT), str(ENGINE_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import ad_word_db as awdb  # noqa: E402
import app as studio_app  # noqa: E402
import chapter_parser as cp  # noqa: E402
import cleaner_v4 as cv  # noqa: E402
import common_words as cw  # noqa: E402


class TestEngineAuditFixes(unittest.TestCase):
    def test_strip_edge_ad_symbols_whitespace_no_crash(self):
        self.assertEqual(cv._strip_edge_ad_symbols('   '), '   ')
        self.assertEqual(cv._strip_edge_ad_symbols('\u3000\u3000'), '\u3000\u3000')

    def test_sweep_junk_insert_no_x01_leak_or_prose_corruption(self):
        # 构造带夹在非汉字间括号的句子，确保回填不会写入 \x01 或覆盖下游标点
        s1 = '青云&a（&捌&玖&）&长老，今天天气真好。'
        out1 = cv.sweep_junk_insert(s1)
        self.assertNotIn('\x01', out1)
        self.assertIn('今天天气真好。', out1)

        s2 = '青云&a&捌&玖&长老，今天天气&（&真好。'
        out2 = cv.sweep_junk_insert(s2)
        self.assertNotIn('\x01', out2)
        self.assertTrue(out2.endswith('真好。'))

    def test_narrow_to_out_mid_span_keeps_prose_not_ad(self):
        # 中间剥离：AAA广告BBB -> AAABBB，必须返回两侧正文，绝不能返回广告区间
        res = cv._narrow_to_out('AAA广告BBB', 'AAABBB')
        self.assertEqual(res, [(0, 3), (5, 8)])
        # 中间替换无法对齐时返回 None，绝不返回被删广告
        self.assertIsNone(cv._narrow_to_out('AAA广告XBBB', 'AAAYBBB'))

    def test_remove_char_ranges_linear(self):
        text = '0123456789'
        self.assertEqual(cv._remove_char_ranges(text, [(1, 3), (5, 8)]), '03489')

    def test_find_all_ad_ranges_empty_active_no_crash(self):
        db = awdb.AdWordDB()
        db._chars = {'是': 'custom'}  # 全在 SAFE 中，_ad_pos_re 将为 None
        db._touch()
        self.assertEqual(db.find_all_ad_ranges('这是一段测试文本'), [])

    def test_absorb_orphan_brackets_does_not_eat_adjacent_pair(self):
        db = awdb.AdWordDB()
        # '(甲)(广告)乙' 中 (4, 6) 为 '广告'，左侧 '(' 不应与 '(甲)' 的 ')' 误配为空括号
        res = db._absorb_orphan_brackets('(甲)(广告)乙', [(4, 6)])
        self.assertEqual(res, [(4, 6)])

    def test_adj_word_at_index_zero(self):
        db = awdb.AdWordDB()
        self.assertTrue(db._should_protect_prose_span('Kris Wu ! 哈哈', 5, 7))
        self.assertFalse(db._should_protect_prose_span('中文！ ba yi !', 7, 9))

    def test_atomic_save_and_disable_disk_save(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'db.json'
            db = awdb.AdWordDB()
            db.add_chars(['岜'], 'custom')
            db.save_to_file(str(p))
            self.assertTrue(p.is_file())
            # 禁用写盘后不应覆盖文件
            old_mtime = p.stat().st_mtime_ns
            db._disable_disk_save = True
            db.add_chars(['魃'], 'custom')
            db.save_to_file(str(p))
            self.assertEqual(p.stat().st_mtime_ns, old_mtime)

    def test_common_words_kaomoji_comma_fixed(self):
        self.assertIn('(°□°)', cw.COMMON_WORDS)
        self.assertIn('(°△°〃)', cw.COMMON_WORDS)
        self.assertNotIn('(°□°)(°△°〃)', cw.COMMON_WORDS)

    def test_chapter_parser_fixes(self):
        parser = cp.ChapterParser([])
        self.assertEqual(parser._parse_cn_number('二十万'), 200000)
        self.assertEqual(parser._parse_cn_number('十万'), 100000)
        self.assertEqual(parser._parse_cn_number('两百'), 200)
        ok, _ = parser._match_chapter_title('第一章\n')
        self.assertTrue(ok)
        ok2, _ = parser._match_chapter_title('第一卷：01：开端\n')
        self.assertTrue(ok2)
        cleaned = cp.ChapterParser._clean_title('第一卷：082：测试一下非常长的章节标题 2025')
        self.assertIn('2025', cleaned)


class TestAppAuditFixes(unittest.TestCase):
    def test_app_review_cache_reanalysis_no_leak(self):
        api = studio_app.Api()
        for i in range(1, 20):
            api._cache_review(f'rev-{i}', {'path': 'C:/book.txt', 'deletions': []})
        self.assertEqual(len(api._review_cache), 1)
        self.assertIn('rev-19', api._review_cache)

    def test_app_aux_progress_ignored_after_finish(self):
        aux = studio_app.AuxTasks()
        tid = aux.reserve('review')['task_id']
        aux.finish(tid, result={'x': 1})
        aux.progress(tid, 'analyze', 50, 'late tick')
        st = aux.state(tid)
        self.assertFalse(st['running'])
        self.assertEqual(st['percent'], 100)
        self.assertEqual(st['stage'], 'done')

    def test_app_open_output_rejects_unc(self):
        api = studio_app.Api()
        res = api.open_output(r'\\evil-host\share')
        self.assertFalse(res['ok'])

    def test_ui_dom_ids_and_api_bindings_valid(self):
        import re as _re
        html = (ROOT / 'ui' / 'index.html').read_text(encoding='utf-8')
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        html_ids = set(_re.findall(r'id="([^"]+)"', html))
        m = _re.search(r'var ids = \[(.*?)\];', js, _re.S)
        self.assertIsNotNone(m, 'ui/app.js cacheDom ids list missing')
        js_ids = _re.findall(r"'([^']+)'", m.group(1))
        missing_ids = [i for i in js_ids if i not in html_ids]
        self.assertEqual(missing_ids, [], f'Missing HTML IDs: {missing_ids}')
        api_methods = set(dir(studio_app.Api))
        called = set(_re.findall(r"invoke\('([^']+)'", js))
        missing_api = sorted(called - api_methods)
        self.assertEqual(missing_api, [], f'Missing Api methods: {missing_api}')

    def test_review_add_whitelist_untruncated(self):
        api = studio_app.Api()
        long_seg = '测试未截断白名单词组' + '甲' * 260
        api._cache_review('rev-long', {
            'path': 'C:/fake.txt',
            'deletions': [{'deleted_text': long_seg, 'type': 'two_pass'}],
        })
        # 使用临时隔离的 DB_PATH，避免污染仓库种子词库
        orig_db_path = studio_app.DB_PATH
        try:
            with tempfile.TemporaryDirectory() as td:
                studio_app.DB_PATH = Path(td) / 'ad_word_db.json'
                api._db = None
                res = api.review_add_whitelist('rev-long', 0)
                self.assertTrue(res.get('ok'), res)
                self.assertIn(long_seg, api._ensure_db().get_phrase_whitelist())
        finally:
            studio_app.DB_PATH = orig_db_path
            api._db = None


if __name__ == '__main__':
    unittest.main()
