# -*- coding: utf-8 -*-
"""引擎修复回归测试（v1.53）。

任务 #1：`cleaner_v4._fix_chapter_noise` 不得清空纯数字章号
    （`第12章 夜行` / `第１２章 夜行`），同时保留旧功能
    （混排乱码章号 `第一00一4六七0105五4章 惊诧` → `第一章 惊诧`）。

任务 #2：`ad_word_db` 的 two_pass 不得误删正文
    · `都会掉san值的地狱景象`（单个拼音借词嵌在正文汉字旁）
    · `宁大师一五一十地`（中文数字成语 + 至多一个罕见谐音修饰字）
    · `锻造宗师一百零六名`（中文数字串 + 至多一个罕见谐音修饰字）
    · `相当于半箱回san药剂。`（与 `掉san值` 同形同类）
    同时真 QQ 群号谐音广告（含 san / 师 / 拼串 sansi / qiba）仍要被删。

运行（必须 Python 3.12，含 jieba）：
    python \
        -m unittest tests.test_engine_fixes -v
整书回归用例在对应的外部测试书不存在时自动 skip。
"""
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE_DIR = ROOT / 'engine'
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import cleaner_v4 as cv  # noqa: E402
from ad_word_db import AdWordDB, _is_cn_number_phrase  # noqa: E402

SEED_DB = ROOT / 'data' / 'ad_word_db.json'

# 外部测试书（本机 QA 用；缺失时对应整书用例 skip）
BOOK_DIR = Path(os.environ.get('NC_TEST_BOOK_DIR',
                               ''))
BOOK_CHAPTER_NOISE = BOOK_DIR / 'sample_chapter_noise.txt'
BOOK_TWO_PASS = BOOK_DIR / 'sample_two_pass.txt'


def _load_seed_db() -> AdWordDB:
    """加载仓库种子词库（只读，不写回）。"""
    db = AdWordDB()
    if SEED_DB.exists():
        db.load_from_file(str(SEED_DB))
    return db


class TestFixChapterNoise(unittest.TestCase):
    """任务 #1：`_fix_chapter_noise` 章节号修复。"""

    CASES = [
        # (输入, 期望输出)
        ('第12章 夜行', '第12章 夜行'),
        ('第１２章 夜行', '第12章 夜行'),
        ('第1章', '第1章'),
        ('第123章 X', '第123章 X'),
        ('第一章 开端', '第一章 开端'),
        ('第一百二十三章 夜行', '第一百二十三章 夜行'),
        ('第一00一4六七0105五4章 惊诧', '第一章 惊诧'),
        # 保护缩进 + 全角数字规范化
        ('  第１２章 夜行', '  第12章 夜行'),
        # 非章节行不动
        ('他说第12章太长了', '他说第12章太长了'),
    ]

    def test_fix_chapter_noise_cases(self):
        for raw, expected in self.CASES:
            with self.subTest(raw=raw):
                self.assertEqual(cv._fix_chapter_noise(raw), expected)

    def test_digit_chapter_num_not_emptied(self):
        # 回归：旧实现 `re.sub(r'[0-9０-９]', '', num)` 会把纯数字清空成 `第章`
        for raw in ('第12章 夜行', '第１２章 夜行', '第1章', '第123章 X'):
            with self.subTest(raw=raw):
                out = cv._fix_chapter_noise(raw)
                self.assertNotIn('第章', out)
                self.assertRegex(out, r'^第\d+[章回节卷]')
                # 章节后标题原样保留
                tail = re.match(r'^第\d+[章回节卷](.*)$', raw).group(1)
                self.assertTrue(out.endswith(tail))

    def test_mixed_garble_chapter_still_restored(self):
        self.assertEqual(cv._fix_chapter_noise('第一00一4六七0105五4章 惊诧'),
                         '第一章 惊诧')


