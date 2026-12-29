# -*- coding: utf-8 -*-
"""引擎 v1.58 修复回归（全库 QA 复核轮）。"""
import sys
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


class TestPreCleanV158(unittest.TestCase):
    def test_normal_number_dialogue_kept(self):
        lines = [
            '“一年4.8万，十年48万，二十年也才96万。”',
            '周一，1100多万。周二，1210多万。周三，1250万。周四，1380万……',
            '“九九八十一……三九……啊不……81乘9……九……八 九七十二……729！”',
            '142杏的地狱二十四小时',
            '帮爷爷叁71奶奶7贰九干活...11九.....',
            '恶梦的二十七祖No.13',
            '这么骂她.一00一六....七105五..',
            '1千9，1千9百5，2千，2千零五十....',
            '【霸皇十二剑（剑一）】：7500/10000（入门）；',
            '成绩：1530（十五胜—三平—零负）',
            '零阶17%……零阶18%……',
            '售贰壹价：200零肆贰柒捌0进化点！',
            '（一）（二）（三）（四）（五）',
            '【一】【二】【三】【四】【五】',
        ]
        for line in lines:
            with self.subTest(line=line[:24]):
                self.assertEqual(cv.pre_clean([line]), [line + '\n'])

    def test_circled_dialogue_and_title_kept(self):
        lines = [
            '“我选①，我选①！”',
            '安⒐七六⒊!⒋⒈0澜：“？”',
            '至于落Ⅱ镹⑺⑹jіu①Ⅲbɑ溜败？',
            '66洱]壹 伞wu起九硫⒊②$5.柳神医',
        ]
        for line in lines:
            with self.subTest(line=line[:20]):
                self.assertTrue(cv.pre_clean([line]))

    def test_noisy_chapter_titles_kept(self):
        lines = [
            '第一千七百零JIaＯＬiＵＱｕN：8∑/576＂※634＆¤42三章是幸存者',
            '第四千四⒐□◇⒋⒏⒉⒋¨″⒊☆⒊～０⒌肿＠♂zｈｕaNＱｕn:百二十八章求救信号',
            '74.多一个不多⑵酒VII⒍究尹3',
            '第二千八百七搜¤％索‰',
            '第二千八百六蒐',
            '３第九百七十八章尴尬一笑',
            '０第一千零九十一章幸存者',
            '泤第十一章重生',
        ]
        for line in lines:
            with self.subTest(line=line[:20]):
                self.assertTrue(cv.pre_clean([line]), line)

    def test_watermark_prefix_suffix_only_stripped(self):
        cases = [
            ('千早爱音笑嘻嘻地调侃道灵[梦)首+发。', '千早爱音笑嘻嘻地调侃道'),
            ('眼下已经是没有办法的办法了君 .羊 号jiu qi wu liu san e;r ]si yi lin*g……',
             '眼下已经是没有办法的办法了'),
            ('首~发?嗤！', '嗤！'),
        ]
        for line, want in cases:
            with self.subTest(line=line[:20]):
                out = cv.pre_clean([line])
                self.assertTrue(out, line)
                self.assertIn(want, out[0])

    def test_real_templates_still_removed(self):
        lines = [
            '057（备注进群）！',
            '连载状态已完结',
            '资源来自网络，仅作学习交流使用，版权归原作者所有。',
            '每日更新Q群962827651',
            '今日首发注入！',
            '刺猬猫、飞卢、点娘、少年梦等全网小说资源每日更新，日更50+，每月更新1500+，从此告别书荒，',
            '本书仅供交流学习使用,版权归原作者和出版社所有,如果喜欢,请支持正版。',
        ]
        for line in lines:
            with self.subTest(line=line[:24]):
                self.assertEqual(cv.sweep_site_ad_phrases(line), '')
                self.assertEqual(cv.pre_clean([line]), [])
        for line in ('衣零零衣六妻衣零五五', '....嗖索 q?q   伊韭九六零叁肆玖二.'):
            with self.subTest(line=line[:24]):
                self.assertEqual(cv.pre_clean([line]), [])

    def test_template_guard_not_eating_prose(self):
        cases = [
            '仅作学习交流使用，这句话被印在每本书的扉页上。',
            '连载状态：已完结。他盯着屏幕上的这几个字发了很久的呆。',
            '本群只是转载群？你从哪听来的？他皱眉问道。',
            '「记住，网络上（Internet）的东西不能全信。」他说道。',
            '「站长，我们的comic网站上线了！」她兴奋地说。',
            '「记住，上网不要随便输入www开头的网址。」',
            '这章没有结束，他顺手点开了下一页。',
            '本小章还未完，他翻到下一页继续看。',
            '用手机看书，当然是本地缓存提供最快！',
            '他一边看书一边念叨着5G提供最快。',
            '她很爱吃棉花糖，尤其喜欢草莓味。',
            '这个软件更新好快，界面也很清爽。',
            '更多精彩内容，请见下回分解。',
            '“shit，shit，why？why？？”',
            '　　“shit，shit，why？why？？”',
        ]
        for line in cases:
            with self.subTest(line=line[:22]):
                self.assertEqual(cv.sweep_site_ad_phrases(line), line)
                self.assertEqual(cv.pre_clean([line]), [line + '\n'])

    def test_html_prose_kept_ui_removed(self):
        line = '<p>这是正文段落，不能被删。</p>'
        self.assertEqual(cv.sweep_site_ad_phrases(line), '这是正文段落，不能被删。')
        self.assertEqual(cv.pre_clean([line]), ['这是正文段落，不能被删。\n'])
        ui = '　　<em id="returnmessage3_Laj8X">找回密码</em>'
        self.assertEqual(cv.sweep_site_ad_phrases(ui), '')
        self.assertEqual(cv.pre_clean([ui]), [])
        ifr = '<iframesandbox="allow-top-navigationallow-scripts"id="amzn_assoc_ad_0"style="border:none"src="https://rcm-on-/e/cm?t=69shuba-20">'
        self.assertEqual(cv.sweep_site_ad_phrases(ifr), '')
        self.assertEqual(cv.pre_clean([ifr]), [])


