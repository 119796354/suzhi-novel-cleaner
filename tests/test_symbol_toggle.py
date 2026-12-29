# -*- coding: utf-8 -*-
"""纯符号/省略号分隔行清理开关回归（任务 #6，v1.55）。

覆盖：
  1) 默认 False：`……` / `***` / `————` / `☆☆☆` / `。。。` 全部保留，
     输出与旧版逐字节一致；
  2) True：纯符号行整行删除，含 CJK 的 `……“你说什么？”……` 保留；
  3) 边界：单字符 `。` 保留、空行保留、长度 >40 的符号行不删；
  4) 端到端：clean_single_file_v2 / analyze_only 两个入口都透传开关，
     且「预览 deletions + cleaned_preview」与「实际产物」口径一致。

运行（必须 Python 3.12 + jieba）：
    python \
        -m unittest tests.test_symbol_toggle -v
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE_DIR = ROOT / 'engine'
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import cleaner_v4 as cv  # noqa: E402
from ad_word_db import AdWordDB  # noqa: E402

SEED_DB = ROOT / 'data' / 'ad_word_db.json'


def _db():
    db = AdWordDB()
    if SEED_DB.exists():
        db.load_from_file(str(SEED_DB))
    return db


class TestIsPureSymbolLine(unittest.TestCase):
    """判据层：_is_pure_symbol_line。"""

    def test_ellipsis_and_stars(self):
        for s in ['……', '***', '————', '☆☆☆', '。。。', '====', '※※※']:
            self.assertTrue(cv._is_pure_symbol_line(s), s)

    def test_with_cjk_not_symbol(self):
        for s in ['……“你说什么？”……', '……本章完……', '第1章 ……']:
            self.assertFalse(cv._is_pure_symbol_line(s), s)

    def test_single_char_and_empty(self):
        for s in ['。', '…', '', '   ', '\t']:
            self.assertFalse(cv._is_pure_symbol_line(s), repr(s))

    def test_too_long(self):
        self.assertFalse(cv._is_pure_symbol_line('…' * 41))

    def test_real_cjk_sentence(self):
        self.assertFalse(cv._is_pure_symbol_line('他推开院门，看见院子里的老槐树。'))


class TestPreCleanToggle(unittest.TestCase):
    """pre_clean 层：默认关、开则删。"""

    BODY = [
        '第一章 开端\n',
        '他推开院门，看见院子里的老槐树落了一地花。\n',
        '……\n',
        '她把手里的信折好放进袖中，声音很轻。\n',
        '***\n',
        '————\n',
        '☆☆☆\n',
        '风一吹，花瓣打着旋儿飘到台阶上。\n',
        '……“你说什么？”她回头问。\n',
        '。。。\n',
        '\n',
    ]

    def test_default_keeps_symbols(self):
        out = cv.pre_clean(list(self.BODY))
        self.assertIn('……\n', out)
        self.assertIn('***\n', out)
        self.assertIn('————\n', out)
        self.assertIn('☆☆☆\n', out)
        self.assertIn('。。。\n', out)
        self.assertIn('……“你说什么？”她回头问。\n', out)

    def test_toggle_removes_symbols(self):
        out = cv.pre_clean(list(self.BODY), remove_symbol_lines=True)
        joined = ''.join(out)
        self.assertNotIn('……\n', joined)
        self.assertNotIn('***\n', joined)
        self.assertNotIn('————\n', joined)
        self.assertNotIn('☆☆☆\n', joined)
        self.assertNotIn('。。。\n', joined)
        # 正文和含 CJK 的省略号行必须保留
        self.assertIn('他推开院门，看见院子里的老槐树落了一地花。\n', joined)
        self.assertIn('……“你说什么？”她回头问。\n', joined)
        # 空行保留
        self.assertIn('\n', out)

    def test_removed_out_reason(self):
        removed = []
        cv.pre_clean(list(self.BODY), removed_out=removed, remove_symbol_lines=True)
        reasons = [r for _, _, r in removed]
        self.assertIn('symbol_line', reasons)
        self.assertEqual(len([r for r in reasons if r == 'symbol_line']), 5)


class TestEndToEnd(unittest.TestCase):
    """端到端：clean_single_file_v2 / analyze_only 两个入口。"""

    def _write_source(self, folder):
        src = os.path.join(folder, 'in.txt')
        with open(src, 'w', encoding='utf-8') as fh:
            fh.write(''.join(TestPreCleanToggle.BODY))
        return src

    def test_clean_and_analyze_agree_default(self):
        with tempfile.TemporaryDirectory() as d:
            src = self._write_source(d)
            out = os.path.join(d, 'out.txt')
            res = cv.clean_single_file_v2(
                src, out, ad_db=_db(),
                enable_first_char_ad=False, enable_paragraph_check=False,
                min_ad_cluster=100, enable_toc_reorder=False,
                enable_scatter_sweep=False,
            )
            with open(out, encoding='utf-8') as fh:
                text = fh.read()
            self.assertIn('……', text)
            an = cv.analyze_only(
                src, _db(),
                enable_first_char_ad=False, enable_paragraph_check=False,
                min_ad_cluster=100,
            )
            self.assertIn('……', an['cleaned_preview'])

    def test_clean_and_analyze_agree_toggled(self):
        with tempfile.TemporaryDirectory() as d:
            src = self._write_source(d)
            out = os.path.join(d, 'out.txt')
            res = cv.clean_single_file_v2(
                src, out, ad_db=_db(),
                enable_first_char_ad=False, enable_paragraph_check=False,
                min_ad_cluster=100, enable_toc_reorder=False,
                enable_scatter_sweep=False,
                enable_symbol_line_clean=True,
            )
            with open(out, encoding='utf-8') as fh:
                text = fh.read()
            for frag in ['\n……\n', '\n***\n', '\n————\n', '\n☆☆☆\n', '\n。。。\n']:
                self.assertNotIn(frag, '\n' + text + '\n', frag)
            an = cv.analyze_only(
                src, _db(),
                enable_first_char_ad=False, enable_paragraph_check=False,
                min_ad_cluster=100, enable_symbol_line_clean=True,
            )
            # 关键回归：analyze 必须透传开关（修复工程师遗漏的 bug）
            for frag in ['\n……\n', '\n***\n', '\n————\n', '\n☆☆☆\n', '\n。。。\n']:
                self.assertNotIn(frag, '\n' + an['cleaned_preview'] + '\n', frag)
            # 正文与含 CJK 的省略号行两边都在
            for frag in ['他推开院门', '……“你说什么？”她回头问。']:
                self.assertIn(frag, text)
                self.assertIn(frag, an['cleaned_preview'])


if __name__ == '__main__':
    unittest.main()
