# -*- coding: utf-8 -*-
"""v1.59 回归测试：长篇网文实测残余广告治理 + 正文/拟声/颜文字零误伤保护。

覆盖根因：
  1. clean_single_file_v2 后置过滤 `_ROMAN_TAIL_RE` / `_CN_DIG` 误豁免完整 QQ 广告；
  2. `_is_prose_like_span` 引号分支与 `_has_protectable_dict_word` 误豁免高密度 QQ 广告；
  3. 切罗基/哥特/古意大利/吕基亚/卢恩/格鲁吉亚/拉丁扩展 D&E/APL/加拿大音节等异体锚点；
  4. `sweep_junk_insert` 把高频注入拆字 `亻尔`/`衤三`/`吧罒`/`越漪` 误当书内人名保护；
  5. `sweep_exotic_insert` / `_strip_head_ad_prefix` 遇括号数字/群标记/空格腰斩留残；
  6. 混淆月漪水印 `*月-*-yi~首++发##`、双向覆盖符 `U+202E/U+202C`、跨缝成词 `附[广告]身`；
  7. `_apply_first_char_ad_deletion` 拟声词（`咻咻咻咻咻` / `唔唔唔唔唔唔唔唔`）与颜文字保护。
"""

import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
ENG = os.path.join(ROOT, 'engine')
if ENG not in sys.path:
    sys.path.insert(0, ENG)

import cleaner_v4 as cv
from ad_word_db import AdWordDB


def _make_db() -> AdWordDB:
    db = AdWordDB()
    db.load_from_file(os.path.join(ROOT, 'data', 'ad_word_db.json'))
    db._disable_disk_save = True
    return db


def _clean_lines(lines: list[str], db: AdWordDB) -> list[str]:
    with tempfile.TemporaryDirectory(prefix='ncs_v159_') as td:
        inp = os.path.join(td, 'in.txt')
        out = os.path.join(td, 'out.txt')
        with open(inp, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines) + '\n')
        cv.clean_single_file_v2(inp, out, ad_db=db)
        with open(out, 'r', encoding='utf-8') as f:
            return f.read().splitlines()