class TestTwoPassProseSafety(unittest.TestCase):
    """任务 #2：two_pass 正文误删回归 + 真广告召回。"""

    @classmethod
    def setUpClass(cls):
        cls.db = _load_seed_db()

    # ---- 1) 正文不得被删 ----
    PROSE_LINES = [
        '　　这幅光是看一眼都会掉san值的地狱景象深深烙印在了三人的脑海里，'
        '一向情绪淡漠的苏珈都忍不住流露出了反感的情绪。',
        '　　宁大师一五一十地将之前落落和他说的，结合上了军团长奥罗和他讲述的那些一并简要告知。',
        '　　“罗德大师，这一次我们不会再选错边了…矮人族残余族人八千五百一十六人，'
        '神匠十位，锻造宗师一百零六名…愿意追随罗德大师的步伐，共同救世！”',
        # 与 `掉san值` 同形同类（book4 实测）
        '　　六道难以下咽，相当于半箱回san药剂。',
        '　　这碗面让人疯狂掉San。',
        '　　疯狂掉san，我受不了了。',
    ]

    def test_prose_lines_not_deleted(self):
        for line in self.PROSE_LINES:
            with self.subTest(line=line[:18]):
                ranges = self.db.two_pass_confirm(line)
                self.assertEqual(
                    ranges, [], '正文被 two_pass 误删: %r -> %r'
                    % (line, [line[a:b] for a, b in ranges]))

    def test_san_deleted_text_specific(self):
        # 旧实现会删出这些片段，逐条确认已消失
        line = '都会掉san值的地狱景象'
        self.assertEqual(self.db._find_qq_homophone_ads(line, []), [])
        self.assertEqual(self.db.two_pass_confirm(line), [])

    # ---- 2) 真 QQ 谐音广告仍召回 ----
    AD_LINES = [
        # (广告行, 期望删除片段里必须包含的载荷)
        ('　　加群san852104278，一起看小说', 'san852104278'),
        ('　　书友群saner587692领福利', 'saner587692'),
        ('　　加群sansi852104278', 'sansi852104278'),
        ('　　加群qiba852104278', 'qiba852104278'),
        ('　　加群壹贰叁肆伍san 领福利', '壹贰叁肆伍san'),
        ('　　欢迎加入书友群师柒玖肆伍', '师柒玖肆伍'),
        ('　　加群师一百零六，免费看书', '师一百零六'),
        ('　　群号：san852104278', 'san852104278'),
    ]

    def test_real_qq_ads_still_deleted(self):
        for line, payload in self.AD_LINES:
            with self.subTest(line=line.strip()):
                ranges = self.db.two_pass_confirm(line)
                deleted = ''.join(line[a:b] for a, b in ranges)
                self.assertTrue(ranges, '真广告漏检: %r' % line)
                self.assertIn(payload, deleted,
                              '广告载荷未完整删除: %r -> %r' % (line, deleted))

    # ---- 3) 数字串/成语结构判据 ----
    def test_cn_number_phrase_helper(self):
        self.assertTrue(_is_cn_number_phrase(list('一五一十')))
        self.assertTrue(_is_cn_number_phrase(list('师一五一十')))
        self.assertTrue(_is_cn_number_phrase(list('师一百零六')))
        self.assertTrue(_is_cn_number_phrase(list('一百零六师')))
        self.assertTrue(_is_cn_number_phrase(list('四百八十亿')))
        # 群号广告：群(COMMON) 不算罕见修饰字；多个非数字/夹中间 → 不保护
        self.assertFalse(_is_cn_number_phrase(list('群壹贰叁肆伍')))
        self.assertFalse(_is_cn_number_phrase(list('师一五师一十')))
        self.assertFalse(_is_cn_number_phrase(list('师一二三')))
        self.assertFalse(_is_cn_number_phrase(list('师一五零六师')))
        self.assertFalse(_is_cn_number_phrase(list('翏拔爸呜')))
        self.assertFalse(_is_cn_number_phrase(list('')))


class TestWholeBookRegression(unittest.TestCase):
    """整书回归（外部测试书缺失时 skip）。"""

    @classmethod
    def setUpClass(cls):
        cls.db = _load_seed_db()

    @unittest.skipUnless(BOOK_CHAPTER_NOISE.exists(), '章节号测试书不存在')
    def test_book_chapter_numbers_restored(self):
        # 993,934 B 书：157 个「第N章」清洗后必须仍为「第N章」
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, 'out.txt')
            cv.clean_single_file_v2(
                str(BOOK_CHAPTER_NOISE), out, ad_db=self.db,
                enable_first_char_ad=False, enable_paragraph_check=False,
                min_ad_cluster=5, enable_toc_reorder=True,
                enable_scatter_sweep=True)
            with open(out, 'r', encoding='utf-8', errors='replace') as f:
                text = f.read()
        chapters = re.findall(r'(?m)^\s*第\d+[章节回卷]', text)
        self.assertEqual(len(chapters), 157,
                         '期望 157 个数字章号，实际 %d 个' % len(chapters))
        self.assertNotIn('第章', text)

    @unittest.skipUnless(BOOK_TWO_PASS.exists(), 'two_pass 测试书不存在')
    def test_book_two_pass_deletions_zero(self):
        # 长篇样本修复前 two_pass=3（全为正文误删），修复后应为 0
        res = cv.analyze_only(
            str(BOOK_TWO_PASS), self.db,
            enable_first_char_ad=False, enable_paragraph_check=False,
            min_ad_cluster=5)
        dels = res.get('deletions', [])
        tp = [d for d in dels if d.get('type') == 'two_pass']
        self.assertEqual(
            len(tp), 0,
            'two_pass 仍有删除: %r' % [d.get('deleted_text') for d in tp])


if __name__ == '__main__':
    unittest.main()
