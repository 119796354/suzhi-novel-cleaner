# -*- coding: utf-8 -*-
"""单次/低频广告覆盖 + 正文安全回归（任务 #3 / #4，v1.54）。

覆盖：
  1) 内置受控夹具 的 21 个受控夹具：01/03/04/05/08/09/14 达标，
     06/07 稀疏变形也安全覆盖，12/13/15/16~21 正文/作者注保持原样；
  2) 正文安全断言（对方 juzi 误删的陷阱行必须保留）：手打/广告牌/首播首发/
     转载/邮箱/【鲜花加更】/（评价票加更）/【神秘组织】等；
  3) 同形正文保护：微信公众号讨论、书友群讨论、山海笔趣阁、免费阅读作者注；
  4) 整书回归（外部书存在时）：长篇样本probe 残留归 0。

运行（必须 Python 3.12 + jieba）：
    python \
        -m unittest tests.test_ad_coverage -v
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
BOOK_DIR = Path(os.environ.get('NC_TEST_BOOK_DIR',
                               ''))
BOOK_TWO_PASS = BOOK_DIR / 'sample_two_pass.txt'

# 《_cmp_fixtures.py》21 个受控夹具
FIXTURES = {
    '01_short_ad_line': '笔趣阁 www.biquge.com 最新章节免费阅读，无弹窗广告。',
    '02_short_ad_words': '请记住本站域名，一秒记住更新最快，加入书签方便下次阅读。',
    '03_inline_url_para': '他推开院门，看见院子里的老槐树落了一地花。笔趣阁 www.biquge.com 最新章节免费阅读，风一吹，花瓣打着旋儿飘到台阶上，他站了一会儿才转身进屋。',
    '04_inline_ad_nourl': '她把手里的信折好放进袖中，声音很轻：最快更新无弹窗免费阅读，“明日一早就走，不必送了。”',
    '05_uu_book_inline': '宁渊正待继续说些什么，uu看书外头忽然传来了马车声，他皱了皱眉。',
    '06_scatter_chars': '他走过长街，笔 阁 小 说 首 发 更 快 免 费 阅 读，心中想着别的事。',
    '07_pinyin_url': '他翻到最后一页，上面印着 www . bi qu ge . com ，便合上了书。',
    '08_qq_group': '书友群：123456789，每日更新，欢迎进群聊天。',
    '09_wechat_ad': '关注微信公众号【XX小说】，回复书名即可免费阅读全文。',
    '12_author_note_bracket': '【鲜花加更】',
    '13_author_note_paren': '（评价票加更）',
    '14_chapter_end': '……（本章完）',
    '15_scene_break': '……',
    '16_trap_shouda': '林默抬手打断了他的话，面色很不好看。',
    '17_trap_guanggao': '街角的广告牌被风吹得哗哗作响。',
    '18_trap_shoufa': '这部新剧将在周五首播，首发平台还没定。',
    '19_trap_zhuanzai': '他随手转载了那条动态，也没多说什么。',
    '20_trap_email': '他的邮箱是 test@example.com ，有事可以发邮件。',
    '21_trap_bracket_keep': '他看到【神秘组织】四个字，心里一惊。',
}


class TestSiteAdSweepFixtures(unittest.TestCase):
    """任务 #3 目标夹具：清洁后不再残留广告片段，且正文完整保留。"""

    def test_short_pure_ad_lines_removed(self):
        # 01 / 08 / 09：纯广告短行 → strip 返回空，pre_clean 整行删除
        for key in ('01_short_ad_line', '08_qq_group', '09_wechat_ad'):
            with self.subTest(case=key):
                line = FIXTURES[key]
                self.assertEqual(cv.sweep_site_ad_phrases(line), '')
                self.assertEqual(cv.pre_clean([line]), [])

    def test_inline_ads_stripped_body_kept(self):
        expected = {
            '03_inline_url_para':
                '他推开院门，看见院子里的老槐树落了一地花。'
                '风一吹，花瓣打着旋儿飘到台阶上，他站了一会儿才转身进屋。',
            '04_inline_ad_nourl':
                '她把手里的信折好放进袖中，声音很轻：“明日一早就走，不必送了。”',
            '05_uu_book_inline':
                '宁渊正待继续说些什么，外头忽然传来了马车声，他皱了皱眉。',
            # 可选稀疏变形也安全覆盖（不扩大误删）
            '06_scatter_chars': '他走过长街，心中想着别的事。',
            '07_pinyin_url': '他翻到最后一页，上面印着，便合上了书。',
        }
        for key, exp in expected.items():
            with self.subTest(case=key):
                line = FIXTURES[key]
                out = cv.sweep_site_ad_phrases(line)
                self.assertEqual(out, exp)
                # pre_clean 必须保留该行（长行不可整行删）
                self.assertEqual(cv.pre_clean([line]),
                                 [exp + '\n'])

    def test_chapter_end_marker_stripped_keep_ellipsis(self):
        line = FIXTURES['14_chapter_end']
        self.assertEqual(cv.sweep_site_ad_phrases(line), '……')
        self.assertEqual(cv.pre_clean([line]), ['……\n'])
        # 标记单独一行 → 整行删
        self.assertEqual(cv.pre_clean(['（本章完）']), [])

    def test_scene_break_and_author_notes_unchanged(self):
        # 12 / 13 / 15 保留（作者注/分隔符不是广告）
        for key in ('12_author_note_bracket', '13_author_note_paren',
                    '15_scene_break'):
            with self.subTest(case=key):
                line = FIXTURES[key]
                self.assertEqual(cv.sweep_site_ad_phrases(line), line)
                self.assertEqual(cv.pre_clean([line]), [line + '\n'])


