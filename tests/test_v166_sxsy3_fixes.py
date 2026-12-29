# -*- coding: utf-8 -*-
"""v1.66 尚香采集器变体（Book3：无空格引号中文数字 + 全角括号占位字）回归。"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENG = os.path.join(ROOT, 'engine')
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if ENG not in sys.path:
    sys.path.insert(0, ENG)

import cleaner_v4 as cv
from ad_word_db import AdWordDB


def _make_db():
    db = AdWordDB()
    db.load_from_file(os.path.join(ROOT, 'data', 'ad_word_db.json'))
    db._disable_disk_save = True
    return db


class TestSxsy3Fixes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.D, _H, _CS = cv._wm_ctx()

    def _fn(self, s):
        return cv._sweep_sxsy3_watermarks(s, self.D)

    def test_placeholders_quotes_symbols_and_ads(self):
        self.assertEqual(self._fn('　　他猛地转头，那个（钱好好）一脸挑衅的罗根。'),
                         '　　他猛地转头，那个一脸挑衅的罗根。')
        self.assertEqual(self._fn('　　（bbej）这个小混蛋。'), '　　这个小混蛋。')
        self.assertEqual(self._fn('　　因为霍克（吗好赵）说得有道理。'),
                         '　　因为霍克说得有道理。')
        self.assertEqual(self._fn('　　琦栮（三）冷牛顿。'), '　　琦栮冷牛顿。')
        self.assertEqual(self._fn('　　她像个“三零七”精力过剩的孩子。'),
                         '　　她像个精力过剩的孩子。')
        self.assertEqual(self._fn('　　空气中弥漫着绝望吧二∆的气息。'),
                         '　　空气中弥漫着绝望吧二的气息。')
        self.assertEqual(self._fn('　　符合霍克ↀ预期。'), '　　符合霍克预期。')
        self.assertEqual(self._fn('　　脸色黑如锅㡳。'), '　　脸色黑如锅底。')
        for line in ('　　0 。。。。。。', '　　0求鲜花', '　　求鲜花0',
                     '　　【图为塞弗，《示例电影》】'):
            with self.subTest(line=line):
                self.assertEqual(self._fn(line), '')
        # 全库站点公告行由 scraper 入口统一清空
        self.assertEqual(cv._sweep_sxsy_scraper_watermarks(
            '　　为进一步提升阅读质量，作者正在对本章节进行修稿，24小时后再阅读本章',
            self.D, False), '')

    def test_number_word_restore_and_context_protection(self):
        cases = {
            '　　霍克环住她腰590肢的手。': '　　霍克环住她腰肢的手。',
            '　　顺带隐晦地提4。9醒她们。': '　　顺带隐晦地提醒她们。',
            '　　他走4。3到吧台边。': '　　他走到吧台边。',
            '　　赌场和制12毒工厂。': '　　赌场和制毒工厂。',
            '　　第403一次专访。': '　　第一次专访。',
            '　　与你的能力进行一670次比对。': '　　与你的能力进行一次比对。',
            '　　塞弗斟酌着3。7用词。': '　　塞弗斟酌着用词。',
            '　　一声咆哮0。0从破洞中响起。': '　　一声咆哮从破洞中响起。',
            '　　根本没得用了。250': '　　根本没得用了。',
            '　　不会又恋爱脑上头了吧？263': '　　不会又恋爱脑上头了吧？',
            '第158章 159这次，我们的目标是斯塔克集团':
                '第158章 这次，我们的目标是斯塔克集团',
            '　　根本530无力反抗。': '　　根本无力反抗。',
            '　　完全27拥有加入资格。': '　　完全拥有加入资格。',
            '　　在这种环境24显得格格不入。': '　　在这种环境显得格格不入。',
            '　　我们17绝境项目很成功。': '　　我们绝境项目很成功。',
            '　　“……650只是，要说生死之仇。”': '　　“……只是，要说生死之仇。”',
            '　　“为什么有人说，31美利坚控制世界？”': '　　“为什么有人说，美利坚控制世界？”',
            '　　，100十分的甜美迷人。': '　　，十分的甜美迷人。',
            '　　，14位于哈德逊河旁。': '　　，位于哈德逊河旁。',
            '　　，210成为了上根器。': '　　，成为了上根器。',
        }
        for src, out in cases.items():
            with self.subTest(src=src):
                self.assertEqual(self._fn(src), out)
        keep = (
            '　　进行绝境病毒3。0血清的实验。',
            '　　血清3。0版本制造成本很高。',
            '　　绝境病毒2。0版本可以民用化。',
            '　　地点：汉密尔顿楼305。',
            '　　核心原料只够维持72小时！',
            '　　连续72小时的高强度测试。',
            '　　一共四十八具19联装的发射器。',
            '　　只有来叶蓝秋家小区外面的444便利店。',
            '　　小10站在姐姐身后半步。',
            '　　就逮着你一个人用啊，996犯法的！',
            '　　香辣香骨鸡9。9六块。',
            '　　香辣香骨鸡19。9十五块。',
            '　　拦截死亡概率99。9999%。',
            '　　开盘即重挫21。01%。',
            '　　身高185，体重100公斤。',
            '　　收入比号角日报工资高1。5倍的兼职。',
            '　　这是一把格洛克17。',
            '　　他觉得290这个数字吉利。',
            '　　但是13现在嘛……还不好说。',
            '　　拥有980平米豪宅。',
            '　　已经派遣009特工去救援。',
            '　　，24小时内发送给你。',
            '　　，100万元已经到账。',
            '　　，20到40的年龄段。',
        )
        for s in keep:
            with self.subTest(keep=s):
                self.assertEqual(self._fn(s), s)

    def test_tilde_and_hyphen_inside_words(self):
        self.assertEqual(self._fn('　　他看起来气~质很好。'), '　　他看起来气质很好。')
        self.assertEqual(self._fn('　　他们都是朋~友。'), '　　他们都是朋友。')
        self.assertEqual(self._fn('　　声音低~沉。'), '　　声音低沉。')
        self.assertEqual(self._fn('　　绝境病毒的能-力很强。'), '　　绝境病毒的能力很强。')
        self.assertEqual(self._fn('　　一群无辜-的生命。'), '　　一群无辜的生命。')
        self.assertEqual(self._fn('　　他们加入这里，有什么问题-吗？'), '　　他们加入这里，有什么问题吗？')
        self.assertEqual(self._fn('　　根本没有-机会。'), '　　根本没有机会。')
        # 紧邻中文标点的半角 - / 标点后的 ~ 为注入噪声
        self.assertEqual(self._fn('　　“好吧，给个地址，-我来找你。”'),
                         '　　“好吧，给个地址，我来找你。”')
        self.assertEqual(self._fn('　　“最近日本发生了核泄漏啊！-”'),
                         '　　“最近日本发生了核泄漏啊！”')
        self.assertEqual(self._fn('　　“不要-！停！我认输了！”'),
                         '　　“不要！停！我认输了！”')
        self.assertEqual(self._fn('　　“你居然要我们去做间谍-？”'),
                         '　　“你居然要我们去做间谍？”')
        self.assertEqual(self._fn('　　“把电影弄砸了，~怎么办？”'),
                         '　　“把电影弄砸了，怎么办？”')
        self.assertEqual(self._fn('　　只听见嗦冰棒的动静。- 。。'),
                         '　　只听见嗦冰棒的动静。。。')
        self.assertEqual(self._fn('　　-'), '')
        self.assertEqual(self._fn('　　语气-肯定。'), '　　语气肯定。')
        self.assertEqual(self._fn('　　赶紧-说道。'), '　　赶紧说道。')
        self.assertEqual(self._fn('　　霍克戏谑-道。'), '　　霍克戏谑道。')
        self.assertEqual(self._fn('　　显得有些-怪异了。'), '　　显得有些怪异了。')
        # 合法并列/人名连字符与语气波浪号保留
        for s in ('　　离线-在线双模式切换。', '　　慈善晚宴-最终确认名单。',
                  '　　帕特里克-瓦茨伯格。', '　　“嗨~”她挥了挥手。',
                  '　　“回家咯~”她舒展了一下身体。', '　　神经-机械接口。'):
            with self.subTest(keep=s):
                self.assertEqual(self._fn(s), s)

    def test_full_pipeline_sxsy3_gate(self):
        db = _make_db()
        fills = [
            '　　罗克森集团的人到了。',
            '　　罗克森集团的股价跌了。',
            '　　罗克森集团召开会议。',
            '　　罗克森集团总部。',
            '　　罗克森集团董事长。',
            '　　罗克森集团很庞大。',
            '　　罗克森集团发言。',
            '　　罗克森集团旗下。',
            '　　罗克森集团总裁。',
            '　　罗克森集团的人说。',
            '　　罗克森集团的大楼。',
        ] * 3
        marks = [
            '　　“六九七”',
            '　　“二六七”',
            '　　“三零七”',
            '　　“九零七”',
            '　　“八一七”',
            '　　（钱好好）',
            '　　（李的的）',
            '　　（了得赵）',
            '　　（诺的赵）',
            '　　（王诺好）',
        ]
        body = [
            '　　“欢迎来到我的世界，做我的小公“六九七”主。”',
            '　　他猛地转头，看着那个（钱好好）一脸挑衅的罗根。',
            '　　罗123克森集团总裁。',
            '　　霍克环住她腰590肢。',
            '　　她点了点头（bbej）走了。',
            '　　进行绝境病毒3。0血清的实验。',
            '　　地点：汉密尔顿楼305。',
            '　　只有444便利店还开着。',
            '　　一670次比对。',
            '　　他终于知道了真530相。',
            '　　看他那（好好赵）说道。',
            '　　两人动作猛地一滞。（看暴爽小说，就上飞卢小说网！）',
        ]
        with tempfile.TemporaryDirectory(prefix='ncs_v166_') as td:
            inp = os.path.join(td, 'in.txt')
            out = os.path.join(td, 'out.txt')
            with open(inp, 'w', encoding='utf-8') as f:
                f.write('\n'.join(fills + marks + body) + '\n')
            res = cv.clean_single_file_v2(
                inp, out, ad_db=db, enable_first_char_ad=False,
                enable_paragraph_check=False, min_ad_cluster=5,
                enable_toc_reorder=True, enable_scatter_sweep=True)
            self.assertGreater(res.get('sxsy3_cleaned_lines', 0), 0)
            with open(out, 'r', encoding='utf-8') as f:
                lines = f.read().splitlines()
        joined = '\n'.join(lines)
        self.assertIn('做我的小公主。', joined)
        self.assertIn('那个一脸挑衅的罗根', joined)
        self.assertIn('罗克森集团总裁', joined)
        self.assertIn('霍克环住她腰肢', joined)
        self.assertIn('她点了点头走了', joined)
        self.assertIn('绝境病毒3。0血清', joined)
        self.assertIn('汉密尔顿楼305', joined)
        self.assertIn('444便利店', joined)
        self.assertIn('一次比对', joined)
        self.assertIn('知道了真相', joined)
        self.assertIn('看他那说道', joined)
        self.assertNotIn('看暴爽小说', joined)
        self.assertNotIn('（bbej）', joined)
        self.assertNotIn('（好好赵）', joined)


if __name__ == '__main__':
    unittest.main()
