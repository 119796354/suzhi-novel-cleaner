# -*- coding: utf-8 -*-
"""v1.70 常规文 / 属性面板保真 & 隐蔽群号补全回归测试（全合成样例）。

覆盖 5 项修复：
1. pre_clean 尾裁不再误删 `：` / `～` / `~` / `—` / `、` / `，` 后的属性/区间数值，
   也不再误删成对括号后的纯 ASCII 数量数字（`（可交易）1`）。
2. pre_clean Rule 2 不再被孤立单边噪声括号阻断，整行删除含孤立括号的谐音群号
   （如 `二灵扒舞林玖三）六九`），同时保留成对括号的正常列表/编号。
3. pre_clean 新增纯罗马数字 + 0/O 拼凑群号行识别（如 `VIVIIVIIIVIII0VIIVII`），
   同时保留合法单一罗马数字（`XVIII`）与普通英文单词。
4. pre_clean 新增缺章/防失联直接报群号行识别（如 `上章不见了，加123456789`），
   不误删游戏面板长数值行（`生命值：1200000`）。
5. reorder_toc 修复 `not s_l.startswith('\\u3000')` 缩进判定失效问题，
   带段首缩进或完整叙述句（含逗号/句号结尾）的“番外…”正文不再被改写为目录标题。
"""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE_DIR = os.path.join(ROOT, 'engine')
if ENGINE_DIR not in sys.path:
    sys.path.insert(0, ENGINE_DIR)

import cleaner_v4 as cv  # noqa: E402


class TestV170RegularNovelFixes(unittest.TestCase):
    def test_pre_clean_preserves_stat_and_range_digits(self):
        """属性面板数值、攻击区间、括号后数量数字绝不被尾裁。"""
        cases = [
            '\u3000\u3000物理攻击12～14',
            '\u3000\u3000魔法攻击：90～99',
            '\u3000\u3000体力：28',
            '\u3000\u3000力量：5',
            '\u3000\u3000使用等级：10',
            '\u3000\u3000强化等级：0',
            '\u3000\u3000物理防御：66',
            '\u3000\u3000全元素抗性：44',
            '\u3000\u3000任务奖励：基础技能书1、星辰晶石（可交易）1',
            '\u3000\u3000数量：一、二',
        ]
        out = cv.pre_clean(cases)
        self.assertEqual([x.rstrip('\n') for x in out], cases)

    def test_pre_clean_still_trims_real_sentence_end_ad_tail(self):
        """真正的句末标点（。！？”）后的竖排单字/数字广告尾仍正常裁剪。"""
        out = cv.pre_clean([
            '\u3000\u3000他推开门走了进去。六',
            '\u3000\u3000“别过来！”灵',
        ])
        self.assertEqual(
            [x.rstrip('\n') for x in out],
            ['\u3000\u3000他推开门走了进去。', '\u3000\u3000“别过来！”'],
        )

    def test_pre_clean_removes_homophone_qq_with_unpaired_bracket(self):
        """含孤立单边噪声括号的纯谐音群号整行删除，成对括号正常数字保留。"""
        self.assertEqual(cv.pre_clean(['\u3000\u3000二灵扒舞林玖三）六九']), [])
        self.assertEqual(cv.pre_clean(['\u3000\u3000二灵扒舞林玖三六九']), [])
        # 成对括号/引号的正常编号与倒计时保留
        keep = [
            '\u3000\u3000（三）五四运动简介',
            '\u3000\u3000「五四.三.二.一」',
        ]
        out = cv.pre_clean(keep)
        self.assertEqual([x.rstrip('\n') for x in out], keep)

    def test_pre_clean_removes_pure_roman_qq_line(self):
        """纯罗马数字 + 0/O 拼凑的群号行整行删除；单一罗马数字/正常英文保留。"""
        self.assertEqual(cv.pre_clean(['\u3000\u3000VIVIIVIIIVIII0VIIVII']), [])
        self.assertEqual(cv.pre_clean(['\u3000\u3000II-III-IV-0-VI-VII-VIII']), [])
        keep = [
            '\u3000\u3000XVIII',
            '\u3000\u3000VIVID',
            '\u3000\u3000LV100',
        ]
        out = cv.pre_clean(keep)
        self.assertEqual([x.rstrip('\n') for x in out], keep)

    def test_pre_clean_removes_missing_chapter_qq_line(self):
        """缺章/防失联直接报群号行整行删除；正常属性大数字保留。"""
        self.assertEqual(cv.pre_clean(['\u3000\u3000上章不见了，加123456789']), [])
        self.assertEqual(cv.pre_clean(['\u3000\u3000缺章防失联群：987654321']), [])
        keep = [
            '\u3000\u3000生命值：1200000',
            '\u3000\u3000耐久：100100',
            '\u3000\u3000【战力榜：196798战斗力】',
        ]
        out = cv.pre_clean(keep)
        self.assertEqual([x.rstrip('\n') for x in out], keep)

    def test_reorder_toc_does_not_corrupt_indented_fanwai_prose(self):
        """缩进正文或完整句子以“番外”开头不得被改写为目录项；真正番外标题照常规范。"""
        lines = [
            '第一章 起始',
            '\u3000\u3000番外势必会有不少，不然作者自己都觉得过意不去。',
            '番外之后还会继续更新，请大家稍等。',
            '番外：星海旅人的过往',
        ]
        out, _stats = cv.reorder_toc(lines)
        self.assertEqual(out[1], '\u3000\u3000番外势必会有不少，不然作者自己都觉得过意不去。')
        self.assertEqual(out[2], '番外之后还会继续更新，请大家稍等。')
        self.assertEqual(out[3], '番外 星海旅人的过往')


if __name__ == '__main__':
    unittest.main()
