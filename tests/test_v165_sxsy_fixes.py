# -*- coding: utf-8 -*-
"""v1.65 SXSY 采集器水印规则回归：句尾粒子/数值/括号空白修复。

实测样本：`采集站重度注入样本`
- 旧句尾规则删除任意“粒子+汉字+?/!”的末字（`怎么办?`→`怎么?`、`救了你!`→`救了!`），
  全文件 363 行命中、361 行实际丢字；
- 数字规则误删 `世界500强` / `世界前30以内`，却漏删 `满033脸`；
- 括号水印 `(诺李  )` 多空格未覆盖。
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENG = os.path.join(ROOT, 'engine')
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if ENG not in sys.path:
    sys.path.insert(0, ENG)

import cleaner_v4 as cv  # noqa: E402


class TestSxsyScraperFixes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.D, _H, _CS = cv._wm_ctx()

    def _fn(self, s):
        return cv._sweep_sxsy_scraper_watermarks(s, self.D, True)

    def test_tail_particle_guard_preserves_common_dialogue(self):
        same = (
            '　　“那我现在该怎么办?”',
            '　　“我可是救了你!”',
            '　　“你们怎么这么早?”',
            '　　“喂,你们是什么人?”',
            '　　“什么人!”',
            '　　“怎么这么晩?”',
            '　　“你们总算回来,怎么样?”',
            '　　“这么重要的任务怎么能少了我?”',
            '　　“嘿,我可是救了你!”',
            '　　“行行行,你最大,你说了算!”',
            '　　“笨是笨,但不是你这么教!”',
            '　　“你们,看看我怎么做!”',
            '　　“伊森体内的力量，万他被神控制怎么办?”',
        )
        for s in same:
            with self.subTest(s=s):
                self.assertEqual(self._fn(s), s)
        # 低词频噪声字仍可清（原注释目标例）
        self.assertEqual(self._fn('　　“知道么屿?”'), '　　“知道么?”')

    def test_numeric_context_and_word_restore(self):
        keep = (
            '　　她手里一家服装奢侈品公司,更是世界500强的企业之一.',
            '　　每年的净利润和营业额,甚至能排在世界前30以内.',
            '　　他足足有180厘米高.',
            '　　时间过去了30天.',
            '　　这是第987一次表演,100个人.',
            '　　他带着30多个人.',
            '　　现场有30余人,来了30来人.',
        )
        for s in keep:
            with self.subTest(keep=s):
                self.assertEqual(self._fn(s), s)
        # 删数字后恢复常用词/固定搭配 → 是注入数字，应清理
        self.assertEqual(
            self._fn('　　泰沙满033脸尴尬地从桌下爬了出来.'),
            '　　泰沙满脸尴尬地从桌下爬了出来.')
        self.assertEqual(self._fn('　　他多677来几次.'), '　　他多来几次.')
        self.assertEqual(self._fn('　　他握30紧拳头.'), '　　他握紧拳头.')
        self.assertEqual(self._fn('　　这蓝色03光芒.'), '　　这蓝色光芒.')
        self.assertEqual(self._fn('　　如果507拆分.'), '　　如果拆分.')
        self.assertEqual(
            self._fn('　　她也不知道怎么回事,937但是闲下来的时候.'),
            '　　她也不知道怎么回事,但是闲下来的时候.')
        self.assertEqual(self._fn('　　让罗德心里043一沉.'), '　　让罗德心里一沉.')
        self.assertEqual(self._fn('　　简直是引人堕落恶魔.387'), '　　简直是引人堕落恶魔.')

    def test_parenthetical_watermark_variable_spaces(self):
        self.assertEqual(self._fn('　　万万 (诺李  )没想到.'),
                         '　　万万没想到.')
        self.assertEqual(self._fn('　　冷 (王诺 )静.'), '　　冷静.')

    def test_sxsy_flower_line_removed_only_standalone(self):
        for line in ('　　0求鲜花0', '　　求鲜花', '　　求鲜花0', '　　0求鲜花'):
            with self.subTest(line=line):
                self.assertEqual(self._fn(line), '')
        self.assertEqual(self._fn('　　这片花园里求鲜花的游客很多.'),
                         '　　这片花园里求鲜花的游客很多.')

    def test_full_scatter_gate_integration(self):
        fills = [
            '　　抬头的 “六九零 ”瞬间。',
            '　　然后 “七八九 ”响起。',
            '　　随后 “四五七 ”出现。',
            '　　接着 “一二三 ”传来。',
            '　　最后 “九零零 ”消失。',
        ]
        targets = [
            '　　“那我现在该怎么办?”',
            '　　“我可是救了你!”',
            '　　“你们怎么这么早?”',
            '　　“喂,你们是什么人?”',
            '　　“什么人!”',
            '　　更是世界500强的企业之一.',
            '　　甚至能排在世界前30以内.',
            '　　泰沙满033脸尴尬地从桌下爬了出来.',
        ]
        text = '\n'.join(['第一章 测试'] + fills + targets) + '\n'
        out, _n = cv.sweep_scatter_ads_text(text)
        lines = out.split('\n')
        for t in targets[:-1]:
            self.assertIn(t, lines)
        self.assertIn('　　泰沙满脸尴尬地从桌下爬了出来.', lines)
        self.assertNotIn('　　泰沙满033脸尴尬地从桌下爬了出来.', lines)


if __name__ == '__main__':
    unittest.main()
