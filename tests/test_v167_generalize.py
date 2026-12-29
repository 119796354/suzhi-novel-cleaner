# -*- coding: utf-8 -*-
"""v1.67 跨书籍通用化回归：Book3/Marvel 防误删、半角小数、旧版 SXSY 终稿补扫。"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENG = os.path.join(ROOT, 'engine')
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if ENG not in sys.path:
    sys.path.insert(0, ENG)

import cleaner_v4 as cv


class TestSxsyGeneralization(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.D, _H, _CS = cv._wm_ctx()

    def _book3(self, s):
        return cv._sweep_sxsy3_watermarks(s, self.D)

    def _old(self, s):
        return cv._sweep_sxsy_old_final(s, self.D)

    def test_book3_gate_requires_rare_placeholder_parens(self):
        self.assertTrue(cv._is_sxsy3_book_text(
            '“六九七”\n' * 5 + '（钱好好）\n' * 5))
        # 普通小说里的 `“一二三”` / `（好了吗）` 不应触发 Book3 清扫
        self.assertFalse(cv._is_sxsy3_book_text(
            '“一二三”\n' * 5 + '（好了吗）\n' * 5))
        self.assertFalse(cv._is_sxsy3_book_text('“一二三”\n' * 5))

    def test_ascii_decimal_injection_and_protection(self):
        cases = {
            '　　秦枫看着屏幕5.6上的两个作品。': '　　秦枫看着屏幕上的两个作品。',
            '　　现在的5.6浩克。': '　　现在的浩克。',
            '　　这个曾3.5经和他们并肩作战。': '　　这个曾经和他们并肩作战。',
            '　　身体4.7表面会分泌信息素。': '　　身体表面会分泌信息素。',
            '　　伯爵夫3.7人,也就是那位贵族夫人.': '　　伯爵夫人,也就是那位贵族夫人.',
            '　　艾米莉亚叹0.6口气。': '　　艾米莉亚叹口气。',
        }
        for src, out in cases.items():
            with self.subTest(src=src):
                self.assertEqual(self._book3(src), out)
        keep = (
            '　　口径和普通的12.7毫米子弹差不多。',
            '　　大概相当于是1.5个奥斯顿王国。',
            '　　他说：“今天气温28.4度。”',
            '　　绝境病毒3.0版本血清。',
        )
        for s in keep:
            with self.subTest(keep=s):
                self.assertEqual(self._book3(s), s)

    def test_marvel_false_positives_protected(self):
        keep = (
            '　　“猛禽007收到！确认进攻指令！！”',
            '　　“北纬72度，西经35度。”',
            '　　人数635万人，早就超过了人数500万人。',
            '　　已经派遣009特工去救援。',
            '　　绝境病毒3。0血清的实验。',
        )
        for s in keep:
            with self.subTest(keep=s):
                self.assertEqual(self._book3(s), s)

    def test_trailing_zero_and_punct_separators(self):
        cases = {
            '　　“你敢骂我土气?0”': '　　“你敢骂我土气?”',
            '　　他提起诉讼0”': '　　他提起诉讼”',
            '　　扫落0.': '　　扫落.',
            '　　“.~我想要购买别墅.”': '　　“.我想要购买别墅.”',
            '　　“~神”力量': '　　“神”力量',
            '　　~和生命之树类似。': '　　和生命之树类似。',
            '　　主要目 ~ .': '　　主要目.',
        }
        for src, out in cases.items():
            with self.subTest(src=src):
                self.assertEqual(self._book3(src), out)
        keep = (
            '　　但这个混蛋竟然还是个0.',
            '　　心理的防御力几乎为0.',
            '　　“嗨~”她挥了挥手。',
            '　　“人类!有敌人 ~~!”',
        )
        for s in keep:
            with self.subTest(keep=s):
                self.assertEqual(self._book3(s), s)

    def test_old_sxsy_final_structural_sweep(self):
        cases = {
            '　　或许一497两年,又或者是三五年后.': '　　或许一两年,又或者是三五年后.',
            '　　身体4.7表面会分泌信息素.': '　　身体表面会分泌信息素.',
            '　　扫落0.': '　　扫落.',
            '　　4.8 “罗德,你说真的有兽人吗?”': '　　“罗德,你说真的有兽人吗?”',
            '　　什么?5.9杰克年纪还小.': '　　什么?杰克年纪还小.',
            '　　..0 ...': '',
            '　　0求鲜花 ': '',
            '　　“~瞎折腾.”': '　　“瞎折腾.”',
            '　　~和生命之树类似的特性!': '　　和生命之树类似的特性!',
            '　　主要目 ~ .': '　　主要目.',
            '　　“243威尔顿以下犯上.”': '　　“威尔顿以下犯上.”',
        }
        for src, out in cases.items():
            with self.subTest(src=src):
                self.assertEqual(self._old(src), out)
        keep = (
            '　　他还是个0.',
            '　　几乎为0.',
            '　　“人类!有敌人 ~~!”',
        )
        for s in keep:
            with self.subTest(keep=s):
                self.assertEqual(self._old(s), s)

    def test_old_sxsy_fingerprint(self):
        self.assertTrue(cv._is_sxsy_old_book_text('“六九零 ”\n' * 5))
        self.assertTrue(cv._is_sxsy_old_book_text('(王诺 )\n' * 5))
        self.assertTrue(cv._is_sxsy_old_book_text(
            ('[]' * 10 + '\n') + (' ~汉\n' * 10)))
        self.assertFalse(cv._is_sxsy_old_book_text('普通正文。\n' * 20))


if __name__ == '__main__':
    unittest.main()