class TestSiteResidualV158(unittest.TestCase):
    WHOLE = [
        '??9提供最快', '????????.??????提供最快',
        '菠萝包、刺猬猫，次元姬全网小说资源共享',
        '（每日资源更新；分享图书，游戏，包含后续更新。）',
        '（免费找书）', '进群就是最诚实的告白', 'tg链接：https://t.me/xiaoshuonovel',
        '备注进群', '『读书会』备用域名', '读书会论坛：',
        '来源：速读谷', '网址：', '更多精彩小说，请访问：速读谷',
        '必应搜：德齐小说网，查看本书！本章节首发德齐小说网！',
        '请牢记 速 读 谷 首发看书不迷路哦！',
        '最新小说在六⊥9⊥⊥书吧首发！',
        '【记住全网最快小说站 就来 ，????????????.??????超方便 】',
        '喜欢众仙俯首请大家收藏：()众仙俯首书海阁网更新速度全网最快。',
        '百度搜索更新最快的小说站！',
        '最⊥新⊥小⊥说⊥在⊥六⊥9⊥⊥书⊥⊥吧⊥⊥首⊥⊥发！',
        '小说网友请提示:长时间阅读请注意眼睛的休息。推荐阅读：',
        '无错版本在69书吧读！6=9+书_吧首发本小说。',
        '搜索书旗吧，看更新最快的书！',
        '最快更新，阅读请。', '上一章←章节列表→下一章加入书签',
        '[记住网址三五]', '[本站更换新域名.首字母，以前注册的账号依然可以使用]',
        '本站访问地址任意搜索引擎内输入:即可访问!',
        '纯文字在线阅读本站域名手机同步阅读请访问',
        '本书首发来自，第一时间看正版内容！',
        '最快更新无错小说阅读，请访问请收藏本站阅读最新小说!',
        'http:..永久网址，请牢记！', '..为你提供jing彩热门小说免费阅读！',
        '手机小说免费阅读器上线咯！超百万小说免费随便看',
        '作者为您推荐一款免费小说手机客户端,大量下载离线阅读',
        '++本站重要通知：本站的免费小说app',
        '本小说手机移动端首发地址：', '章节更新最快', 'txt小说下载/',
        '[海棠书屋.info]', '[海棠书屋]', '[龙腾小说网]', '[txt小说]',
        '~搜搜篮色，即可全文阅读后面章节', '手机请访问：m..(..)',
        '请到999wx,手机同步阅读请访问j999w,清爽无广告。敬请记住我们最新999w',
        '请百度搜索【999文學网】，页面简洁，更新更快，请牢记我们的地址：○m',
        '｀｀し【鳳\\/凰\\/更新快请搜索//ia/u///】',
        '咸鱼木子书屋，QQ 更新群  搜索器 /MUZISHUWEU',
        '可爱的分割线：QQ更新', '飞机更新',
        '更多乡村言情流行加公众号syzjxs2阅读速度更快',
        '水印广告测试水印广告测试',
    ]

    def test_whole_line_residual_templates_removed(self):
        for line in self.WHOLE:
            with self.subTest(line=line[:24]):
                self.assertEqual(cv.sweep_site_ad_phrases(line), '')
                self.assertEqual(cv.pre_clean([line]), [])

    def test_inline_residuals_strip_and_keep_body(self):
        cases = [
            ('见苏离都没有14!40$48&（备注进群）理会自己，甚至是一副完全不在意他的表情。',
             '见苏离都没有理会自己，甚至是一副完全不在意他的表情。'),
            ('他就算现在开057（备注进群）启阵法毁掉这里。', '他就算现在开启阵法毁掉这里。'),
            ('看这个杀人不找书群￡ˇ：耙｝·◎陆∠〃三｛∵丝司2眨眼的恶魔越来越近，不由得声音发颤。',
             '看这个杀人不眨眼的恶魔越来越近，不由得声音发颤。'),
            ('杨恒抽出已首，转身又砍倒几个企图攻击他的丧尸，然后背起找书群↑：杨浩文的遗体，继续朝村子深处走去。',
             '杨恒抽出已首，转身又砍倒几个企图攻击他的丧尸，然后背起杨浩文的遗体，继续朝村子深处走去。'),
            ('爸，谢谢您关心，这几天的训练，我的伤势已经痊愈了。杨恒微微一笑，淡淡的找书群＄→：说道。',
             '爸，谢谢您关心，这几天的训练，我的伤势已经痊愈了。杨恒微微一笑，淡淡的说道。'),
            ('收藏，轻松访问猫扑小说，畅读《示例小说乙》等万千好书。', ''),
            ('但她的身体不会骗人，独家！有理想的粽子专访及《示例小说乙》创作幕后，仅限猫扑小说。',
             '但她的身体不会骗人，独家！'),
            ('林[海棠书屋.info]白看着花青海说道。', '林白看着花青海说道。'),
            ('“将话说清楚[龙腾小说网]！”', '“将话说清楚！”'),
            ('独孤[txt小说]云直接发出了邀请', '独孤云直接发出了邀请'),
            ('…费某应该将你等当场灭杀。第一时间更新但此时费某心情不错…',
             '…费某应该将你等当场灭杀。但此时费某心情不错…'),
            ('长崎素灵梦 首发世的笑容真实了几分。', '长崎素世的笑容真实了几分。'),
            ('…结果却被反运用到灵*,梦-^首发自己身上……', '…结果却被反运用到自己身上……'),
            ('那徐州和青州就不好办了。&&最新章节百度搜索：笔趣阁&&', '那徐州和青州就不好办了。'),
        ]
        for line, want in cases:
            with self.subTest(line=line[:22]):
                self.assertEqual(cv.sweep_site_ad_phrases(line), want)
                self.assertEqual(cv.pre_clean([line]), ([want + '\n'] if want else []))

    def test_mopbook_promos_strip_keep_dialogue(self):
        want_empty = [
            '作者有理想的粽子亲推：希望您在猫扑小说享受《示例小说乙》的故事。',
            '猫扑小说读者票选最佳衍生同人作品，《示例小说乙》名列前茅！',
            '跟随有理想的粽子的笔触，在猫扑小说上共赴《示例小说乙》的冒险。',
            '作者有理想的粽子携《示例小说乙》在猫扑小说等你。',
            '欢迎来到猫扑小说，海量小说等您探索！',
            '猫扑小说，翻开下一页，就是另一个世界。',
            '猫扑小说，总有一个故事，在等你翻开。',
            '猫扑小说 - 专注提供最舒适的阅读体验。',
            '有理想的粽子说：欢迎到猫扑小说阅读本书！',
        ]
        for line in want_empty:
            with self.subTest(line=line[:20]):
                self.assertEqual(cv.sweep_site_ad_phrases(line), '')
                self.assertEqual(cv.pre_clean([line]), [])
        line = '宫本由美由美摆了摆手，“酸是酸，欢迎来到猫扑小说，海量小说等您探索！但不是腿的问题。我总觉得脑子不太好使。”'
        want = '宫本由美由美摆了摆手，“酸是酸，但不是腿的问题。我总觉得脑子不太好使。”'
        self.assertEqual(cv.sweep_site_ad_phrases(line), want)
        self.assertEqual(cv.pre_clean([line]), [want + '\n'])
        emb = '“陈默。作者有理想的粽子携《示例小说乙》在猫扑小说等你。码头上那家便利店的店长。我怀疑他非法经营。”'
        self.assertIn('码头上那家便利店的店长', cv.sweep_site_ad_phrases(emb))

    def test_old_site_inline_and_wechat(self):
        cases = [
            ('这让林白感到一丝惊诧，同时也有[笔趣岛]一丝心惊胆战。', '这让林白感到一丝惊诧，同时也有一丝心惊胆战。'),
            ('看着手中翠绿火焰，秦凤鸣心中却是欢喜非常。请使用http:..访问本站。融焱诀中曾有明言。',
             '看着手中翠绿火焰，秦凤鸣心中却是欢喜非常。融焱诀中曾有明言。'),
            ('二人并不着急，以化婴修士的普通遁速向着传送门所在方向飞遁。[本站更换新域名.首字母，以前注册的账号依然可以使用]',
             '二人并不着急，以化婴修士的普通遁速向着传送门所在方向飞遁。'),
            ('仅仅盏茶时间，司马博方圆二三十里的精纯灵气，就已然被波及调动了。txt小说下载/',
             '仅仅盏茶时间，司马博方圆二三十里的精纯灵气，就已然被波及调动了。'),
            ('说到白博士，现场的人都变得格外的激动，他们并始看着周围的地方。，最快更新九龙归一诀！',
             '说到白博士，现场的人都变得格外的激动，他们并始看着周围的地方。'),
            ('她的身体往后仰，一只手撑着料理台，猫扑小说读者票选最佳衍生同人作品，《示例小说乙》名列前茅！另一只手不自觉地按住了陈默的后脑勺。',
             '她的身体往后仰，一只手撑着料理台另一只手不自觉地按住了陈默的后脑勺。'),
        ]
        for line, want in cases:
            with self.subTest(line=line[:20]):
                self.assertEqual(cv.sweep_site_ad_phrases(line), want)
                self.assertEqual(cv.pre_clean([line]), [want + '\n'])
        for line in (
                '大家好，我们公众.号每天都会发现金、点币红包，只要关注就可以领取。年末最后一次福利，请大家抓住机会。公众号[书友大本营]',
                '交流好书，关注vx公众号.【书友大本营】。现在关注，可领现金红包！',
                '本书由公众号整理制作。关注VX【书友大本营】，看书领现金红包！',
                '交流群：（免费找书）'):
            with self.subTest(line=line[:20]):
                self.assertEqual(cv.pre_clean([line]), [])

    def test_domain_and_html_body_guards(self):
        body = [
            '12月，A.me改名成了抖音，明年关注一个叫a.me的APP。',
            '海外电商Fab.com最近怎么样？',
            '打开rogerebert.com罗杰的个人网站，看到了这篇影评。',
            '成立qwikster.co两个网站。',
            '亲爱读者们，repeat.after.me！',
            '这是Noli.Me.Tangere.的用法。',
            'its on us.org(责任在我们.org)',
            '“我不怎么看书啦。”她说。',
            '“请备注进群。”她淡淡道。',
            'a < b 是数学式。',
        ]
        for line in body:
            with self.subTest(line=line[:22]):
                self.assertEqual(cv.sweep_site_ad_phrases(line), line)
                self.assertEqual(cv.pre_clean([line]), [line + '\n'])


