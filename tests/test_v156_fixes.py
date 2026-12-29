# -*- coding: utf-8 -*-
"""引擎 v1.56 修复回归（2026-12-23 桌库 QA 新发现）。

1) `开学第二周的周四便是教师节了` 被章节编号注入规则误删正文 → 必须保留；
   真正的章节编号注入（`第三百一十六[广告]章`）仍要清洗；
2) 标题行内水印块不得吃掉中文章号（`第八百六十九章 她冷眼旁观峮…` → `第章` 回归）；
3) `本文件来自尚香书苑。` 页首/页尾水印整行清除，正文里的「孙尚香」不动；
4) 苍灵小说群模板/残片整行清除，正文提及「苍灵」不动；
5) 作者后记里的 `群号：852141937` 行内移除，其余正文保留。

运行（Python 3.12 + jieba）：
    python -X utf8 \
        -m unittest tests.test_v156_fixes -v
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


def _load_db() -> AdWordDB:
    db = AdWordDB()
    if SEED_DB.exists():
        db.load_from_file(str(SEED_DB))
    return db


def _clean_text(text: str) -> str:
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, 'in.txt')
        out = os.path.join(td, 'out.txt')
        old = cv._ad_db_path
        cv._ad_db_path = lambda: os.path.join(td, 'ad_word_db.json')
        try:
            with open(src, 'w', encoding='utf-8') as fh:
                fh.write(text)
            cv.clean_single_file_v2(
                src, out, ad_db=_load_db(),
                enable_first_char_ad=False, enable_paragraph_check=False,
                min_ad_cluster=5, enable_toc_reorder=True,
                enable_scatter_sweep=True)
            with open(out, 'r', encoding='utf-8', errors='replace') as fh:
                return fh.read()
        finally:
            cv._ad_db_path = old


BODY = ('\u3000\u3000这是正文句子，用来撑住上下文，足够长不会被当成短行过滤掉。\n' * 8)


class TestChapterInjectionProseUntouched(unittest.TestCase):
    def test_false_positive_line_not_matched(self):
        line = '开学第二周的周四便是教师节了，除了后黑板要出一个节日相关的黑板报外，班级里关于要不要给老师们送花也有争论。'
        self.assertEqual(cv._find_chapter_number_injections([line]), [])
        out = _clean_text(BODY + line + '\n' + BODY)
        self.assertIn('开学第二周的周四便是教师节了', out)
        self.assertNotIn('开学第二节了', out)

    def test_real_chapter_number_injections_still_cleaned(self):
        cases = [
            ('初次的爱恋：第三百一十六箘疑铃意祁肆武诌紦章 玛丽安的蜘蛛肉汤',
             '箘疑铃意祁肆武诌紦'),
            ('第一百一十吆O1奇死物<韭斯揪+坝三章 喵梦亲的野心。',
             '吆O1奇死物<韭斯揪+坝'),
            ('第一祁貳san霖 肆久 VI I山事百四十七章 争取祥子的抚养权。',
             '祁貳san霖 肆久 VI I山事'),
            ('正文 第一百[广告]二章 标题', '[广告]'),
            ('番外：第一百[广告]二章 标题', '[广告]'),
        ]
        for line, payload in cases:
            with self.subTest(line=line[:24]):
                dels = cv._find_chapter_number_injections([line])
                self.assertTrue(dels, line)
                self.assertEqual(dels[0]['type'], 'chapter_number')
                self.assertEqual(dels[0]['deleted_text'], payload)


class TestChapterNumberSurvivesWatermarkBlock(unittest.TestCase):
    TITLE = '第八百六十九章 她冷眼旁观峮·引〇νІІ𝚷扒思弃死物硫全场乱'

    def test_strip_wm_block_keeps_chapter_number(self):
        out, deleted = cv._strip_wm_block(self.TITLE)
        self.assertFalse(deleted)
        self.assertTrue(out.startswith('第八百六十九章'), repr(out))

    def test_full_clean_keeps_chapter_number(self):
        out = _clean_text(BODY + self.TITLE + '\n' + BODY)
        self.assertNotIn('第章', out)
        chapter_lines = [ln for ln in out.split('\n') if '她冷眼旁观' in ln]
        self.assertTrue(chapter_lines, out[:500])
        self.assertTrue(chapter_lines[0].startswith('第八百六十九章'), chapter_lines[0])
        self.assertIn('她冷眼旁观', chapter_lines[0])


class TestHangshangWatermark(unittest.TestCase):
    def test_watermark_line_removed_prose_kept(self):
        self.assertEqual(cv.sweep_site_ad_phrases('本文件来自尚香书苑。'), '')
        self.assertEqual(cv.sweep_site_ad_phrases('本文件来自尚香书苑'), '')
        prose = '孙尚香就很不错，有身份，还是三分之地的霸主之一。'
        self.assertEqual(cv.sweep_site_ad_phrases(prose), prose)

    def test_full_clean_removes_header_footer_keeps_sunshangxiang(self):
        text = ('本文件来自尚香书苑。\n' + BODY +
                '孙尚香就很不错，有身份，还是三分之地的霸主之一。\n' +
                BODY + '本文件来自尚香书苑。\n')
        out = _clean_text(text)
        self.assertNotIn('本文件来自尚香书苑', out)
        self.assertIn('孙尚香就很不错', out)


class TestCanglingTemplates(unittest.TestCase):
    LINES = [
        '每日更新来自苍灵小说群',
        '苍灵小说群99 62 72 688',
        '苍灵小说群二群酒气45三22零五',
        '苍灵中转3群102 2 83 09 28',
        '每日更新小说欢迎加入QQ群(看群简介备注入群)',
        '月群免费找书',
        '入群加『苍灵』 小说群99 62 72 688中转3群102 2 83 09 28————————',
        '入群加群————————',
        '文本不得用于任何非法及商业用途。任何基于此文本行使盈利和非法行为均与制作者无关。',
    ]

    def test_sweep_removes_templates(self):
        for line in self.LINES:
            with self.subTest(line=line[:24]):
                self.assertEqual(cv.sweep_site_ad_phrases(line), '', line)

    def test_prose_mentioning_cangling_kept(self):
        prose = '苍灵是这座城的守护神，每年春天人们都会来祭拜。'
        self.assertEqual(cv.sweep_site_ad_phrases(prose), prose)
        self.assertIn(prose, cv.pre_clean([prose + '\n'])[0])

    def test_full_clean_no_cangling_residue(self):
        text = '\n'.join(self.LINES) + '\n《测试书名》\n作者：测试\n' + BODY
        out = _clean_text(text)
        for needle in ('二群酒气', '欢迎加入QQ群', '月群免费找书', '入群加群', '苍灵小说群', '文本不得用于'):
            self.assertNotIn(needle, out, needle)
        self.assertIn('《测试书名》', out)


class TestInlineGroupNumber(unittest.TestCase):
    def test_inline_group_number_stripped(self):
        line = '最后因为没有间贴和评论，放个二群的群号吧，想吐槽的可以进群，群号：852141937'
        out = cv.sweep_site_ad_phrases(line)
        self.assertNotIn('852141937', out)
        self.assertIn('最后因为没有间贴和评论', out)
        # 讨论书友群但无号码的正文不动（既有安全口径）
        prose = '另外作者建立了个书友群，欢迎任何人加入一起玩啊！'
        self.assertEqual(cv.sweep_site_ad_phrases(prose), prose)


class TestPaginationAndSiteTemplates(unittest.TestCase):
    PAGES = [
        '本小章还未完，请点击下一页继续阅读后面精彩内容！',
        '本小章还未完，请点击下一页继续后面精彩内容！',
        '这章没有结束，请点击下一页继续阅读！',
        '这章没有结束，请点击下一页继续！',
        '小主，这个章节后面还有哦，请点击下一页继续，后面更精彩！',
        '小主，这个章节后面还有哦，请点击下一页继续阅读，后面更精彩！',
    ]

    def test_pagination_lines_removed(self):
        for line in self.PAGES:
            with self.subTest(line=line[:12]):
                self.assertEqual(cv.sweep_site_ad_phrases(line), '', line)
                self.assertEqual(cv.pre_clean(['\u3000\u3000' + line + '\n']), [])
        text = ('\u3000\u3000正文第一段，足够长不会被当成广告。\n' +
                '\u3000\u3000' + self.PAGES[0] + '\n' +
                '\u3000\u3000正文第二段，足够长不会被当成广告。\n' +
                self.PAGES[3] + '\n')
        out = _clean_text(text)
        self.assertNotIn('请点击下一页', out)
        self.assertIn('正文第二段', out)
        # `正在阅读：第97章：…，最新章节尽在。` 前 5 字含 `第…章`，旧流程被章节标题
        # 保护跳过而漏删；必须整行删除且不影响真正的章节标题
        nav = '\u3000\u3000正在阅读：第97章：洗手间的安抚（求月票），最新章节尽在。'
        text2 = (BODY + nav + '\n' + BODY + '第97章 真正的章节标题\n' + BODY)
        out2 = _clean_text(text2)
        self.assertNotIn('正在阅读', out2)
        self.assertIn('第97章 真正的章节标题', out2)

    def test_feilu_netdisk_and_group_templates(self):
        tail = '最新飞卢天榜热门书+收集全网飞卢，刺猬猫小说资源，汇聚成的超大网盘（一万本以上）'
        self.assertEqual(cv.sweep_site_ad_phrases('　　' + tail), '')
        self.assertEqual(cv.sweep_site_ad_phrases('梅开二度。　　' + tail), '梅开二度。')
        group = '　　' + '永久免费入群，入群赠送网盘资源，可通过中转QQ群号：954220372，获得新群群号。'
        self.assertEqual(cv.sweep_site_ad_phrases(group), '')
        for line in (
            '作者「N狐N」推荐阅读《示例小说甲》使用「人人书库」PP，下载安装。',
            '在「人人书库」PP上可阅读《示例小说甲》无GG的最新更新章节，超一百万书籍全部免费阅读。即可访问PP官网',
            '已满或搜不到请换个群号，后续更新请加内群',
            '1群群号：493579553',
            '1群群号：4935 79553',
        ):
            with self.subTest(line=line[:20]):
                self.assertEqual(cv.sweep_site_ad_phrases(line), '', line)
        text = ('\u3000\u3000' + tail + '\n' + group + '\n' +
                '梅开二度。　　' + tail + '\n' + BODY)
        out = _clean_text(text)
        self.assertNotIn('飞卢天榜', out)
        self.assertNotIn('永久免费入群', out)
        self.assertIn('梅开二度。', out)


class TestRenrenAndUpdateTemplates(unittest.TestCase):
    def test_renren_templates_removed_inline_keeps_prose(self):
        cases = {
            '它一边走，作者“无常马”推荐阅读《邪神之影》使用“人人书库”APP，访问www.renrenshuku.com下载安装。尾巴一边左摇右晃':
                '它一边走，尾巴一边左摇右晃',
            '“怎么样了？在“人人书库”APP上可阅读《示例小说乙》无广告的最新更新章节，超一百万书籍全部免费阅读。renrenshuku.com人人书库的全拼.com即可访问APP官网”陈默走了过去问。':
                '“怎么样了？”陈默走了过去问。',
            '如此说罢，梓郁又随意打了个响指，在“人人书库”上可阅读《女训练家风味品鉴指南》无广告的最新更新章节，超一百万书籍全部免费阅读。.人人书库的全拼.即可访问官网莉莉艾和祥子立马就消失了。':
                '如此说罢，梓郁又随意打了个响指，莉莉艾和祥子立马就消失了。',
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw[:18]):
                self.assertEqual(cv.sweep_site_ad_phrases(raw), expected)
        self.assertEqual(cv.sweep_site_ad_phrases(
            '便利店的恶役先生来自“人人书库”免费看书APP，百度搜索“人人书库”下载安装安卓APP，便利店的恶役先生最新章节随便看！'), '')

    def test_update_and_nav_templates(self):
        for line in (
            '??.???更新最快，精彩不停',
            '??????5?? 5??.??????更新最快，精彩不停',
            '???.??m提供最快更新',
            '提供最快更新',
            '正在阅读：第97章：洗手间的安抚（求月票），最新章节尽在。',
            '记住首发网站域名??????????.??????',
            '诚邀读者朋友加入，打开微信之后，在通讯簿查找公众号，输入账号之后即可添加。',
        ):
            with self.subTest(line=line[:18]):
                self.assertEqual(cv.sweep_site_ad_phrases(line), '', line)
        out = _clean_text('\u3000\u3000' + '??.???更新最快，精彩不停' + '\n' + BODY)
        self.assertNotIn('精彩不停', out)
        self.assertIn('这是正文句子', out)

    def test_homophone_group_number_in_author_line(self):
        line = '写的我有点心酸，今天没什么话想说，书群号码：六衣叁巴衣衣耳耳漆'
        out = cv.sweep_site_ad_phrases(line)
        self.assertNotIn('六衣叁巴衣衣耳耳漆', out)
        self.assertIn('写的我有点心酸', out)
        # 文字引用（不是群号）不动
        self.assertEqual(cv.sweep_site_ad_phrases('群号：在简介里'), '群号：在简介里')
        self.assertEqual(cv.sweep_site_ad_phrases('种群：哺乳动物是地球上分布最广的动物类群。'),
                         '种群：哺乳动物是地球上分布最广的动物类群。')


class TestOnomatopoeiaPreserved(unittest.TestCase):
    def test_repeated_sound_line_not_deleted(self):
        db = _load_db()
        self.assertEqual(db.two_pass_confirm('　　咻！咻！咻！咻！咻......'), [])
        self.assertEqual(db.two_pass_confirm('　　哈哈哈！'), [])
        text = (BODY + '\u3000\u3000咻！咻！咻！咻！咻......\n' + BODY)
        out = _clean_text(text)
        self.assertIn('咻！咻！咻！咻！咻', out)

    def test_real_ad_still_deleted(self):
        db = _load_db()
        line = '\u3000\u3000加群san852104278，一起看小说'
        self.assertTrue(db.two_pass_confirm(line), line)


class TestInjectedIndentedChapterTitles(unittest.TestCase):
    def test_indented_injected_titles_restore_number(self):
        cases = [
            ('　　第四百（ 备用2群三十八章 想要帮你8939们64460）', '第四百三十八章'),
            ('　　第二百一十君羊8521四章     六星龙前来救援04278', '第二百一十四章'),
        ]
        for raw, expected in cases:
            with self.subTest(raw=raw[:16]):
                out = _clean_text(BODY + raw + '\n' + BODY)
                lines = [ln.strip() for ln in out.split('\n') if '章' in ln]
                self.assertTrue(any(ln.startswith(expected) for ln in lines),
                                (expected, lines[:5]))
                self.assertNotIn('第章', out)
                self.assertNotIn('备用2群', out)
                self.assertNotIn('君羊', out)


if __name__ == '__main__':
    unittest.main()