class TestMagicGirlResidualFixesV159(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = _make_db()

    def test_roman_tail_and_cn_dig_no_longer_exempt_qq_ads(self):
        """后置 _ROMAN_TAIL_RE 与 _CN_DIG 不得误豁免含圈号/异体/多罕见字的 QQ 广告。"""
        src = [
            '第一章 战斗',
            '　　在战场上，哪怕是一秒钟三罒铃VIᎥ鸸鸸思玐逝 的分神也会造成严重后果。',
            '　　“既然这样的话——越漪 仪邻盈起𝙵④伍⑨罒I　X八”',
            '　　指尖传来的温度，比平时裙·③似林崎侕II泗覇似要高出那么一点点。',
            '疚⊙⑥4陸泣扒弍VιI𝐖𝒷⒩I　　北极星和天狼星点点头，神色坚定。',
            '　　林青默伊齐留𝘖依三二（二!）⑨E⑰r默攥紧了拳头。',
            '　　身为自己的正牌男友，‎（‍七‌）​5⁡弍Ɛ⊙思⑼‎棋⁢陕咝居然当着她的面去亲偷腥猫！',
        ]
        out = _clean_lines(src, self.db)
        self.assertEqual(out[1], '　　在战场上，哪怕是一秒钟的分神也会造成严重后果。')
        self.assertEqual(out[2], '　　“既然这样的话——”')
        self.assertEqual(out[3], '　　指尖传来的温度，比平时要高出那么一点点。')
        self.assertEqual(out[4], '　　北极星和天狼星点点头，神色坚定。')
        self.assertEqual(out[5], '　　林青默默攥紧了拳头。')
        self.assertEqual(out[6], '　　身为自己的正牌男友，居然当着她的面去亲偷腥猫！')

    def test_quote_and_dict_word_guards_and_edge_prose_preservation(self):
        """搭界引号与偶发撞词不豁免高密度 QQ 广告，同时保留边缘正文词与跨缝词。"""
        src = [
            '第一章 对话',
            '　　“说白了不就是邻居么，真说起来还不如恋人关系吧。”删罒邻（七）（二）倭𝜐四疤肆',
            '　　“没事，懂你意思印七硫意衤三二鸸疚陾。”苏远耸了耸肩。',
            '　　“……我哪里不正常了？”林青反驳。‏yI⁢令旗罢！⁠逝弃逝邬　3（六）',
            '　　“侕盈删务（七）玖（六）（三）倭难道不是吗？”',
            '　　叫得不亦乐乎，不知道的还以为被公公附（‏六⁤）‌⁡易气‌I‏児　ᵥ‎ιᎥ‎Isl飼8身了呢！',
        ]
        out = _clean_lines(src, self.db)
        self.assertEqual(out[1], '　　“说白了不就是邻居么，真说起来还不如恋人关系吧。”')
        self.assertEqual(out[2], '　　“没事，懂你意思。”苏远耸了耸肩。')
        self.assertEqual(out[3], '　　“……我哪里不正常了？”林青反驳。')
        self.assertEqual(out[4], '　　“难道不是吗？”')
        self.assertEqual(out[5], '　　叫得不亦乐乎，不知道的还以为被公公附身了呢！')

    def test_exotic_scripts_radicals_and_watermarks_cleaned(self):
        """异体字母、拆字偏旁 `亻尔`/`衤三`/`箘`、混淆 `月漪首发`、双向控制符清净。"""
        src = [
            '第一章 异体与拆字',
            '　　“嗷——！！！！箘祁亻尔氵邻肆Ꭻiꭒ齐山死！！”',
            '　羣·伞逝冥齐児\u200e二\u2061司b\u2062ꭺ\u2060𐌔i\u200b　————',
            '　　哼，就这么自信群‍·‎‌聊‍伊𐊈‌流壹衤‌三（‌二）迩揪亻尔吗？',
            '　　那双一向以冷静熘伊ϳ一ᘔ拔罒_肆覇自持著称的眼眸泛起了湿润。',
            '　　“……好吧，我承认群 \u202e逝uᎥl~;溜玖\u202cVɩ鳍罢児扒。”',
            '　　那浸染*月-*-yi~首++发##绝望般深邃的暗黑五芒星眼眸。',
            '　　听完苏远的话，晨星不箘　艺器镏依叄栮二鸠由得愣住了。',
            '亦铃意⑦咝午就事镹（八）·裙　　何意味啊？',
            '　　“少啰\u202c嗦！”',
        ]
        # 追加 6 次不同上下文的 `亻尔` 广告模拟全书高频注入，确保不被 _NAME_FREQ 误当人名
        src.append('　　毕竟吃了北极星那⑵\u200b0亻\u200f尔\u2064陾\u2063\u2060y\u2064i\u2060⍳Ꭵ|𝝙⒔\u200cO爸亻尔么多魔力。')
        src.append('　　通讯铃声作响，不亻尔@玲ɘʀ侕𝛷印ЅᎪn𝐷溜&爸尔绝于耳。')
        src.append('亻尔\u2060Ⅰ3巫\u200f七九\u200d留\u200c鏾爾\u2061　　有时候，善意的谎言也是很有必要的。')
        src.append('　　“………………亻\u200b尔易\u2060厁⑸祁九⑥\u200f衫⑵”')
        src.append('　　刚才那个对话，究竟是何意味？𝗸\u200e~\u200fe\u2063r\u2063玲2児⑴三铃⒢:把亻\u200f尔')
        src.append('　　“这样胡乱的攻击，q|亻尔鏾灵（四）（九）起③⑷即便伤到北极星也没关系吗？”')
        out = _clean_lines(src, self.db)
        self.assertEqual(out[1], '　　“嗷——！！！！！！”')
        self.assertEqual(out[2], '　　————')
        self.assertEqual(out[3], '　　哼，就这么自信吗？')
        self.assertEqual(out[4], '　　那双一向以冷静自持著称的眼眸泛起了湿润。')
        self.assertEqual(out[5], '　　“……好吧，我承认。”')
        self.assertEqual(out[6], '　　那浸染绝望般深邃的暗黑五芒星眼眸。')
        self.assertEqual(out[7], '　　听完苏远的话，晨星不由得愣住了。')
        self.assertEqual(out[8], '　　何意味啊？')
        self.assertEqual(out[9], '　　“少啰嗦！”')
        self.assertEqual(out[10], '　　毕竟吃了北极星那么多魔力。')
        self.assertEqual(out[11], '　　通讯铃声作响，不绝于耳。')
        self.assertEqual(out[12], '　　有时候，善意的谎言也是很有必要的。')
        self.assertEqual(out[13], '　　“………………”')
        self.assertEqual(out[14], '　　刚才那个对话，究竟是何意味？')
        self.assertEqual(out[15], '　　“这样胡乱的攻击，即便伤到北极星也没关系吗？”')

    def test_prose_onomatopoeia_emoji_kaomoji_preserved(self):
        """重复拟声词、颜文字、Emoji、谐音打码词与数学不等式均完整保留。"""
        src = [
            '第一章 正文保护',
            '　　咻咻咻咻咻！！！',
            '　　“唔唔唔唔唔唔唔唔——！！！！！！！！！！！”',
            '　　过马路没问题的😊，想想都开心(っﾟДﾟ)っ(ᗜ‸ᗜ)！',
            '　　【真夜：@苏远，什么时候回来，想你惹(；′⌒`)。】',
            '　　北极星，极致的情绪≠极端的情绪啊！一个女人≈500只鸭子。',
            '　　【叮！支〇宝到账！】',
            '　　小心被捉〇，感觉不如〇神。',
            '　　真夜：“¿”',
        ]
        out = _clean_lines(src, self.db)
        self.assertEqual(out, src)

    def test_v160_helium_audit_residuals_and_prose_rescues(self):
        """v1.60：Helium 全量审计发现的盗站水印变体/孤立括号符号/边缘高频字/标题正文注入与正文抢救。"""
        src = [
            '第一卷：049：“偷吃就得当面才爽依l\u2060Ꭵng\u2063齐.\u2060⓼斯鳍\u200c飼巫⑥！”',
            '　　而且正是确认了林青安全抵貳盈\u2062\u200b氵I\u200f物\u200e企\u2062氿榴叁贰\u200f达避难所。',
            '　　取ѕαn似玲气陾栮寺八丝-栎怡而代之的是越来越近的身影！',
            '　　说起魔悦怡熘意琦①亻尔罢Ѕɩ咝八力，夜枭，我问你个事儿——',
            '　　正牌情侣越已易妻陆意3陾爾⑨Ii！',
            '　　暗梦的声音好似越$已亦灵霓爸^四起逝洽⑥那并非刻意的宣告。',
            '　　“我有壹令！气虾俬霓四⑤VI-裙问题！”',
            '　　“（啊？）”齐弍3铃咝氿（七）掺是',
            '　　“再睡五分钟好了。一陵泣bA$师弃5i舞-熘”',
            '　　维克惊恐地睁大双眼：“为泣\u2061𝙛2\u200c𝟮o=\u2061散𝕕冷~寺\u2061蹴\u2061泣厁寺什么……我会输……”',
            '　　对于灵魂方峮_翼⑺溜衣叁弍贰酒倭面的研究，夜枭肯定比他更深。',
            '　　前有天狼星⑺，倭3铃\u2061\u200d死\u200f^咎泣\u20633师虎视眈眈，后有天王星暗中偷窥。',
            '　　那位大人的禁脔QU-η⑵　　磷倭贰1氵龄岜贰，你不要命啦！',
            '　　最终直接进行一个话题的转?\u200eIІ\u2061ji。\u200fu\u2060奇瘤镹⑴傘岜翏移——',
            '　　漆黑的五芒星眼眸中倒映着她/月・漪／首＊发ー们的身影。',
            '　　听完苏远的话，晨星不箘　艺器镏依叄栮二鸠 二由得愣住了。',
            '　　但被对方当场pas月_漪~首#发*s多少还是有点伤人的！',
            '　　怎么越听越有种R〇8小黄油的错觉呢！',
            '　　【林青：方便在群里说吗？月/漪-首*发~】',
            '　　行事诡秘，极韭零  1094352262少在外界活动。',
        ]
        out = _clean_lines(src, self.db)
        self.assertEqual(out[0], '第一卷：049：“偷吃就得当面才爽！”')
        self.assertEqual(out[1], '　　而且正是确认了林青安全抵达避难所。')
        self.assertEqual(out[2], '　　取而代之的是越来越近的身影！')
        self.assertEqual(out[3], '　　说起魔力，夜枭，我问你个事儿——')
        self.assertEqual(out[4], '　　正牌情侣！')
        self.assertEqual(out[5], '　　暗梦的声音好似那并非刻意的宣告。')
        self.assertEqual(out[6], '　　“我有问题！”')
        self.assertEqual(out[7], '　　“（啊？）”')
        self.assertEqual(out[8], '　　“再睡五分钟好了。”')
        self.assertEqual(out[9], '　　维克惊恐地睁大双眼：“为什么……我会输……”')
        self.assertEqual(out[10], '　　对于灵魂方面的研究，夜枭肯定比他更深。')
        self.assertEqual(out[11], '　　前有天狼星虎视眈眈，后有天王星暗中偷窥。')
        self.assertEqual(out[12], '　　那位大人的禁脔，你不要命啦！')
        self.assertEqual(out[13], '　　最终直接进行一个话题的转移——')
        self.assertEqual(out[14], '　　漆黑的五芒星眼眸中倒映着她们的身影。')
        self.assertEqual(out[15], '　　听完苏远的话，晨星不由得愣住了。')
        self.assertEqual(out[16], '　　但被对方当场pass多少还是有点伤人的！')
        self.assertEqual(out[17], '　　怎么越听越有种R〇8小黄油的错觉呢！')
        self.assertEqual(out[18], '　　【林青：方便在群里说吗？】')
        self.assertEqual(out[19], '　　行事诡秘，极少在外界活动。')

    def test_v161_two_pass_wu_and_remaining_residuals(self):
        """v1.61：two_pass 独立识别 `貳盈氵I物企氿榴叁贰` + 全书剩余 20 处残渣收口 + `来`/`支〇宝` 误吞修复。"""
        # 1) 即使关闭散点清扫（仅跑 two_pass，如复核分析/断缝扫描路径），`物` 桥接也必须整段删净
        line_wu = '　　而且正是确认了林青安全抵貳盈\u2062\u200b氵I\u200f物\u200e企\u2062氿榴叁贰\u200f达避难所。'
        cleaned_tp, _ = cv._apply_two_pass_cleaning(line_wu, self.db, min_ad_cluster=5)
        self.assertEqual(cleaned_tp, '　　而且正是确认了林青安全抵达避难所。')
        # 正文里的 `物`（怪物/魔物/物体/礼物）绝不误伤
        prose_wu = '　　这件礼物和那只魔物都是关键物体。'
        cleaned_prose, _ = cv._apply_two_pass_cleaning(prose_wu, self.db, min_ad_cluster=5)
        self.assertEqual(cleaned_prose, prose_wu)

        # 2) 端到端全管线：覆盖 Helium 第二轮扫出的高/中优先级残留 + 2 处正文误吞修复
        src = [
            '第一章 终极收口',
            '　　林青散⑷0鳍⑵②四VIIIsi心里一紧，表情有点僵硬：“我怎么了？”',
            '　　总之，以后咱一定会好好注意，尽量一口气\u3000\u200f玖𐌏琉\u200d是陸\u3000旗\u2064岜迩\u200d拔\u2063\u200b写完的！',
            '　　夜莺当即摆正姿态，行⑶是令`气        \u3000児（二）死罢sl了一个标准的礼仪。',
            '　　我要对她\u3000\u2062栮⑨磷!eAʀ\u200e陾\u200f尹𝞹\u200c&y⑶灵𝛚\u3000\u200b拔\u2061栮采取遏制手段。',
            '　　眼瞳剧烈越已 吆冷①ϳ丝ϛ蹴罒九坝地抖动起来。',
            '　　对于灵魂方峮_翼⑺溜衣\u200b叁\u200b弍\u200f贰酒倭\u2064面的研究，夜枭肯定比他更深。',
            '　　守护骑er亿厁五崎氿镏（三）（\u3000二）士！',
            '　　那很有可能就会有无（\u3000-二）       冷尔陾衣)伞冷⑻2辜的路人遭殃。',
            '　　“那栎怡Vl依⑺⑴尔    ṁIiI四⍳\u3000V巴你打算……！”',
            '　　“唔！;溜伊漆艺e;r⑻飼四（八）”',
            '　　—月漪*漆<倭氵O*𝜥似咎鳍陕是—',
            '　　当场惊呆        \u200e\u3000児9\u200f\u200b旗\u200d锍韭引氵罢\u200b陆\u2062了！',
            '\u3000.陾异彡焐器疚榴伞迩-群\u3000露比闻言笑了笑。',
            '\u3000异l\u200bi\u200b$Ը\u200b…g衣\u200f企⑷w\u200fᏬ咎\u200f事久8\u3000忍住，还不能笑！',
            "镹…陵轳ɩV6祁玐贰'Ꮟ8aa\u3000\u3000“………………”",
            '翼⊙⑴祁逝%屋 氿e④jiu吧\u3000\u3000“大家……”',
            '　　与7貳氵另]罒究琦鏾死 ,囷暗梦几乎如出一辙的温柔语气。',
            '　　“？”（九）冷轳寺锍齐坝侕扒·qսn',
            '　　“好了好了，我这不是来鸸引衫\u200e五\u2062⑦⑼刘珊亻尔了吗~”',
            '　　【滴！\u200e溜翼\u2061崎Ӏ\u200c\u3000\u200e$\u2064尔\u2061\u200b捌\u2063事\u2064司\u2060坝支〇宝到账，10000元。】',
        ]
        out = _clean_lines(src, self.db)
        self.assertEqual(out[1], '　　林青心里一紧，表情有点僵硬：“我怎么了？”')
        self.assertEqual(out[2], '　　总之，以后咱一定会好好注意，尽量一口气写完的！')
        self.assertEqual(out[3], '　　夜莺当即摆正姿态，行了一个标准的礼仪。')
        self.assertEqual(out[4], '　　我要对她采取遏制手段。')
        self.assertEqual(out[5], '　　眼瞳剧烈地抖动起来。')
        self.assertEqual(out[6], '　　对于灵魂方面的研究，夜枭肯定比他更深。')
        self.assertEqual(out[7], '　　守护骑士！')
        self.assertEqual(out[8], '　　那很有可能就会有无辜的路人遭殃。')
        self.assertEqual(out[9], '　　“那你打算……！”')
        self.assertEqual(out[10], '　　“唔！”')
        self.assertEqual(out[11], '　　——')
        self.assertEqual(out[12], '　　当场惊呆了！')
        self.assertEqual(out[13], '\u3000\u3000露比闻言笑了笑。')
        self.assertEqual(out[14], '\u3000\u3000忍住，还不能笑！')
        self.assertEqual(out[15], '\u3000\u3000“………………”')
        self.assertEqual(out[16], '\u3000\u3000“大家……”')
        self.assertEqual(out[17], '　　与暗梦几乎如出一辙的温柔语气。')
        self.assertEqual(out[18], '　　“？”')
        self.assertEqual(out[19], '　　“好了好了，我这不是来了吗~”')
        self.assertEqual(out[20], '　　【滴！支〇宝到账，10000元。】')

    def test_v162_full_book_blind_audit_fixes(self):
        """v1.62：全书双向 100% 盲审发现的根因批量收口（`无` 夹心桥 / `罒⊙` 误判颜文字 / 广告内插标点 / 英文与正文词抢救）。"""
        # 1) two_pass 独立路径支持 `无` 夹心桥接
        line_wu_tp = '　　“……成、成功了⓶仪伞无泣揪陆删児！”'
        cleaned_tp, _ = cv._apply_two_pass_cleaning(line_wu_tp, self.db, min_ad_cluster=5)
        self.assertEqual(cleaned_tp, '　　“……成、成功了！”')

        # 2) 全管线：覆盖双向盲审确认的 30+ 处残渣、标点切口与正文抢救
        src = [
            '第一章 全书盲审回归',
            '　　“……成、成功了⓶仪伞无泣揪陆删児！”',
            '　　“……你、你观察迩一③无弃酒留⑶eɾ得还挺仔细的嘛。”',
            '　　“她已经进入这座城市了，很快就会找爾\u2063意傘\u2061无气氿榴傘I\u2063I到你。”',
            '　　林青乖巧地点了点头，脑子里想的却是ɩI盈衫"无起酒留散洱玥漪别的事情……',
            '　　晨星的声宭\u2063 壹球\u200b\u2061妻拔四\u2060弃si无l|u音平淡如水。',
            '　　始终悬停在手杖⑦贰傘龄四⍳。ꭓ棋氵飼的尖端。',
            '　　于是苏远韭Ꮣɩnq|Іụ司V、I妻紦爾~8只能举手投降。',
            '　　“正准备叫印〇亿⑦师务九！si揪捌你起床呢。”',
            '　　“苏远，她们……是谁衣妻硫意掺ІI倭？^疚贰？”',
            '　　“呃盈令艺⑦④。焐韭丝⑨岜(！”',
            '　　林青那激烈的反应，？揪0溜逝硫%VιI玐②捌当即吓了苏远一大跳。',
            '　　不是，您在干吗这是？—爾\u2064疑衤三o 伍I崎究流鏾尔',
            '　　同—\u200c\u200e𝐻依𝟹\u2060   ⒃\u200e邻器\u2062芭Ѕ        i\u200b起\u2060罒\u2060⑸、\u2060锍时，一种酥酥麻麻的感觉。',
            '　　她的声音轻柔，却透着毋庸置疑的九林VᎥ寺νI7疤lIⅧ·悦"怡—认真。',
            '　　不是，这节奏是不玖笼遛④⑥气芭栮拔是有点太快了？',
            '　　得到了暗梦的回答，当即将体内的依球柒虾⑷奇④伍ӏ)|u群·聊魔力尽数灌入！',
            '　　一旁的银狐立刻表示抗议：“主人是伊祁⑥（一）珊侕陾究贰我的专属称呼！”',
            '　　不同于银狐和夜枭的翼冷柒罢c罒泣（四）儛锍不理解，苏远则是深表同意。',
            '　　作为才刚刚给自家正牌女友扣上一顶原镏盈7异（ 二\u3000）𝕞覇罒是吧谅帽的苏远，表情顿时一僵。',
            'I玲易祁斯务疚҈就把\u3000\u3000“这样啊……”',
            '\u30003（四） ⊙（七）侕贰逝 （八）四\u3000“只不过，怎么说呢……”',
            '　　“光炮！（Pha<⑼邻\u2060柳四\u2064鹨\u200e七\u200e玐二@\u200b八ser）”',
            '　　“多重炮击！（MultipleArt⑥衣七衣O⍳I玐私⑷吧illeryStrikes）”',
            '　　“形态转化·炮！（Ca印齐l\u3000i uI删亻尔{迩蹴⑵群nnonMode）”',
            '　　就看到手机屏幕传来的V艺冥Ⅶ扒咝企4Vꮩɩ信通话。',
            '　　那就请做好进入战败箘鸠铃镏事刘 \u200b漆\u2060扒贰\u2060紦CG的心理准备吧！',
            '　　苏远注视着琉歌专注于冰淇（二）①叄吾起IхVІ删⑵ϙ0U-N淋的模样。',
            '　　便是那些黑不IX冥\u200bliu四榴柒捌尔罢溜秋的锁链。',
            '　　怕不是又将会是一\u200f爾韭七\u2061榴鸠尹三ᵥ\u200b\u200fIIІ瘤场腥风血雨！',
            '　　三道辉光闪烁一}I⑦遛尹]3侕⑵jiս⑵瞬，星灵使者现身于此。',
            '　　面对夜枭那堪比X光疑弃𝕗熘翼散?二倭鸠倭扫描般的审视目光，苏远没有说话。',
            '　　窝在手推车的金属车（二）零二Er衣叄林ba倭]筐里。',
            '　　⑦{\u2064栮鏾\\\u200b零事疚\u200c漆散似呱！说好的一同跟踪监视苏远！',
            '　　强〇？',
            '　　第一节课，就这样开始了。',
            '　　林青可裙-児零贰２⑴掺磷疤貳是千叮咛万嘱咐要保守秘密的。',
            '　　维克即使是在不吸收那么多魔气的情况下，也是e\u2063ᚱ\u200fI\u2062\u200b③𐍅⑺\u2060\u200e⑨刘（三）贰\u200e一个极其强大的敌人。',
        ]
        out = _clean_lines(src, self.db)
        self.assertEqual(out[1], '　　“……成、成功了！”')
        self.assertEqual(out[2], '　　“……你、你观察得还挺仔细的嘛。”')
        self.assertEqual(out[3], '　　“她已经进入这座城市了，很快就会找到你。”')
        self.assertEqual(out[4], '　　林青乖巧地点了点头，脑子里想的却是别的事情……')
        self.assertEqual(out[5], '　　晨星的声音平淡如水。')
        self.assertEqual(out[6], '　　始终悬停在手杖的尖端。')
        self.assertEqual(out[7], '　　于是苏远只能举手投降。')
        self.assertEqual(out[8], '　　“正准备叫你起床呢。”')
        self.assertEqual(out[9], '　　“苏远，她们……是谁？”')
        self.assertEqual(out[10], '　　“呃！”')
        self.assertEqual(out[11], '　　林青那激烈的反应，当即吓了苏远一大跳。')
        self.assertEqual(out[12], '　　不是，您在干吗这是？')
        self.assertEqual(out[13], '　　同时，一种酥酥麻麻的感觉。')
        self.assertEqual(out[14], '　　她的声音轻柔，却透着毋庸置疑的认真。')
        self.assertEqual(out[15], '　　不是，这节奏是不是有点太快了？')
        self.assertEqual(out[16], '　　得到了暗梦的回答，当即将体内的魔力尽数灌入！')
        self.assertEqual(out[17], '　　一旁的银狐立刻表示抗议：“主人是我的专属称呼！”')
        self.assertEqual(out[18], '　　不同于银狐和夜枭的不理解，苏远则是深表同意。')
        self.assertEqual(out[19], '　　作为才刚刚给自家正牌女友扣上一顶原谅帽的苏远，表情顿时一僵。')
        self.assertEqual(out[20], '\u3000\u3000“这样啊……”')
        self.assertEqual(out[21], '\u3000\u3000“只不过，怎么说呢……”')
        self.assertEqual(out[22], '　　“光炮！（Phaser）”')
        self.assertEqual(out[23], '　　“多重炮击！（MultipleArtilleryStrikes）”')
        self.assertEqual(out[24], '　　“形态转化·炮！（CannonMode）”')
        self.assertEqual(out[25], '　　就看到手机屏幕传来的V信通话。')
        self.assertEqual(out[26], '　　那就请做好进入战败CG的心理准备吧！')
        self.assertEqual(out[27], '　　苏远注视着琉歌专注于冰淇淋的模样。')
        self.assertEqual(out[28], '　　便是那些黑不溜秋的锁链。')
        self.assertEqual(out[29], '　　怕不是又将会是一场腥风血雨！')
        self.assertEqual(out[30], '　　三道辉光闪烁一瞬，星灵使者现身于此。')
        self.assertEqual(out[31], '　　面对夜枭那堪比X光扫描般的审视目光，苏远没有说话。')
        self.assertEqual(out[32], '　　窝在手推车的金属车筐里。')
        self.assertEqual(out[33], '　　呱！说好的一同跟踪监视苏远！')
        self.assertEqual(out[34], '　　强〇？')
        self.assertEqual(out[35], '　　第一节课，就这样开始了。')
        self.assertEqual(out[36], '　　林青可是千叮咛万嘱咐要保守秘密的。')
        self.assertEqual(out[37], '　　维克即使是在不吸收那么多魔气的情况下，也是一个极其强大的敌人。')

    def test_v163_extreme_single_char_boundary_fixes(self):
        """v1.63：攻克全书 16 处极端单字缺字/单字残留边界（7/7 缺字清零 + 9 处单字残渣收口）。"""
        src = [
            '第一章 极端单字边界',
            # 构造适量全书高频上下文（变身器、似是、委屈巴巴、美好的），模拟真实整书频次环境
            '　　林青拿起变身器，又看了一眼变身器，再确认了变身器和变身器以及变身器的状态。',
            '　　她委屈巴巴地看着苏远，又委屈巴巴地撇嘴，委屈巴巴地叹气，委屈巴巴地低头，委屈巴巴地嘀咕。',
            '　　这是最美好的回忆，最美好的时光，最美好的笑容，最美好的夜晚，最美好的承诺，最美好的相遇，最美好的明天，最美好的愿望，最美好的景色，最美好的瞬间。',
            # 7 处极端缺字/缺符全抢救
            '　　“什么！那个星灵使者抢走了你的变身器⑶⑷O7爾二私𝜃玐4·踆？！”',
            '　　只见林青一把攥裠厁是%磷       \u3000鳍児二是1紦⑷住变身器。',
            '　　粉底的高跟长筒靴落在地面上，发出啪嗒的轻陸伊棋衣er⑻④④紦箘微声响。',
            '　　“苏远艺琦|iu盈三弍亻尔韭陾~！”',
            '　　敌人还没有解决，也不一定能对付得了那只机械怪兽吧阅-0漪弃爾删笼⑷九⑦陕思！',
            '　　“刚才那个児酒琦刘韭依III紦陸是……”',
            # 9 处极端单字/标点残留全收口
            '　　“（直播需要实名认证吧？）”夜枭在脑海中越漪 jiu〇六似陸泣6̷ꭺ迩巴问。',
            '　　————尔陵洱洱⓵s a𐌍𝞴笼吧 侕',
            '　　“我可不酒冷锍思榴vII（八）\u3000鸸爸想变成你这样的丑八怪！”',
            '　　苏远一脸诧异：“不好笑吗？还是伊气流)尹-散贰二玖贰说你们没get到笑点？”',
            '　　“就、就是说柒陾陕零IV鸠ṁᎥ=I删泗。啊！”',
            '　　她们𝓃𝒁𝓳删师灵⑦亻尔陾似罢似是守护骑士！不是精灵！',
            '　　一分钟后，真夜又委屈qụ𐌍-棋二ЅᎪη霖思疚旗伞是巴巴地走了出来，满脸不忿！',
            '　　为了让你能在第一时间见到她最美好就笼轳⑷刘𐊈吧lIȣ的模样，特地守在你身边。',
            '　　开挂衣妻鹨医鏾洱貳疚栮月/漪-了是吧晨星！',
        ]
        out = _clean_lines(src, self.db)
        self.assertEqual(out[4], '　　“什么！那个星灵使者抢走了你的变身器？！”')
        self.assertEqual(out[5], '　　只见林青一把攥住变身器。')
        self.assertEqual(out[6], '　　粉底的高跟长筒靴落在地面上，发出啪嗒的轻微声响。')
        self.assertEqual(out[7], '　　“苏远~！”')
        self.assertEqual(out[8], '　　敌人还没有解决，也不一定能对付得了那只机械怪兽吧！')
        self.assertEqual(out[9], '　　“刚才那个是……”')
        self.assertEqual(out[10], '　　“（直播需要实名认证吧？）”夜枭在脑海中问。')
        self.assertEqual(out[11], '　　————')
        self.assertEqual(out[12], '　　“我可不想变成你这样的丑八怪！”')
        self.assertEqual(out[13], '　　苏远一脸诧异：“不好笑吗？还是说你们没get到笑点？”')
        self.assertEqual(out[14], '　　“就、就是说啊！”')
        self.assertEqual(out[15], '　　她们是守护骑士！不是精灵！')
        self.assertEqual(out[16], '　　一分钟后，真夜又委屈巴巴地走了出来，满脸不忿！')
        self.assertEqual(out[17], '　　为了让你能在第一时间见到她最美好的模样，特地守在你身边。')
        self.assertEqual(out[18], '　　开挂了是吧晨星！')

    def test_v164_book2_antiscrape_and_vertical_fixes(self):
        """v1.64：混合拼接重度反爬书（局部窗口判定/纵列撒点/锚点混淆块/句内散点/6类缺字抢救）。"""
        # 构造足够密度的重度反爬文本（触发 heavy 模式），同时加入高频人名上下文（特蕾娅/维什黛尔/普瑞斯）
        ctx = [
            '第一章 重度反爬与纵列撒点回归',
            '　　特蕾娅点点头，维什黛尔和普瑞斯也走了过来，特蕾娅看着特蕾娅和维什黛尔。',
            '　　特蕾娅再次确认了维什黛尔与普瑞斯的话，特蕾娅对维什黛尔说特蕾娅明白了。',
            '　　特蕾娅和维什黛尔一起帮普瑞斯整理资料，特蕾娅对普瑞斯十分敬重。',
        ]
        # 纵列 HEAD（8行连续）+ 纵列 TAIL（6行连续）
        vert_head = [
            '　　羓其他版本',
            '　　五black hairband,diamond pupils',
            '　　⑺明日方舟塞西莉亚',
            '　　瘤{{cecelia(arknights)}}',
            '　　陆明日方舟安比尔',
            '　　⑶{{ckground},',
            '　　si阿尔图罗(n4已有，半废弃)',
            '　　⑵北风女巫卡莱莎（简单复刻版）',
        ]
        vert_tail = [
            '　　整理㈧',
            '　　整理wu',
            '　　西幻凄',
            '　　rt,⑹',
            '　　彩色线条（看画风，不稳定）戮',
            '　　black soul风格児',
        ]
        # 缺字抢救 + 重度混淆块 + 句内散点 + 整行纯谐音 QQ 号 + 正文词保护
        cases = [
            # 1) 稀有人名字/词典词桥接保护（特蕾娅/贪婪/汹汹/畸变魔/长裙/浑身一颤/，一股/纱衣/研究）
            '　　莱恩看着特蕾⒈娅，那双浅红色⑺的瞳3孔里写满了期9待和紧⑵张。捌◎」③〕〈㈢≡⒌’？',
            '　　“特蕾９娅，”莱恩4放下水㈧杯，身体微二微前倾4，目光变得深㈢邃。',
            '　　他俯下⒈身，０温热的气息⒎喷在特⒊蕾娅⒐的耳廓上，让⒉她浑⒏身一⒊颤。⒊‰>⒌~~',
            '　　来的时贰候气势汹９汹，⑷走的时候灰头土脸四，还顺便三当了一回免㈤费的清洁工。㈥□∥⑷｝',
            '　　一件是为⑺阿瓦图逻准④备的，纯白⒈色的长六裙，⑼点缀着细碎的lin银色7丝线，简约而㈧不失优0雅。',
            '　　她看着丽莎jiu狼狈又4迷离的模样⒏，一⑵股莫名其妙si的妒火3从心头三生气。',
            '　　按照莱恩的测２试，真实之９眼的天赋４在升到０S级以后４，可以看穿S级及以５下的天赋。',
            '　　取而代之的，贰是一套极其9华丽，甚四至有些过分暴0露的祭⒋祀纱⒊衣。wu◎￣6※⒋♀§',
            '　　他认得出来⒏，这是⑤他老师柒普瑞斯早liu年间的六一项理论研san究。⒋｀４〖□贰々＾',
            # 2) 重度锚点混淆块（不吞前后正文 `幻光蛛丝衣`/`啜`/`身后`/`维什黛尔`/`十八颗`/`刺杀`/`第一卷 : 126.流浪`）
            '　　她的脸色严肃起来：“这套‘幻光蛛丝衣’，衣０⒎【↓③≠’玖尓⒏々÷3仨［五搜索‰◇:我只借不卖！”',
            '　　“嗯哼，”莱恩刺猬′4折代购～/：柒§肆壹∴陆〓∵玖／零(柒÷≌捌零啜了一口茶，“然后呢？”',
            '　　但她身贰—」⒐si齡●×④散武⒍４嗖嗦：后的缄默却往后缩了缩。',
            '　　“维玖±‘㈣跁２』㈣－⒊）3^●０污ＳｏｕｓＵＯ：什黛尔姐姐，你回来了。”',
            '　　十蒐索:⒐牭捌≤∶二◇㈣〓⑶÷◎⑶№≡零↓◇芜八颗死不瞑目的人头滚落出来。',
            '　　“你竟然还敢想着刺杀找∵□书群：⒏五岓』↓⒍⌒”⑥弎￡←⒋＾≤牭ˇ」贰的事情吗？”',
            '　　第一卷 : 126.壹℃〈０⑦≠㈢＃玖㈡∫ˇ釟¨‖叁］∷仨五嗖嗦：流浪法师杰东卡？',
            '第一卷 ①: 8０4.慈善音７乐会以及人san才学校的9筹办２，∑⒏;≯㈢;＊叁—※伍℃±',
            # 3) 行首全角数字保护英文台词 + 句内纯拼音数字 + 句末标点单字尾巴 + 整行纯谐音 QQ 广告
            '　　５“Greee-tah！”',
            '　　无数穿jiu着各式装si备的冒险者进ba进出出er，吆si喝声混杂lin在一起，充满wu了活力。',
            '　　他抬头看向莱恩，眼神中带着一丝疑惑。玖',
            '　　夷陵伊尔而把伞龄就把',
            # 4) 正文词保护：普通 `人群：` / `虫群：` 不得被误删
            '　　董忘忧哈哈大笑，伸手按下嘈杂的人群：',
            '　　露琪卡的目光捕捉到了逐渐渗透防线的啮生虫群：',
        ]
        # 追加足够行数构造前 500 行重度污染 + 后 123 行干净章节的混合拼接书，验证局部 500 行窗口判定！
        _prefix = ctx + vert_head + vert_tail + cases[:-2]
        pad_heavy = [f'　　测①试②行③文④本⑤第{k}句。' for k in range(max(0, 500 - len(_prefix)))]
        pad_clean = [
            '　　董忘忧哈哈大笑，伸手按下嘈杂的人群：',
            '　　露琪卡的目光捕捉到了逐渐渗透防线的啮生虫群：',
            '　　这是后半本完全干净的正文章节，效果①：力量提升100%，三个人站在广场中央。',
        ] + [f'　　干净章节测试段落第{k}行，莱恩与特蕾娅继续向前走去。' for k in range(120)]
        src = _prefix + pad_heavy + pad_clean
        out = _clean_lines(src, self.db)
        joined = '\n'.join(out)
        # 纵列 HEAD & TAIL 验证
        self.assertIn('　　其他版本', joined)
        self.assertIn('　　明日方舟塞西莉亚', joined)
        self.assertIn('　　{{ckground},', joined)
        self.assertIn('　　阿尔图罗(n4已有，半废弃)', joined)
        self.assertIn('　　北风女巫卡莱莎（简单复刻版）', joined)
        self.assertIn('　　西幻', joined)
        self.assertIn('　　black soul风格', joined)
        # 缺字抢救验证
        self.assertIn('　　莱恩看着特蕾娅，那双浅红色的瞳孔里写满了期待和紧张。', joined)
        self.assertIn('　　“特蕾娅，”莱恩放下水杯，身体微微前倾，目光变得深邃。', joined)
        self.assertIn('　　他俯下身，温热的气息喷在特蕾娅的耳廓上，让她浑身一颤。', joined)
        self.assertIn('　　来的时候气势汹汹，走的时候灰头土脸，还顺便当了一回免费的清洁工。', joined)
        self.assertIn('　　一件是为阿瓦图逻准备的，纯白色的长裙，点缀着细碎的银色丝线，简约而不失优雅。', joined)
        self.assertIn('　　她看着丽莎狼狈又迷离的模样，一股莫名其妙的妒火', joined)
        self.assertIn('真实之眼的天赋在升到S级以后', joined)
        self.assertIn('过分暴露的祭祀纱衣。', joined)
        self.assertIn('理论研究。', joined)
        # 锚点混淆块验证
        self.assertIn('：“这套‘幻光蛛丝衣’，我只借不卖！”', joined)
        self.assertIn('　　“嗯哼，”莱恩啜了一口茶，“然后呢？”', joined)
        self.assertIn('　　但她身后的缄默却往后缩了缩。', joined)
        self.assertIn('　　“维什黛尔姐姐，你回来了。”', joined)
        self.assertIn('　　十八颗死不瞑目的人头滚落出来。', joined)
        self.assertIn('你竟然还敢想着刺杀', joined)
        self.assertIn('第一卷 : 126.', joined)
        self.assertIn('第一卷 : 84.慈善音乐会以及人才学校的筹办', joined)
        # 英文台词、拼音数字、尾巴、整行纯谐音 QQ、干净区块零误伤验证
        self.assertIn('　　“Greee-tah！”', joined)
        self.assertIn('　　无数穿着各式装备的冒险者进进出出，吆喝声混杂在一起，充满了活力。', joined)
        self.assertIn('　　他抬头看向莱恩，眼神中带着一丝疑惑。', joined)
        self.assertNotIn('夷陵伊尔', joined)
        self.assertIn('伸手按下嘈杂的人群：', joined)
        self.assertIn('逐渐渗透防线的啮生虫群：', joined)
        self.assertIn('这是后半本完全干净的正文章节，效果①：力量提升100%，三个人站在广场中央。', joined)


if __name__ == '__main__':
    unittest.main()
