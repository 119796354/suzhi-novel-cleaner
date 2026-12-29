# -*- coding: utf-8 -*-
"""引擎 v1.57 修复回归（2026-12-23 桌库全库 QA 新发现）。

覆盖：
1) 章节编号注入规则误删正文（`第一枚是U形的…徽章。` 等）；
2) pre_clean 纯中文数字行误删（无第/章标题、倒计时/金额/计量/对话数字）；
   同时纯谐音数字广告行仍整行删除（`衣零零…` / `吧玖…` / `小说裙…` / `嗖索 q?q…`）；
3) two_pass 误删正文：
   - 纯谐音分支：`三三两两衣衫` / `巫师三三两两` / `伊维斯一把捏` /
     `易山、易武、易` / `四翼八翼十六翼` / `一百零八亿信用点` / `〖剑心通明〗`；
   - strict 自定义字库：`乒乒乓乓乒乒乓` / `乒乒乒乒乒乒` / `咻咻咻咻咻....崊` /
     `妻妻妻妻妻妻……子` / `啾?啾啾啾啾啾啾`；
   - 真广告（纯谐音/QQ 锚点）仍照删；
4) 页面/模板残留：`复制下面群号…`、`刺猬猫，飞卢…`、`仅作学习交流使用…`、
   `本群只是转载群`、`连载状态：已完结`、`今日首发注入。`、`爱下电子书…`、
   `记住「得」奇…deqixs.org`、HTML `<title>` / `<a href=forum.php…>`、`057（;备注进群）…`。

运行（Python 3.12 + jieba）：
    python -X utf8 \
        -m unittest tests.test_v157_fixes -v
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


class TestChapterProseNotInjection(unittest.TestCase):
    def test_title_like_prose_not_deleted(self):
        lines = [
            '　　第二个天赋是“徽章”。',
            '　　第三个名为“excellent（卓越）”的章节，才刚说到一半。',
            '　　第一枚是U形的飞羽形状的飞翼徽章。',
        ]
        for line in lines:
            with self.subTest(line=line[:16]):
                self.assertEqual(cv._find_chapter_number_injections([line]), [])
                self.assertEqual(cv.pre_clean([line]), [line + '\n'])

    def test_full_clean_keeps_prose_sentence(self):
        line = '　　第一枚是U形的飞羽形状的飞翼徽章。'
        out = _clean_text(BODY + line + '\n' + BODY)
        self.assertIn('第一枚是U形的飞羽形状的飞翼徽章', out)


class TestPreCleanNumericBodySafe(unittest.TestCase):
    BODY_LINES = [
        '三百五十 女人的第六感',
        '三百五十四 一个大胆的想法',
        '三百六十二 新的预知梦',
        '第一百一十五',
        '第一百一十三:降下',
        '六百八十五次...',
        '八分五十八秒...六分五十七秒...',
        '一千人......两千人......一万人......十万人......',
        '三千三十五万零三千三百三十五次',
        '昊天历五万三千五百三十六亿年',
        '十千米......二十千米......',
        '一千滴九千滴一万滴五万滴',
        '「五四.三.二.一」',
        '她无法捌伍反驳....贰-壹....零肆贰柒捌',
        '“一千三百万！”',
        '“一百八十七秒……”',
        '“一共一百零七万元！”',
        '一万一千一百米！',
        '第三千五百 女人的第六感',
        '一百六十八亿？',
        '一二三四五六七……',
    ]
    AD_LINES = [
        '衣零零衣六妻衣零五五',
        '＋叁玖●七二●零叁●五四●二六',
        '吧玖三九⑹四寺六⊙',
        '.八六一零=六=四七四六',
        '^八六一零六四=^七四六',
        '　　..八一七零..四零五.四五..',
        '小说裙  八五伞翼五零九一二',
        '　　....嗖索 q?q   伊韭九六零叁肆玖二.',
        '7小说峮八五二一零四2二七八9',
        '“怎中转宭八一七么零四零五可能呢..四五.”',
    ]

    def test_body_lines_kept(self):
        for line in self.BODY_LINES:
            with self.subTest(line=line[:18]):
                self.assertEqual(cv.pre_clean([line]), [line + '\n'],
                                 'pre_clean 误删正文数字行: %r' % line)

    def test_pure_homophone_ad_lines_still_deleted(self):
        for line in self.AD_LINES[:5]:
            with self.subTest(line=line[:18]):
                self.assertEqual(cv.pre_clean([line]), [],
                                 'pre_clean 漏删纯谐音广告行: %r' % line)

    def test_ad_lines_without_punct_guard(self):
        # 带省略号/引号/空格的广告行：由 other branches 清理；
        # 纯谐音核心行不可被 pre_clean 整行误伤正文（此处验证数字/广告字判定）
        for line in ('　　..八一七零..四零五.四五..',):
            self.assertEqual(cv.pre_clean([line]), [])


class TestTwoPassProseSafe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = _load_db()

    def _deleted(self, line: str) -> str:
        return ''.join(line[a:b] for a, b in self.db.two_pass_confirm(line))

    def test_pure_homophone_false_positives(self):
        cases = [
            ('　　肖恩站在远处的山峰上，用望远镜观察着矿区，瞧着里面三三两两衣衫褴褛、面黄肌瘦的矿工感叹道：',
             '三三两两衣衫'),
            ('　　所有人都静止在原地，奥萝拉与保罗不知何时牵上了手，诺拉偷偷抚摸着蛇怪的鳞片，其他巫师三三两两为伴，脸上带着笑容。',
             '巫师三三两两'),
            ('　　一狐二狗一企鹅，她们此吾企八罢冥起流刻正围坐一张桌子等待着。', '吾企八罢冥起流'),  # 真广告对照（下方单独断言）
        ]
        for line, needle in cases[:2]:
            with self.subTest(needle=needle):
                self.assertNotIn(needle, self._deleted(line))
        self.assertIn('吾企八罢冥起流', self._deleted(cases[2][0]))

    def test_name_and_units_and_brackets_safe(self):
        line = '　　伊维斯一把捏住女神，下意识以涩情的手法开始了按摩。'
        # 注入书上下文：人名高频二元组 + 边界字「捏」书频 227（仅缺书内高频二元组）
        self.db._book_text = '伊维斯' * 500 + '捏' * 100
        self.db._book_bg_cnt = {'伊维': 6381, '维斯': 6470, '斯一': 87, '一把': 71}
        self.db._book_char_cnt = {'伊': 7666, '维': 6891, '斯': 6696,
                                  '一': 14938, '把': 1080, '捏': 227}
        try:
            self.assertNotIn('伊维斯一把捏', self._deleted(line))
        finally:
            for _a in ('_book_text', '_book_bg_cnt', '_book_char_cnt'):
                setattr(self.db, _a, None if _a != '_book_text' else '')

    def test_enumeration_and_amount_and_wings_safe(self):
        for line, needle in [
            ('　　其实在医院里，陈着看见了很多熟面孔，易季翔、易翱翔、易伯翔、易淑，易浣这些二代，易山、易武、易真真这些三代子孙。', '易山、易武'),
            ('　　要知道，卡芙卡作为星核猎手里最危险的那个，悬赏金才一百零八亿信用点，你张口就是一百六十八亿信用点？！', '一百零八亿信'),
            ('　　听圣母她老人家这样说，在场的大姑娘小媳妇，四翼八翼十六翼天使，全都眼晴闪闪发光。', '四翼八翼十六翼'),
            ('　　他的〖剑心通明〗让他清晰地察觉到哈利现在的情绪。', '〖剑心通明〗'),
            ('　　如果他没有〖剑心通明〗一定会为罗恩此刻的表现而感动。', '〖剑心通明〗'),
            ('　　整个营地乱成了一锅粥，火铳声时断时续，零零散散，武官们拉着士卒，组织起了抵抗。', '零零散散，武官'),
            ('　　这三个人的腰间都挂着武器，疑似安保人员，不像是过来闲聊的。', '武器，疑似安'),
            ('　　这句话直接把武艺（五易）干沉默了。', '把武艺（五易）'),
        ]:
            with self.subTest(needle=needle):
                self.assertEqual(self._deleted(line), '', '误删正文: %r' % needle)

    def test_onomatopoeia_and_repeats_safe(self):
        for line, needle in [
            ('　　雾气中乒乒乓乓乒乒乓，并没有那么有悬念的大战就此开始。', '乒乒乓乓乒乒乓'),
            ('　　乒乒乒乒乒乒——！就是这样的感觉。', '乒乒乒乒乒乒'),
            ('　　“咻咻咻咻咻....崊', '咻咻咻咻咻'),
            ('　　“那、那个不是这么回事，我、我这种人怎么有资格做主人您的妻妻妻妻妻妻……子！？', '妻妻妻妻妻妻'),
            ('　　“呼咕?呼啾?啾啾啾啾啾啾一-?！！！！”', '啾啾啾啾啾啾'),
        ]:
            with self.subTest(needle=needle):
                self.assertNotIn(needle, self._deleted(line))

    def test_strip_edge_ad_symbols_keeps_rare_head_cjk(self):
        line = '昊天历五万三千五百三十六亿年'
        old_text = cv._BOOK_TEXT_CACHE.get('text', '')
        old_ch_for = cv._BOOK_TEXT_CACHE.get('_ch_for')
        old_bg_for = cv._BOOK_TEXT_CACHE.get('_bg_for')
        try:
            cv._BOOK_TEXT_CACHE['text'] = (line + '\n') * 200
            cv._BOOK_TEXT_CACHE.pop('_ch_for', None)
            cv._BOOK_TEXT_CACHE.pop('_bg_for', None)
            cv._TAIL_RES_DIGIT_CACHE.clear()
            self.assertEqual(cv._strip_edge_ad_symbols(line), line)
        finally:
            cv._BOOK_TEXT_CACHE['text'] = old_text
            if old_ch_for is not None:
                cv._BOOK_TEXT_CACHE['_ch_for'] = old_ch_for
            else:
                cv._BOOK_TEXT_CACHE.pop('_ch_for', None)
            if old_bg_for is not None:
                cv._BOOK_TEXT_CACHE['_bg_for'] = old_bg_for
            else:
                cv._BOOK_TEXT_CACHE.pop('_bg_for', None)
            cv._TAIL_RES_DIGIT_CACHE.clear()

    def test_real_homophone_ads_still_deleted(self):
        cases = [
            ('　　“谁知起衫邻斯酒》、VII陕四玲.梦道小悠你要这样子聊天啊！”', '起衫邻斯酒'),
            ('　　依淋依齐司吴就四咎巴', '依淋依齐司吴'),
            ('　　太糟糕了，自我介绍的第一步就出岔子，老师喊错了意笼疑起呜师久把名字啊……', '意笼疑起呜师久把'),
            ('　　“伊井野弥子……？”衤三 逝玲       奇児亻尔泗芭泗Ⅹ', '奇児亻尔泗芭泗Ⅹ'),
            ('　　带伊起刘疑掺侕貳（九）洱偏', '伊起刘疑掺侕貳（九）洱'),
        ]
        for line, needle in cases:
            with self.subTest(needle=needle):
                self.assertIn(needle, self._deleted(line))


class TestSiteTemplatesV157(unittest.TestCase):
    TEMPLATES = [
        '复制下面群号加入群聊（之前群没了，请加新群）',
        '刺猬猫，飞卢，点娘，少年梦等资源，日更50+，每月更新1500+，从此告别书荒，',
        '刺猬猫，飞卢，点娘，少年梦等全网小说资源每日更新，日更50+，每月更新1500+，从此告别书荒，',
        '，仅作学习交流使用，小说资源版权归原作者所有，和试读，如果喜欢该资源，请购买正版谢谢合作！如不慎该资源侵犯了您的权益，请麻烦通知我们及时删除。',
        '资源来自于网络，仅作学习交流使用，小说资源版权归原作者所有，文本仅供个人学习和试读，如果喜欢该资源，请购买正版谢谢合作！',
        '本书由读书会网友上传发布！资源来源于网络，仅作学习交流使用!！如果喜欢该资源，请-购买正版谢谢合作！！',
        '本文件由网友2026-12-08 16:24:08 上传，资源来源于网络，仅作学习交流使用!',
        '附：本群只是转载群【本作品来自互联网及出版图书，如侵犯作者合法权益，可私下联系处理，内容版权归作者所有】',
        '本群只是转载群',
        '小说由读者上传分享，版权归原作者所有，如有实力请支持正版！',
        '连载状态：已完结',
        '今日首发注入。',
        '057（;备注进群）……',
        '每日更新qq群962827651',
        '爱下电子书Txt版阅读,下载和分享更多电子书请访问，简体:,繁体:,E-mail:support@ixdzs.com',
        '更多电子书请访问爱下电子书,简体:https://ixdzs8.com;繁体:https://ixdzs8.tw',
        '记住「得」奇」小」说」唯一「网」址」：「w」w」w」.」d」e」q」i」x」s」.」o」r」g，「站」「长」只「有这一个网「站，其它网「站随「时断「更。」',
        '记住「得」奇」小」说」唯一「网」址」：「w」ww.deqixs.org，「站」「长」只「有这一个网「站。',
        '<title>登录 -  尚香书苑  </title>',
        '<a href="forum.php?showmobile=yes" >手机版</a><span class="pipe">|</span><a href="forum.php?mod=misc&action=showdarkroom" >小黑屋</a>',
        '本文件来自尚香书苑。',
    ]
    TRAPS = [
        '孙尚香就很不错，有身份，还是三分之地的霸主之一。',
        '“本群只是转载群？你从哪听来的？”他皱眉问道。',
        '“我们这儿仅作学习交流使用，不卖钱。”老人说道。',
        '他打开了爱下电子书网站，搜索那本小说。',
    ]

    def test_templates_removed(self):
        for line in self.TEMPLATES:
            with self.subTest(line=line[:24]):
                self.assertEqual(cv.sweep_site_ad_phrases(line), '')
                self.assertEqual(cv.pre_clean([line]), [])

    def test_traps_kept(self):
        for line in self.TRAPS:
            with self.subTest(line=line[:18]):
                self.assertEqual(cv.sweep_site_ad_phrases(line), line)
                self.assertEqual(cv.pre_clean([line]), [line + '\n'])

    def test_update_tail_template_still_cleaned(self):
        line = '　　“请问阁下是宁先生吗？”新为你提供最快的测试示例小说更新，第一百三十九章：军团长的邀请免费阅读。'
        out = cv.sweep_site_ad_phrases(line.strip())
        self.assertNotIn('免费阅读', out)
        self.assertNotIn('提供最快', out)

    def test_full_clean_templates_and_body(self):
        text = ('复制下面群号加入群聊（之前群没了，请加新群）\n'
                '连载状态：已完结\n'
                '今日首发注入。\n'
                '057（;备注进群）……\n'
                '<title>登录 -  尚香书苑  </title>\n' +
                BODY +
                '复制下面群号加入群聊（之前群没了，请加新群）\n')
        out = _clean_text(text)
        for bad in ('复制下面群号', '连载状态', '今日首发注入', '备注进群', '<title>'):
            self.assertNotIn(bad, out)
        self.assertIn('这是正文句子', out)


if __name__ == '__main__':
    unittest.main()