class TestProseSafetyTraps(unittest.TestCase):
    """任务 #4 正文安全：对方误删/易误伤的正文行必须原样保留。"""

    TRAPS = [
        FIXTURES['16_trap_shouda'],
        FIXTURES['17_trap_guanggao'],
        FIXTURES['18_trap_shoufa'],
        FIXTURES['19_trap_zhuanzai'],
        FIXTURES['20_trap_email'],
        FIXTURES['21_trap_bracket_keep'],
        FIXTURES['12_author_note_bracket'],
        FIXTURES['13_author_note_paren'],
        FIXTURES['15_scene_break'],
    ]

    def test_trap_lines_untouched(self):
        for line in self.TRAPS:
            with self.subTest(line=line[:18]):
                self.assertEqual(cv.sweep_site_ad_phrases(line), line)
                self.assertEqual(cv.pre_clean([line]), [line + '\n'])

    def test_same_shape_prose_not_damaged(self):
        # 语料审计中发现/论证的同形正文（规则不得裸词误伤）
        prose = [
            # `资本之王`：正常讨论微信公众号
            '“不过这种联名只能提高‘不渡’的品牌调性，对销量增长效果不明显，'
            '我们需要做微信公众号，搭建社群做私域流量营销。”谢景行逐一说着琐碎细节。',
            '崔阿柳若有所思攥着手：“通过微信公众号传播专属口令？”',
            # 作者讨论书友群（无冒号+号码，不删）
            '另外作者建立了个书友群，欢迎任何人加入一起玩啊！',
            # 正文提到 `笔趣阁` 品牌（无 URL/站点词，不删）
            '这不，明日山海笔趣阁又有新题材了，少不了润色几笔。',
            # 作者注里的 `免费阅读`（不能裸删）
            '【写了新书，是一个男人独自在火星挣扎求生的故事。出版社对我的新书不感兴趣，'
            '只好放在网上让大家免费阅读了。这是一本硬科幻。】',
            # 邮箱（trap 20 同款，保护）
            '有事请联系 support@example.com 反馈。',
        ]
        for line in prose:
            with self.subTest(line=line[:18]):
                self.assertEqual(cv.sweep_site_ad_phrases(line), line)


class TestBookTwoResidual(unittest.TestCase):
    """整书回归：book2 的 uu看书 / 模板 / 章节慢 残留归零。"""

    PROBES = ['uu看书', 'UU看书', '免费阅读', '章节内容慢', '为你提供最快']

    @unittest.skipUnless(BOOK_TWO_PASS.exists(), 'two_pass 测试书不存在')
    def test_book_two_probe_zero(self):
        db = AdWordDB()
        if SEED_DB.exists():
            db.load_from_file(str(SEED_DB))
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, 'out.txt')
            cv.clean_single_file_v2(
                str(BOOK_TWO_PASS), out, ad_db=db,
                enable_first_char_ad=False, enable_paragraph_check=False,
                min_ad_cluster=5, enable_toc_reorder=True,
                enable_scatter_sweep=True)
            with open(out, 'r', encoding='utf-8', errors='replace') as f:
                text = f.read()
        hits = {p: text.count(p) for p in self.PROBES if text.count(p)}
        self.assertEqual(hits, {}, 'book2 仍残留广告探针: %r' % hits)
        # 正文关键片段仍在（确认不是整行误删）
        self.assertIn('宁渊正待继续说些什么，外头忽然传来了', text)
        self.assertIn('有翡翠雪军团的士兵过来彬彬有礼地邀请道', text)


if __name__ == '__main__':
    unittest.main()