class TestTwoPassV158(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = _load_db()

    def _deleted(self, line):
        return '\n'.join(line[a:b] for a, b in self.db.two_pass_confirm(line))

    def test_fp_forms_not_deleted(self):
        cases = [
            '〖0、移花接玉〗', '1：总计〖20份〗的“老书实物周边”',
            '可就在玫幸咬牙强笑着的时候，林祸的小人突然鬼畜地上下奠起来，上下上下，BABA地搓了一段连招，接着血条变成了20条。',
            '第一百零七章 废村少女〜SIREN〜',
            '“伦、伦家是柳白的〇〇器……不，不对……”',
            '　　三亦两亦把这该死的美国锅盔吃完，陈诺才仿佛想起了什幺。',
            '“有人能进官网吗？我刷新了十分钟，一直显示502 ba atay！”',
            '“你要开车出去々「？”（x2）',
            '“什么？！々「！”（×4）',
            '　　古代的拉丁字母是根据数值设定的，因此将所有字母的总和还原为1〜9的数值应用于占卜。',
            '　　1：总计〖20份〗的“老书实物周边”',
            '　　「我是XX，650号，今后由我负责你的奴隶教育。」',
            '　　“还有Linger的L，逗留。”',
            '　　左左、右右、上上、下下、BA、BA，无数力道从四面八方袭来。',
            '　　“人在地错”LV. 9，升到LV. 2，DC=15，2D6。',
            '第二章 H₂O → 2H₂ + O₂',
            '　　H₂ + O₂ → H₂O',
            '　　(a²b+ab²+a²+2ab+a)',
            '　　Linger', '　　baba',
        ]
        for line in cases:
            with self.subTest(line=line[:24]):
                self.assertEqual(self.db.two_pass_confirm(line), [], line)

    def test_real_ads_still_deleted(self):
        cases = [
            ('加群伊起、刘疑、掺侕、貳九。', '群伊起'),
            ('加群伊起刘疑、掺侕貳九。', '群伊起刘疑'),
            ('加群武器巫师武林山林。', '武器巫师武林山林'),
            ('赶紧加群巫师巫师巫师。', '巫师巫师巫师'),
            ('赶紧加群〖一起久久一起〗。', '一起久久一起'),
            ('加群衣衫（九）伊起刘疑掺。', '伊起刘疑'),
            ('加群武器（五易）伊起刘疑。', '伊起刘疑'),
            ('加群爸爸武器一起久久。', '武器一起'),
        ]
        for line, needle in cases:
            with self.subTest(line=line[:20]):
                self.assertIn(needle, self._deleted(line))

    def test_system_panel_brackets_kept(self):
        lines = [
            '【战士族／效果ＡＴＫ：１５００ＤＥＦ：１５００】',
            '【这张卡从手卡的召唤 ・特殊召唤成功时才能发动.这张卡以外的场上的怪兽全部破坏,给与对方破坏的怪兽之内攻击力最高的怪兽的攻击力数值的伤害.这张卡傻墓セ髁Ρ涑珊驼飧鲂Ч给与对方的伤害相同数值.】',
        ]
        for line in lines:
            with self.subTest(line=line[:16]):
                self.assertEqual(self.db.two_pass_confirm(line), [], line)

    def test_chapter_number_injection_punctuation_repair(self):
        for line in ('第三百一十[伊起]章、初见', '第三百一十[伊起]章，初见', '第三百一十[伊起]章。'):
            with self.subTest(line=line):
                dels = cv._find_chapter_number_injections([line])
                self.assertEqual(len(dels), 1)
                self.assertEqual(dels[0]['deleted_text'], '[伊起]')
        for line in ('　　第一枚是U形的飞羽形状的飞翼徽章。',
                     '　　第三个名为“excellent（卓越）”的章节，才刚说到一半。'):
            self.assertEqual(cv._find_chapter_number_injections([line]), [])


class TestChapterTitleProtectionV158(unittest.TestCase):
    def test_scatter_and_tail_keep_titles(self):
        lines = [
            '第二百四十五章 ××的春梦',
            '第一百一十一章 嗯～扑倒～',
            '第一百九十四章 未曾出世的铃溜 邪神之卡',
            '第一百三十章 有珠＆青子：一秒都不可以休息喔❤',
            '第六百三十七章 沈琦2',
            '第九十五章 强化300档（求订阅）',
            '第三十章 引达咩~',
            '第七百二十六章 …掉进你的温柔陷阱~(1/)',
            '第十四章 苏姐姐，我想看你穿高跟鞋，裙子还有丝袜(2/)',
        ]
        for line in lines:
            with self.subTest(line=line[:18]):
                self.assertTrue(cv._looks_like_chapter_heading(line))
                self.assertIn(line[:10], cv.sweep_scatter_ads(line))
                # 关键标题词不得被 scatter/tail 吞掉
                for key in ('春梦', '扑倒', '铃溜', '休息喔', '沈琦2', '强化300档',
                            '引达咩', '陷阱', '丝袜'):
                    if key in line:
                        self.assertIn(key, cv.sweep_scatter_ads(line), line)
                        self.assertIn(key, cv._strip_tail_ad_run(line), line)

    def test_formula_and_english_not_zeroed(self):
        for line in ('H₂ + O₂ → H₂O', '2H₂ + O₂ → 2H₂O', 'H₂O → 2H₂ + O₂'):
            self.assertEqual(cv._strip_edge_ad_symbols(line), line)


class TestRound4InlineGuardsV158(unittest.TestCase):
    """v1.58 QA 第二轮 inline 误删/残留回归（2026-12-24）。"""

    @classmethod
    def setUpClass(cls):
        cls.db = _load_db()

    def test_old_fp_prose_spans_are_kept(self):
        lines = [
            '　　“Na\'v kouk！e’jiu！”',
            '　　【老爹古董店_bA】：希望没有吧，我挺喜欢林默的戏和歌的。',
            '　　“馬鹿（ba ka）、変態（hen tai）、うるさい（u ru sai）！”',
            '　　Vo.&Ba.——LAYER',
            '　　jiu~~~~~~',
            '　　国教枢机有足足70位，勉强能通过她的服装判断她是一位司（si一声）铎级。',
            '　　“这……这是百解化骛（wu）樽，你怎么会有此物？”',
            '　　只说了“Kris Wu”。',
        ]
        for line in lines:
            with self.subTest(line=line[:20]):
                self.assertEqual(self.db.two_pass_confirm(line), [], line)

    def test_inline_fp_guards(self):
        kept = [
            '　　至尊道器的器灵灵智都不低。',
            '　　一个身形枯瘦，白发苍苍的老者盘膝而坐。',
            '　　灭杀那只五级苍灵兽，把握就要大得多了。',
            '　　道靈上人更是在没有准备完好情形下冒险渡劫。',
            '　　与其说白若珑是绑架犯，不如说是英雄。',
            '　　她那双水灵灵的大眼睛看过来。',
            '　　明明破不开夏洛克·玲珑钢铁气球的防御。',
            '　　拜见摩根·勒·菲阁下。',
            '　　他的属性为中立·天·善。',
            '　　两人站在一起，一起对抗外敌。',
            '　　边上还有147点伤害，木叶48年，铁甲760套。',
            '　　他根本不应该死在这里。',
        ]
        for line in kept:
            with self.subTest(line=line[:18]):
                self.assertEqual(cv._strip_cangling(line), line)
                self.assertEqual(cv.sweep_scatter_ads(line), line)
                self.assertEqual(cv._strip_tail_ad_run(line), line)
        for line in ('　　啵~', '　　咕噜~', '　　咔', '　　咻',
                     '　　感谢加愧疚……啧', '　　呼呼呼，这样啊……啾',
                     '　　“你不偷看的话，我就给你一点奖励~”'):
            with self.subTest(line=line):
                a = cv._strip_tail_ad_run(line)
                self.assertEqual(cv._strip_edge_ad_symbols(a), line)
        self.assertEqual(cv.sweep_search_watermark('大肆搜索。'), '大肆搜索。')
        self.assertEqual(cv.sweep_search_watermark('挥手在身上一阵搜索，各自得到了储物镯。'),
                         '挥手在身上一阵搜索，各自得到了储物镯。')
        self.assertFalse(cv._is_scatter_piece('★★★'))
        self.assertFalse(cv._wm_has_mark('第二天坐上了g650，在京城中转降落了一次。'))
        self.assertEqual(cv._strip_bare_digit_run('还有147点。'), '还有147点。')
        self.assertEqual(cv._strip_bare_digit_run('木叶48年。'), '木叶48年。')
        self.assertEqual(cv._strip_bare_digit_run('503房间。'), '503房间。')

    def test_pinyin_and_english_terms_kept(self):
        text = '\n'.join([
            '　　乃是灯中jīng灵。',
            '　　以后还是尽量jiāo好为上。',
            '　　你给他安排一个神位ba。',
            '　　在广场zhongyāng之处。',
            '　　不能自外面cāo控法阵进入。',
            '　　莫莱就san值爆炸。',
            '　　正在污污污运作的洗衣机上。',
            '　　Servant-Berserker，退场。',
            '　　进行○×行为也是完全有可能的。',
        ])
        out, _ = cv.sweep_scatter_ads_text(text)
        for needle in ('jīng灵', 'jiāo好', '神位ba', 'zhongyāng', 'cāo控',
                       'san值', '污污污运作', 'Servant-Berserker', '○×行为'):
            with self.subTest(needle=needle):
                self.assertIn(needle, out)

    def test_new_site_template_fixes(self):
        removed = [
            '　　【千寻新免费满文件小说外群：（2月新群）1012283098】',
            '　　【看书福利】送你一个现金红包！关注vx公众【书友大本营】即可领取！',
            '　　有理想的粽子诚意奉献《示例小说乙》，猫扑小说！',
            '　　剧情高能！快来猫扑小说！',
            '　　在「人人库」APP上可《灭门夜，我易筋经大圆满！》无GG的章节，超一百万籍全部免费。即可访问APP',
            '　　+欢迎阅读【docdoc】个人校对电子书。转载请保留本声明，谢谢合作～',
            '　　+仅因个人爱好订阅及整理，如果您喜欢，望您购买VIP章节或正版纸质书。',
            '　　+★☆更多校对、精校版电子书下载及阅读敬请访问：★☆',
            '　　更新不易，记得分享，速 读 谷 w w w . s u d u g u . o r g 看最新无错章节！',
            '　　更新不易，记得分享网',
            '　　飞机更新群:https://t.me/zxcvb0807',
            '　　可爱的分割线：QQ更新群:591109805',
            '　　。顶点手机版网址：',
            '　　下书吧',
            '　　这不是GG，是宝藏籍《灭门夜，我易筋经大圆满！》的安利：。',
            '　　最⊥新⊥小⊥说⊥在⊥⊥⊥首⊥发！',
        ]
        for line in removed:
            with self.subTest(line=line[:20]):
                self.assertEqual(cv.pre_clean([line]), [], line)
        # 更新地址前缀只剥前缀，保留紧跟的对白正文
        line = ('　　记住更新地址不迷路：？？?….……….….…？？…？、？？?？…ɡ、'
                '？？?？…？？、？？?？…？ɡ、？？?…？？ɡ、？？?？ɡ、？？?？…？、'
                '？？?…？？ɡ或者必应搜索：“不用。”劳伦斯很肯定，“四月中旬照常发。”')
        out = cv.pre_clean([line])
        self.assertEqual(out, ['　　“不用。”劳伦斯很肯定，“四月中旬照常发。”\n'])
        # 152 章标题尾分页提示只剥尾部
        title = '　　第二千二百三十一章 别有用意(第3/4页),点击下一页继续阅读。\n'
        self.assertEqual(cv.pre_clean([title]), ['　　第二千二百三十一章 别有用意\n'])
        # r151 月费群+9位数字码整段删，前后正文拼接
        s = '\u3000\u3000挡在了矮桌月费群六玖肆九叁陆壹③伍前，用身体遮住了罗素的视线。'
        self.assertEqual(cv.sweep_site_ad_phrases(s.strip()),
                         '挡在了矮桌前，用身体遮住了罗素的视线。')
        # 行尾看暴爽/上飞卢小网括号广告
        s2 = '\u3000\u3000“会去找吗？”(看暴爽小，上飞卢小网！)'
        self.assertEqual(cv.sweep_site_ad_phrases(s2.strip()), '“会去找吗？”')

    def test_kaomoji_and_punctuation_fp_guards(self):
        lines = [
            '　　（⊙o⊙）',
            '　　王腾：→_→',
            '　　“可以去武道协会考证的亲，难道你没有吗？亲！（○′?д?）?”',
            '　　芳泽霞：“啊~堇的脸好红哦，变得像番茄一样了?(?＞?＜)☆”',
            '　　“6，5，4，3……2……1！”',
            '　　“盾群：风雨漫天！”',
            '　　“无法肯定，这只是猜测而已，不过却有八/九成把握。”',
            '　　火系和冰系肯定会相克，加入进去，恐怕又会是一**动。',
            '　　※※※※※※',
            '　　——(=-ω-=)——',
            '　　█，也就是说，会产生出更多的人。',
            '　　「█别人的，当然比被█的强。」',
            '　　“好的呢，亲ε=（′ο｀*）））”',
            '　　※※※※※※',
            '　　【属性】：秩序·善·地',
            '　　【姓名】：摩根·勒·菲',
            '　　女主角：【泽村·斯潘塞·英梨梨】',
            '　　里面有一些黑漆漆的污渍。',
        ]
        out, _ = cv.sweep_scatter_ads_text('\n'.join(lines))
        out_lines = out.split('\n')
        for i, line in enumerate(lines):
            with self.subTest(line=line[:20]):
                # 允许纯句读合并（外层缩进可能被清理），但表情/内容/符号必须保留
                for key in ('⊙', '→_→', '○′?д?', '?＞?＜', '6，5，4，3……2……1',
                            '盾群：风雨漫天', '八/九', '一**动', '※※※',
                            '=-ω-=', '█，也就是说', '「█别人的', 'ε=',
                            '秩序·善·地', '摩根·勒·菲',
                            '泽村·斯潘塞·英梨梨', '黑漆漆的污渍'):
                    if key in line:
                        self.assertIn(key, out_lines[i], out_lines[i])

    def test_round4_two_pass_boundary_body_chars_kept(self):
        cases = [
            ('　　“前线群BA WU ER 战YI LING SI 报？ER QI BA”', ('战', '报')),
            ('　　杨恒微微欠身蒐索ｑ群:er′∧奺寺〇。≌４々￡３○∷五…¨路④，然后。', ('身',)),
            ('　　建立，了完善的教育和医er九≡⒋^∽０☆＄④《⒊>°唔硫4蒐〈∵索∞—ｑＵn：疗体系。', ('医',)),
            ('　　终于迎来了久er揂⑷淋「′si糤芜浏④蒐※∈索‖：违的和平。', ('久',)),
            ('　　伊地知星歌瞥了一引零旗把师气似5六眼旁边摸鱼的山田凉。', ('一',)),
            ('　　“努力唱~吆咿吆咿吆咿吆咿吆咿吆~”', ('吆', '咿')),
            ('　　第七百八十二章 谁说人与人之间没有真正的感同韭陵陸（四）刘气把І⍳八身受？', ('身',)),
        ]
        for line, must_keep in cases:
            with self.subTest(line=line[:20]):
                rngs = self.db.two_pass_confirm(line)
                deleted = ''.join(line[a:b] for a, b in rngs)
                for ch in must_keep:
                    self.assertNotIn(ch, deleted, (line, rngs, deleted))

    def test_round4_boundary_placeholder_guards(self):
        text = '\n'.join([
            '　　【属性】：秩序·善·地',
            '　　【姓名】：摩根·勒·菲',
            '　　狐狸○潮，萝■控，滥●渣男，跳○。',
            '　　“这、这可不是瞎想……想要向这里的神许的愿就是这个呢～～』',
            '　　-4℃~-10℃，1℃~8℃。',
            '　　※※※※※※',
            '　　里面有一些黑漆漆的污渍。',
        ])
        out, _ = cv.sweep_scatter_ads_text(text)
        for keep in ('秩序·善·地', '摩根·勒·菲', '狐狸○潮', '萝■控',
                     '滥●渣男', '跳○', '呢～～』', '-4℃~-10℃', '1℃~8℃',
                     '※※※※※※', '黑漆漆的污渍'):
            with self.subTest(keep=keep):
                self.assertIn(keep, out)
        self.assertEqual(cv._sweep_group_fragment('挤进了人群：'), '挤进了人群：')
        self.assertEqual(cv._sweep_group_fragment('嘈杂的人群：'), '嘈杂的人群：')
        self.assertEqual(cv._strip_cangling('　　苏苍，灵剑宗长老。'),
                         '　　苏苍，灵剑宗长老。')
        self.assertFalse(cv._is_scatter_piece('○'))
        self.assertFalse(cv._is_scatter_piece('●'))

    def test_round5_kaomoji_inline_and_lines_kept(self):
        """【v1.58 QA round6】正文颜文字内嵌片段/纯颜文字行不得被当广告/乱码删。"""
        tp_kept = [
            '　　以上的例子告诉我们，从小要锻炼身体……罒ω罒',
            '　　带着0ω0的猫猫嘴笑容凑了过来。',
            '　　艾夏立马抢答：“(°Д°)淋雨了，一定是因为淋雨了啊，游零先生！”',
            '　　小嘴张成O型，(0Д0)，因为殷桀的身上散发着合道境的气势。',
            '　　-_-?+-д-？=2★！',
            '　　直接将她的表情给变成了6д9的模样。',
            '　　(0Д0)',
        ]
        for line in tp_kept:
            with self.subTest(line=line[:24]):
                self.assertEqual(self.db.two_pass_confirm(line), [], line)
        pre_kept = [
            '　　(ಡωಡ)', '　　|д)っ', '　　ヽ(ー_ー)ノ', '　　ψ`ー´)ﾉ',
            '　　ヾ(｡ꏿ﹏ꏿ)ﾉﾞ', '　　0u0：Σ(ﾟдﾟlll)', '　　(ﾟДﾟ;)',
        ]
        for line in pre_kept:
            with self.subTest(line=line[:20]):
                self.assertEqual(cv.pre_clean([line + '\n']), [line + '\n'])
        # 纯颜文字守卫不得放行含 ⊙/ω 的 QQ 谐音数字广告行
        for ad in ('　　吧玖三九⑹四寺六⊙', '　　君羊伍I琦吧捌⊙齐六I'):
            with self.subTest(ad=ad[:16]):
                self.assertFalse(cv._is_pure_kaomoji_line(ad))

    def test_round6_symbol_terms_and_repair_guards(self):
        """【v1.58 QA round6】罗马数字/术语公式/编号/颜文字/搜索/章节号/修名保护。"""
        cases = [
            ('　　第三百一十九章 合不来的Ⅰ与Ⅵ', ['合不来的Ⅰ与Ⅵ']),
            ('　　比如数学Ⅰ、Ⅱ、Ⅲ的系列书，高中数学的主要内容依旧是函数和微积分。',
             ['数学Ⅰ、Ⅱ、Ⅲ']),
            ('　　“要是扎古Ⅱ和狙击型吉姆Ⅲ、厄运式Ⅳ都来了，第Ⅶ音级也不够看。”',
             ['扎古Ⅱ', '狙击型吉姆Ⅲ', '厄运式Ⅳ', '第Ⅶ音级']),
            ('　　“……游白。HI-ν高达，出动了！”', ['HI-ν高达']),
            ("　　“琥珀1986纪，编号'α-Emperor-0'权杖，成为零号权杖。”",
             ["'α-Emperor-0'"]),
            ('　　……正常的α-GalA产量就会严重不足……', ['α-GalA']),
            ('　　“△x△p≥h/4π，且△E△T≥h/4π。”', ['△x△p≥h/4π', '△E△T≥h/4π']),
            ('　　【青眼究极龙 ATK: 4500→∞(无限大 )】', ['ATK: 4500→∞', '无限大']),
            ('　　【蛇神彝 ATK: ∞】', ['ATK: ∞']),
            ('　　奥迦斯林特LP：1950→∞', ['LP：1950→∞']),
            ('　　［投掷术高级技巧精通］×1', ['［投掷术高级技巧精通］×1']),
            ('　　……能一次性携带67.4×99×12=80071.2公斤——也就是80吨的物资！',
             ['67.4×99×12=80071.2公斤']),
            ('　　yīn阳蛇、赤尻马猴、福德金猪三者，都潜伏在伏羲周围……', ['yīn阳蛇']),
            ('　　san值掉得越多，你被幻咒虹吸的超凡之力越多。', ['san值']),
            ('　　其实除了这个α（A）计划，她还做了β（B）计划，δ（C）计划。',
             ['α（A）计划', 'β（B）计划', 'δ（C）计划']),
            ('　　……α、β、γ三体形态各异的磁石战士，相互变形连接……',
             ['α、β、γ三体']),
            ('　　【效果①：你可以宣告某个对象的死亡……】', ['效果①：']),
            ('　　【天赋②灵力超群：天生拥有超过普通人的灵力……】', ['天赋②灵力超群']),
            ('　　【精神力：95/1053 → 1053(+10000)/1053】',
             ['【精神力：95/1053 → 1053(+10000)/1053】']),
            ('　　〖天赋〗移花接玉', ['〖天赋〗移花接玉']),
            ('　　“芙芙——芙芙↘，芙芙——芙芙↗！”', ['芙芙↘', '芙芙↗']),
            ('　　①：打电话给凛的妈妈，告诉她女儿被绑架了。', ['①：打电话']),
            ('　　“这题的答案选③。”', ['选③。']),
            ('　　↑这是兴高采烈的兰斯洛特↑', ['↑这是兴高采烈', '兰斯洛特↑']),
            (
                '　　一扭头，模仿起了语调阴阳怪气道：“我们家诗羽可↗真↘厉↙害↖，噗叽叽叽叽！”',
                ['可↗真↘厉↙害↖']),
            (
                '　　儿子对父亲的感情，也会经历崇拜父亲→质疑父亲→嫌弃父亲→成为父亲→',
                ['父亲→质疑父亲→嫌弃父亲→成为父亲→']),
            (
                '　　“――陷阱卡 【现世与冥界的逆转 】发动!”小 说 共 享 裙⑥ ６ 二６O O⑧２ ②',
                ['【现世与冥界的逆转 】发动!']),
            ('　　摇摇欲坠的联盟√', ['联盟√']),
            ('　　【装备需求：力量≥3】', ['力量≥3']),
            (
                '　　「x-x-6≥0」可以化成（x-3）(x+2)≥0，由此可得x的范围是「≥3」或「≤-2」。',
                ['「≥3」或「≤-2」']),
            ('　　【任务要求（二）长期复查0∞】', ['长期复查0∞']),
            ('　　Call期权总盈利3900万+8200万=1.21亿美元，收益率≈605%',
             ['收益率≈605%']),
            ('　　江溯：我有一个女朋友√', ['女朋友√']),
            ('　　我老婆解锁了新的战斗形态√', ['战斗形态√']),
            ('　　……实在是太❤棒❤了❤”', ['太❤棒❤了❤']),
            ('　　……王腾能够这么问，必然是知道了什△。', ['知道了什△。']),
            ('　　“嗯？（・∀・）”', ['（・∀・）']),
            ('　　姜橙子：!!!∑ノ', ['∑ノ']),
            ('　　【OK～˙ᵕ˙ᰔ】', ['【OK～˙ᵕ˙ᰔ】']),
            ('　　这一次，张员瑛回的更快：【行，我马上过来！(•̀ө•́)】', ['(•̀ө•́)']),
            ('　　“๑ᵒᯅᵒ๑”', ['๑ᵒᯅᵒ๑']),
            ('　　“女士们、先生们，中早晚上好Ciallo(∠', ['Ciallo(∠']),
            ('　　“不会，不用担心。◎◎”', ['。◎◎”']),
            ('　　( ᖛ ̫ ᖛ )ʃ)', ['( ᖛ ̫ ᖛ )ʃ)']),
            ('　　(☉☉)', ['(☉☉)']),
            ('　　O(∩∩)O哈哈！', ['O(∩∩)O哈哈！']),
            ('　　修修改改后新的女主汇总，方便有需要的读者查看_(:з」∠)_',
             ['_(:з」∠)_']),
            ('　　【温泉_(3⌒)_】', ['【温泉_(3⌒)_】']),
            ('　　↱【明天我有行程啦，就放你那儿好了，ƪ(˘⌣˘)ʃ】',
             ['↱【明天我有行程啦，就放你那儿好了，ƪ(˘⌣˘)ʃ】']),
            ('　　恶女支配：不屈的阿尔弗 >\t⇃↾正序', ['不屈的阿尔弗 >\t⇃↾正序']),
            ('　　+五个传说级自选宝箱+神明核心，不枉费他付出那么努力。',
             ['+五个传说级自选宝箱+神明核心']),
            ('　　莫德雷德话还没说完，罗德说出对她来说如同死刑宣读般的话语+',
             ['如同死刑宣读般的话语+']),
            ('　　“拾玖就拾玖吧，希望一切顺利。”', ['拾玖就拾玖吧']),
            ('　　……票据上写的是“壹贰叁肆伍陆柒捌玖拾”，而不是阿拉伯数字……',
             ['壹贰叁肆伍陆柒捌玖拾']),
            ('　　日之呼吸·壹型·圆舞！', ['日之呼吸·壹型·圆舞']),
            ('　　【队友琉·璃昂杀死二十八只巨人……】', ['队友琉·璃昂']),
            ('　　……大妈b mm夏洛特·玲玲，那真的成功极了！', ['夏洛特·玲玲']),
            ('　　【■■涟：■■■■境】', ['【■■涟：■■■■境】']),
            ('　　「○情值（↑↑↑）」', ['「○情值（↑↑↑）」']),
            ('　　■■由“根基”构成；造物主的阴性体态则由“王国”构成。',
             ['■■由“根基”构成']),
            ('　　●这个回合，自己怪兽不会被战斗破坏。', ['●这个回合']),
            ('　　○棒体验卷耶！', ['○棒体验卷耶！']),
            ('　　→「拾取」', ['→「拾取」']),
            ('　　“汪~” ●', ['“汪~” ●']),
            ('　　◎卷一：第四次圣杯战争', ['◎卷一：第四次圣杯战争']),
            ('　　＿＿＿＿', ['＿＿＿＿']),
            ('　　烂 ２ ⑦', ['烂 ２ ⑦']),
            ('　　图 ２ ⑨', ['图 ２ ⑨']),
            ('　　「哦、哦哦⋯⋯」', ['「哦、哦哦⋯⋯」']),
            (
                '　　「抱、抱歉⋯⋯朱音姐姐的嘴唇，好软⋯⋯」',
                ['「抱、抱歉⋯⋯朱音姐姐的嘴唇，好软⋯⋯」']),
            ('　　　　②：将这张卡从手牌丢弃才能发动。', ['②：将这张卡从手牌丢弃才能发动。']),
            ('　　舰桥组员报告道：“着手搜索VEDA！”', ['搜索VEDA！']),
            ('　　“要在这里搜索MS……？”', ['搜索MS……？']),
            ('　　搜索JYP顾问，跳出来的全是几年前的旧资讯。', ['搜索JYP顾问']),
            ('　　史正良艰难的挤进了人群：“两位美女……”', ['挤进了人群：']),
            ('　　董忘忧哈哈大笑，伸手按下嘈杂的人群：', ['按下嘈杂的人群：']),
            ('　　露琪卡的目光捕捉到了那些逐渐渗透防线的啮生虫群：',
             ['啮生虫群：']),
        ]
        for line, must in cases:
            with self.subTest(line=line[:24]):
                out, _ = cv.sweep_scatter_ads_text('①\n' + line + '\n')
                oline = out.split('\n')[1] if len(out.split('\n')) > 1 else ''
                for k in must:
                    self.assertIn(k, oline, (line, oline))
        # 日期/正文不得被 _fix_chapter_noise 误当乱码章号重组
        for line in (
                '　　第二天，早上11点过，这一节是公共课。',
                '　　第二天，12月25日，圣诞节。',
                '　　第一行那154万，是赵迟之前的预付款，是宋寂要退回给他的部分。'):
            self.assertEqual(cv._fix_chapter_noise(line), line)
        # 混英文/短语 gap 不做 repair_split 拼合删除
        for line in (
                '……也好意思叫all in。好好抱着莆田爸爸的粗腿啦你。',
                '……派人去赵国HD接信陵君魏无忌回国。',
                '　　上身是短T恤，下身是牛仔裤。',
                '……把BW艺能公司经营成最大的神奇宝贝艺能公司。',
                '　　塞巴斯蒂安VS奥维莱一年级第一名。',
                '　　昨天是群友rebellious（Re一串字母先生）的生日。',
                '　　“英雄王，你的意思是-------”话说到一半。'):
            self.assertEqual(cv._repair_split_names(line, line), line)
        # 多行卡牌面板的跨行括号不逐行当孤儿删
        card = '　　【这张卡的①②的效果1回合只能有1次使用其中任意1个。\n　　①：发动。\n　　②：继续攻击。】'
        self.assertEqual(cv._strip_orphan_brackets(card), card)

    def test_round6_preclean_residual_fixes(self):
        removed = [
            '　　【看书领现金】关注vx公.众号【书友大本营】，看书还可领现金！',
            '　　【看书领现金】关注vx公众号【书友大本营】看书还可领现金！',
            '　　每天更新几百本小说裙7577 458 42【公.众.号：5\'1\'读\'书\'】         757745 842',
            '　　每 天更 新几百本小说 裙7577 458 4 2【公.众.号：5\' 1\' 读\'书\'】         757 745 842',
            '　　书友热议：到底发生了什么？来猫扑小说参与讨论。',
            '　　==手机小说免费阅读器上线咯！超百万小说免费随便看，智能书架管理，喜欢的小说永远不会丢失！',
            '　　……[想看的书几乎都有啊，比一般的站要稳定很多更新还快，的没有广告。],访问:。请大家搜索看最全！更新最快的',
        ]
        for line in removed:
            with self.subTest(line=line[:20]):
                self.assertEqual(cv.pre_clean([line + '\n']), [], line)
        kept = '　　老仙王扫了诸族新仙王一眼，然后淡淡的说道。思.兔520阅读最新无错小说章节'
        self.assertEqual(cv.pre_clean([kept + '\n']),
                         ['　　老仙王扫了诸族新仙王一眼，然后淡淡的说道。\n'])
        self.assertEqual(cv.pre_clean(['　　书友热议：到底发生了什么？这是正文。\n']),
                         ['　　书友热议：到底发生了什么？这是正文。\n'])

    def test_round6_serial_numbers_not_eaten_by_ad_num(self):
        keep_lines = [
            '　　「好，这样2031805便器的数据已经登记完毕，朱莉小姐可以先回去。」',
            '　　“查到了，数据库中有相应的符箓纹样可以对应上，编号·PT012451在案，对整个战舰群进行大范围密集打击。”',
        ]
        text = '①\n' + '\n'.join(keep_lines * 2) + '\n'
        res, _ = cv.sweep_scatter_ads_text(text)
        for line in keep_lines:
            # 2031805 后接“便器”本行局部无广告 cue（安装 cue 在 25 字外）
            # PT012451 前有“编号·PT”且仅远处“战舰群”含群字
            self.assertIn(line[2:], res, line)
        ad = '　　加群123456789领取福利。'
        res2, _ = cv.sweep_scatter_ads_text('①\n' + ad + '\n' + ad + '\n')
        self.assertNotIn('123456789', res2)

    def test_r011_group_marker_residue(self):
        cases = [
            ('　　吉水夏子估计也月群是看出来杨恒心中的想法。',
             '　　吉水夏子估计也是看出来杨恒心中的想法。'),
            ('　　然后背起找书群↑：杨浩文的遗体。',
             '　　然后背起杨浩文的遗体。'),
            ('　　柳依倩挑了挑漂亮的柳叶眉汃更新群℃：风情万种。',
             '　　柳依倩挑了挑漂亮的柳叶眉风情万种。'),
            ('　　而且，他月群■：」耳的身体强度很高。',
             '　　而且，他的身体强度很高。'),
            ('　　淡淡的找书群＄→：说道。', '　　淡淡的说道。'),
            ('　　第二千一找书群！：耙（!er百六十五章随我迎敌',
             '　　第二千一百六十五章随我迎敌'),
            ('　　林悦脸色瞬间苍白：“牺牲月群？≤：罢\\务（欺镏↑，品？你是说。…',
             '　　林悦脸色瞬间苍白：“牺牲？你是说。…'),
        ]
        for inp, want in cases:
            with self.subTest(inp=inp[:20]):
                self.assertEqual(cv._strip_group_marker_residue(inp), want)
        # 正常“月群/群岛/群星/群体”绝不动
        good = '　　“海月群岛、七月群岛、明月群星、风月群体都是正文。”'
        self.assertEqual(cv._strip_group_marker_residue(good), good)
        # r027 备注进群乱码码与 裙 数字群号（只删乱码，保留正文）
        for bad, body in (
                ('　　他根本04#85057（,备注%进群）不应该死在这里！',
                 '　　他根本不应该死在这里！\n'),
                ('　　想要报仇，也不应该是现在1[<4404;8（备注&进群）。',
                 '　　想要报仇，也不应该是现在。\n')):
            with self.subTest(bad=bad[:20]):
                self.assertEqual(cv.pre_clean([bad]), [body], bad)
        self.assertEqual(cv.pre_clean(['　　（备注']), [], '孤立备注行')
        qline = '　　他从山洞裙  七 七  九 七 六 四 八  二  六里出来。'
        self.assertIn('他从山洞里出来', cv.sweep_site_ad_phrases(qline.strip()))


class TestRound8FixesV158(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = _load_db()

    def test_short_and_foreign_lines_kept(self):
        keep = [
            '　　“……”', '　　“？”', '　　“？？？”', '　　(RRRRR)',
            '　　SMS？！', '　　T，G，W。', '　　emmmmm…………',
            '　　Emmmmmm', '　　emmmmmmm', '　　WQNMLGB！！！',
            '　　WTF？！', '　　TMD！', '　　Skr！', '　　CNM！',
            '　　rnm！', '　　wtf？', '　　prprpr～', '　　Zzzzzz……',
            '　　Zzzz……', '　　Hhhhhhhhh。', '　　난난난너아니면',
            '　　ああやりたくてやりたくて', '　　【P Ky cnfm. ay t Bak】',
            '　　1.《blnn lht》', '　　DawnYJ',
        ]
        for line in keep:
            with self.subTest(line=line[:18]):
                self.assertEqual(cv.pre_clean([line + '\n']), [line + '\n'], line)
        # 纯小写低元音键盘乱码仍清
        self.assertEqual(cv.pre_clean(['　　sdfghjkl\n']), [])

    def test_chapter_range_decimal_and_title_prefix(self):
        for line in ('　　第117-118章 龙山使者（2合1）',
                     '　　第7.3章 乐队x修罗场'):
            with self.subTest(line=line):
                self.assertEqual(cv._fix_chapter_noise(line), line)
                res, _ = cv.sweep_scatter_ads_text('①\n' + line + '\n')
                self.assertIn(line.strip(), res)
        raw = ('　　每天更 新几 百本小 说裙95^3,1          9 531 68762      '
               '九五三一六八 七六 二           第215章：布置妥当！（求订阅）')
        pre = cv.pre_clean([raw + '\n'])
        self.assertEqual(len(pre), 1)
        self.assertIn('第215章：布置妥当！', pre[0])

    def test_wm_block_numbers_units_kept(self):
        cases = [
            ('　　辅助技能：大火球术lv40，狂化巨狮lv30，狮爪之印lv30，重型克制lv30',
             ('lv40', 'lv30')),
            ('　　高峮书今年36岁，这个年龄在导演圈算小的。', ('36岁',)),
            ('　　此时的19号也受到了极大的震撼。', ('19号',)),
            ('　　此时开启了全功率模灵珑小説羣371式的他，战斗飙升100倍。',
             ('模式', '100倍')),
            ('　　他可是知小说qun3柒道，改变为了一名十八九岁的青年女郎。',
             ('知道', '十八九岁')),
            ('　　韩信点兵之后，率领四十万大军，赶60小説羣赴齐地。',
             ('四十万大军',)),
            ('　　不会备用宭低于超凡7级的2911玖奖励。', ('超凡7级',)),
            ('　　使得四小说群371周都是有些许震动。', ('四周',)),
            ('　　【一楼:130m×130m (16900㎡)】', ('130m×130m', '16900㎡')),
            ('　　【情报种类：融资审查基准变更（三菱）｜提供者：会员编号 '
             'TKS-TK-00009｜希望积分：80P｜状态：可交易】',
             ('TKS-TK-00009', '80P')),
            ('　　【奖励军事无人机×50000架........】', ('×50000架',)),
            ('　　【食用后，生命再生力×100000％，再生过程将以蛆虫形式表现。】',
             ('×100000％',)),
            ('　　【升级所需：机械核心×1,动力引擎×1,木材×5000,防水布×50,'
             '玻璃×40,铜线圈×200,潮汐之心×1】',
             ('防水布×50', '铜线圈×200')),
            ('　　辅助天赋：十倍重力，钢骨强化。', ('十倍重力',)),
            ('　　敏捷：2.069⑹易气1栮 拔（四 ）sі八', ('2.069',)),
        ]
        for line, must in cases:
            with self.subTest(line=line[:20]):
                pre = cv.pre_clean([line + '\n'])
                self.assertEqual(len(pre), 1, line)
                for k in must:
                    self.assertIn(k, pre[0], (line, pre))
                sw, _ = cv.sweep_scatter_ads_text('①\n' + line + '\n')
                for k in must:
                    self.assertIn(k, sw, (line, sw))

    def test_symbols_formula_and_circled_kept(self):
        for line in (
                '　　爱丽丝破防：get√',
                '　　裁判：这场面我真tm没见过！？√',
                '　　“我，我不是××大学的，我是要去那找人……““行了，上车吧。”',
                '　　然后，就在那条“××已接入区域频道”的文字下方，新的对话文字开始快速浮现。',
                '　　笨蛋作者完全沉浸于自己的艺术 (XP)里无法自拔(≥髓≤)',
                '　　威严向前走去，【DDD双晓王末法神】左右手各自凝聚圆圈状的魔力，然后将其合并之后，成为了另一个∞。',
                '　　③加快生物的成长速度',
                '　　技能：①狂暴冲锋（lv30），重装防御（lv35）。',
                '　　效果：①……',
                '　　……合理。①',
        ):
            with self.subTest(line=line[:20]):
                self.assertEqual(cv.pre_clean([line + '\n']), [line + '\n'], line)
                sw, _ = cv.sweep_scatter_ads_text('①\n' + line + '\n')
                self.assertIn(line.strip(), sw, (line, sw))

    def test_preclean_boundary_and_residual_lines_kept(self):
        # 广告噪声粘连正文/对话：整行不删
        for line, must in (
                ('　　⒐~七六⒊⒋⒈0拜月教。', '拜月教。'),
                ('　　⒐#⒎⒌⒍⒊⒉⒋⒈0小说　　“哦？是谁？”', '“哦？是谁？”'),
                ('　　2一0　8群5三苍4“转四灵七中6是吗五？”', '是吗五？”'),
                ('　　九十九游夜LP:4000', '九十九游夜LP:4000'),
        ):
            with self.subTest(line=line[:20]):
                pre = cv.pre_clean([line + '\n'])
                self.assertEqual(len(pre), 1, line)
                self.assertIn(must, pre[0])
        # 正文 + `裙:` 群号后缀：只剥后缀
        for line, want in (
                ('　　一处水榭亭台处。裙:六玖1*玖三六_壹3五',
                 '　　一处水榭亭台处。\n'),
                ("　　小巷子深处。裙:六'玖1*玖三六_壹3五",
                 '　　小巷子深处。\n')):
            with self.subTest(line=line[:20]):
                self.assertEqual(cv.pre_clean([line + '\n']), [want])
        # 混排全角 www 域名与 月群+噪声段 清理（保留两侧正文）
        self.assertEqual(cv.pre_clean(['　　Www.ｓhUB12３.ｃOｍ\n']), [])
        sw, _ = cv.sweep_scatter_ads_text('①\n　　Www.ｓhUB12３.ｃOｍ\n')
        self.assertEqual(sw.strip(), '①')
        noisy = ('　　吉水夏子估计也月群￣〔：⑧⑤￡…⑦⑥°*⑥③·〔④■④…②是看出来'
                 '杨恒心中的想法，她希望杨恒不要对自已有任何的隐满')
        want = '　　吉水夏子估计也是看出来杨恒心中的想法，她希望杨恒不要对自已有任何的隐满\n'
        self.assertEqual(cv.pre_clean([noisy + '\n']), [want])
        sw2, _ = cv.sweep_scatter_ads_text('①\n' + noisy + '\n')
        self.assertIn(want.strip(), sw2)
        # 正常 `月群` 词不受影响
        good = '　　海月群岛、月群星、明月群峰都是正文。'
        self.assertEqual(cv.pre_clean([good + '\n']), [good + '\n'])

    def test_two_pass_term_formula_circled_kept(self):
        lines = [
            "　　“琥珀1986纪，编号'α-Emperor-0'权杖，成为零号权杖。”",
            '　　简单介绍一下普廷雅，叶夫菲米·瓦西里耶维奇·普廷雅（俄语：ЕвфимийВасильевичПутятин，1803年11月8日-1883年10月16日）是俄罗斯海军上将。',
            '　　“逻辑：这台权杖的编号名——\'δ-me13\'并不符合权杖标准编号规则。”',
            '　　丘比们是掌握能将智慧生命体的感情转化为可利用能量（魔力），并且获得的能量转化效率η>100％，即第一类永动机的种族。',
            '　　这把枪1951年列装，用来替换ТТ-33式手枪，后期淘汰。',
            '　　“圆的面积公式s＝πr2……”',
            '　　“当然，只听你的，”林克点头确认，“除非我说出R_μν−(R/2) g_μν= 8πG_N T_μν+Λ g_μν……”',
            '　　“α3，汇报现场状况，敌人现位于何处？”',
            '　　“一艘纳斯卡级，八、八艘罗拉西亚级！？”操作员帕尔的声音都在抖，“方位GR8α500！预测十五分钟后会敌！”',
            '　　第一千九百四十四章 奇迹⑥P！摩根的超精心体位安排！（4k）',
            '　　【这张卡的①②的效果1回合只能有1次使用其中任意1个。',
            '　　虽然利用现实编辑可以解决这个问题，这也正是银狼上次入侵机械星球-Ⅸ挑战螺丝咕姆最终失败的主要原因。',
            '　　分别是①【生理】、②【安全】、③【爱与归属】、④【尊重】、⑤【自我实现】。',
            '　　牟佳雯翻个白眼：「这是从红藻类海草中提炼出来的亲水性胶体，通过α-1，3糖苷键和β-1……」',
        ]
        for line in lines:
            with self.subTest(line=line[:24]):
                dels = ''.join(line[a:b]
                               for a, b in self.db.two_pass_confirm(line))
                self.assertEqual(dels, '', line)

    def test_round9_preclean_block_and_wm_quote_fixes(self):
        # 1) 纯句读/引号短行不得被相邻 3+ 广告块扩容吞掉
        for punct in ('……', '“？”', '“……”', '“？？？”', '？？？'):
            block = ['　　' + punct + '\n',
                     '　　本文件来自尚香书苑。\n',
                     '　　本文件来自尚香书苑。\n',
                     '　　本文件来自尚香书苑。\n']
            with self.subTest(punct=punct):
                pre = cv.pre_clean(block)
                self.assertEqual(pre, ['　　' + punct + '\n'])
        # 2) 句内 `书友热议…来猫扑小说` 只剥推广短语，保留前后对白/叙述
        line = ('　　“不会疼。你闭上眼睛，放轻松。书友热议：到底发生了什么？'
                '来猫扑小说参与讨论。”陈默笑着走过去。')
        want = '　　“不会疼。你闭上眼睛，放轻松。”陈默笑着走过去。\n'
        self.assertEqual(cv.pre_clean([line + '\n']), [want])
        # 3) 水印裹挟短对白/拟声：保留引号短句
        for inp, expected in (
                ('　　“好！中转裙3（七）1七”2玖1衣酒', '　　“好！”\n'),
                ('　　“哦？小説羣371729119”', '　　“哦？”\n'),
                ('　　“铮灵珑100！167”1055', '　　“铮！”\n'),
                ('　　“叮小説羣3七！1七29”11九', '　　“叮！”\n')):
            with self.subTest(inp=inp[:16]):
                self.assertEqual(cv.pre_clean([inp + '\n']), [expected])
                sw, _ = cv.sweep_scatter_ads_text('①\n' + inp + '\n')
                self.assertIn(expected.strip(), sw)
        # 4) `裙:` 群号后缀剥离不得吃掉句尾右引号
        self.assertEqual(
            cv.pre_clean(['　　“佛法不在我处。裙:六玖1*玖三六_壹3五”\n']),
            ['　　“佛法不在我处。”\n'])
        # 5) 盗版站页眉/尾行模板整行清除
        for line in (
                '　　偷#书#死#爹 死#全#jia',
                '　　}shou?发{久?久一?六?三 {八9?八叁}褕死?爹',
                '　　找不到的，可以进群找，专找稀缺资源】',
                '　　全网共享，每月更新3000+本，小说每天更新'):
            with self.subTest(line=line[:18]):
                self.assertEqual(cv.pre_clean([line + '\n']), [])

    def test_round9_inline_anchor_edge_and_mopbook_fixes(self):
        # P0-1 中…转 锚点不得跨句读/数值
        for line in ('　　消散在空中。转瞬间，同样两条火蛇',
                     '　　其中20％转化为无视防御力',
                     '　　悬浮在半空中。转瞬之间'):
            with self.subTest(line=line[:16]):
                self.assertEqual(cv.pre_clean([line + '\n']), [line + '\n'])
                sw, _ = cv.sweep_scatter_ads_text('①\n' + line + '\n')
                self.assertIn(line.strip(), sw)
        # P0-2 行尾/行首：左引号括号、单位值、句读/闭合符保留
        edge_keep = (
            '　　“车快到了？「',
            '　　陈默轻轻点头：“好吧，全力以赴。”（',
            '　　？身穿综漫世界十年，系统终于来了。',
            '　　：“美月，恢复的如何？身体有没有不舒服？”',
            '　　气温：10~28℃',
            '　　弹匣容量：∞',
            '　　理智：∞/∞',
        )
        for line in edge_keep:
            with self.subTest(line=line[:18]):
                pre = cv.pre_clean([line + '\n'])
                self.assertIn(line.strip(), pre[0] if pre else '')
                self.assertEqual(cv._strip_edge_ad_symbols(line), line)
                sw, _ = cv.sweep_scatter_ads_text('①\n' + line + '\n')
                self.assertIn(line.strip(), sw)
        # P0-3/行尾噪声：不吞正常人名/数值
        self.assertIn('陈晖', cv._strip_tail_ad_run('　　为首的中年人，就是陈晖④'))
        self.assertIn('需要10',
                      cv._strip_tail_ad_run('　　“可是。实力提升需要10⑧'))
        # 圈号列表 / 卡牌【● / √√ 占位符
        for line in ('　　②若有欧皇同时抽中两个奖及以上时也可叠加领取',
                     '　　【●1个以上：这张卡不会被战斗破坏。',
                     '　　让机车√√的发出引擎的剧响'):
            with self.subTest(line=line[:16]):
                self.assertEqual(cv.pre_clean([line + '\n']), [line + '\n'])
                sw, _ = cv.sweep_scatter_ads_text('①\n' + line + '\n')
                self.assertIn(line.strip(), sw)
        # 搜索水印后紧接「数值+积分」不吞价格
        price = '　　【售价搜?索 qun 106÷092?87?35：12000积分（包含副作用）】'
        self.assertIn('12000积分', cv.pre_clean([price + '\n'])[0])
        sw, _ = cv.sweep_scatter_ads_text('①\n' + price + '\n')
        self.assertIn('12000积分', sw)
        # lv 等级被广告劈开（l羣852v30）修复为 lv30
        lvline = '　　辅助技能：大火球术lv40，狮爪之印l羣852v30，重型克制lv30'
        self.assertIn('狮爪之印lv30', cv.pre_clean([lvline + '\n'])[0])
        self.assertIn('狮爪之印lv30',
                      cv.sweep_scatter_ads_text('①\n' + lvline + '\n')[0])
        # H r064：行内猫扑模板只剥模板，不吞前后正文/引号
        mop_cases = (
            ('　　“是的！我要打开七扇门！将mopbook.com设为首页，每天第一时间获取《示例小说乙》等作品更新。不是为了让它出来，是为了把它彻底拽出来杀了它。”神谷守的眼里带着疯狂。',
             ('不是为了让它出来，是为了把它彻底拽出来杀了它。”神谷守的眼里带着疯狂。',)),
            ('　　“嗯，我居然在，夸你的味道，最新章引爆剧情！登录mopbook.com追更。我是个老师，跪在地上夸男人的味道。”',
             ('“嗯，我居然在，夸你的味道，', '我是个老师，跪在地上夸男人的味道。”')),
            ('　　“行，最新更新，已在猫扑小说上线，等待您的解读。我也不差这七分钟了。”',
             ('“行，我也不差这七分钟了。”',)),
            ('　　“小兰，剧情白热化：更新，速来猫扑小说围观！轮到你了哦。”',
             ('“小兰，轮到你了哦。”',)),
            ('　　陈默轻轻点头，“嗯，最新更新，已在猫扑小说上线，等待您的解读。回去还有正事。”',
             ('陈默轻轻点头，“嗯，回去还有正事。”',)),
            ('　　她撑在赤井玛丽上方，跨在了她身上，猫扑小说阅读盛宴：海量图书、极致体验，尽在mopbook.com。她们的两团贴在了一起。',
             ('跨在了她身上，她们的两团贴在了一起。',)),
            ('　　她伸手将黑色风衣取下来，猫扑小说，追更，从未如此畅快。围在腰上遮住了裙子下摆。',
             ('取下来，围在腰上遮住了裙子下摆。',)),
        )
        for raw, must in mop_cases:
            with self.subTest(raw=raw[4:18]):
                out = cv.sweep_site_ad_phrases(raw)
                for k in must:
                    self.assertIn(k, out, (raw[:30], out))

    def test_junk_insert_first_call_builds_rare_regex(self):
        # 进程内首次调用：`_RARE_H_RE` 必须在预检前就绪，不得首行跳过。
        line = '　　韭?零小?说房间内。'
        old = (cv._RARE_H_KEY, cv._RARE_H_RE, cv._RARE_H_SET)
        try:
            cv._RARE_H_KEY = None
            cv._RARE_H_RE = None
            cv._RARE_H_SET = frozenset()
            out = cv.sweep_junk_insert(line, _prepaired=True)
            self.assertNotIn('韭?零', out)
            self.assertIn('小?说房间内', out)
        finally:
            cv._RARE_H_KEY, cv._RARE_H_RE, cv._RARE_H_SET = old

    def test_round10_residual_templates_and_wm_tokens(self):
        removed_lines = (
            '　　完美破防盗章节，请用搜索引擎搜索关键词云+来+阁，各种小说任你观看',
            '　　完美破防盗章节，请用搜索引擎搜索关键词，各种小说任你观看',
            '　　本书由??????????.??????全网首发',
            '　　请记住：ЕⅰХ.О德小.说网、首发只有这一个站，其它点网站随时断更哦！',
            '　　写到这里，请收藏我们的域名，sūdūgū.ōrg看最新小说章节！',
            '　　【写到这里我希望读者记一下我们域名 体验棒，超靠谱 】',
            '　　uuɡu.首发更新，无错字。看不到地址输入的拼音后缀…即可进入首发更新站点。',
            '　　ps：我的微信公众帐号开通了，打开手机微信，搜索gengxin7512，即可添加，欢迎大家关注！！！',
            '　　ps：看《测试样本小说》背后的独家故事，听你们对小说的更多建议，关注公众号（微信添加朋友-添加公众号-输入dd即可），悄悄告诉我吧！',
            '　　ps：想听到更多你们的声音，想收到更多你们的建议，现在就搜索微信公众号“dd”并加关注，给《测试样本小说》更多支持！',
            '　　正在猫扑小说阅读第111章：我要插队了！ （求月票），沉浸其中无法自拔。',
            '　　高能章节第133章：少女的救赎 (求月票)更新！立即阅读：。',
            '　　立即阅读第228章：谁塞的？：，开启今日精彩。',
            '　　无防盗小说网',
            '　　小说网首发更新！',
            '　　更多精彩内容，ＳＴ５５．ＣＭ',
            '　　本章节来源于??????５５.??????',
            '　　前往???５５.???更多精彩内容',
            '　　??????５５.??????提醒您查看最新内容',
            '　　??????５５.??????是您获取的首选',
            '　　小】说】网】首】发】更】新！',
        )
        for line in removed_lines:
            with self.subTest(line=line[:22]):
                self.assertEqual(cv.pre_clean([line + '\n']), [], line)
        for line in ('　　这里还有更多精彩内容等着你。',
                     '　　本章节来源于网络，仅供学习参考。'):
            got = cv.pre_clean([line + '\n'])
            self.assertEqual(len(got), 1, line)
            self.assertIn(line.strip(), got[0])

        inline_cases = (
            ('　　“前辈，这里只是化婴以下修士的聚集地，晚辈也是不知。下载方式请关注微信公众号leishidushi（按住三秒复制）安装小说客户端！',
             ('晚辈也是不知。',), ('下载方式请关注', 'leishidushi')),
            ('　　一连串变故，就是已然将警惕之心提高到极处的秦凤鸣，都未能反应过來。本小说手机移动端首发地址：本能的体内法力一涌，急速下坠之势，豁然消失。',
             ('秦凤鸣，都未能反应过來。本能的体内法力一涌',), ('首发地址',)),
            ('　　寒凰仙子是谁，秦凤鸣不曾知晓。[看书新域名.,首字母，以前注册的账号依然可以使用]天籁小说.|2但霎魅仙子是谁，秦凤鸣已经自舒雨口中知晓了。',
             ('秦凤鸣不曾知晓。但霎魅仙子是谁',), ('天籁小说', '看书新域名')),
            ('　　“黑烈域阴山，秦某倒是听闻过，好像能够得到不少好处。[本站更换新域名.首字母，以前注册的账号依然可以使用]天籁小说ww仙子不知有没有兴趣前去一试呢？”',
             ('黑烈域阴山，秦某倒是听闻过', '仙子不知有没有兴趣前去一试呢？”'), ('天籁小说',)),
            ('　　看着天鹰老祖端坐施术，秦凤鸣目光闪烁间，心中却不由暗自摇头。天籁小说|2',
             ('心中却不由暗自摇头。',), ('天籁小说',)),
            ('　　二人并不着急，以化婴修士的普通遁速向着传送门所在方向飞遁。[本站更换新域名.首字母，以前注册的账号依然可以使用]ziyouge',
             ('向着传送门所在方向飞遁。',), ('ziyouge',)),
            ('　　“这是万年雪晴液？”看着舒雨手中玉瓶之中所盛放的淡蓝色粘稠液体，秦凤鸣猛然口中惊呼出声道。[看书新域名.,首字母，以前注册的账号依然可以使用]□番茄小說□網w`w`',
             ('秦凤鸣猛然口中惊呼出声道。',), ('番茄',)),
            ('　　故此其作为木属性炼器之物，绝对是通神甚至玄阶大能极为欣喜之物。☆◇▽☆☆番茄小說網w-w`.|',
             ('绝对是通神甚至玄阶大能极为欣喜之物。',), ('番茄',)),
            ('　　“再坚持一下，心魔劫降临，众生劫就会退却！！！”(。手机用户请到m.qidian.阅读。)',
             ('“再坚持一下，心魔劫降临，众生劫就会退却！！！”',), ('手机用户请到',)),
            ('　　进退不得，一群猪！！！(。手机用户请到阅读。)',
             ('进退不得，一群猪！！！',), ('手机用户请到',)),
            ('　　母树！！！（天上掉馅饼的好活动，炫酷手机等你拿！关注起~點/公众号（微信添加朋友-添加公众号-输入dd即可），马上参加！人人有奖，现在立刻关注dd微信公众号！）',
             ('母树！！！',), ('天上掉馅饼', '公众号')),
            ('　　“修成主宰，就可以走出这个世界了。”(小说《测试样本小说》将在官方微信平台上有更多新鲜内容哦，同时还有100%抽奖大礼送给大家！现在就开启微信，点击右上方“+”号“添加朋友”，搜索公众号“dd”并关注，速度抓紧啦！)',
             ('“修成主宰，就可以走出这个世界了。”',), ('官方微信平台', '抽奖大礼')),
            ('　　“主要是火候，立即阅读第184章：调皮的有希子！（求月票）：，开启今日精彩。先大火锁皮再小火焖肉，每一面时间都算好。”',
             ('“主要是火候，先大火锁皮再小火焖肉，每一面时间都算好。”',), ('立即阅读', '开启今日精彩')),
            ('　　蟠桃树栽好，载灵气，汇聚气运，与沈龙的凌霄殿一前一后，相互呼应。TXT电子书下载',
             ('相互呼应。',), ('TXT电子书下载',)),
            ('　　当然这五方佛祖之中，有一尊佛位乃是陆压的恶念化身，这也算是一种双赢，两方不吃亏。(百度搜索：随梦小说网,看小说最快更新)',
             ('两方不吃亏。',), ('百度搜索', '随梦小说网')),
            ('　　……这简直是破天荒头一遭！将一种新的、不可控的变量引入了考场。（看暴爽就上飞卢小说网！）',
             ('不可控的变量引入了考场。',), ('看暴爽', '飞卢小说网')),
        )
        for line, must, forbid in inline_cases:
            with self.subTest(line=line[:20]):
                pre = cv.pre_clean([line + '\n'])
                self.assertEqual(len(pre), 1, line)
                out = pre[0]
                for k in must:
                    self.assertIn(k, out, (line[:30], out))
                for k in forbid:
                    self.assertNotIn(k, out, (line[:30], out))

    def test_round11_antiscrape_residual_cleanup(self):
        cases = [
            ('　　“这栋楼差不多已经被清理干净毶０=伍。”',
             '　　“这栋楼差不多已经被清理干净。”'),
            ('　　准备二就绪后，杨④恒开〇始回忆所处的⑷环境叁和房屋伍布局6。④',
             '　　准备二就绪后，杨恒开始回忆所处的环境和房屋布局。'),
            ('　　【叮！宿主击杀一〇阶丧尸，获得随机属性点*⒏1】４♀＜2≯≥９¤０△#伍',
             '　　【叮！宿主击杀一阶丧尸，获得随机属性点*1】'),
            ('　　两人都贰为樱花⑼国一si个小公司的〇高管，生活过⒋得不错。',
             '　　两人都为樱花国一个小公司的高管，生活过得不错。'),
            ('　　见识过走玖廊上的④一幕捌后，㈡她毫不怀疑⑷，若是自叁己再敢多说③一句话。',
             '　　见识过走廊上的一幕后，她毫不怀疑，若是自己再敢多说一句话。'),
            ('　　很快一个计划的雏形出现在杨恒脑海。叁',
             '　　很快一个计划的雏形出现在杨恒脑海。'),
            ('　　她多希望这一刻，这个男人和丑陋的丧尸双双殒命。④',
             '　　她多希望这一刻，这个男人和丑陋的丧尸双双殒命。'),
        ]
        for inp, want in cases:
            with self.subTest(inp=inp[:24]):
                got = cv._sweep_antiscrape_residual(inp, heavy=True)
                self.assertEqual(got, want)
        # 正常列表面板/公式/数值/对白一律不动
        legit = (
            '　　【效果①：你可以宣告某个对象的死亡，被宣告的对象将在三天内死亡。】',
            '　　“就算是抛去效果①不算，单看能够让自己年轻十岁的效果②，也能算是一个很好的能力。”',
            '【选项①：走个过场，假冒黄毛男友陪她回家一趟。】',
            '①：这张卡只要在场上・墓地存在，卡名作为「悠悠」使用。',
            '①成长进化：幼崽期→成长期→成熟期→完全体',
            '　　“力量≥3才能装备，售价12000积分。”',
            '　　第117-118章 龙山使者（2合1）',
            '　　“汪~” ●',
        )
        for line in legit:
            for heavy in (False, True):
                with self.subTest(line=line[:18], heavy=heavy):
                    self.assertEqual(
                        cv._sweep_antiscrape_residual(line, heavy=heavy), line)

    def test_round12_antiscrape_gating_and_safety(self):
        """round12：反爬清扫默认关闭；medium 只清高置信嵌入噪声，保护人名/全角数值/卡牌。"""
        noise = '　　０当然，这种特训只是简单的一些动作训练，让他们看上去更有军人的样子。'
        # 未开 heavy/medium 时一律不动，避免全库普通书误伤。
        self.assertEqual(cv._sweep_antiscrape_residual(noise), noise)
        self.assertEqual(
            cv._sweep_antiscrape_residual(noise, medium=True),
            '　　当然，这种特训只是简单的一些动作训练，让他们看上去更有军人的样子。')
        self.assertEqual(
            cv._sweep_antiscrape_residual(
                '　　３而导演林朝贤很擅长拍这种大片，也非常有能力拍好这片子。',
                medium=True),
            '　　而导演林朝贤很擅长拍这种大片，也非常有能力拍好这片子。')
        self.assertEqual(
            cv._sweep_antiscrape_residual('　　“张小姐，欢迎~~”②', medium=True),
            '　　“张小姐，欢迎~~”②')
        legit = [
            '　　陆朝夕歪头看了他一眼。',
            '　　陆压道人和伍先生都笑了。',
            '　　他走进房间，收拾东西。',
            '　　队伍里所有人都到了。',
            '　　他们走在大陆上。',
            '　　【阿柿与你的亲密度提升了５点】',
            '　　他目前的亲密度１００',
            '　　第一回合１３秒ＫＯ获胜！',
            '【古代的机械融合魔法卡效果：①：从自己的手卡・场上把「古代的机械」融合怪兽卡决定的融合素材怪兽送去墓地，把那1只融合怪兽从额外卡组融合召唤。】',
        ]
        for line in legit:
            for mode in ({'medium': True}, {'heavy': True}):
                with self.subTest(line=line[:20], **mode):
                    self.assertEqual(
                        cv._sweep_antiscrape_residual(line, **mode), line)
        # C 类汉字/数值词、人名和面板圈号不得被 medium/heavy 误删。
        legit2 = [
            '　　你家门黄金做的，一脚下去就是贰佰！',
            '　　她意识到只有久世羽才能让她肆无忌惮地释放本性！',
            '　　“哎呦……三玖你挡路干嘛？”',
            '　　文斯莫克家族的长女蕾玖挑眉喝道：“喂！别太过分了。”',
            '　　御灵：①金刚恶魔森源暴熊③蛮荒狂血',
            '　　品质：①稀有五星极品三星③绝世五星',
            '　　种族：①恶魔族兽族③混血龙族',
        ]
        for line in legit2:
            for mode in ({'medium': True}, {'heavy': True}):
                with self.subTest(line=line[:20], **mode):
                    self.assertEqual(
                        cv._sweep_antiscrape_residual(line, **mode), line)
        # 圈号 + 连续数字注入仍要清掉（r046 类重复水印 token）。
        self.assertEqual(
            cv._sweep_antiscrape_residual(
                '　　“你真备1⑦⑨60③⑦⑨②想培养我出道，备1⑦⑨60③⑦⑨②而不是金屋藏娇？”',
                medium=True),
            '　　“你真备想培养我出道，备而不是金屋藏娇？”')
        # 人名/常用词在重度清扫下也不得被当作噪声汉字删除。
        self.assertEqual(
            cv._sweep_antiscrape_residual('　　陆朝夕和伍先生一起收拾队伍。④', heavy=True),
            '　　陆朝夕和伍先生一起收拾队伍。')
        self.assertEqual(
            cv._sweep_antiscrape_residual('　　身后传来一阵肆无忌惮的狂笑声④', heavy=True),
            '　　身后传来一阵肆无忌惮的狂笑声')
        self.assertEqual(
            cv._sweep_antiscrape_residual('　　你家门黄金做的，一脚下去就是贰佰！④', heavy=True),
            '　　你家门黄金做的，一脚下去就是贰佰！')

    def test_round12_card_stats_tail_preserved(self):
        """卡牌/面板数值收尾：`ＡＴＫ：１５００ＤＥＦ：１５００】` 不得被行尾规则削掉。"""
        for line in (
            '【战士族／效果ＡＴＫ：１５００ＤＥＦ：１５００】',
            '【恶魔族／效果ＡＴＫ：１４００ＤＥＦ：１８００】',
            '【混沌幻魔阿米泰尔ＡＴＫ：０→１００００】',
            '攻击力：１５００',
            '防御力：１８００',
            '攻击力：１５００】',
        ):
            with self.subTest(line=line[:24]):
                self.assertEqual(cv.sweep_scatter_ads(line), line)

    def test_two_pass_noise_spans_still_deleted(self):
        # round9 发现：宽泛的希腊/数学/圈号保护会让真实乱码广告段逃漏；
        # 收紧后以下噪声段必须仍被 two_pass 删除（不得为保术语而放行乱码）。
        noise_lines = [
            '　　⒍‰…si×',
            '　　⑴『②■×',
            '　　救:、⒋-〇⊥∩④三≈］⑸陆◆四',
            '　　群∞:玖◎④↓捌＃★⒉４弎×@毶０=伍',
            '　　裠Ⅹ',
            '　　镹⊙琉俬翏qі玐（二）把令',
            '　　тσ55.￠σм',
            '　　з68',
            '　　Ω81Δ',
            '　　⑵疚零',
            '　　⑻＋＂㈤qi',
        ]
        for line in noise_lines:
            with self.subTest(line=line[:22]):
                rng = self.db.two_pass_confirm(line)
                self.assertTrue(rng, line)
                # 至少吸附该噪声段（避免保护规则整段放行）
                self.assertTrue(
                    ''.join(line[a:b] for a, b in rng).strip(), line)


if __name__ == '__main__':
    unittest.main()
