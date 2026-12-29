#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
广告字词数据库 — 人工标注广告字词，分类存储，支持双向扩展检测 + 词语模糊匹配
Ad Word Database — manual ad word annotation, categorized storage, bidirectional detection + fuzzy phrase matching
"""

import re
import json
import os
import tempfile
import unicodedata
from typing import Set, Dict, List, Tuple, Optional
from common_words import COMMON_WORDS


# ============================================================
# 预设广告字符分类
# ============================================================

# 0-9 数字谐音字（只保留广告特异的冷僻变体，常见谐音字移入 HIGH_FREQ_NUMBER）
PRESET_NUMBER_HOMOPHONE = {
    # 大写/正式数字（罕见，广告中常用）
    '壹', '贰', '叁', '肆', '伍', '陆', '柒', '捌', '玖', '拾', '佰', '仟', '〇',
    # 广告特异的谐音变体（正常小说中极少出现）
    '玖', '酒', '久', '旧', '救',                     # 9 谐音（无 就，太常见）
    '玲', '铃', '龄',                                 # 0 谐音（无 另/令/灵，太常见）
    '伞', '散',                                       # 3 谐音
    '霸', '爸', '靶',                                 # 8 谐音（无 把，太常见）
    '尔', '耳',                                       # 2 谐音（无 而，太常见）
    '舞', '捂',                                       # 5 谐音（无 午，太常见）
    '寺',                                             # 4 谐音（无 思/似，太常见）
    '亿',                                             # 1 谐音（无 衣/依，太常见）
    '妻', '戚',                                       # 7 谐音（无 气/期，太常见）
    '溜', '刘', '榴',                                 # 6 谐音（无 留，太常见）
    # v1.01 增补：罕见广告字（正文极少出现，strict 需纳入才能成簇/续接）
    '翏', '鷗', '氿', '诌', '撩',                     # 翏=6/鸥/氿/诌 罕见谐音；撩=广告尾缀（'流群/撩'）
}

# 长得像数字的符号
PRESET_NUMBER_SYMBOL = {
    '①', '②', '③', '④', '⑤', '⑥', '⑦', '⑧', '⑨', '⑩',
    '⑴', '⑵', '⑶', '⑷', '⑸', '⑹', '⑺', '⑻', '⑼', '⑽',
    '⓵', '⓶', '⓷', '⓸', '⓹', '⓺', '⓻', '⓼', '⓽', '⓾',
    '➀', '➁', '➂', '➃', '➄', '➅', '➆', '➇', '➈', '➉',
    '➊', '➋', '➌', '➍', '➎', '➏', '➐', '➑', '➒', '➓',
    '¹', '²', '³', '⁴', '⁵', '⁶', '⁷', '⁸', '⁹', '⁰',
    '₁', '₂', '₃', '₄', '₅', '₆', '₇', '₈', '₉', '₀',
    # 【v1.15 实测增补】带点数字 ⒈-⒐（U+2488-2490）：本书残留 21~49 次/字，
    # 全部出现在广告上下文（`…确实是真品。⒎` 类句末散点），正文 0 次。
    '⒈', '⒉', '⒊', '⒋', '⒌', '⒍', '⒎', '⒏', '⒐',
    # 全角数字 ０-９：句末/行首散点广告常用（已在 QQ_WEIRD_ANCHORS，此处
    # 一并纳入单字字库，使其参与广告字符计数）
    '０', '１', '２', '３', '４', '５', '６', '７', '８', '９',
}

# 群名相关（只保留广告高度特异的字符，常见字移入 HIGH_FREQ_GROUP）
PRESET_GROUP_NAME = {
    '群', '裙', '羣', '号', '號',       # 群/号
    '苍', '灵', '月', '漪',             # 苍灵/月漪 — 广告品牌专有
    '扣', '抠', '筘', '釦',             # QQ 谐音/形近字
    '企', '鹅', '鳥',                   # QQ 企鹅
    '捜',                               # 搜的罕见异体
    # 【v1.51 海贼/大秦/迷雾 实测增补】群族异体 + 品牌另一半
    '峮', '宭', '囷', '说', '説', '說',  # 峮/宭/囷 = 群；说/説/說 = 小说
    '珑', '瓏', '嚨',                   # 灵珑 / 灵瓏（繁体半边，简体书里近乎只当水印）
    '羊',                               # 君羊（君+羊 拆字）
    '外',                               # 小说外群一群 / 内群
}

# 中文数字（用于段落首字广告检测的补充）
PRESET_CN_DIGITS_FULL = {
    '零', '一', '二', '三', '四', '五', '六', '七', '八', '九', '十',
    '百', '千', '万', '亿',
    '壹', '贰', '叁', '肆', '伍', '陆', '柒', '捌', '玖', '拾',
    '佰', '仟', '两',
}

# 高频汉字（在正常小说中出现频繁，单独开关控制，开启后检测更全面但耗时更长）
HIGH_FREQ_NUMBER = {
    # 基础数字（小说中极常见）
    '零', '一', '二', '三', '四', '五', '六', '七', '八', '九', '十',
    '百', '千', '万', '〇',
    # 常见谐音字（正常文本中也高频出现）
    '就', '把', '而', '思', '似', '午', '气', '期', '留', '衣', '依',
    '另', '令', '灵', '巴',
}

# 高频广告词组（由常见字组成，必须按顺序出现才识别，单字不算）
HIGH_FREQ_PHRASES = [
    # 群号引流
    '小说群', '中转群', '加入群', '资源群', '福利群', '免费群',
    '关注公众号', '微信公众号', '搜索群号', '全网小说',
    '全本小说', '小说资源', '全文免费',
    '欢迎加入', '欢迎各位', '各位书友',
    # 版权声明
    '小说版权归原作者', '版权归原作者所有', '请在下载后',
    '文本仅供学习', '仅供学习交流', '不得用于非法商业',
    '请支持正版', '支持正版阅读', '资源来自于网络',
    '如不慎侵犯', '请联系删除', '本群免费提取',
    # 常用广告短句
    '关注微信公众号', '加入书架', '搜索微信公众号',
    '更多小说', '尽在', '全本免费',
    # 【v1.51 海贼/大秦/迷雾/末日 四书实测增补】盗站落款与章节尾巴话术
    '以上群号搜不到', '群号搜不到可以加', '灵珑书库', '小说外群',
    '备用2群', '备用群', '中转峮', '中转裙', '峮号', '君羊号',
    '求鲜花', '鲜花加更', '评价票加更', '打赏加更', '求首订',
    '即将上架', '求订阅', '跪求鲜花', '发布页', '最新章节',
]

# 常见英文词语白名单（小说中常出现的缩写/术语/基础词）
COMMON_ENGLISH_WORDS = [
    # 基础代词/be动词/助动词
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "shall",
    "should", "can", "could", "may", "might", "must",
    "this", "that", "these", "those",
    # 介词/连词/副词
    "and", "or", "but", "not", "if", "so", "as", "no", "yes",
    "all", "any", "some", "just", "only", "also", "very", "too",
    "now", "then", "here", "there", "up", "down", "out", "off",
    "over", "under", "into", "onto", "more", "less", "much", "many",
    "few", "one", "two", "etc",
    # 小说常见缩写/术语
    "VIP", "vip", "APP", "app", "ID", "OK", "ok", "Ok",
    "URL", "IP", "OS", "ROM", "CPU", "RAM", "RPG", "NPC",
    "GPS", "WiFi", "wifi", "DNA", "PDF", "USB", "SIM", "DIY",
    "SOS", "IQ", "EQ", "FAQ", "AM", "PM", "No", "VS",
    "Chapter", "Vol", "Page",
    # 常见计量单位
]
_COMMON_ENGLISH_WORDS_LOWER = frozenset(w.lower() for w in COMMON_ENGLISH_WORDS)

# 娱乐/偶像题材正文高频复合词（见 _load_common_whitelist 注释）。
# 这些词的字（事/务/艺/旗/社/长/偶/象/辖/下 等）与 custom 广告谐音字重叠，
# 单独命中时极易被 min_ad_cluster=5 误判为广告删除；加入白名单后，
# 分词切割会把这些正文词剔除，不再参与广告信号计数，从而避免误删正文。
IDOL_INDUSTRY_WORDS = [
    "事务所", "娱乐公司", "经纪公司", "旗下", "艺人", "偶像", "女团",
    "男团", "组合", "成员", "社长", "经理人", "经纪人", "应援", "打歌",
    "出道", "练习生", "粉丝", "追星", "Livehouse", "livehouse", "live house",
    "演唱会", "握手会", "握手", "剧场", "公演", "巡演", "单曲", "专辑",
    "制作人", "导演", "制片人", "角色", "人设", "少女", "妹妹", "姐姐",
    "莓Pro", "B小町", "小町", "漫画", "动画", "配音", "声优", "番剧",
]

PUNCT_SET = set(
    '，。！？；：、""''（）《》【】「」『』〈〉'
    '—…～~　 '
    ',.!?;:\'"\'()[]{}<>@#$%^&*+=/\\|-_'
    ' \t\r\n'
    '＞＜＝≥≤±×÷≈≠'  # 数学比较/运算符
)

# 标点/空白剥离正则（修复原代码相邻字符串拼接导致的非raw片段语法警告）
_STRIP_RE = re.compile(r"""[\s,，。！？、；：""''（）《》【】\[\]\(\)\{\}]+""")

# 中文最高频字。用于计算短语"门控字符集"——每条短语取它不在本表中的字，
# 若某短语的字全在本表内则整条保留。这样可保证门控预检不会漏掉任何短语。
_COMMON_STOP_CHARS = frozenset(
    '的一是不了在人有我他这个们中来上大为和国地到以时要就出会可也你对生能而子那得于着下自之年过发后作里用道行所然家种事成方多经么去法学如都同现当没动面起看定天分还进好小部其些主样理心她本前开但因只从想实日军者意无力它与长把机十民第公此已工使情明性知全三又关点正业外将两高间由问很最重并物手应战向头文体政美相见被利什二等产或新己制身果加西斯月话合回特代内信表化老给世位次度门任常先海通教儿原东声提立及比员解水名真论处走义各入几口认条平系气题活尔更别打女变四神总何电数安少报才结反受目太量再感建务做接必场件计管期市直德资命山金指克许统区保至队形社便空决治展马科司五基眼书非则听白却界达光放强即像难且权思王象完设式色路记南品住告类求据程北边死张该交规万取拉格望觉术领共确传师观清今切院让识候带导争运笑飞风步改收根干造言联持组每济车亲极林服快办议往元英士证近失转夫令准布始怎呢存未远叫台单影具罗字爱击流备兵连调深商算质团集百需价花党华城石级整府离况亚请技际约示复病息究线似官火断精满支视消越器容照须九增研写称企八功吗包片史委乎查轻易早曾除农找装广显吧阿李标谈吃图念六引历首医局突专费号尽另周较注语仅考落青随选列武红响虽推势参希古众构房半节土投某案黑维革划敌致陈律足态护七兴派孩验责营星够章音跟志底站严巴例防族供效续施留讲型料终答紧黄绝奇察母京段依批群项故按河米围江织害斗双境客纪采举杀攻父苏密低朝友诉止细愿千值仍男钱破网热助倒育属坐帝限船脸职速刻乐否刚威毛状率甚独球般普怕弹校苦创假久错承印晚兰试股拿脑预谁益阳若哪微尼继送急惊煤读块娘富跟调垂排富'
)

# ============================================================
# 安全常见字（内置硬保护）
# ------------------------------------------------------------
# 这些字符在现代中文里出现频率极高，几乎必然在正常正文中大量出现
# （一/是/而/吧/起/冷/衣/事/气/已/把/发/无/务/奇/丝/色/三/思/齐/依/越/二/伊/留/
# 流/山/首/似/四/疑/师/五/谁/艺/且/聊/物/死/引/八/斯/月/私/易/另/巴/群/火/崎/
# 午/医/六/七/司/异/弃/器/零/究/九/翼/灵/印/令…），还包括全部 ASCII 字母/数字
# （小说正文常含 MyGO / AveMujica / 4K 等拉丁串）。
#
# 背景：广告字库（ad_word_db.json）可能被"单字模式"拆解整段广告文本入库时污染，
# 把其中的正常汉字和英文单词也一并标为广告字。若这些常见字参与"广告字聚类"，
# 一句正文只要出现 >=min_ad_cluster(默认5) 个此类字就会被整段误删（错删）。
#
# 本集合作为**内置硬保护**：构建广告字符表时直接剔除这些字，使其既不计入广告簇、
# 也不会被当作删除目标。真正特异的广告谐音/形近变体（壹贰叁肆伍陆柒捌玖 /
# 漪遛咝芭漆祁…）不在本集合内，仍正常命中广告。
# ============================================================

# 绝不可能作为"广告信号"的通用符号：标点、符号、空格、格式符、组合符、
# 未分配字符、以及日文假名。它们在正常正文里几乎每句都会出现。
# 逐个扫 Unicode 全码区太慢，只在模块加载时构建一次。
class _CachedCharPredicate:
    """惰性按需缓存的字符集合代理（替代全码区 83 万项 set，省 ~200 MB 内存与 ~1.1s 启动）。"""

    __slots__ = ('_fn', '_cache')

    def __init__(self, fn):
        self._fn = fn
        # 预热常用 ASCII，热路径直接 dict.get 命中
        self._cache: Dict[str, bool] = {chr(cp): fn(chr(cp)) for cp in range(128)}

    def __contains__(self, ch) -> bool:
        if not isinstance(ch, str) or len(ch) != 1:
            return False
        v = self._cache.get(ch)
        if v is None:
            v = self._fn(ch)
            self._cache[ch] = v
        return v

    def __rsub__(self, other):
        return type(other)(c for c in other if c not in self)


def _is_never_ad_symbol(ch: str) -> bool:
    cp = ord(ch)
    if cp < 0x20:
        return False
    if (0x3040 <= cp < 0x30FF or 0x31F0 <= cp < 0x31FF
            or 0xFF65 <= cp < 0xFF9F
            or cp in (0x200B, 0x200C, 0x200D, 0xFEFF, 0x3000, 0x00A0)):
        return True
    cat = unicodedata.category(ch)
    return cat[0] in ('P', 'S', 'Z') or cat in ('Cf', 'Cn', 'Mn', 'Mc', 'Me')


def _is_ad_bridge_symbol(ch: str) -> bool:
    if _is_never_ad_symbol(ch):
        return True
    return unicodedata.category(ch) in ('Lm', 'Nl')


_SAFE_COMMON_EXTRA = frozenset(
    'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
    '是事就务吧好色心感的了在有和也那都点来'
)


def _is_safe_common_char(ch: str) -> bool:
    return ch in _SAFE_COMMON_EXTRA or _is_never_ad_symbol(ch)


def _build_never_ad_symbols() -> Set[str]:
    out: Set[str] = set()
    for cp in range(0x20, 0x110000):
        ch = chr(cp)
        if _is_never_ad_symbol(ch):
            out.add(ch)
    return out


# 按需缓存代理（与原全码区集合在 0x00..0x10FFFF 上完全等价，零启动扫表）
_NEVER_AD_SYMBOLS = _CachedCharPredicate(_is_never_ad_symbol)

# 广告"桥"字符（仅用于桥接检测，不影响广告信号判定）：含 Lm(修饰字母)/Nl(数字字母)
_AD_BRIDGE_SYMBOLS = _CachedCharPredicate(_is_ad_bridge_symbol)

# 句子终结符：扩展广告簇时遇到这些字符必须格外谨慎。
# QQ 谐音广告可能跨越句号延续（如"企e r叁灵思。 〕々诌霓〥散〖似"句号在广告中间），
# 但也可能句号后就是正文（如"吉翏61祁印侕疤⒋寺捌裙。聊他…"的"聊他"是正文标题）。
# 判据：只有句号后紧跟 桥/符号/ASCII（广告延续迹象）才允许穿过；
# 若句号后直接是纯谐音字（正文常用字如 聊/他），则停在句号处，避免吞掉正文。
_SENT_END_PUNCT = frozenset('。！？!?…')

# 句读标点（正文断句用）：出现在"残渣清扫"候选段里即判定该段是正文，放弃吸收。
# 依据：广告残渣由 谐音字/锚点/圈号/括号/ASCII 组成，不会带中文句读标点；
# 而 `祥子迟到没来[，]经理也不惯着` 的逗号属正文（曾被当残渣吸收）。
_BODY_PUNCT = frozenset('，。！？；：、…—～')


# ============================================================
# QQ 群号谐音广告锚点（怪异 CJK 兼容/迭记符号）
# ------------------------------------------------------------
# 实测：本小说（107585 行）中下列怪异符号只出现在 719 行广告里，
# 正文 0 误报 —— 它们是 QQ 群号谐音广告最可靠的锚点。
# 覆盖：CJK 兼容/迭记/数字符号 々〥〭〲〼〺〣〡〢 等 + 圈号上标数字。
# ============================================================
QQ_WEIRD_ANCHORS = frozenset(
    "〼〥〆〻〨〾〫〱々〺〤〡〢〧〭〸〩〣〽〮〯〰〬〲〹〴〦〟〞〓"
    # 日式邮政符号 〒（U+3012）/〠（U+3020）：正文小说绝不使用，广告却常混入
    # 谐音串做"桥/装饰"（"柳衣吧逝 肆〒紦"）。实测 17/16 行全部出现在广告
    # 上下文，正文 0 误报 → 与 〼〥〭〲 同级可靠锚点。
    "〒〠"
    # 【v1.06 锚点扩展，治本】下述 CJK 符号正文小说绝不使用（全书实测正文 0 误报，
    # 全部只出现在广告上下文），但此前不在锚点集，导致含它们的广告串**整段漏检**：
    #   L25333 "e〖r易删务琦九〝溜彡2"（〖=U+3016、〝=U+301D）
    #   L37496 "e r 翼"掺V七就熘>IIIe%r" 等
    # 扩展后，换新书时含这些符号的广告也能自动识别，无需依赖手工词组补丁。
    # 各符号全书出现次数/广告行占比（100%=正文0误报）：
    #   〷U+3037×22 │〗U+3017×17 │〪U+302A×16 │〖U+3016×15 │〛U+301B×15
    #   〝U+301D×14 │〜U+301C×14 │〶U+3036×14 │〙U+3019×13
    "〷〗〪〖〛〝〜〶〙"
    # 【v1.12 锚点扩展，长篇样本A实测】单字符罗马数字 Ⅰ-Ⅻ 与全角数字 ０-９：
    # 三本小说（21 万行）正文出现 **0 次**，却只出现在广告里（长篇样本A Ⅹ 109 次、
    # 全角数字 165 次），是可靠锚点。此前未收录导致两类漏删：
    #   `巨⑶６师大的不确定性`（全角 ６ 无法穿过 → 簇 = ⑶ 单符号，信号不足）
    #   `股权架构思⑧Ⅹ下`（Ⅹ 不被识别 → 思/⑧ 信号不足）
    "ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩⅪⅫ"
    "０１２３４５６７８９"
)

# QQ 群号谐音字（0-9 数字谐音 + 群/聊/加/维/信 等 QQ 关键词）。
# 分三层：
#   QQ_HOMOPHONE_RARE — 罕见谐音（全文频次低，绝无正文误报风险）
#   QQ_HOMOPHONE_NUM  — 中文数字
#   QQ_HOMOPHONE_COMMON — 正文也常见、但 QQ 广告同样使用的谐音
# 判定安全原则：仅在"怪异符号锚点 + 密集度≥3"的已确认广告簇内扩展，
# 因此把常见谐音也纳入不会误删正文（正文无锚点，根本不会触发）。
QQ_HOMOPHONE_RARE = frozenset(
    "亿爸裙玲罢屋捏漆悦企旗溜盈疚龄拔球捂芭伍衫陆淋逝揪肆阅删武妻児仪爾弍盛栮捌迩"
    "伞洱倭侕笼貳韭霓鸸扒林寺亻陾泗玖棋贰呜虾洽咝陕俬尹疤祁吆琦污吾泣柒硫飼邻榴"
    "咎冥衤鳍玐叄刘坝怡陸罒羊岜紦轳琉蹴氿鹨瘤磷亦柳熘彡镏鸠翏厁锍诌遛霖鏾镹叁覇"
    "珊澪氵玥傘君陵鷗巫箘邬栎焐儛岄帬裠羣逡吴麇踆囷"
    "印引究医岄铃艺令叄侕另崎児姜峮翼衫瘤弍卢帕弃悦珊是拔翏鸠午掺榴师裠陆硫逝疚"
)
QQ_HOMOPHONE_NUM = frozenset(
    "零一二三四五六七八九十百千万两壹贰叁肆伍陆柒捌玖拾佰仟"
)
QQ_HOMOPHONE_COMMON = frozenset(
    "群聊山留久吉安散商仪伞丝司企棋旗气奇意灵依起巴齐思似司斯身伶淋流劉柳妻期戚漆"
    "器气泣玲铃龄林陵异椅怡儀漪伊忆宜壹疑易衣迩洱尔貳贰兒栮侕児爾叄叁參泗寺死私肆舞呜污"
    "巫吾伍溜留琉硫瘤柳遛熘镏陸罒柒坝疤巴芭扒爸把吧捌久酒玖韭咎揪阄玲铃菱淋邻鳞微维码"
    "信友扫事务就"
)
QQ_HOMOPHONE = QQ_HOMOPHONE_RARE | QQ_HOMOPHONE_NUM | QQ_HOMOPHONE_COMMON


# 【v1.57】数值+单位后缀 / 数值+单位列举（`一百零八亿信` / `一百零八亿九千九百万信` /
# `四翼八翼十六翼天使`）：全库 QA 实测被纯谐音分支误删。数字部分须完整成中文数，
# 单位只允许常见量词/货币/计量字，且非数字字不超过 1 个（或严格 `数+单位` 重复列举）。
_CN_NUM_UNIT_SUFFIX = frozenset(
    '信元块年岁次个只名位人天秒分时米克斤吨层倍枚颗株棵张本条件辆架艘间座')
_CN_UNIT_LIST_UNITS = '翼层阶星转重倍年岁天时分秒米克斤吨人个只名位张本件辆架艘间座次'
_CN_UNIT_LIST_RE = re.compile(
    r'^(?:[零〇一二三四五六七八九十百千万亿两壹贰叁肆伍陆柒捌玖拾佰仟]+'
    r'[' + _CN_UNIT_LIST_UNITS + r']){2,}$')
# 【v1.58】数词前的常见正文限定字（`期一千叁佰人` / `中期一千叁佰`）
_CN_NUM_PREFIX_PROSE = frozenset('中后前初末期第约近逾满共总余')


def _is_cn_number_phrase(chars) -> bool:
    """【v1.53】中文数字串 / 数字成语判定（可带至多一个谐音修饰字）。

    纯中文数字段（`一二三四五` / `一百六十八` / `四百八十亿`）是正文计数/金额，
    不是广告。实测新增两类正文形态：四字以上中文数字串（数字成语 `一五一十`、
    读数 `一百零六`）的首/尾挂一个 QQ 谐音修饰字——
      `宁大师一五一十地` 的 `师一五一十`、`锻造宗师一百零六名` 的 `师一百零六`
    （`师`≈十，在 QQ_HOMOPHONE_RARE 内，旧逻辑把整段当纯谐音广告删掉）。

    【v1.57】扩展：
      · `一百零八亿信` / `一百六十八亿信` / `一百零八亿九千九百万信` → 尾部单位
        `信`（信用点）虽属 COMMON 谐音而非 RARE，仍是正文金额；
      · `四翼八翼十六翼` → `数+单位` 重复列举（至少 2 组、数字合计 ≥4）。
    仍防广告借壳：非数字字只能 1 个且贴首/尾（或严格 `数+单位` 列举），
    广告串是多个生僻谐音字混排（洱/溜/翏/拔/爸…）。

    判据（宁严勿宽，防广告借壳）：数字部分 ≥4 字，非数字字符至多 1 个、
    只能贴在首或尾，且必须是 QQ **罕见层**谐音字（`师` 属 RARE；`群` 属
    COMMON，`群壹贰叁肆伍` 这类群号广告因此不受保护）。广告谐音串是多个
    生僻谐音字混排（洱/溜/翏/拔/爸…），不会是「一个谐音字 + 完整中文数字串」。
    """
    if not chars:
        return False
    num_cnt = sum(1 for c in chars if c in PRESET_CN_DIGITS_FULL)
    if num_cnt == len(chars):
        return num_cnt >= 1
    # 数+单位 列举：`四翼八翼十六翼`（翼是 RARE 谐音字，旧规则只看非数字=1 会漏）
    _s = ''.join(chars)
    if _CN_UNIT_LIST_RE.match(_s) and num_cnt >= 4:
        return True
    if len(chars) - num_cnt != 1 or num_cnt < 4:
        return False
    if chars[0] in PRESET_CN_DIGITS_FULL:
        ornament = chars[-1]      # 修饰字贴尾
    elif chars[-1] in PRESET_CN_DIGITS_FULL:
        ornament = chars[0]       # 修饰字贴首
    else:
        return False              # 非数字字夹在中间 → 不是数字串
    return (ornament in QQ_HOMOPHONE_RARE or ornament in _CN_NUM_UNIT_SUFFIX
            or ornament in _CN_NUM_PREFIX_PROSE)

# --- QQ 广告拼音数字词（2026-09-01 增补）---
# QQ 群号谐音广告除了用同音汉字（洱/霓/箘/溜…）和怪异符号，还常直接写拼音
# 数字词（liu=6 / san=3 / er=2 / si=4 / ba=8 / yi=1 …），与谐音字/符号混排。
# 实测本库 241 处 pinyin 数字词出现全部都是广告（0 误报），正文从不这么用，
# 因此它是和怪异符号同级的强广告信号。
# 注意：须整词匹配（前后非字母），避免把 liu/er 等拼进正常英文串（如 quiver 里的 "er"）。
_QQ_PINYIN_DIGIT_WORDS = ('ling', 'yi', 'er', 'san', 'si', 'wu', 'liu',
                          'qi', 'ba', 'jiu', 'shi', 'bai', 'qian', 'wan')
_QQ_PINYIN_DIGIT_RE = None  # 惰性编译


def _qq_pinyin_digit_re():
    global _QQ_PINYIN_DIGIT_RE
    if _QQ_PINYIN_DIGIT_RE is None:
        import re as _re
        # 【连续拼音串】广告会把多个拼音数字词连写（qiba=78 / saner=32 /
        # liuba=68 / jiuqi=97…）。单词模式 (?:qi|ba)(?![a-zA-Z]) 下，qiba 中
        # "qi" 后跟 "b"、"ba" 前跟 "i" 都是字母 → 双双失配 → 整串漏检。
        # 改为 (?:...)+ 匹配连续 1~N 个拼音数字词，仍要求前后非字母：
        #   qiba → qi+ba ✓；quiver 里的 "er" 前后有字母 → 不匹配 ✓；
        #   yilong 的 "yi" 后跟 "l" → 整体断言失败，不匹配 ✓（不会误截英文前缀）。
        _QQ_PINYIN_DIGIT_RE = _re.compile(
            r'(?<![a-zA-Z])(?:' + '|'.join(_QQ_PINYIN_DIGIT_WORDS) + r')+(?![a-zA-Z])',
            _re.IGNORECASE)
    return _QQ_PINYIN_DIGIT_RE


# 【v1.53】单个拼音音节（非 qiba/sansi 拼串）——现代借词保护用
_QQ_SINGLE_PINYIN_RE = None


def _qq_single_pinyin_re():
    global _QQ_SINGLE_PINYIN_RE
    if _QQ_SINGLE_PINYIN_RE is None:
        import re as _re
        _QQ_SINGLE_PINYIN_RE = _re.compile(
            r'(?:' + '|'.join(_QQ_PINYIN_DIGIT_WORDS) + r')', _re.IGNORECASE)
    return _QQ_SINGLE_PINYIN_RE


# 【v1.53】拼音借词两侧允许出现的中文标点/空白（跳过它们找正文汉字）
_PINYIN_LOAN_PUNCT = frozenset(
    ' \t\u3000\r\n，。、；：！？…—–-－·～~“”‘’（）()《》〈〉「」『』【】[]{}'
    '.,;:!?\'"/\\=_+*')


# --- QQ 广告罗马数字串锚点（2026-09-01 增编；v1.58 收紧）---
# 广告常在谐音串尾部/中部混入大写罗马数字（II/III/IV/VI/VII/VIII/IX…）做
# "数字桥"，如 "9令六寺6qiba爾VI  II"、"韭 林溜师[|轳漆覇迩VIII"。
# 实测（全书 107,966 行）：II(87)/III(31)/IV(28)/VI(29)/VII(26)/VIII(22)/IX(29)
# 等罗马串**全部**出现在广告上下文，正文 0 误报；
# 但 MV(音乐视频)/CD(光盘)/DV(录像机)/ID/MIDI(键盘)/CM(漫展) 是正文英文缩写，
# 必须排除——即使它们在字符层面也是合法罗马数字（CD=400/CM=900）。
# 【v1.58】边界加数字/连字符排除（VM-70 / LD-3000 / DVD-5 / MX4 / 1DX3 等型号），
# 且不再单独当锚点：仅当 ±6 字符内存在独立 QQ 信号（CJK 谐音/怪异锚点/圈数字/
# 拼音数字词/群号关键词）时才计为罗马桥（LV/DC/CMC/XX/DLC/DDD 等正文不再误删）。
_QQ_ROMAN_ANCHOR_RE = None
_QQ_ROMAN_EXCLUDE = frozenset({
    'MV', 'CD', 'DV', 'ID', 'MIDI', 'CM', 'LV', 'DC', 'MX', 'VL', 'VM',
    'XX', 'XL', 'XXL', 'XXX', 'XXXL', 'DDD', 'DLC', 'CMC', 'CDCD', 'DM',
    'MD', 'MM', 'CC', 'DI', 'DX', 'LD', 'VC', 'VR', 'PS', 'TV', 'PC',
})
_QQ_ROMAN_PAT = r'(?<![A-Za-z0-9\-])([IVXLCDM]{2,4})(?![A-Za-z0-9\-])'
_ROMAN_UNICODE_CHARS = frozenset('ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩⅪⅫ')
_PINYIN_COMPONENT_WORDS = ('ling', 'qian', 'san', 'shi', 'liu', 'jiu', 'ji',
                           'wan', 'bai', 'er', 'yi', 'si', 'wu', 'qi', 'ba',
                           'i', 'w')


def _pinyin_component_count(tok: str) -> int:
    """把 `qiba`/`sansi`/`ling` 拆成拼音数字词计数；含未知片段返回 0。"""
    low = (tok or '').lower()
    i = 0
    c = 0
    while i < len(low):
        for w in _PINYIN_COMPONENT_WORDS:
            if low.startswith(w, i):
                i += len(w)
                c += 1
                break
        else:
            return 0
    return c


_EN_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'’\-]+")
_QQ_PINYIN_DIGIT_WORDS_SET = frozenset(_QQ_PINYIN_DIGIT_WORDS)


def _looks_like_english_sentence(text: str) -> bool:
    """英文正文句判定（不是纯拼音数字词广告）：≥2 个非拼音英文词且成句。"""
    words = _EN_WORD_RE.findall(text or '')
    if len(words) < 3:
        return False
    py = _QQ_PINYIN_DIGIT_WORDS_SET
    non_py = [w for w in words if w.lower() not in py]
    if len(non_py) < 2:
        return False
    common = sum(1 for w in non_py if w.lower() in _COMMON_ENGLISH_WORDS_LOWER)
    long_non = sum(1 for w in non_py if len(w) >= 3)
    return (common >= 1 and (len(non_py) >= 3 or long_non >= 2)) or long_non >= 4


def _qq_roman_anchor_re():
    global _QQ_ROMAN_ANCHOR_RE
    if _QQ_ROMAN_ANCHOR_RE is None:
        import re as _re
        _QQ_ROMAN_ANCHOR_RE = _re.compile(_QQ_ROMAN_PAT)
    return _QQ_ROMAN_ANCHOR_RE


# --- QQ 检测保护词（人名/常用词，2026-09-01）---
# QQ 谐音字与正文人名/常用词重叠（卢=6/帕=8 → 人名"卢帕"；奇=7 → "波奇"…），
# 若广告簇/残留清扫把它们一并吞掉就是错删。这些词在任何情况下都不得删除。
# 注意：`吉` 是 QQ_HOMOPHONE_COMMON 谐音字但正文高频（吉他/吉他英雄，全库
# 1148 行含"吉"，仅 12 行疑似广告且多为"吉他英雄"正文+嵌入广告）。广告里
# 用"吉"作数字谐音极罕见，故单字保护——宁可广告残留一个"吉"，也绝不误删正文。
_QQ_PROTECTED_WORDS = frozenset([
    "卢帕", "波奇", "广井", "祥子", "素世", "爱音", "虹夏", "星歌",
    "仁菜", "桃香", "小智", "喵梦", "凉", "喜多", "海铃", "八幡",
    "长崎", "伊地知", "山田", "安和", "井芹", "星川", "丰川",
    # v1.01 自动扫描增补（scan_names.py）：高频角色全名
    "水野爱", "星野爱", "初华", "广井菊里", "菊里",
    # v1.12 回归修复：'伊莱莎' 的 '伊'（1 谐音/测试姓氏成员）在
    # '曰伊莱莎和志麻两个人' 中被广告簇吞掉（2026-09-01）
    "伊莱莎",
    "吉他", "吉他英雄", "吉它", "吉", "吉他手",
    # 【v1.13 长篇样本B 全书审计增补】实测被广告簇吞掉边缘字的主角/角色名：
    #   店员瞄着格[广告]林 → "格"（丢 林，全书 4 处）
    #   常见译名保护（预防高频角色名边界字被吞）
    "格林", "阿妮斯", "尼恩", "拉毗", "红莲", "桃乐丝", "舒恩", "银华",
    "白雪公主", "白雪", "丽塔", "吉尔提", "毒蛇", "克拉乌", "哈兰",
    "格拉维", "英格丽", "贝斯蒂", "罗珊娜", "利维坦", "贝希摩斯", "玛丽安",
    # 【v1.51 海贼同人实测增补】`·D·` 挂名家族 —— 广告簇会把
    #   `波特卡斯·D·艾斯` 吞成 `波特卡斯斯`（本书 23 处全灭）。
    #   只收 4 个姓氏：逐字保护会把 特/卡 等常用字一起豁免，
    #   收太多会让群号残留 1 字，得不偿失。
    "波特卡斯", "蒙奇", "马歇尔", "哥尔",
])

# 人名逐字保护集（v1.01）：广告可能把 人名 从中间切开
# （'波玥漪（六）①器尹@洱巴肆寺⑻奇' 的 波…奇 = 人名"波奇"），此时
# 连续词匹配（text.find('波奇')）找不到 → 人名首尾字被删。
# 对每个【人名】（非"吉他"类词组）逐字保护：广告删除后 波/奇 各自保留。
# 权衡：保护字中 奇/八/爱/山/田/小/多 等也出现在广告（谐音/装饰），
# 单字保护会致广告残留 1 字——但人名完整性优先（宁广告残留，不误删人名）。
_QQ_PROTECTED_CHARS = frozenset(
    ''.join(w for w in _QQ_PROTECTED_WORDS
            if w not in ('吉他', '吉他英雄', '吉它', '吉他手'))
)

# 正文高频词（成词判据扩展，v1.02）：QQ 谐音字与正文词重叠（好奇的 奇=7、
# 不安的 安=1），广告簇把词从中间切开或吞掉边缘字时（'好奇尔一傘洽器…'、
# '不?越UH+仪起er陕O斯;韭起珊逝安'），成词判据需要这些词的字对关系
# （好→奇、不→安）才能跨广告元素连回正文邻字并保护。与 _QQ_PROTECTED_WORDS
# 同级保护优先级，但不派生逐字保护（_QQ_PROTECTED_CHARS 不使用本集合）。
_QQ_ADJ_WORDS = (
    "好奇", "不安",
)

# 预计算人名保护单字集与双向邻字表（原在 _protect_qq_name_chars 每次调用重建）
_QQ_NAME_SINGLE = frozenset(w for w in _QQ_PROTECTED_WORDS if len(w) == 1)
_QQ_NAME_ADJ: Dict[str, Set[str]] = {}
for _qw in (*_QQ_PROTECTED_WORDS, *_QQ_ADJ_WORDS):
    if _qw in ('吉他', '吉他英雄', '吉它', '吉他手') or len(_qw) < 2:
        continue
    for _qk in range(len(_qw) - 1):
        _qa, _qb = _qw[_qk], _qw[_qk + 1]
        _QQ_NAME_ADJ.setdefault(_qa, set()).add(_qb)
        _QQ_NAME_ADJ.setdefault(_qb, set()).add(_qa)
_QQ_NAME_ADJ = {k: frozenset(v) for k, v in _QQ_NAME_ADJ.items()}
_QQ_PROTECTED_BY_FIRST: Dict[str, Tuple[str, ...]] = {}
for _qw in _QQ_PROTECTED_WORDS:
    _QQ_PROTECTED_BY_FIRST.setdefault(_qw[0], []).append(_qw)
_QQ_PROTECTED_BY_FIRST = {k: tuple(v) for k, v in _QQ_PROTECTED_BY_FIRST.items()}
_PURE_HOMO_BRIDGE_CACHE: Dict[str, bool] = {}


# ============================================================
# 正文英文词白名单（2026-09-01）
# ------------------------------------------------------------
# QQ 谐音广告常被"嵌进"正文英文品牌词中间或紧贴词边界（自我“PUA亿妻…”、
# Liveh[广告]ouse → 把 "Livehouse" 从中间拆开）。正文英文词在书里是有限、
# 明确、正文高频的专有名词（乐队名/场地名/术语），而 QQ 广告串由 CJK 谐音 +
# 拼音数字词 + 罗马数字组成，**绝不会完整拼出** PUA/Livehouse/CRYCHIC/MyGO/
# AveMujica 这类正文词。因此用"正文英文词完整重建"判据最可靠：
#
# 在 _protect_words_in_ranges 中，把删除范围挖掉后，若正文能拼出某个白名单词
# （即该词被广告从中间切开，删掉广告后恢复完整），则保护该词所有原字符——
# 这样 Liveh[广告]ouse → 挖广告后拼回 Livehouse，Liveh 与 ouse 都保留。
#
# 不能沿用 _QQ_PROTECTED_WORDS 的逐字/连续匹配：正文英文词由字母组成，且
# 拼音词子串（an/wan/san…）会与 QQ 拼音词冲突，必须整词重建而非逐字母。
_BODY_ENG_WORDS = frozenset([
    # 乐队/演出相关（正文高频）
    "PUA", "Livehouse", "Live", "CRYCHIC", "MyGO", "AveMujica",
    "Mujica", "RING", "STARRY", "RiNG", "Band", "MyHellow", "Hellow",
])


# --- 正文中文词保护（v1.08，2026-09-02）---
# QQ 广告常被"嵌进"正文 2 字中文词中间，并把词首或词尾的谐音字一起吞掉：
#   贝児亿叄巫旗〙韭鹨⑶2斯  ← "贝斯"被广告从中间切开，末尾"斯"(谐4)被吞
#   舞悦/怡栮蹴⒎鹨韭1珊紦瘤台  ← "舞台"被广告切开，词首"舞"(谐5)被吞
# 与 _BODY_ENG_WORDS 同思路但针对 CJK：在 _protect_words_in_ranges 里做"含隙整词
# 重建"，当删除范围把保护词从中切开时恢复该词两端正文字。
# 注意：不能像人名那样逐字保护（"斯/舞"的谐音字也真出现在广告数字串里），只能
# 在"该字确属正文词的一部分、且被广告删除切开"时才保护。
# 本列表只是换书后的初始种子；运行时由 GUI"扫描常用词"功能把当前文本的高频
# 正文词扫描进 DB(_body_zh_words) 增补。
_PRESET_BODY_ZH_WORDS = frozenset([
    # 本小说(少女偶像/乐队题材)确认被广告切开误删的正文高频词
    "贝斯", "舞台",
    # 【v1.11 全量断缝审计增补】广告簇吞掉边缘正文字的实测案例：
    #   酒精[伊〇漆…亿依]赖症 / 很了不[AD]起嘛 / 一盆冷[AD]水 / 隐藏身[AD]份 /
    #   透着一[AD]种 / 因为得[AD]意而微微发烫 / 他下意[AD]识 / 却发[AD]现 /
    #   那再加[AD]一块 / 透出[AD]一股 / 吐出[AD]一句 / 那两个[AD]一致认可 /
    #   兴奋劲[AD]丝毫未减 / 这些质[AD]疑言论 / 起伏，[AD]齐声呼喊 /
    #   策划公[AD]司，除了 / 心中无[AD]语 / 开始思[AD]量 / 垂着头，[AD]耳根 /
    #   重新[AD]拾起 / 注[AD]意安[AD]全 / 总[AD]是强制要求 / 那[AD]er酒吧 /
    #   热气[AD]正从 / 广井[捏AD]着下巴 / 手指在自己发[AD]尾上 / 似真[似AD]吧假
    # 这些词被广告"从中间切开且边界字在删除段内"时，含隙整词重建把它们拼回，
    # 边界字不再被吞（机制与贝斯/舞台相同，只恢复被切开的词、不影响其它删除）。
    "依赖", "冷水", "身份", "一种", "得意", "下意识", "发现", "了不起",
    "发尾", "一块", "一股", "一句", "一致", "一应俱全", "似真似假",
    "公司", "注意", "安全", "无语", "丝毫", "质疑", "齐声", "拾起",
    "思量", "耳根", "热气", "微微", "捏着", "总是",
    # 【v1.12 长篇样本A全书审计增补】广告字表边缘吞字实测案例：
    #   三锍医…疤∆[维]属性 → 三维 / 喜[AD]羊羊 / 矢児咎…[志]田 → 矢志田 /
    #   手[AD]机（"手机"被广告插在中间） / 大[AD]陆酒（"大陆"+"酒店"）
    "三维", "喜羊羊", "矢志田", "手机", "大陆", "酒店", "横扫", "千军",
    # 低频词典词（jeiba 频次 <200 或未收录），靠固定词表兜底：
    "钢管舞", "安迪", "下午", "上午",
    # 【v1.13 长篇样本B 全书审计增补】实测被广告簇吞掉边缘字的正文词：
    #   要相[信]她 / 亦师亦友亦[母] / 爸爸！！被整段吞 / 伊[甸]园
    # （注意：不可加单字词如"吧" —— 单字保护会严重削弱广告删除，
    #   `是这样[吧溜]~` 的 吧 误删应改短语而不是加保护词）
    "相信", "爸爸", "亦师亦友", "伊甸园",
    # 【注意】"酒吧" 曾试加后回退：含隙匹配(MAX_GAP=40)会把 `酒…吧` 跨整段广告
    # 伪匹配（L13472 `酒\⒋韭吧`、L44568 `那er酒弃…吧` 的 酒/吧 实为广告谐音 9/8，
    # 正文里并非成词），保护后造成新增残留。加词前必须验证"跨广告伪匹配"风险。
])


# --- 网络用语库（v1.23，2026-09-29 用户反馈）---
# 部分轻小说/网文大量使用网络梗/缩写（大do特do、0和1、play、emo、tmd、
# 卖my一辈子go子〔MyGO 动漫梗〕、暗梦x苏远x晨星 CP配对写法…）。
# 这些不是广告：ASCII 片段(do/my/go/emo/tmd/x…)不得当拼音广告 token，
# 含这些词的行不得被整行删。
# _NETWORK_SLANG_TOKENS：小写 ASCII token（散点/穿插算法直接跳过）
_NETWORK_SLANG_TOKENS = frozenset([
    'do', 'my', 'go', 'emo', 'tmd', 'tnnd', 'rua', 'biu', 'hhh', 'xswl',
    'yyds', 'awsl', 'u1s1', 'dddd', 'dbq', 'zqsg', 'gkd', 'kdl', 'nsdd',
    'bdjw', 'yjsl', 'ysm', 'cp', 'ooc', 'be', 'he', 'te', 'gal', 'galgame',
    'bc', 'sjb', 'xdm', 'jms', 'dl', 'qaq', 'qwq', 'ovo', 'owo', 'tvt',
    'orz', 'emmm', 'emm', 'oo', 'xx', 'ps', 'nb', 'wtf', 'gg', 'kksk',
    'wryy', 'yygq', 'x1', 'x2', 'x3', 'x10',
])
# _NETWORK_SLANG_PHRASES：含中文/长短语（进预设词组白名单，two_pass 整行删除时
# 命中即跳过——短语都足够独特，不会让真广告蒙混）
_NETWORK_SLANG_PHRASES = [
    '大do特do', 'do特do', '卖my一辈子go子', '谁才是0', '谁才是1', '0和1',
    '磕cp', '炒cp', 'cp粉', '双a', 'x游黎', '桥豆麻袋', '尊嘟假嘟',
    '蚌埠住了', '绷不住了', '破大防', '拿捏了', '一整个爱住', '夺笋', '针不戳',
    '雨女无瓜', '柠檬精', '我酸了', '你品你细品', '有一说一', '实锤了',
    '心态崩了', '我裂开了', '名场面', '冥场面', '白学现场', '车祸现场',
    '吃瓜群众', '带节奏', '节奏大师', '躺平', '摸鱼', '内卷', '打工人',
    '真香', '塌房', '官宣', '翻车', '拉胯', '硬核', '上头', '下头',
    '出圈', '拉满', '开挂', '卖萌', '白嫖', '白给', '好耶', '纳尼',
    '十有8九', '一食二梦', '三段笑', '二段笑', '大豪斯', '地球OL',
    '过肩摔+炮拳', '崇拜+憧憬', '转生者=主角', '秦始皇还活着的概率',
    '北极星≠伊泠',
]


# ============================================================
# 安全常见字（内置硬保护）
# ------------------------------------------------------------
# 设计要点（重要修正，2026-09-01）：
# 之前的版本把大量真正用作数字谐音的 custom CJK（如 旗=7/俬=4/芭=8/咝=4/
# 迩=2/貳=2/崎=7/一=1/三=3/四=4/起=7/就=9/斯=4/意=1/思=4/事=4/引=1/司=4/
# 师=4/漪=1…）也误当"正常字"剔除了，导致真广告（群号谐音密集序列）检测不出，
# 删除数从一千多条暴跌到 26 条（漏删严重）。
#
# 正确的做法是：**绝不用"剔除 CJK"来防误删**，因为 custom CJK 里既含谐音广告字
# 也含正文常用字，无法二值区分。防误删应该靠两个机制：
#   1. min_ad_cluster 密集度阈值：正文里"是/一/就"是分散的，凑不够 5 个连续信号
#   2. _expand_from 的"标点墙"：标点不穿过、不计数，防止省略号"......"误删
# 因此这里只剔除两类**无论如何都不该算广告信号**的字符：
#   - ASCII 字母/数字（MyGO/CRYCHIC/house 等正文英文、年份数字）
#   - Unicode 标点/符号/空白/格式符/组合符（，。！？"…… 等，每句都有）
# custom 里的 CJK 谐音字全部保留为广告信号，交由密集度阈值判断。
_SAFE_COMMON_CHARS = _CachedCharPredicate(_is_safe_common_char)

# 【性能优化】密集谐音预检的有效字符集（谐音表 - 安全常见字），
# 一次成员判断替代「先查 SAFE 再调 _is_qq_homophone」两次查找。
_QQ_HOMO_ACTIVE = frozenset(c for c in QQ_HOMOPHONE if c not in _SAFE_COMMON_CHARS)

# 首尾应剥离的标点集合（原 two_pass_confirm 内每次调用重建，提取为模块常量）
_SENTINEL_STRIP_SET = frozenset(
    chr(cp) for cp in (
        0x201C, 0x201D, 0x2018, 0x2019, 0x300C, 0x300D,
        0x0022, 0x0027, 0xFF0C, 0x3002, 0xFF01, 0xFF1F,
        0xFF1B, 0xFF1A, 0x3001, 0xFF08, 0xFF09, 0x300A,
        0x300B, 0x3010, 0x3011, 0x300E, 0x300F,
        0x3008, 0x3009, 0x2026, 0xFF5E, 0x2014,
        0x0020, 0x0009, 0x000D, 0x000A, 0x3000,
        0x002C, 0x002E, 0x003A, 0x003B, 0x0021, 0x003F,
        0x005F, 0x005B, 0x005D, 0x007B, 0x007D,
    )
)

# 首尾应剥离的标点（不含@等广告符号）
SENTINEL_CHARS = set('“”‘’「」'
                    '，。！？；：、（）《》【】『』〈〉…～——'
                    ',.!?;:\'\"-_()[]{}'
                    ' \t\r\n　')


class AdWordDB:
    """广告字词数据库 — 人工标注 + 预设 + 分类 + 词语模糊匹配"""

    def __init__(self):
        # 核心存储：所有广告字符 → 分类
        self._chars: Dict[str, str] = {}  # char → category

        # 词语/短语存储：phrase → category（支持模糊匹配，允许中间隔1-2字符）
        self._phrases: Dict[str, str] = {}  # phrase → category

        # 白名单：这些字符永不视为广告
        self._whitelist: Set[str] = set()

        # 词组白名单：完整的词/短语永不视为广告
        self._preset_phrase_whitelist: Set[str] = set()  # 内置常见词库
        self._user_phrase_whitelist: Set[str] = set()    # 用户手动添加

        # 广告字聚类阈值：连续广告字达到此数量才判定为广告（默认5）
        self.min_ad_cluster = 5

        # 可开关的常用字列表（从 JSON 加载）
        self._high_freq_custom_chars: List[str] = []

        # 正文中文词保护集（v1.07+）：QQ 广告会"嵌进"正文 2 字词中间并把边界谐音字
        # 吞掉（贝児亿叄巫旗〙韭鹨⑶2斯 → 误删正文"贝斯"的"斯"；舞悦/怡栮蹴⒎鹨韭1珊
        # 紦瘤台 → 误删正文"舞台"的"舞"）。与 _BODY_ENG_WORDS 的"含隙整词重建"同理，
        # 这里保护正文中文词：当删除范围把该词从中切开（词首/词尾谐音字被贪婪吞并），
        # 跨删除区重建该词并保护两端正文字。集合由 DB(_body_zh_words) 持久化 + GUI
        # "扫描常用词"功能维护；不可用逐字保护（这些字的谐音字也真出现在广告里）。
        self._body_zh_words: Set[str] = set()

        # 预置常见的、被 QQ 广告嵌入风险的正文中文词（换书后由"扫描常用词"功能重扫增补）
        self._body_zh_words.update(_PRESET_BODY_ZH_WORDS)

        # ===== 性能缓存（数据变更时自动失效重建）=====
        self._cache_dirty = True
        self._wl_union_cache: Set[str] = set()          # 词组白名单并集
        self._wl_regex_cache = None                     # 白名单词组联合正则（C速度扫描）
        self._ad_count_table = None                     # 删除广告字符的 translate 表
        self._ad_pos_re = None                          # 广告字符定位正则
        self._ad_active_chars: Set[str] = set()         # 剔除安全字后的活动广告字符集（计数用）
        self._phrase_char_cache: List[Tuple[str, Tuple[str, ...]]] = []  # 短语→字符元组
        self._phrase_index: Dict[str, List[Tuple[str, ...]]] = {}       # 首字 → 短语字符元组列表
        self._phrase_all_chars: Set[str] = set()                        # 所有短语涉及的字符
        self._phrase_char_re = None                                     # 短语字符集定位正则（C速预检）
        self._phrase_re_cache: Dict[tuple, object] = {}                 # (gap, 最小长度) → 联合模糊正则
        self._qq_anchor_cache: Dict[str, bool] = {}                     # 【性能优化】字符→是否 QQ 锚点
        self._qq_anchor_seen: Set[str] = set()                          # 【性能优化】已判定过的字符（cache 键）
        self._qq_anchor_true: Set[str] = set()                          # 【性能优化】判定为锚点的字符
        self._qq_anchor_true_re = None                                  # 【性能优化】锚点字符类正则（缓存）
        self._qq_anchor_true_n: int = -1                                # 正则对应的锚点字符数（变更即重建）
        self._rebuild_words_sorted: Tuple[str, ...] = ()                # 【性能优化】预排序正文重建词缓存
        self._rebuild_words_by_first: Dict[str, List[str]] = {}         # 【性能优化】按首字索引重建词

        # 加载预设
        self._load_presets()
        # 加载预设短语
        self._load_preset_phrases()
        # 加载常见正常词语到词组白名单
        self._load_common_whitelist()

    # ============================================================
    # 性能缓存管理
    # ============================================================

    def _touch(self):
        """数据变更后标记缓存失效"""
        self._cache_dirty = True
        self._phrase_re_cache.clear()
        if getattr(self, '_qq_anchor_cache', None) is not None:
            self._qq_anchor_cache.clear()
            self._qq_anchor_seen.clear()
            self._qq_anchor_true.clear()
            self._qq_anchor_true_re = None
            self._qq_anchor_true_n = -1

    def _ensure_cache(self):
        """确保性能缓存可用（脏则重建）"""
        if not self._cache_dirty:
            return
        # 【v1.58】上下标数字（₂₃⁰¹²…）是化学式/代数正文，不是 QQ 圈号广告锚点：
        # 从 _chars 剔除（圈号数字 ①②⑴ 等仍保留）。
        for ch in list(self._chars):
            if self._chars.get(ch) == 'number_symbol' and (
                    0x2070 <= ord(ch) <= 0x209F or ch in '¹²³'):
                self._chars.pop(ch, None)
        # 安全常见字否决：只遍历当前 _chars（~300 项，避免遍历 83 万全码区）
        for ch in [c for c in self._chars if c in _SAFE_COMMON_CHARS]:
            self._chars.pop(ch, None)
        # 词组白名单并集 + 联合正则（长词优先，保证匹配最长的白名单词）
        wl = self._preset_phrase_whitelist | self._user_phrase_whitelist
        self._wl_union_cache = wl
        wl_items = sorted((w for w in wl if len(w) >= 2), key=len, reverse=True)
        if wl_items:
            self._wl_regex_cache = re.compile('|'.join(re.escape(w) for w in wl_items))
        else:
            self._wl_regex_cache = None
        # 广告字符 translate 表（C 速度统计/预检）
        # 【硬保护】从广告字符集中剔除"安全常见字"，防止常见汉字被误标进库时
        # 参与广告聚类导致整段正文误删（错删）。真正特异的广告谐音字不受影响。
        if self._chars:
            _ad_active = {ch for ch in self._chars
                          if ch not in _SAFE_COMMON_CHARS and ch not in self._whitelist}
            self._ad_active_chars = _ad_active
            if _ad_active:
                self._ad_count_table = str.maketrans('', '', ''.join(_ad_active))
                self._ad_pos_re = re.compile('[' + re.escape(''.join(_ad_active)) + ']')
            else:
                self._ad_count_table = None
                self._ad_pos_re = None
        else:
            self._ad_active_chars = set()
            self._ad_count_table = None
            self._ad_pos_re = None
        # 短语字符缓存 + 首字索引（按长度降序，长短语优先命中）
        self._phrase_char_cache = [(p, tuple(p)) for p in self._phrases]
        self._phrase_index = {}
        self._phrase_all_chars = set()
        for _p, _chars in sorted(self._phrase_char_cache,
                                 key=lambda x: len(x[1]), reverse=True):
            if len(_chars) >= 2:
                self._phrase_index.setdefault(_chars[0], []).append(_chars)
                self._phrase_all_chars.update(_chars)
        if self._phrase_all_chars:
            self._phrase_char_re = re.compile(
                '[' + re.escape(''.join(self._phrase_all_chars)) + ']')
        else:
            self._phrase_char_re = None

        # 短语"门控字符集"：每条短语贡献它区分度最高的若干字。
        # 构造上保证"短语能匹配 ⇒ 该段必含门控字符"，因此可以用一条正则
        # 廉价预筛掉绝大多数正常段落（正常行文里很少同时出现 苍/漪/企鹅/微信…）。
        self._phrase_gate_chars = set()
        for _p, _chars in self._phrase_char_cache:
            if len(_chars) < 2:
                continue
            rare = [c for c in _chars if c not in _COMMON_STOP_CHARS]
            self._phrase_gate_chars.update(rare if rare else _chars)
        self._phrase_gate_re = (
            re.compile('[' + re.escape(''.join(self._phrase_gate_chars)) + ']')
            if self._phrase_gate_chars else None)
        # 【性能优化】预建正文重建词表（长词优先 + 首字索引）
        _rw = sorted(_BODY_ENG_WORDS | self._body_zh_words, key=len, reverse=True)
        self._rebuild_words_sorted = tuple(_rw)
        _rw_by_first: Dict[str, List[str]] = {}
        for _w in _rw:
            if _w:
                _rw_by_first.setdefault(_w[0], []).append(_w)
        self._rebuild_words_by_first = _rw_by_first
        # 【性能优化】_chars 安全字已剔除，锚点字符缓存需重建
        self._qq_anchor_cache.clear()
        self._qq_anchor_seen.clear()
        self._qq_anchor_true.clear()
        self._qq_anchor_true_re = None
        self._qq_anchor_true_n = -1
        self._cache_dirty = False

    def count_ad_chars(self, text: str) -> int:
        """C 速度统计文本中广告字符的数量"""
        if not text or not self._chars:
            return 0
        if self._cache_dirty:
            self._ensure_cache()
        if self._ad_count_table is None:
            return 0
        return len(text) - len(text.translate(self._ad_count_table))

    def may_contain_phrase(self, text: str) -> bool:
        """
        极廉价预检：段落字符集与短语字符集是否有交集。
        无交集即可确定该段不可能命中任何短语，直接跳过整轮短语扫描。
        """
        if not text or not self._phrases:
            return False
        # 【性能优化】热路径（两遍筛选逐段调用）：脏标记检查内联，省函数调用
        if self._cache_dirty:
            self._ensure_cache()
        if self._phrase_gate_re is None:
            return False
        return self._phrase_gate_re.search(text) is not None

    def contains_whitelist_phrase(self, text: str) -> bool:
        """检查文本是否包含任何词组白名单条目（C 速度），True=应跳过"""
        if not text:
            return False
        self._ensure_cache()
        if self._wl_regex_cache is None:
            return False
        return self._wl_regex_cache.search(text) is not None

    def _load_presets(self):
        """加载预设广告字符"""
        for ch in PRESET_NUMBER_HOMOPHONE:
            self._chars[ch] = 'number_homophone'
        for ch in PRESET_NUMBER_SYMBOL:
            self._chars[ch] = 'number_symbol'
        # 群名字不再作为单字匹配，仅通过词组短语匹配
        # （群/号/月/灵等太常见，单字匹配假阳性过高）

    def _load_common_whitelist(self):
        """加载常见正常词语到预设词组白名单（从 common_words.py 导入）"""
        for word in COMMON_WORDS:
            if len(word) >= 2:
                self._preset_phrase_whitelist.add(word)
        # 常见英文词语（小说中常出现的缩写/术语/基础词，防止被误删）
        for word in COMMON_ENGLISH_WORDS:
            if len(word) >= 2:
                self._preset_phrase_whitelist.add(word)
        # 娱乐/偶像题材正文高频词（防止把正文误判为广告）。
        # 背景：事/务/发/起/一/二/八/艺/旗 等字既在正文高频出现，
        #       又是 custom 广告谐音字，min_ad_cluster=5 时会把
        #       "事务所发起一""是事务所旗下艺"等正文句误判为广告删除。
        #       将这些正文高频复合词加入白名单，可消除误删而保留真广告
        #       （"児盈3吾7蹴瘤陕亻尔悦怡波奇"等谐音群号仍能被检出）。
        for word in IDOL_INDUSTRY_WORDS:
            if len(word) >= 2:
                self._preset_phrase_whitelist.add(word)
        # 【v1.23】网络用语库：网文正文的网络梗/缩写（大do特do/emo/tmd/
        # 卖my一辈子go子 等），防止整行删除与散点清扫误伤（用户实测反馈）
        for word in _NETWORK_SLANG_PHRASES:
            if len(word) >= 2:
                self._preset_phrase_whitelist.add(word)
        # 【V1.0】将原先随种子词库下发的 9 条常见词归入内置预设白名单，
        # 让用户词库默认干净留给用户自定义维护。
        for word in ('一次', '两次', '三次', '这把武器', '就是武器',
                     '一把武器', '一把刀', '另一把武器', '另一把刀'):
            self._preset_phrase_whitelist.add(word)

    def _load_preset_phrases(self):
        """加载预设广告短语"""
        preset_phrases = [
            ('苍灵小说群', 'group_name'),
            ('苍灵中转', 'group_name'),
            ('月漪免费外群', 'group_name'),
            ('免费外群', 'group_name'),
            ('中转群', 'group_name'),
            ('小说群', 'group_name'),
            ('企鹅群', 'group_name'),
            ('全网小说', 'group_name'),
            ('小说资源', 'group_name'),
            ('全本小说', 'group_name'),
            ('关注公众号', 'group_name'),
            ('搜索群号', 'group_name'),
            ('小说版权归原作者', 'group_name'),
            ('文本仅供个人学习', 'group_name'),
            ('本群免费提取', 'group_name'),
            ('资源来自于网络', 'group_name'),
            ('福利群', 'group_name'),
            ('资源群', 'group_name'),
            ('入群加', 'group_name'),
            ('欢迎进群', 'group_name'),
        ]
        for phrase, cat in preset_phrases:
            self._phrases[phrase] = cat

    # ============================================================
    # 增删查 — 单字
    # ============================================================

    def add_text(self, text: str, as_phrase: bool = False) -> List[Tuple[str, str]]:
        """
        将用户输入的广告文本入库。

        Args:
            text: 用户输入的广告文本
            as_phrase: True=作为词语整体入库（支持模糊匹配），False=拆解为单字入库

        Returns: [(字符/词语, 分类), ...] 新增的条目列表
        """
        added = []
        cleaned = _STRIP_RE.sub('', text)
        if not cleaned:
            return added

        if as_phrase:
            # 作为词语整体入库（不拆单字，避免常见汉字污染黑名单）
            if cleaned not in self._phrases:
                self._phrases[cleaned] = 'group_name'
                added.append((cleaned, 'group_name'))
                self._touch()
        else:
            # 拆解为单字入库 — 用户主动添加，信任用户判断
            for ch in cleaned:
                if ch not in self._chars:
                    cat = self._auto_categorize(ch)
                    if cat == 'digit_skip':
                        continue  # ASCII 数字太常见，跳过
                    self._chars[ch] = cat
                    added.append((ch, cat))
                    self._touch()
                else:
                    if (ch, self._chars[ch]) not in added:
                        added.append((ch, self._chars[ch]))
        return added

    def add_phrase(self, phrase: str, category: str = 'group_name'):
        """添加一个词语/短语"""
        cleaned = re.sub(_STRIP_RE, '', phrase)
        if cleaned and cleaned not in self._phrases:
            self._phrases[cleaned] = category
            self._touch()
            # 同时将单字入库——但排除普通 CJK 汉字，防止常见字污染黑名单
            for ch in cleaned:
                if ch not in self._chars:
                    cat = self._auto_categorize(ch)
                    if cat == 'custom' and '一' <= ch <= '鿿':
                        continue  # 普通 CJK 字不单独入库，避免假阳性
                    self._chars[ch] = category
                    self._touch()

    def add_chars(self, chars: List[str], category: str = 'custom'):
        """批量添加字符（指定分类）"""
        added = []
        for ch in chars:
            if ch and ch not in self._chars:
                self._chars[ch] = category
                added.append(ch)
        if added:
            self._touch()
        return added

    def remove_char(self, char: str):
        """从数据库中移除一个字符并加入白名单"""
        changed = self._chars.pop(char, None) is not None
        if char and char not in self._whitelist:
            self._whitelist.add(char)
            changed = True
        if changed:
            self._touch()

    def remove_chars(self, chars: List[str]):
        """批量移除字符并加入白名单"""
        changed = False
        for ch in chars:
            if self._chars.pop(ch, None) is not None:
                changed = True
            if ch and ch not in self._whitelist:
                self._whitelist.add(ch)
                changed = True
        if changed:
            self._touch()

    def add_whitelist(self, chars):
        """批量加入白名单（不移除数据库中的字，只是标记永不命中）"""
        changed = False
        for ch in chars:
            if ch and ch.strip():
                c = ch.strip()
                if c not in self._whitelist:
                    self._whitelist.add(c)
                    changed = True
        if changed:
            self._touch()

    def remove_whitelist(self, char: str):
        """从单字白名单中移除一个字符并失效缓存"""
        c = (char or '').strip()
        if c and c in self._whitelist:
            self._whitelist.discard(c)
            self._touch()

    def get_custom_blacklist_phrases(self) -> List[str]:
        """返回用户自定义黑名单短语（category 为 custom / custom_phrase），按长度降序。

        内置预置的 22 条 group_name 仍走原有模糊短语通道，避免影响历史基线；
        用户手动添加的自定义广告词走精确强制删除通道，保证无论长短或是否含常见词均立即生效。
        """
        wl = self._user_phrase_whitelist
        items = [
            ph for ph, cat in self._phrases.items()
            if cat in ('custom', 'custom_phrase') and len(ph) >= 2 and ph not in wl
        ]
        items.sort(key=len, reverse=True)
        return items

    def get_user_phrase_whitelist_sorted(self) -> List[str]:
        """返回用户词组白名单（长度 >= 2），按长度降序。"""
        items = [w for w in self._user_phrase_whitelist if w and len(w) >= 2]
        items.sort(key=len, reverse=True)
        return items

    def is_user_phrase_whitelisted(self, text: str) -> bool:
        """用户手动词组白名单命中判定（**不含**内置预设词库）。

        只服务「人工保留」通道（Studio 复核页勾选保留）：预设白名单含数千常用词，
        若拿它去豁免两遍筛选的删除，会把大量真广告一起放过，所以这里只查
        `_user_phrase_whitelist`。

        Args:
            text: 待判定的文本片段（通常是 two_pass 的一个删除区间）。

        Returns:
            该片段是否被用户词组白名单整体/部分命中。
        """
        if not text:
            return False
        for word in self._user_phrase_whitelist:
            if word and word in text:
                return True
        return False

    def migrate_legacy_whitelist(self) -> List[str]:
        """把历史误存入「白名单字」的词条迁到「用户白名单词」。

        历史数据曾把 2~4 字的白名单词（如 `一次` / `这把武器`）写进
        `_whitelist`，导致：UI 的「白名单字」显示成词、「白名单词」为空；
        且引擎的词组白名单保护只查 `_user_phrase_whitelist`，这些词实际从未生效。

        本方法幂等，只纠正数据归属，不改任何清洗判据：
          * `_whitelist` 只保留长度为 1 的字符（strip 后）；
          * 长度 >= 2 的条目移入 `_user_phrase_whitelist`；
          * 非字符串 / 空白条目直接丢弃。

        Returns:
            本次迁出的词条列表（已排序）。重复调用返回空列表。
        """
        legacy_words: List[str] = []
        single_chars: Set[str] = set()
        changed = False
        for item in self._whitelist:
            if not isinstance(item, str):
                changed = True
                continue
            text = item.strip()
            if not text:
                changed = True
                continue
            if len(text) >= 2:
                legacy_words.append(text)
                changed = True
            else:
                single_chars.add(text)
                if text != item:
                    changed = True
        if legacy_words:
            self._user_phrase_whitelist.update(legacy_words)
        if changed:
            self._whitelist = single_chars
            self._touch()
        return sorted(legacy_words)

    def is_whitelisted(self, char: str) -> bool:
        """检查字符是否在白名单中"""
        return char in self._whitelist

    def get_whitelist(self) -> Set[str]:
        """获取单字白名单集合（历史混入的词条已在加载时迁出）"""
        return set(self._whitelist)

    def add_phrase_whitelist(self, text: str):
        """添加一个词/短语到用户白名单"""
        cleaned = text.strip()
        if cleaned and len(cleaned) >= 2:
            self._user_phrase_whitelist.add(cleaned)
            self._touch()

    def remove_phrase_whitelist(self, text: str):
        """从白名单移除一个词/短语"""
        cleaned = text.strip()
        self._user_phrase_whitelist.discard(cleaned)
        self._preset_phrase_whitelist.discard(cleaned)
        self._touch()

    def get_phrase_whitelist(self) -> Set[str]:
        """获取用户手动添加的词组白名单"""
        return set(self._user_phrase_whitelist)

    def get_preset_phrase_whitelist(self) -> Set[str]:
        """获取内置预设词组白名单"""
        return set(self._preset_phrase_whitelist)

    def add_body_zh_word(self, word: str):
        """添加一个正文中文保护词（QQ 广告可能嵌进并吞其谐音边界字）。"""
        cleaned = (word or '').strip()
        if cleaned and len(cleaned) >= 2 and cleaned not in self._body_zh_words:
            self._body_zh_words.add(cleaned)
            self._touch()

    def add_body_zh_words(self, words):
        """批量添加正文中文保护词。"""
        added = False
        for w in words or []:
            c = (w or '').strip()
            if c and len(c) >= 2 and c not in self._body_zh_words:
                self._body_zh_words.add(c)
                added = True
        if added:
            self._touch()

    def remove_body_zh_word(self, word: str):
        """移除一个正文中文保护词（用户维护部分）。"""
        c = (word or '').strip()
        # 预置种子不可删（代码级保护），只删用户通过扫描/手动加的
        if c and c not in _PRESET_BODY_ZH_WORDS:
            self._body_zh_words.discard(c)
            self._touch()

    def set_body_zh_words(self, words):
        """整体覆盖正文中文保护词（保留预置种子），供 GUI"扫描常用词"勾选后写入。"""
        self._body_zh_words = set(_PRESET_BODY_ZH_WORDS)
        for w in words or []:
            c = (w or '').strip()
            if c and len(c) >= 2:
                self._body_zh_words.add(c)
        self._touch()

    def get_body_zh_words(self) -> Set[str]:
        """获取全部正文中文保护词（含预置种子）。"""
        return set(self._body_zh_words)

    def _get_all_phrase_whitelist(self) -> Set[str]:
        """获取全部词组白名单（预设 + 用户，缓存加速）"""
        self._ensure_cache()
        return set(self._wl_union_cache)

    def remove_phrase(self, phrase: str):
        """移除一个词语"""
        if self._phrases.pop(phrase, None) is not None:
            self._touch()

    def contains(self, char: str) -> bool:
        """查询某个字是否在广告数据库中（黑名单优先于单字白名单）"""
        if char in self._chars:
            return True
        if char in self._whitelist:
            return False
        return False

    def get_category(self, char: str) -> Optional[str]:
        """获取字的分类"""
        return self._chars.get(char, None)

    def get_all_chars(self) -> Set[str]:
        """获取所有广告字符集合"""
        return set(self._chars.keys())

    def get_all_phrases(self) -> Dict[str, str]:
        """获取所有广告短语"""
        return dict(self._phrases)

    def get_chars_by_category(self, category: str) -> List[str]:
        """获取指定分类的所有字符"""
        return [ch for ch, cat in self._chars.items() if cat == category]

    def get_phrases_by_category(self, category: str) -> List[str]:
        """获取指定分类的所有短语"""
        return [ph for ph, cat in self._phrases.items() if cat == category]

    def get_all_categories(self) -> Dict[str, List[str]]:
        """获取所有分类及其字符"""
        cats: Dict[str, List[str]] = {}
        for ch, cat in self._chars.items():
            if cat not in cats:
                cats[cat] = []
            cats[cat].append(ch)
        return cats

    def size(self) -> int:
        """数据库中的字符总数"""
        return len(self._chars)

    def phrase_count(self) -> int:
        """词语数量"""
        return len(self._phrases)

    # ============================================================
    # 自动分类
    # ============================================================

    def _auto_categorize(self, char: str) -> str:
        """根据字符特征自动分类"""
        cp = ord(char) if char else 0

        # 检查是否为数字符号
        if char in PRESET_NUMBER_SYMBOL:
            return 'number_symbol'
        if 0x2460 <= cp <= 0x24FF:  # 带圈数字
            return 'number_symbol'
        if 0x2776 <= cp <= 0x2793:  # 反白圈数字
            return 'number_symbol'
        if 0x2070 <= cp <= 0x2079 or 0x2080 <= cp <= 0x2089:  # 上下标数字
            return 'number_symbol'

        # 检查是否为中文数字或谐音
        if char in PRESET_NUMBER_HOMOPHONE:
            return 'number_homophone'
        if char in PRESET_CN_DIGITS_FULL:
            return 'number_homophone'
        # CJK范围内（群名字不再单字归类，由词组短语匹配）
        if 0x4E00 <= cp <= 0x9FFF:
            return 'custom'

        # ASCII 数字太常见，不作为广告单字（靠桥梁字符机制在上下文中检测）
        if char.isdigit():
            return 'digit_skip'

        return 'custom'

    # ============================================================
    # 双向扩展检测
    # ============================================================

    def expand_range(self, text: str, start_pos: int) -> Tuple[int, int]:
        """
        从 start_pos 位置开始，双向扩展到不再出现广告字符为止。
        返回: (expand_start, expand_end) 扩展后的范围（左闭右开）
        """
        if start_pos < 0 or start_pos >= len(text):
            return (start_pos, start_pos)

        # 向左扩展
        left = start_pos
        while left > 0 and self.contains(text[left - 1]):
            left -= 1

        # 向右扩展（包含 start_pos 本身）
        right = start_pos + 1
        while right < len(text) and self.contains(text[right]):
            right += 1

        return (left, right)

    def expand_range_bidirectional(self, text: str, start_pos: int) -> Tuple[int, int]:
        """
        从 start_pos 位置双向扩展。
        与 expand_range 相同，但起始位置必须本身是广告字符。
        """
        if start_pos < 0 or start_pos >= len(text):
            return (start_pos, start_pos)
        if not self.contains(text[start_pos]):
            return (start_pos, start_pos)
        return self.expand_range(text, start_pos)

    # ============================================================
    # 词语/短语模糊匹配（允许中间隔1-2个字符）
    # ============================================================

    def find_phrase_fuzzy(self, text: str, phrase: str, max_gap: int = 2,
                          chars=None) -> List[Tuple[int, int]]:
        """
        在文本中模糊匹配词语，允许词语各字之间隔0~max_gap个字符。
        当匹配成功时，返回整个匹配范围（包含中间间隔的字符），一并删除。

        Args:
            text: 要搜索的文本
            phrase: 要匹配的词语
            max_gap: 各字之间允许的最大间隔字符数（默认2）
            chars: 预计算的词语字符序列（性能优化，可选）

        Returns:
            [(start, end), ...] 所有匹配范围列表（左闭右开）
        """
        if len(phrase) < 2:
            return []
        results = []
        chars = chars if chars is not None else list(phrase)
        n = len(text)
        m = len(chars)
        first = chars[0]

        # 用 str.find 快速跳到第一个字出现的位置（C 速度）
        i = text.find(first)
        while i != -1:
            # 尝试匹配剩余字符
            pos = i
            matched = True
            positions = [i]  # 记录每个匹配字符的位置

            for k in range(1, m):
                # 在 pos+1 到 pos+1+max_gap 范围内查找下一个字
                found = False
                search_start = positions[-1] + 1
                search_end = min(search_start + max_gap + 1, n)
                for j in range(search_start, search_end):
                    if text[j] == chars[k]:
                        positions.append(j)
                        found = True
                        break
                if not found:
                    matched = False
                    break

            if matched and len(positions) == m:
                # 匹配成功，范围从第一个字到最后字（包含间隔字符）
                start = positions[0]
                end = positions[-1] + 1
                results.append((start, end))
                i = text.find(first, end)  # 跳过已匹配的范围
            else:
                i = text.find(first, i + 1)

        return self._merge_ranges(results)

    def _get_phrase_re(self, max_gap: int, min_phrase_len: int):
        """
        取得按 (max_gap, min_phrase_len) 预编译的短语模糊匹配联合正则。

        把 find_phrase_fuzzy 的"逐字 Python 循环"整体降级为一条正则：
            "中转群" + gap=1  →  中.{0,1}?转.{0,1}?群
        匹配全程在 C 层完成，不再有逐字符的 Python 迭代。
        非贪婪 {0,g}? 保证优先匹配最近的字，与原实现的语义一致。

        【v1.12 修复】只纳入含至少一个 CJK 汉字的短语：
        纯 ASCII 短语（库里的 'an' 等）匹配正文英文单词的内部片段
        （Want 里的 "an"、Channel 里的 "an"）会直接把英文词挖掉，
        属高危误删；它们的广告价值也极低（拼音数字词已有专门检测路径）。
        """
        key = (max_gap, min_phrase_len)
        if key in self._phrase_re_cache:
            return self._phrase_re_cache[key]
        gap = '' if max_gap <= 0 else '.{0,%d}?' % max_gap
        # 长短语优先，尽量让更具体的广告先命中
        items = sorted((p for p in self._phrases if len(p) >= min_phrase_len),
                       key=len, reverse=True)
        parts = []
        for p in items:
            pat_p = gap.join(re.escape(c) for c in p)
            if all(ord(c) < 128 for c in p):
                # 【v1.12】纯 ASCII 短语（er/qun/an…）只允许"夹在汉字之间"时命中
                # （`赶不久[er]赶得上`），避免挖掉英文单词内部（her/Ever 里的 er）。
                pat_p = r'(?<=[\u4e00-\u9fff])' + pat_p + r'(?=[\u4e00-\u9fff])'
            parts.append(pat_p)
        pat = re.compile('|'.join(parts)) if parts else None
        self._phrase_re_cache[key] = pat
        return pat

    def find_all_phrases_in_text(self, text: str, max_gap: int = 2,
                                 min_phrase_len: int = 2) -> List[Tuple[int, int]]:
        """
        在文本中搜索所有入库词语的模糊匹配，返回匹配范围的并集。

        先做一次 C 级"短语字符集"预检（无交集直接返回），
        再用预编译联合正则一次性扫完所有短语（全 C 层，无 Python 逐字循环）。

        min_phrase_len: 只匹配长度 ≥ 该值的短语。
            稀疏段落用 4（短短语误报率高），常规段落用 2。
        """
        if not text or not self._phrases:
            return []
        # 【性能优化】热路径：脏标记检查内联
        if self._cache_dirty:
            self._ensure_cache()
        if not self._phrase_all_chars:
            return []
        # 廉价预检：段落不含任何短语"门控字符"则不可能命中
        if self._phrase_gate_re is not None and self._phrase_gate_re.search(text) is None:
            return []
        pat = self._get_phrase_re(max_gap, min_phrase_len)
        if pat is None:
            return []
        spans = [m.span() for m in pat.finditer(text)]
        # 【v1.13 精确匹配豁免】先做一次"无 gap"的精确匹配：这些串是人工核验过
        # 的完整广告串（各自全书唯一、边界已确认），必须直接采纳——
        # 不能走下面的"gap 正文词否决"，否则含正常词的真广告会被放过
        # （长篇样本B `盈冥壹祁[事务]九寺八` 因"事务"是词典词而被否决 → 漏删）。
        exact_spans = []
        if max_gap > 0:
            exact_pat = self._get_phrase_re(0, min_phrase_len)
            if exact_pat is not None:
                exact_spans = [m.span() for m in exact_pat.finditer(text)]
                if exact_spans:
                    spans = self._merge_ranges(list(spans) + list(exact_spans))
        # 【v1.12 修复：gap 语境的正文词否决】短广告短语的模糊匹配（gap≤2）
        # 会误吞正文：短语 `就拔`（广告谐音 9-8）以 gap=2 匹配到正文
        # `就要提拔`（就[要提]拔）→ 整词被当广告删除。
        # 判据：**用了 gap 的匹配**（匹配段长 > 短语长）里，若"短语字 + gap 字"
        # 构成的 2~3 字串是 jieba 词典中的正常词（就要 / 提拔），说明这是正文，
        # 否决该匹配。真正相邻的广告串（无 gap）不受影响。
        if max_gap > 0 and spans:
            DICT = self._get_jieba_dict()
            if DICT:
                kept = []
                for s0, e0 in spans:
                    if (s0, e0) in set(exact_spans):
                        kept.append((s0, e0))     # 精确匹配 → 直接放行
                        continue
                    seg = text[s0:e0]
                    if self._phrase_span_hits_body_word(seg, DICT):
                        continue
                    kept.append((s0, e0))
                spans = kept
        return self._merge_ranges(spans)

    @staticmethod
    def _phrase_span_hits_body_word(seg: str, DICT) -> bool:
        """模糊匹配段 seg 是否"其实是正文词"（用来否决 gap 触发的误匹配）。

        判据：
          1. 段内**含广告特征**（ASCII 字母/数字、怪异锚点、符号类 S、数字类 N）
             → 判为广告，直接放行（不否决）——否则会把真广告短语否决掉
             （实测 `本群免费提取…vip章节，制成txt等格式…` 因含"章节/格式"
             等正常词而被否决 → 整行广告漏删 15 处）。
          2. 否则：段内出现频次 ≥300 的 2~3 字词典词 → 判为正文，否决该匹配
             （`就拔` 以 gap 匹配到 `就[要提]拔` 的情形）。
        """
        import unicodedata as _ud
        for ch in seg:
            if ch.isascii() or ch in QQ_WEIRD_ANCHORS:
                return False
            try:
                if _ud.category(ch)[0] in ('S', 'N'):
                    return False
            except ValueError:
                pass
        n = len(seg)
        for i in range(n):
            for L in (2, 3):
                if i + L > n:
                    continue
                w = seg[i:i + L]
                if not all('\u4e00' <= c <= '\u9fff' for c in w):
                    continue
                if DICT.get(w, 0) >= 300:
                    return True
        return False

    # ============================================================
    # 广告范围检测 — 双向扩展算法
    #
    # 算法：逐字扫描 → 找到广告字 → 双向扩展直到非广告字
    #   ignore_punct=True:  扩展时穿过标点（loose，范围更宽）
    #   ignore_punct=False: 扩展时遇标点即停（strict，范围更窄）
    #   边界处多看一眼相邻字，防止错漏
    # ============================================================

    def find_all_ad_ranges(self, text: str, ignore_punct: bool = False) -> List[Tuple[int, int]]:
        """
        逐字扫描：找到广告字 → 双向扩展 → 至少N个广告信号才标记。

        性能优化（相对旧版，行为保持一致）：
        1. 无广告字符时零开销早退（translate C 速度预检）
        2. 用联合正则定位广告字符（替代逐字符 Python 循环）
        3. 白名单词组不再全文扫描，只在候选范围内切割并重验阈值
        """
        if not text or not self._chars:
            return []
        # 【性能优化】热路径：脏标记检查内联
        if self._cache_dirty:
            self._ensure_cache()
        table = self._ad_count_table
        if table is None or self._ad_pos_re is None:
            return []
        if len(text.translate(table)) == len(text):
            return []  # 段落中没有任何广告字符

        chars_dict = self._ad_active_chars  # 剔除安全常见字后的活动广告字符集
        ranges = []
        last_end = 0
        # 联合正则逐个定位广告字符（C 速度）
        for m in self._ad_pos_re.finditer(text):
            i = m.start()
            if i < last_end:
                continue  # 已被之前的扩展范围覆盖
            left, right = self._expand_from(text, i, ignore_punct, None)
            # 白名单词组切割：范围内含白名单词时按词边界拆分，各段独立重验阈值
            for pl, pr in self._split_by_whitelist(text, left, right):
                if pr <= pl:
                    continue
                ad_count = sum(1 for j in range(pl, pr) if text[j] in chars_dict)
                # 达标条件：信号数 >= 阈值
                if ad_count >= self.min_ad_cluster:
                    ranges.append((pl, pr))
            last_end = right
        return self._merge_ranges(ranges)

    def _split_by_whitelist(self, text: str, start: int, end: int) -> List[Tuple[int, int]]:
        """将 [start, end) 按白名单词组切成若干段（白名单词本身剔除）"""
        if end <= start:
            return []
        self._ensure_cache()
        if self._wl_regex_cache is None:
            return [(start, end)]
        pieces = []
        pos = start
        for m in self._wl_regex_cache.finditer(text, start, end):
            if m.start() > pos:
                pieces.append((pos, m.start()))
            pos = m.end()
        if pos < end:
            pieces.append((pos, end))
        return pieces if pieces else []

    # 广告混淆字符区间：正常小说中不会出现，但常被广告用作"桥梁字符"混排
    _AD_BRIDGE_RANGES = [
        (0x0250, 0x02AF),   # IPA Extensions（ɩ等）
        (0x0370, 0x03FF),   # Greek（希腊字母）
        (0x0400, 0x04FF),   # Cyrillic（西里尔字母 І等，视觉同拉丁I）
        (0x0500, 0x052F),   # Cyrillic Supplement
        (0x0530, 0x058F),   # Armenian（Ը等）
        (0x13A0, 0x13FF),   # Cherokee（ᎫᎥᎪᏓ等）
        (0x16A0, 0x16FF),   # Runic（ᚱ等）
        (0x1D00, 0x1D7F),   # Phonetic Extensions（ᵥ等）
        (0x2070, 0x209F),   # Superscripts & Subscripts（₈等，仅作桥不作锚点）
        (0x1D400, 0x1D7FF), # Mathematical Alphanumerics（粗斜体数学字母）
        (0x10280, 0x1034F), # Lycian / Old Italic / Gothic（𐊈𐌔𐌵𐍅𐍇等）
        (0x2100, 0x214F),   # Letterlike Symbols
        (0x2150, 0x218F),   # Number Forms
        (0x2370, 0x237F),   # APL Functional Symbols（⍳等）
        (0x2460, 0x24FF),   # Enclosed Alphanumerics（圈数字①②③等）
        (0x2C60, 0x2C7F),   # Latin Extended-C
        (0xA720, 0xA7FF),   # Latin Extended-D（ꜱꞁ等）
        (0xAB30, 0xABBF),   # Latin Extended-E + Cherokee Supplement（ꬲꭒꭺ等）
    ]

    @staticmethod
    def _is_ad_bridge_char(ch: str) -> bool:
        """是否为广告混淆字符（西里尔/希腊/IPA等仿拉丁/CJK脚本）"""
        cp = ord(ch)
        # ASCII 范围内：大小写字母 + 数字视为潜在桥梁（广告中的微信号/QQ号）
        if ord('a') <= cp <= ord('z') or ord('A') <= cp <= ord('Z') or ord('0') <= cp <= ord('9'):
            return True
        # 已知混淆脚本区间
        return any(lo <= cp <= hi for lo, hi in AdWordDB._AD_BRIDGE_RANGES)

    def _body_ascii_run(self, text: str, idx: int) -> int:
        """返回 idx 处 ASCII 字母连续段的长度（仅 a-zA-Z，不含数字/符号）。

        用于区分"正文英文词"（PUA/Live/MyGO/AveMujica —— 连续 ≥3 个纯字母）与
        QQ 广告混淆串（Q*U-N / y /u*eJ- —— 夹带 * / - 等符号，或孤立的单字母
        K/N 尾缀）。只有"连续纯字母段"才可能是正文词，才需要保护不被广告簇吞掉。
        """
        n = len(text)
        if not (ord('a') <= ord(text[idx]) <= ord('z')
                or ord('A') <= ord(text[idx]) <= ord('Z')):
            return 0
        lo = hi = idx
        while lo > 0 and (text[lo - 1].isascii() and text[lo - 1].isalpha()):
            lo -= 1
        while hi < n and (text[hi].isascii() and text[hi].isalpha()):
            hi += 1
        return hi - lo

    def _region_has_obfuscation_ascii(self, text: str, lo: int, hi: int) -> bool:
        """扩展区 [lo,hi) 是否含 QQ 广告混淆 ASCII（符号/数字/孤立单双字母）。

        只有当跨越的纯桥段里含这类混淆字符，才应把"广告核 → 桥 → 正文"的尾部
        一并删掉（QQ 广告常以 * / - $ + 和孤立 K/N 收尾/开头做混淆）。若整段只是
        纯 CJK 标点 + 纯正文英文词（PUA），则是正文，须退回，不能吞。
        """
        for k in range(max(0, lo), min(len(text), hi)):
            c = text[k]
            if not c.isascii():
                continue
            if c.isdigit() or not (c.isalpha() or c in (' ', '\t')):
                return True          # 数字 / 非字母符号 → 广告混淆
            if c.isalpha() and self._body_ascii_run(text, k) < 3:
                return True          # 孤立单/双字母 → 广告混淆（QQ 随机尾缀）
        return False

    def _expand_from(self, text: str, start: int, ignore_punct: bool, wl_positions: set = None) -> Tuple[int, int]:
        """
        从 start 双向扩展。
        ignore_punct=True:  穿过标点和混淆字符（第一遍，宽松）
        ignore_punct=False: 不穿标点，但标点本身在广告库中则视为广告字（第二遍）
        边界处多看一眼，防错漏。
        """
        n = len(text)

        def _can_skip(ch, loose):
            """判断某字符是否可以穿过"""
            # 标点符号：只在 loose 模式下允许穿过。否则视为"墙"，阻止扩张吞噬正文。
            # 这修复了"......冷""......玲"误删：6 个连续句点不再把后面的正常汉字吞掉。
            if ch in PUNCT_SET:
                return loose
            if self.contains(ch):
                # 在白名单词组覆盖内则不穿过
                # （位置由外层传入，这里只判断是否在DB中）
                return True
            if ch in (' ', '\t', '　'):
                return True
            return False

        def _is_lookahead_bridge(ch):
            """'边界多看一眼'跨越的字符必须是【桥或谐音字】。

            桥：标点/空白/ASCII/混淆脚本——广告字符间的分隔；
            谐音字：广告字串可能含未入库的谐音字（'台盈气流伊衫2尔诌鸸上' 的
            '诌' 在 RARE 谐音库但不在 _chars，旧版靠多看一眼跨过它连到 '鸸'）。
            不能是正文汉字（非谐音）：'坐在一旁裙。聊…' 的 '旁' 是正文，跨越
            会把 '一旁' 吞掉 → 误删。
            """
            if ch in PUNCT_SET:
                return True
            if ch in (' ', '\t', '　'):
                return True
            if self._is_ad_bridge_char(ch):
                return True
            return self._is_qq_homophone(ch)

        # 向左扩展
        left = start
        while left > 0:
            prev = text[left - 1]
            if _can_skip(prev, ignore_punct):
                if wl_positions and (left - 1) in wl_positions:
                    break
                left -= 1
            else:
                # 边界多看一眼：仅当被拒字符是桥（非正文汉字）才跨越
                if (left > 1 and _is_lookahead_bridge(prev)
                        and _can_skip(text[left - 2], ignore_punct)):
                    if wl_positions and (left - 2) in wl_positions:
                        break
                    left -= 1
                    continue
                break

        # 向右扩展
        right = start + 1
        while right < n:
            nxt = text[right]
            if _can_skip(nxt, ignore_punct):
                if wl_positions and right in wl_positions:
                    break
                right += 1
            else:
                # 边界多看一眼：仅当被拒字符是桥（非正文汉字）才跨越
                if (right + 1 < n and _is_lookahead_bridge(nxt)
                        and _can_skip(text[right + 1], ignore_punct)):
                    if wl_positions and (right + 1) in wl_positions:
                        break
                    right += 1
                    continue
                break

        return (left, right)

    def _fill_punct_bridges(self, text: str, ranges: List[Tuple[int, int]]
                            ) -> List[Tuple[int, int]]:
        """
        桥接填充：把 strict 模式下因标点/空格/混淆字符而断裂的广告碎片重新连起来。

        背景：_expand_from(strict) 把标点当"墙"，导致内嵌标点的广告只删到中间段，
        残留前后半截（如 "貳医=〮3午起 （九）陸③倭〉玥〓——衣" 只剩 "九）陸③倭〉玥"）。
        此方法对每个已确认的 strict 范围：
          1. 仅向左/右穿过【标点/空格/广告混淆字符】（绝不穿过正常汉字正文）；
          2. 只有当跨越后在边界外侧又遇到了广告字（能恢复额外信号）才采纳扩展；
          3. 否则保持原范围 —— 从而保住"……冷"的省略号误删防护
             （省略号后是正文汉字，strict 无信号，不会误扩展）。
        """
        if not ranges:
            return ranges
        n = len(text)
        chars = self._chars
        # 桥接字符 = 标点 + 空白 + 组合符/符号/分隔符 等"永不视为广告信号"的字符
        # （含 〮〼〫 这类声调/组合符，广告常混入做"桥"）
        never_ad = _AD_BRIDGE_SYMBOLS
        out = []
        for s, e in ranges:
            # 向左：穿过 广告字/标点/空格/混淆字符 组成的连续广告簇，
            # 只在遇到【真正正文汉字】时停止 —— 标点只是广告内部的"桥"。
            # 【修复 v1.07 PUA 吞字】桥接的本意是"补全因标点断裂的广告内部缺口"，
            # 前提是跨越桥后能连上【更多真正的广告字】（能恢复额外信号），否则不应
            # 无条件扩展。旧实现把广告核外侧紧贴的正文英文词（PUA）和配对引号一起删。
            # 判据：扩展段若没连上真广告字、又非 QQ 混淆 ASCII（*/ 符号/孤立 K/N），
            #   是"广告核→桥→正文"尾部 → 退回原边界；若是 QQ 混淆则属广告保留。
            ns = s
            i = s - 1
            crossed_chars_left = False
            while i >= 0:
                c = text[i]
                # 段落缩进（连续2个全角空格）是强边界
                if c == '\u3000' and i >= 1 and text[i - 1] == '\u3000':
                    break
                if c in chars or c in never_ad or self._is_ad_bridge_char(c):
                    if c in chars:
                        crossed_chars_left = True
                    ns = i  # 广告簇（含桥）的一部分，继续向左边界
                    i -= 1
                    continue
                break  # 遇到正文（普通汉字/字母等）→ 停止
            if (not crossed_chars_left
                    and not self._region_has_obfuscation_ascii(text, ns, s)):
                ns = s  # 纯正文桥段（非广告混淆），退回原左边界（防吞 PUA/引号等）
            ne = e
            j = e
            crossed_chars_right = False
            while j < n:
                c = text[j]
                if c == '\u3000' and j + 1 < n and text[j + 1] == '\u3000':
                    break
                if c in chars or c in never_ad or self._is_ad_bridge_char(c):
                    if c in chars:
                        crossed_chars_right = True
                    ne = j + 1  # 广告簇（含桥）的一部分，继续向右边界
                    j += 1
                    continue
                break  # 遇到正文 → 停止
            if (not crossed_chars_right
                    and not self._region_has_obfuscation_ascii(text, e, ne)):
                ne = e  # 纯正文桥段（非广告混淆），退回原右边界
            out.append((ns, ne))
        # 扩展后可能重叠，合并
        return self._merge_ranges(out)

    def _find_symbol_triggered_ads(self, text: str,
                                   existing: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
        """
        圈号/上标数字（number_symbol：①⑵③④⑤⑥⑦⑧⑨⑩ 等）触发的广告检测。

        原理：正文小说段落几乎从不使用 ①⑵③... 这类圈号/上标数字，
        而 QQ 群号谐音广告喜欢把它们当"数字桥"混排在谐音字之间
        （如 "起n爾III⊙四玖 柒叁⑷" 的 ⑷、"妻六[⑴san贰" 的 ⑴）。
        因此只要段落出现 number_symbol，就高度疑似嵌入广告。

        做法：对每个 number_symbol，向左右扩展到广告簇边界
        （穿过 广告字/标点/空格/混淆字符，遇正文汉字即停；
        对未入库的谐音字如 鷗，仅当 2 格内又连上广告字时才跨过）。
        若该簇广告信号数 ≥ 3（number_symbol 本身算 1 个）则判定为广告。
        existing: 已由 strict/桥接检测出的范围，需避免重复。
        """
        if not self._chars:
            return existing
        if self._cache_dirty:
            self._ensure_cache()
        n = len(text)
        chars = self._chars
        never_ad = _AD_BRIDGE_SYMBOLS
        active = self._ad_active_chars
        # 快速预检：段落不含 number_symbol 直接返回
        found = False
        for ch in text:
            if chars.get(ch) == 'number_symbol':
                found = True
                break
        if not found:
            return existing

        results = list(existing)
        # 【修复 v1.07 PUA 吞字】number_symbol 若已被 strict/桥接检测的范围覆盖，
        #   说明该广告簇已确认完整，无需再以该符号为锚独立重扫——否则会把簇外侧
        #   紧贴的正文英文词（PUA，ASCII 字母但非广告字）和配对引号"…"，再吞一遍
        #   （strict 只确认 [13:22]，symbol_triggered 重扫成 [9:24]）。
        #   仅当 number_symbol 尚不在任何既有范围内（strict 够不到的稀疏广告簇）
        #   才做低阈值(≥3)补抓，这正是本方法的设计初衷。
        covered = [False] * len(text)
        for rs, re_ in results:
            for idx in range(rs, re_):
                covered[idx] = True
        for i, ch in enumerate(text):
            if chars.get(ch) != 'number_symbol':
                continue
            if covered[i]:
                continue  # 已被 strict/桥接范围覆盖，跳过独立重扫
            # 向左扩展到广告簇：只穿过 广告字/桥接字符（标点/空格/混淆符号/日式
            # 记号），遇正文汉字即停 —— 不做"未知汉字"跨越，避免把广告尾部之后
            # 的正文连坐（如"⑵IX…陆　星歌皱起眉"里的"星歌皱起"）。
            left = i
            while left > 0:
                c = text[left - 1]
                # 段落缩进（连续2个全角空格）是强边界，勿吞缩进后的正文
                if c == '\u3000' and left >= 2 and text[left - 2] == '\u3000':
                    break
                if c in chars or c in never_ad or self._is_ad_bridge_char(c):
                    left -= 1
                else:
                    break
            right = i + 1
            while right < n:
                c = text[right]
                if c == '\u3000' and right + 1 < n and text[right + 1] == '\u3000':
                    break
                if c in chars or c in never_ad or self._is_ad_bridge_char(c):
                    right += 1
                else:
                    break
            if right <= left:
                continue
            seg = text[left:right]
            ad_count = sum(1 for c in seg if c in active)
            # ≥3 信号才采纳：避免把正文里合法的序号用法（"排名第一到第三，②号
            # 选手""第一首选唱②号"）误删。number_symbol 在这本小说里也会用作
            # 列表/排名序号，不能单凭 1 个符号+1 个常见字就判广告。
            if ad_count >= 3:
                results.append((left, right))
        return self._merge_ranges(results)

    def _is_qq_anchor(self, ch: str) -> bool:
        """QQ 广告怪异锚点：CJK 兼容/迭记符号 + 圈号/括号数字 + 仿拉丁脚本字母

        关键：除显式锚点集合外，任何"数字形态符号"（①⑵⒈❶➊⑪㈠…）都算锚点——
        正文小说几乎不用它们，QQ 群号谐音广告却爱混排当数字桥。实测含这些
        符号的行基本全是广告，正文 0 误报。

        【性能优化】单字符判定与书无关（_chars 变更时由 _tap/_ensure_cache 清缓存），
        按字符缓存 → 全书约 57 万次调用只需几千次真实计算。
        """
        cache = getattr(self, '_qq_anchor_cache', None)
        if cache is None:
            cache = self._qq_anchor_cache = {}
            self._qq_anchor_seen = set()
            self._qq_anchor_true = set()
            self._qq_anchor_true_re = None
            self._qq_anchor_true_n = -1
        v = cache.get(ch)
        if v is not None:
            return v
        r = self._compute_is_qq_anchor(ch)
        cache[ch] = r
        self._qq_anchor_seen.add(ch)
        if r:
            self._qq_anchor_true.add(ch)
        return r

    # 【v1.59】QQ 广告专用异体仿拉丁/符号锚点（避开拼音声调字 āáǎà 及颜文字 ᗜᵕωД）：
    # 涵盖拉丁扩展 E/D/IPA 仿写字母（ꭒꬲꭱꭺƻƅƐıɩɘʀɑᵥꜱꞁ）、特殊变音（ąṽṁụġ）、
    # 音节/数学/组合仿形（ᘔᑎ∅〴҈）。全书正文 0 出现，仅作广告数字/拼音替身。
    _QQ_EXOTIC_CONFUSABLES = frozenset(
        'ꭒꬲꭱꭺƻƅƐıɩɘʀɑᵥꜱꞁąṽṁụġᘔᑎ∅〴҈'
    )

    def _compute_is_qq_anchor(self, ch: str) -> bool:
        """`_is_qq_anchor` 的实际判定（无缓存）。"""
        if ch in QQ_WEIRD_ANCHORS or ch in self._QQ_EXOTIC_CONFUSABLES:
            return True
        if self._chars.get(ch) == 'number_symbol':
            return True
        # ASCII 字母/数字绝不作为锚点（正文年份、数量、英文串都会用到）
        if ord(ch) < 128:
            return False
        # 数字形态符号：括号/圈号/全角 数字（①②③、⑴⑵⑶、⒈⒉⒊、❶❷❸、⑪⑫…）
        # 只认名字含 DIGIT/CIRCLED/PARENTHESIZED 的整数符号，排除 ½⅓ 分数
        try:
            nm = unicodedata.name(ch, '')
        except ValueError:
            nm = ''
        if nm.startswith(('CYRILLIC', 'GREEK', 'MATHEMATICAL',
                          'LETTERLIKE', 'HANGZHOU', 'IDEOGRAPHIC ITERATION',
                          'CHEROKEE', 'OLD ITALIC', 'GOTHIC', 'LYCIAN',
                          'RUNIC', 'ARMENIAN', 'APL FUNCTIONAL')):
            return True
        if ('DIGIT' in nm or 'NUMBER' in nm) and ('FRACTION' not in nm) \
                and ('ROMAN' not in nm) and ('SUBSCRIPT' not in nm) \
                and ('SUPERSCRIPT' not in nm):
            # 【AI 二次验证修复 v1.04】全角井号 U+FF03 (FULLWIDTH NUMBER SIGN)
            # 名称含 "NUMBER" 被误判为数字锚点 → 正文热搜话题标签
            # （＃MyGO雨中演出＃ / ＃Ave Mujica假面舞会＃）整段被当 QQ 广告误删。
            # ＃ 是话题/井号符号，不是数字形态，必须排除。
            if ch == '\uff03':
                return False
            return True
        return False

    def _is_qq_homophone(self, ch: str) -> bool:
        """是否为 QQ 群号谐音字（罕见/数字/常见三层）"""
        return ch in QQ_HOMOPHONE

    def may_contain_qq_ad(self, text: str) -> bool:
        """快速预检：段落是否含 QQ 怪异锚点（怪异 CJK 符号/圈号数字/仿拉丁字母）
        或拼音数字词（liu/san/er/ba…，QQ 群号谐音编码用）或罗马数字串。

        含这些信号的行正文几乎不会出现，一旦出现即高度疑似 QQ 谐音广告，
        应绕过"广告字符数"门控直接做 QQ 检测。
        """
        if self._cache_dirty:
            self._ensure_cache()
        # 【性能优化】锚点按字符缓存后，逐字只做一次 dict.get（未命中才计算）
        cache = getattr(self, '_qq_anchor_cache', None)
        if cache is None:
            cache = self._qq_anchor_cache = {}
            self._qq_anchor_seen = set()
            self._qq_anchor_true = set()
            self._qq_anchor_true_re = None
            self._qq_anchor_true_n = -1
        # 【性能优化】已判定为锚点的字符集 → 预编译字符类正则（C 速度单次扫描）。
        # 集合只增（字符判定与书无关，清缓存时整组重置），字符数变化时重建。
        true_set = self._qq_anchor_true
        if self._qq_anchor_true_n != len(true_set):
            self._qq_anchor_true_re = (
                re.compile('[' + re.escape(''.join(true_set)) + ']')
                if true_set else None)
            self._qq_anchor_true_n = len(true_set)
        _tre = self._qq_anchor_true_re
        if _tre is not None and _tre.search(text) is not None:
            return True
        # 段落里出现从未判定过的字符（新字/罕见字）→ 逐字补判定；
        # 常见行（字符全在已判定集合内）用 C 级 issuperset 一次跳过。
        seen = self._qq_anchor_seen
        if not seen.issuperset(text):
            for c in text:
                if c not in cache:
                    if self._is_qq_anchor(c):
                        return True
        if _qq_pinyin_digit_re().search(text):
            return True
        for m in _qq_roman_anchor_re().finditer(text):
            if m.group(1) not in _QQ_ROMAN_EXCLUDE:
                return True
        return False

    def _bg_freq(self, bg: str) -> int:
        """【v1.45/T0】二元组书频查询（优先用预计算表，O(1)）。

        背景：v1.44-R 的 R1 把正文判定改成"书内高频二元组"判据后，查询写成
        `book_text.count(bg)`——每个新二元组一次全书扫描。本函数被
        `_is_body_cjk` / `_all_word_cjk` 按"每个间隙汉字"调用，不同二元组成千上万
        → O(个数 × 全书长度)，实测让 6.5MB 书全管线从 24s 退化到 252s。

        cleaner 现在会在 `_apply_two_pass_cleaning` 入口注入
        `ad_db._book_bg_cnt`（单趟 O(n) 预计算）。本函数优先查表；
        表不存在时退回"缓存 + str.count"（仅兼容老调用方，性能差）。

        Args:
            bg: 二元组字符串。

        Returns:
            书内出现次数。
        """
        if not bg or len(bg) < 2:
            return 0
        table = getattr(self, '_book_bg_cnt', None)
        if table is not None:
            return table.get(bg, 0)
        cache = getattr(self, '_bg_cache', None)
        if cache is None:
            cache = {}
            self._bg_cache = cache
        if bg not in cache:
            _bt = getattr(self, '_book_text', '') or ''
            cache[bg] = _bt.count(bg) if _bt else 0
        return cache[bg]

    def _is_body_cjk(self, text: str, i: int) -> bool:
        """【v1.44】位置 i 的汉字是否是"正文"（用于广告簇拆簇）。

        正文 = 书内高频（≥3000 次）或与左右邻字构成书内高频二元组（≥20 次）。
        广告填充字（舞/酒/思/越）书频 ≤3317 且不成词，不拆。
        书频由 cleaner 在 _apply_two_pass_cleaning 里注入：
          ad_db._book_text / ad_db._book_char_cnt / ad_db._book_bg_cnt
        """
        c = text[i]
        _cnt = getattr(self, '_book_char_cnt', None)
        _bt = getattr(self, '_book_text', '') or ''
        if _cnt is not None:
            bf = _cnt.get(c, 0)
        elif _bt:
            bf = _bt.count(c)
        else:
            return False          # 无书上下文 → 保守不拆
        if bf >= 3000:
            return True
        # 【v1.45/T0】二元组走预计算表（原来是每个新二元组一次全书 count）
        for bg in (text[i - 1:i + 1] if i > 0 else '',
                   text[i:i + 2] if i + 1 < len(text) else ''):
            if not bg or len(bg) < 2:
                continue
            if self._bg_freq(bg) >= 20:
                return True
        return False

    def _book_char_freq(self, ch: str) -> int:
        """【v1.57】单字书频（优先预计算表；无书上下文返回 0）。"""
        cnt = getattr(self, '_book_char_cnt', None)
        if cnt is not None:
            return cnt.get(ch, 0)
        bt = getattr(self, '_book_text', '') or ''
        return bt.count(ch) if bt else 0

    @staticmethod
    def _cjk_only_text(s: str) -> str:
        return ''.join(c for c in s if '\u4e00' <= c <= '\u9fff')

    def _all_word_cjk(self, text: str, s: int, e: int) -> bool:
        """【v1.45】区间内 CJK 是否全部与邻字构成书内高频二元组(≥10)。

        `另一把武器`（另/一/把/武/器 全是数字谐音）——但 另一/一把/把武/武器
        都是书内高频词 → 正文。广告串字间二元组书内为 0。

        【v1.57】边界容错：整段仅 1 个字缺高频二元组、且位于范围边界、
        且该字书频 ≥60（正文常见动词/名词，如 `伊维斯一把捏` 的 `捏`=227）
        → 仍视为正文。广告串通常多个字全无书内支持，不受此容错影响。
        """
        _bt = getattr(self, '_book_text', '') or ''
        if not _bt:
            return False
        has_cjk = False
        miss = []
        n = len(text)
        for i in range(s, e):
            c = text[i]
            if not ('\u4e00' <= c <= '\u9fff'):
                continue
            has_cjk = True
            w1 = w2 = False
            if i > 0 and self._bg_freq(text[i - 1:i + 1]) >= 10:
                w1 = True
            if i + 1 < n and self._bg_freq(text[i:i + 2]) >= 10:
                w2 = True
            if not w1 and not w2:
                miss.append(i)
        if not has_cjk:
            return False
        if not miss:
            return True
        if len(miss) == 1:
            i = miss[0]
            if (i == s or i == e - 1) and self._book_char_freq(text[i]) >= 60:
                return True
        return False

    # 【v1.57】词典整词覆盖 / 拟声词保护：判据与阈值见 _is_dict_cover_text。
    _DICT_COVER_MIN_FREQ = 60

    def _is_dict_cover_text(self, s: str) -> bool:
        """【v1.57】整段 CJK 是否可完全切成 jieba 常用词典词（每词频 ≥60）。

        用于保护：
          · `三三两两衣衫` → 三三两两(70) + 衣衫(890)
          · `巫师三三两两` → 巫师(187) + 三三两两(70)
          · `乒乒乓乓乒乒乓` → 乒乒乓乓(84) + 乒(125) + 乒乓(106)
        防广告借壳：至少 1 个多字词、最多 1 个单字词，且**每一个**词频 ≥60；
        纯谐音广告串（异起拔四溜 / 吾企八罢冥起流 / 依淋依齐司吴 …）切出的
        片段在 jieba 词典里频次为 0，全部拒绝。
        """
        DICT = self._get_jieba_dict()
        if not DICT:
            return False
        cjk = self._cjk_only_text(s)
        if len(cjk) < 3:
            return False
        try:
            import jieba
            toks = [t for t in jieba.cut(cjk, HMM=False) if t]
        except Exception:
            return False
        if not toks:
            return False
        singles = 0
        multi = 0
        for t in toks:
            if not all('\u4e00' <= c <= '\u9fff' for c in t):
                return False
            if DICT.get(t, 0) < self._DICT_COVER_MIN_FREQ:
                return False
            if len(t) == 1:
                singles += 1
            else:
                multi += 1
        return multi >= 1 and singles <= 1

    def _is_repeat_onomatopoeia(self, s: str) -> bool:
        """【v1.57】重复/拟声词段：单字 ≥4 连（`咻咻咻咻咻` / `妻妻妻妻妻妻`）
        或 ≤2 个不同 CJK 重复且为词典常用词（`乒乒乓乓乒乒乓`）。
        容 1 个尾随异字（`咻咻咻咻咻....崊` 的 `崊` 是夹带杂质，不得反噬拟声词）。"""
        cjk = self._cjk_only_text(s)
        if len(cjk) < 4:
            return False
        uniq = set(cjk)
        if len(uniq) == 1:
            return True
        counts = {c: cjk.count(c) for c in uniq}
        top = max(counts.values())
        if top >= 4 and top >= len(cjk) - 1:
            return True
        if len(uniq) <= 2:
            return self._is_dict_cover_text(cjk)
        return False

    _SPAN_OUTER_PUNCT = frozenset(
        ' \t\u3000，,。.！!？?；;：:、…—–-~～〜"\'“”‘’「」『』')
    _BODY_PANEL_CUES = re.compile(
        r'(?i)(?:ATK|DEF|HP|MP|LV|等级|技能|属性|效果|天赋|亲密度|年龄|姓名|'
        r'成绩|售价|进化点|种族|职业|任务|奖励|提示|修炼|熟练度|攻击|防御|'
        r'速度|概率|进度|排名|这张卡|怪兽|召唤|破坏|伤害|手卡|墓地|魔法|'
        r'陷阱|卡名|装备|阶级|星级|消耗|冷却|范围|目标|数量|剑道|移花接玉)')
    _BODY_AD_BRACKET_CUES = re.compile(
        r'(?i)(?:全网小说|小说资源|资源分享|免费阅读|最新章节|无弹窗|追更|'
        r'收藏本站|书友|加群|进群|群号|公众号|微信|QQ|Q群|qun|裙|备用|中转|'
        r'网址|域名|永久地址|最新地址|发布页|下载安装|手机版|APP|充值|点券|'
        r'VIP|福利|领取|搜索|百度|必应|笔趣|网址|小说网|书吧|书屋|电子书)')
    _BODY_PROTECTED_ASCII_RE = re.compile(
        r'(?i)(?<![A-Za-z])LV\s*[.．：:，,\s]*\d+(?:[，,]\d{3})*(?:\.\d+)?'
        r'(?:\s*[+＋])?(?:\s*[（(][^）)\n]{0,16}[）)])?'
        r'|(?<![A-Za-z])DC\s*[=:：]?\s*\d+(?:\s*[）)])?'
        r'|(?<![A-Za-z])\d+\s*[dD]\s*\d+(?![A-Za-z])'
        r'|(?<![A-Za-z])(?:ATK|DEF|HP|MP)\s*[：:=]?\s*[0-9０-９]+'
        r'(?:\s*[/／]\s*[0-9０-９]+)?'
        r'|(?<![A-Za-z])R[〇○◯0-9]{1,2}(?![A-Za-z0-9])'
        r'|[0-9０-９]+\s*[〜～~]\s*[0-9０-９]+')
    # 【v1.58 QA】颜文字/表情专用符号（不含广告常用的 ⊙★☆Ω 数字替身）：
    # `ω0` / `(0Д0)` / `д9` / `罒ω罒` / `Д°)淋` 等候选段保护为正文。
    _KAOMOJI_SPAN_MARK_RE = re.compile(
        r'[ω\u03c9Дд∀▽≧≦ﾉノ╮╭๑•₃˙♪♡♥♬ಡﾟꏿψ皿╬◣◢╯╰]')
    # 【v1.58 QA round8】two_pass 正文保护：希腊/西里尔/数学符号、罗马数字、
    # 圈号编号、公式/代号/俄文名/化学键/卡牌①②等（仅非广告噪声行）。
    _TERM_GUARD_RE = re.compile(
        r'[\u0370-\u052f\u2200-\u22ff\u2c60-\u2c7f\U0001d400-\U0001d7ff]')
    _ROMAN_GUARD_RE = re.compile(r'[\u2160-\u217f]')
    _CIRCLED_GUARD_RE = re.compile(r'[\u2460-\u24ff\u2776-\u2793]')

    @classmethod
    def _span_core(cls, s: str) -> str:
        """Trim surrounding sentence punctuation/space for prose-pattern matching.

        【v1.58 QA】同时剥掉全部首尾哨兵标点（`）：】》”` 等）——two_pass 的
        `confirmed` 在保护判据之后还会按 `_SENTINEL_STRIP_SET` 收边；若保护只看
        `ba ka）、` / `bA】：` / `wu）` 这类带括号原段就漏保护，收边后变成
        `ba ka` / `bA` / `wu` 被误删（旧审计 4 例 FP 根因）。
        """
        t = (s or '').strip()
        while t and (t[0] in cls._SPAN_OUTER_PUNCT
                     or t[0] in _SENTINEL_STRIP_SET or t[0].isspace()):
            t = t[1:]
        while t and (t[-1] in cls._SPAN_OUTER_PUNCT
                     or t[-1] in _SENTINEL_STRIP_SET or t[-1].isspace()):
            t = t[:-1]
        return t

    def _is_prose_like_span(self, s: str) -> bool:
        """【v1.57/v1.58】删除候选段是否更像正文（纯谐音/严格/QQ/符号分支统一防线）。

        覆盖：重复拟声/口吃、词典常用词覆盖、普通常用词、引号内正文、颜文字/表情、
        化学式/上下标/数学公式、全角数字/百分比、ASCII 拟声、重复标注 `(x2)`、
        英文/注音/型号/等级/LV/DC/数词重复/省略式等。
        """
        if not s:
            return False
        raw = s.strip()
        st = self._span_core(s)
        if not st:
            return False
        if (self._is_repeat_onomatopoeia(raw)
                or self._is_repeat_onomatopoeia(st)
                or self._is_dict_cover_text(st)
                or self._has_protectable_dict_word(st)):
            return True
        cjk_n = len(self._cjk_only_text(st))
        # 引号内正常中文（`柳七”聊一聊` / `一引：“三` / `零九七”…“呜——呜——呜`）
        # 【v1.59】只看剥掉外缘引号的 st（防止 `”删罒邻（七）（二）倭𝜐四疤肆`
        # 因首字搭界闭引号、且 𝜐 非 ASCII 被误保护），且排除含 QQ 锚点或 ≥2 罕见谐音字的段。
        if (any(q in st for q in '“”「」『』') and cjk_n >= 2
                and not any(ch.isdigit() or ch.isascii()
                            or self._is_qq_anchor(ch) for ch in st)
                and len({c for c in st if c in QQ_HOMOPHONE_RARE
                         and c not in _SAFE_COMMON_CHARS}) < 2):
            return True
        # 括号尾重复标注 `（x2）` / `（×4）` / `々「？”（x2）`
        if (re.search(r'[（(]\s*[xX×]\s*\d+\s*[）)]\s*$', raw)
                and (cjk_n >= 1 or raw.startswith(('々', '〆')))):
            return True
        # 化学式/上下标/数学公式：无 CJK 且含上下标；或纯公式字母表 + 箭头/运算符。
        # 不能只看 `→`/全角数字（否则噪声 `０→＋５` / `san☆3→` 被当公式保护）。
        if not cjk_n and any(ch in st for ch in '₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹'):
            return True
        if (not cjk_n and re.search(r'[A-Za-z]', st)
                and re.search(r'[→↔²³⁰¹⁴⁵⁶⁷⁸⁹⁺⁻]', st)
                and re.fullmatch(
                    r'[A-Za-z0-9₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻→↔+\-*/=().,\s]+', st)):
            return True
        # 全角/半角数字、百分比及常见量词（`５０％` / `１５００` / `２０份`）
        if re.fullmatch(
                r'[０-９0-9]+(?:[.．][０-９0-9]+)?'
                r'(?:[％%]|份|个|名|位|人|年|月|日|号|度|级|层|倍|元|块|岁|次|秒|分|米|章|节)?',
                st):
            return True
        # 颜文字/表情（泰文/日文假名/ω/•́/₃/╮╭ 等 + 无正常中文词）
        if (re.search(r'[╮╭]|๑|•́|₃|˙ω˙|OvO|>_<|T_T|ωﾉ|ωノ|〝|ノ°|ﾉ', st)
                and not re.search(r'[\u4e00-\u9fff]{2,}', st)):
            return True
        if any(ch in st for ch in '♪♡♥♬') and cjk_n <= 1:
            return True
        # 【v1.58 QA】颜文字内嵌片段（`0ω0` 的 `ω0`、`(0Д0)` 的 `Д0)`、
        # `6д9` 的 `д9`、`-_-?+-д-?2★`、`罒ω罒`、`Σ°Д°)` 后接单字）：
        # 专用颜文字符号 + 至多 1 个正常汉字/2 个数字，且不含广告关键词 → 正文。
        # 注意排除 ⊙★☆Ω（QQ 数字替身）防保护 `④⊙⑧...` 类纯数字广告。
        if (self._KAOMOJI_SPAN_MARK_RE.search(st) and len(st) <= 16
                and len(re.findall(r'\d', st)) <= 2
                and not self._NEAR_AD_KW_RE.search(st)):
            _cjk_span = self._cjk_only_text(st)
            if len(_cjk_span) <= 1 or all(c in '罒皿' for c in _cjk_span):
                return True
        # ASCII 拟声（`jiu~~~~~~` / `BABA` / `BA、BA`）
        # 【v1.58 QA】必须看 raw（带 ~），且至少 2 个语气符：单 `yi~` 是广告残片
        if (re.fullmatch(r'[A-Za-z]{1,8}[~～.。…!！]+', raw)
                and len(re.findall(r'[~～.。…!！]', raw)) >= 2):
            return True
        if re.fullmatch(r'(?i)([A-Za-z]{1,3})(?:[、,，\s]*\1)+[!！。.]?', st):
            return True
        if re.fullmatch(r'[（(]\s*[xX×]\s*\d+\s*[）)]', st):
            return True
        if re.fullmatch(r"[々〆]+[「“\"'”」]*[（(]\s*[xX×]\s*\d+\s*[）)]", raw):
            return True
        # 【v1.58 QA】中文数词/战力/数量枚举（`气，一亿，两亿，三亿`）是正文
        if re.fullmatch(
                r'[\u4e00-\u9fff]?[，,、]?'
                r'[零〇一二三四五六七八九十百千万亿两0-9]+'
                r'(?:[，,、][零〇一二三四五六七八九十百千万亿两0-9]+)+',
                st):
            return True
        # 【v1.58 QA】歌词/拟声周期性重复（`吆咿吆咿吆咿吆咿吆咿吆`）：纯 1~2 字
        # 反复 ≥8 字是歌词/口吃/拟声，不是广告
        if (len(st) >= 8 and all('\u4e00' <= c <= '\u9fff' for c in st)
                and len(set(st)) <= 2):
            return True
        if not cjk_n:
            # 混合/纯字母词（Linger / SIREN / baba 等）
            if re.fullmatch(r'[A-Za-z]{2,18}', st):
                if (_pinyin_component_count(st) == 0 and len(st) >= 3
                        and re.search(r'[aeiouyAEIOUY]', st)):
                    return True
                if (len(st) >= 3 and re.search(r'[A-Z]', st)
                        and re.search(r'[a-z]', st)):
                    return True
            # 下划线英文/日文唱名（Bya_ku_shi_ki）
            if re.fullmatch(r'[A-Za-z]{2,}(?:_[A-Za-z]{1,8}){1,6}', st):
                return True
            # 多词外文/名称短语（`Na'v kouk！e’jiu` / `ba ka` / `Kris Wu` /
            # `Ba.——LAYER` / `Crystal Liu`）：只当至少一个词条不是拼音数字
            # 组件时保护；纯广告拼音串（`ba yi i ling si` / `er ji yi yi ji`
            # / `BA W ER` / `LING SI ER I BA`）加入 i/w/ji 后全部识别为拼音，
            # 不再误当英文正文保护（旧 AD 残留根因）。
            if re.search(r'[A-Za-z]', st) and not re.search(
                    r'[\u4e00-\u9fff0-9０-９]', st):
                _wtoks = re.findall(r"[A-Za-z][A-Za-z'’\-]*", st)
                if len(_wtoks) >= 2 and any(
                        _pinyin_component_count(t) == 0
                        and (len(t) >= 2 or "'" in t or '’' in t)
                        for t in _wtoks):
                    return True
            # 编号/门牌 `XX，650`（拉丁缩写 + 逗号 + 数字）
            if re.fullmatch(r'[A-Za-z]{1,4}\s*[，,]\s*\d{1,4}', st):
                return True
            # 等级/缩写/型号
            if re.search(r'(?i)(?<![A-Za-z])LV\s*[.．：:，,\s]*\d', st):
                return True
            if re.search(r'(?i)(?<![A-Za-z])DC\s*[=:：]?\s*\d', st):
                return True
            if re.search(r'\d+\s*[dD]\s*\d+', st):
                return True
            if re.search(r'(?i)(?:XXL|XXS|XXXL|MIDI|DVD|DLC)\b', st):
                return True
            if re.fullmatch(r'[0-9０-９]{1,4}\s*[―—–\-]{1,3}\s*[A-Z]{2,6}', st):
                return True
        # 中文数字/成语/排版
        if re.fullmatch(r'[一二两三四五六七八九十百千万][亦又]'
                        r'[一二两三四五六七八九十百千万][亦又][\u4e00-\u9fff]{0,2}', st):
            return True
        if re.fullmatch(r'[〇○◯]{2,}[\u4e00-\u9fff]{1,4}', st):
            return True
        return False

    _BRACKET_SPAN_RES = tuple(
        (open_ch, re.compile(
            re.escape(open_ch) + r'([^\n' + re.escape(close_ch) + r']{1,400})' + re.escape(close_ch)
        ))
        for open_ch, close_ch in (('【', '】'), ('〖', '〗'), ('〔', '〕'), ('［', '］'))
    )
    _BRACKET_URL_RE = re.compile(
        r'(?i)https?://|www\.|\.(?:com|net|org|cc|cn|me|tv|xyz|top|info|vip|io)\b'
    )
    _DIGIT_ANY_RE = re.compile(r'[0-9０-９]')
    _BODY_LV_RE = re.compile(
        r'(?i)(?<![A-Za-z])LV\s*[.．：:，,\s]*\d+(?:[，,]\d{3})*(?:\.\d+)?'
        r'(?:\s*[+＋])?(?:\s*[（(][^）)\n]{0,20}[）)])?'
    )
    _BODY_DC_RE = re.compile(r'(?i)(?<![A-Za-z])DC\s*[=:：]?\s*\d+(?:\s*[）)])?')
    _BODY_CHAPTER_RE = re.compile(r'[零〇一二三四五六七八九十百千万两0-9０-９]{1,15}章')
    _THANK_RE = re.compile(r'感谢[^\n。！？]{0,32}(?:打赏|月票|刀片|订阅|礼物|支持)')
    _TITLE_SPAN_RE = re.compile(r'^(?:[^。！？\r\n]{0,12}?)第[^。！？\r\n]{1,24}[卷章节]')

    def _body_bracket_spans(self, text: str) -> List[Tuple[int, int]]:
        """【v1.58】安全括号面板/系统属性/技能名保护 span（配合正文过滤器）。"""
        if ('【' not in text and '〖' not in text
                and '〔' not in text and '［' not in text):
            return []
        spans: List[Tuple[int, int]] = []
        for open_ch, _rx in self._BRACKET_SPAN_RES:
            if open_ch not in text:
                continue
            for m in _rx.finditer(text):
                content = m.group(1)
                ctx = text[max(0, m.start() - 5):m.start()] + ' ' + text[m.end():m.end() + 5]
                if self._NEAR_AD_KW_RE.search(ctx) or self._BODY_AD_BRACKET_CUES.search(content):
                    continue
                if self._BRACKET_URL_RE.search(content):
                    continue
                cjk_n = sum(1 for c in content if '\u4e00' <= c <= '\u9fff')
                if cjk_n < 2:
                    continue
                if self._BODY_PANEL_CUES.search(content) or self._DIGIT_ANY_RE.search(content):
                    spans.append((m.start(), m.end()))
                elif open_ch in '〖〔［':
                    spans.append((m.start(), m.end()))
        return spans

    def _compute_body_protected_spans(self, text: str) -> List[Tuple[int, int]]:
        """【v1.58】正文保护 span：数值/公式/等级 token + 安全括号面板。"""
        spans: List[Tuple[int, int]] = []
        if not text:
            return spans
        spans.extend(m.span() for m in self._BODY_PROTECTED_ASCII_RE.finditer(text))
        for m in self._BODY_LV_RE.finditer(text):
            spans.append(m.span())
        for m in self._BODY_DC_RE.finditer(text):
            spans.append(m.span())
        if '章' in text:
            for m in self._BODY_CHAPTER_RE.finditer(text):
                spans.append(m.span())
        spans.extend(self._body_bracket_spans(text))
        return spans

    _NON_CJK_SPLIT_RE = re.compile(r'[^\u4e00-\u9fff]+')

    def _has_protectable_dict_word(self, s: str) -> bool:
        """【v1.58】候选段内出现正常词典词（含 `仪器/刘易斯/零零散散/令旗/维奇`）。

        2 字词频 ≥50、3 字 ≥30、4+ 字 ≥8，且排除纯中文数字词（`三九/一千/一百零八`）。
        `加群武器巫师武林山林` 这类紧邻广告关键词的段由调用方 `_near_ad_keyword` 放过。
        """
        DICT = self._get_jieba_dict()
        if not DICT:
            return False
        s_str = s or ''
        # 【v1.59】压倒性 QQ 广告证据（含 QQ 锚点 + ≥3 非安全罕见谐音字）绝不因段内
        # 偶发撞词（`亦灵霓爸^四起逝洽⑥` 的 `四起`、`（四）Ⅴ⑨死酒吧` 的 `酒吧`）被整段豁免。
        _rare_all = [c for c in s_str
                     if c in QQ_HOMOPHONE_RARE and c not in _SAFE_COMMON_CHARS]
        if len(_rare_all) >= 3 and any(self._is_qq_anchor(ch) for ch in s_str):
            return False
        found_dict = False
        uncovered_rare = 0
        for seg in self._NON_CJK_SPLIT_RE.split(s_str):
            if not seg:
                continue
            try:
                import jieba
                toks = list(jieba.cut(seg, HMM=False))
            except Exception:
                continue
            for t in toks:
                ln = len(t)
                is_prot = False
                if ln >= 2 and not all(c in PRESET_CN_DIGITS_FULL for c in t):
                    f = DICT.get(t, 0)
                    if ((ln == 2 and f >= 50) or (ln == 3 and f >= 30)
                            or (ln >= 4 and f >= 8)):
                        is_prot = True
                if is_prot:
                    found_dict = True
                else:
                    uncovered_rare += sum(
                        1 for c in t
                        if c in QQ_HOMOPHONE_RARE and c not in _SAFE_COMMON_CHARS)
        # 若词典词之外仍残留 ≥4 个罕见谐音字（如 `意思印七硫意衤三二鸸疚陾` 含 6 罕见字，
        # `yI令旗罢！逝弃逝邬　3（六` 含 5 罕见字），不能整段当作正文词保护。
        if uncovered_rare >= 4:
            return False
        return found_dict

    _NEAR_AD_KW_RE = re.compile(
        r'(?:加群|进群|群号|群\s*[:：]|群\s*[0-9０-９]'
        r'|群(?=[^\n]{0,4}[0-9０-９])'
        r'|[书友小说月费资源交流粉丝书迷]+[群裙]'
        r'|裙|裠|峮|宭|羣|箘|麇|踆|备用|備用|中转|中轉|月群|君羊|'
        r'号\s*[:：]|QUN|qun|微信|公众号|搜|嗖|领取|福利)')

    def _near_ad_keyword(self, text: str, s: int, e: int, win: int = 6) -> bool:
        """删除段 ±win 字符内（含段内）是否存在 `加群/群号/备用/中转` 等广告关键词。"""
        if s < 0 or e > len(text) or s >= e:
            return False
        if self._NEAR_AD_KW_RE.search(text[s:e]):
            return True
        ctx = text[max(0, s - win):min(len(text), e + win)]
        return bool(self._NEAR_AD_KW_RE.search(ctx))

    def _should_protect_prose_span(self, text: str, s: int, e: int) -> bool:
        """带上下文的正文保护：紧邻广告关键词时不启用词典/拟声保护（防漏真广告）。"""
        if s < 0 or e > len(text) or s >= e:
            return False
        if self._near_ad_keyword(text, s, e):
            return False
        raw = text[s:e]
        core = self._span_core(raw)
        if raw and self._is_prose_like_span(raw):
            return True
        if core and core != raw.strip() and self._is_prose_like_span(core):
            return True
        if not core:
            return False
        # ---- 行级语境：外文词/注音/书名/对白中英文 token ----
        ls = text.rfind('\n', 0, s) + 1
        le = text.find('\n', e)
        if le < 0:
            le = len(text)
        line = text[ls:le]
        # 【v1.58 QA round8】术语/公式/罗马数字/圈号列表正文保护（非广告噪声行）
        _term_cue = re.search(
            r'(?i)(?:群号|加群|进群|书友群|小说群|月费群|交流群|备用\s*\d*\s*群|'
            r'Q\s*群|QQ\s*群|群\s*[:：]?\s*[0-9０-９]|裙|峮|宭|羣|备用|備用|中[转轉]|'
            r'qq|微信|vx|公众[.．]?号|网址|域名|最新地址|永久地址|下载|安装|APP|'
            r'福利|领取|小说网|电子书|论坛|社区|电报|telegram|t\.me|月群|君羊)', line)
        _noise_n = len(re.findall(
            r'[\u2460-\u24ff\u2776-\u2793\uff10-\uff19⊙○●◎◇◆□■△▲▽▼¤§¶№‰℃]',
            line))
        if not _term_cue and _noise_n < 6:
            _raw_cjk_n = len(re.findall(r'[\u4e00-\u9fff]', raw))
            _raw_circles = self._CIRCLED_GUARD_RE.findall(raw)
            _raw_fw_digits = re.findall(r'[\uff10-\uff19]', raw)
            _raw_bad_syms = re.findall(
                r'[‰…×÷±∞¤§¶№℃⊙◎●○◇◆□■△▲▽▼★☆↑↓←→♂♀々〖〗〘〙〚〛'
                r'\u2200-\u22ff]', raw)
            # (A) 希腊/西里尔术语/公式（排除噪声：圈号/全角数字/希腊西里尔混用/
            #     无词形的短西里尔+数字 `з68`/`Ω81Δ`）
            _has_greek = bool(re.search(r'[\u0370-\u03ff]', raw))
            _has_cyr = bool(re.search(r'[\u0400-\u052f]', raw))
            if ((_has_greek or _has_cyr) and _raw_cjk_n == 0
                    and not _raw_circles and not _raw_fw_digits
                    and not (_has_greek and _has_cyr)
                    and len(_raw_bad_syms) <= 4):
                _cyr_noise = bool(
                    _has_cyr and not _has_greek
                    and not re.search(r'[A-Za-z/\-_\u0370-\u03ff]', raw)
                    and len(re.findall(r'[\u0400-\u052f]', raw)) <= 2
                    and re.search(r'\d', raw))
                if not _cyr_noise and (
                        re.search(r'[\u03b1-\u03c9\u0430-\u044f\u0451]', raw)
                        or re.search(r'[A-Za-z]', raw)
                        or re.search(r'[-_=+/]', raw)):
                    return True
            # (B) 罗马数字（`-Ⅸ`/`球-Ⅸ` 等）：随连字符/字母数字/公式出现才保护
            if (self._ROMAN_GUARD_RE.search(raw) and _raw_cjk_n <= 2
                    and not _raw_circles and not _raw_fw_digits
                    and re.search(r'[A-Za-z0-9_\-/=+()]', raw)):
                return True
            # (C) 圈号列表编号/面板（`①②`、`①【…】`、`⑥P！`）：只认短标记或
            #     无噪声符号+常用汉字的列表项；不保护 末日 乱码圈号串。
            if _raw_circles and not _raw_fw_digits and not _raw_bad_syms:
                _CIRC = r'\u2460-\u24ff\u2776-\u2793'
                _PUNCT = r'，。！？；：、…—\-【】（）()「」『』“”‘’\'"'
                if (len(raw) <= 4 and re.fullmatch(
                        r'[' + _CIRC + _PUNCT + r']*[A-Z]?[' + _CIRC + _PUNCT + r']*',
                        raw)):
                    return True
                if (len(raw) >= 4 and len(_raw_circles) >= 2 and _raw_cjk_n >= 1
                        and not re.search(
                            r'[^\u4e00-\u9fff' + _CIRC + _PUNCT + r']', raw)):
                    DICT = self._get_jieba_dict()
                    _cjk_chars = re.findall(r'[\u4e00-\u9fff]', raw)
                    if DICT and all(DICT.get(c, 0) >= 500 for c in _cjk_chars):
                        return True
        cjk_line = len(re.findall(r'[\u4e00-\u9fff]', line))
        if cjk_line < 2:
            return False
        prev_ch = text[s - 1] if s > 0 else ''
        next_ch = text[e] if e < len(text) else ''
        quoted_line = any(q in line for q in '“”「」『』')
        # 注音/借词前包裹：`=san` `/san` `（qian）` `(bai)`（必须左包裹，
        # 不能把句尾噪声 `wu/` 误当注音）
        if re.fullmatch(
                r"[=＝/(（\[【]\s*[A-Za-z][A-Za-z'’\-]{1,16}\s*[)）\]】]?",
                core):
            return True
        if re.fullmatch(
                r"[=＝/(（\[【]\s*[A-Za-z]{1,6}(?:\s+[A-Za-z]{1,6}){1,4}\s*[)）\]】]?",
                core):
            return True
        if re.fullmatch(r"[A-Za-z]{1,6}(?:\s+[A-Za-z]{1,6}){1,4}", core):
            # 拼音注音只在括号/引号包裹内保护；纯拼音数字串广告仍删
            if ((re.search(r'[（(]', line[max(0, s - ls - 2):s - ls + 1])
                 and re.search(r'[）)]',
                               line[max(0, e - ls - 1):min(len(line), e - ls + 2)]))
                    or (quoted_line and len(core.replace(' ', '')) >= 2
                        and any(t.lower() not in _QQ_PINYIN_DIGIT_WORDS
                                and _pinyin_component_count(t) == 0
                                for t in core.split()))):
                return True
        # 单个英文/拼音词嵌在中文句/引号里：Linger / baba / shi / BA …
        # 【v1.58】噪声碎段 `‰…si×` / `san☆3` / `wu「—` / `．liu`：
        # 邻接噪声符号/数字或非中文字词包围时不得当正文保护，交回删除。
        if re.fullmatch(r"[A-Za-z][A-Za-z'’\-]{1,15}", core):
            # 昵称 `【老爹古董店_bA】：`：下划线紧贴拉丁词是用户名，不是噪声
            if ((s > 0 and text[s - 1] == '_')
                    or (e < len(text) and text[e] == '_')):
                return True
            _NOISE_NB = frozenset(
                '‰×∽≤≥→←↑↓＋∫″°☆★●○◇◆△▲・¨^`|\\/_=+<>[]{}\uFF10-\uFF19'
                '０１２３４５６７８９．')
            _ip = s - 1
            _in = e
            _np = text[_ip] if _ip >= 0 else ''
            _nn = text[_in] if _in < len(text) else ''
            if _np in _NOISE_NB or _nn in _NOISE_NB:
                return False
            _pl = _ip
            while _pl >= 0 and text[_pl] in ' \t\u3000':
                _pl -= 1
            _nr = _in
            while _nr < len(text) and text[_nr] in ' \t\u3000':
                _nr += 1
            _lc = text[_pl] if _pl >= 0 else ''
            _rc = text[_nr] if _nr < len(text) else ''
            _cl = bool(_lc and '\u4e00' <= _lc <= '\u9fff')
            _cr = bool(_rc and '\u4e00' <= _rc <= '\u9fff')
            if _cl or _cr:
                return True
            # 【v1.58 QA】昵称/英文名上下文保护：
            #   · `【老爹古董店_bA】：` → 紧邻下划线（昵称）不删
            #   · `Kris Wu` → 相邻英文词是非拼音外来词（Kris）时整体保留；
            #     纯拼音广告 `BA W ER` 的相邻词都是拼音组件，不进此分支。
            if _np == '_' or _nn == '_':
                return True
            def _adj_word(idx: int, step: int) -> str:
                k = idx
                while 0 <= k < len(text) and (text[k].isascii()
                                               and (text[k].isalpha() or text[k] in "'’")):
                    k += step
                a, b = (k + 1, idx + 1) if step < 0 else (idx, k)
                return text[a:b]
            _lw = _adj_word(_pl, -1) if _pl >= 0 and _lc.isascii() and _lc.isalpha() else ''
            _rw = _adj_word(_nr, 1) if _nr < len(text) and _rc.isascii() and _rc.isalpha() else ''
            for _aw in (_lw, _rw):
                if _aw and (len(_aw) >= 2 or "'" in _aw or '’' in _aw) \
                        and _pinyin_component_count(_aw) == 0:
                    return True
            if ((_np in '（(“「『[［' and _nn in '）)”」』]］')
                    or (_np in '“「『' and _nn in '”」』')
                    or (_np in '（(' and _nn in '）)')):
                return True
            # 括号内含该英文 token（`骛（wu）樽`）：s/e 可能只覆盖 wu 或 wu）
            _win2 = line[max(0, s - ls - 2):min(len(line), e - ls + 2)]
            if (re.search(r'[（(]', _win2) and re.search(r'[）)]', _win2)
                    and not re.search(r'[（(]\s*[0-9０-９]', _win2)):
                return True
        # 日文假名旁的罗马音注音（`馬鹿（ba ka）、変態…`）是正文
        if (re.search(r'[\u3040-\u30ff]', line)
                and re.fullmatch(r"[A-Za-z][A-Za-z'’\-\s]{1,20}", core)):
            return True
        # 读音注音：`司（si一声）铎` —— 删除范围可能从汉字锚点切入（`司（si一`），
        # 与行内 `（拼音…声）` 注音区间重叠时保护。
        if '声' in line:
            for _pm in re.finditer(
                    r'[（(]\s*[A-Za-z][A-Za-z\'’\-\s]{0,12}[一二三四五六七八九十\d]?\s*声\s*[）)]',
                    line):
                _ps, _pe = ls + _pm.start(), ls + _pm.end()
                if _ps < e + 2 and s - 2 < _pe:
                    return True
        # 唱名/拼音夹波浪号或省略号：yi ~dian~ / si ...lv
        if re.fullmatch(r"[A-Za-z]{1,8}\s*[~～]\s*[A-Za-z]{1,10}\s*[~～]?", core):
            return True
        if re.fullmatch(r"[A-Za-z]{1,6}\s*(?:\.{2,}|…)\s*[A-Za-z]{1,6}", core):
            return True
        return False

    def _paren_follows_common_word(self, s: str) -> bool:
        """【v1.57】`把武艺（五易）`：全角括号前紧邻常用词典词（武艺=1019）→ 正文插入语。
        广告 `带伊起刘疑掺侕貳（九）洱偏` 的 `侕貳` 等片段词表频次为 0，不受影响。"""
        DICT = self._get_jieba_dict()
        if not DICT:
            return False
        k = s.find('（')
        if k <= 0:
            return False
        head = s[:k]
        for n in (4, 3, 2):
            if len(head) >= n and DICT.get(head[-n:], 0) >= 200:
                return True
        return False

    def _is_embedded_pinyin_loanword(self, text: str, s0: int, e0: int,
                                     token: str) -> bool:
        """【v1.53】判断拼音数字词是否正文里的现代借词（`掉san值` / `掉San的`）。

        背景：QQ 群号广告用拼音数字词做数字桥（`liu`/`san`/`qiba`/`sansi`…），
        但现代中文正文也夹写单个拼音借词（`掉san值`、`san值狂掉`、`掉San的`、
        `掉san。`），旧逻辑把它当锚点整段删掉（`都会掉san值` → 删 `san`）。
        形态差异：
          · 借词是**单个音节**（`san`/`ba`/`wu`…），广告拼音词多是拼串
            （`qiba`/`sansi`/`saner`…）或紧邻数字/谐音字/怪异符号；
          · 借词嵌在正文汉字旁（左右邻是普通汉字，非 QQ 谐音字）。
        判据（须全部满足，且只在段内无其它广告信号时才有机会命中）：
          1. token 正好是单个拼音数字词；
          2. 邻字不得是 ASCII 字母/数字或 QQ 怪异锚点（`san852` / `saner` 是广告串）；
          3. 左邻直接是正文汉字且右邻是正文汉字/中文标点/空白/行尾
             （`掉san值` / `掉san。` / `回san药剂` / `掉San的面条`），或
             右邻直接是正文汉字，且向左跳过空白/句中标点后仍落在同一行的
             正文汉字上（`，san值` / `（san值`）；行首注入 `　　san将希望`
             左侧无正文汉字 → 不算借词，照删。

        Args:
            text: 整行/整段文本。
            s0: token 起始下标。
            e0: token 结束下标（不含）。
            token: 匹配到的拼音数字词。

        Returns:
            True 表示判为正文借词，撤销其广告信号标记。
        """
        if not _qq_single_pinyin_re().fullmatch(token):
            return False
        n = len(text)

        def _prose_cjk(ch: str) -> bool:
            # 正文汉字 = CJK 且不是 QQ 谐音字（谐音字旁是广告串，不保护）
            return ('\u4e00' <= ch <= '\u9fff'
                    and not self._is_qq_homophone(ch))

        # 1) 左侧紧邻正文汉字；右侧须是正文汉字/中文标点/空白/行尾，
        #    不能是 ASCII 字母数字或谐音字（`掉san值` ✓，`掉san852` ✗），
        #    且空白后不能紧跟数字（`请san 852104278` 是广告串，不是借词）。
        if s0 > 0 and _prose_cjk(text[s0 - 1]):
            r = text[e0] if e0 < n else ''
            if r == '' or _prose_cjk(r) or r in _PINYIN_LOAN_PUNCT:
                k = e0
                while k < n and text[k] in ' \t':
                    k += 1
                if k < n and text[k].isascii() and text[k].isdigit():
                    return False
                return True
            return False
        # 2) 右侧紧邻正文汉字，左侧隔标点/空白仍连着同行正文汉字
        if e0 < n and _prose_cjk(text[e0]):
            k = s0 - 1
            while k >= 0 and text[k] not in '\r\n' \
                    and text[k] in _PINYIN_LOAN_PUNCT:
                k -= 1
            if k >= 0 and text[k] not in '\r\n' and _prose_cjk(text[k]):
                return True
        return False

    def _find_qq_homophone_ads(self, text: str,
                               existing: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
        """
        QQ 群号谐音广告检测（怪异符号/拼音数字词锚点 + 密集度确认 + 残留清扫）。

        背景：QQ 群号广告把数字用同音/形近汉字写成谐音串（如 易=1 / 洱=2 /
        散=3 / 泗=4 / 伍=5 / 溜=6 / 妻=7 / 坝=8 / 久=9），混入 々〥〭〲 这类
        怪异 CJK 兼容符号，或直接写拼音数字词（liu/san/er/ba…）做"桥"。这些
        怪异符号与拼音数字词在正文里几乎不出现（实测 0 误报），是可靠的广告锚点。

        流程：
          1. 找出所有怪异符号锚点，按 ≤20 字符间距聚成簇；
          2. 对每个簇向左右扩展：穿过 谐音字/怪异符号/拼音数字词/标点/空格/ASCII，
             遇正文汉字即停；
          3. 扩展段内 信号数≥3 且 含锚点(怪异符号或拼音词) ≥1 → 判定为广告；
          4. 残留清扫：已确认广告行内，把仍孤立的 谐音/锚点/拼音词 连续段
             （≥2 信号或含锚点）一并删除。
        """
        if not QQ_HOMOPHONE:
            return existing
        if self._cache_dirty:
            self._ensure_cache()
        n = len(text)
        # 章节标题保护：形如"第…章/卷"的标题行，其编号本身就用中文数字写成
        # （一二三四…百千万），这些数字与 QQ 谐音字高度重叠。若在此跑谐音检测，
        # 会把"第一百四十七章"里的"百四十七"也当作广告删掉，导致标题变成"第章"。
        # 【修复】旧逻辑整行跳过检测，导致"第十九章    吉翏61祁印侕疤⒋寺捌裙"这类
        # 标题后嵌 QQ 谐音广告的行整行漏检。现在只保护标题本体（"第…章"匹配到的
        # 区间），标题之后的正文照常参与检测；检测完把标题区间从删除范围里挖掉，
        # 既不破坏章节编号，也能清掉标题后/标题间的嵌段广告。
        title_span: Tuple[int, int] | None = None
        _tm = re.match(r'^(?:[^。！？\r\n]{0,12}?)第[^。！？\r\n]{1,24}[卷章节]', text)
        if _tm:
            title_span = (_tm.start(), _tm.end())
        # 【v1.58】英文正文句豁免（Are you going to use Lin Huo...）：≥2 个非拼音英文词成句。
        # 纯拼音数字串（san qi yi qi / ba wu er yi / ling si er i ba）仍照常检测删除。
        if _looks_like_english_sentence(text):
            return existing
        # 【v1.58】作者感谢读者打赏用户名（感谢liu599105389的打赏 / wushi1122…刀片）不是广告。
        if re.search(r'感谢[^\n。！？]{0,32}(?:打赏|月票|刀片|订阅|礼物|支持)', text):
            return existing
        # 信号位置：怪异符号锚点 + 拼音数字词 + 罗马数字串
        sig = [False] * n
        has_anchor = False

        _STRONG_QQ_KW = ('群', '裙', '裠', '峮', '宭', '羣', '箘', '麇', '踆',
                         '备用', '備用', '中转', '中轉', '轉', '月费', '月費',
                         '书友', '書友', 'QUN', 'qun', '君羊')
        _DECOR_ANCHOR_CHARS = frozenset('〖〗【】「」『』（）()[]{}〔〕〜～~～')

        def _near_strong_qq_context(ps: int, pe: int, win: int = 6) -> bool:
            """Roman numeral bridge only counts when a *strong* independent ad
            signal sits nearby (rare homophone / weird anchor / number symbol /
            multi-syllable pinyin / group keyword). Generic prose words such as
            `号` / `小说` / single `一` must NOT trigger it (XX，650号 etc.)."""
            lo = max(0, ps - win)
            hi = min(n, pe + win)
            for k in range(lo, hi):
                if ps <= k < pe:
                    continue
                c = text[k]
                if '\u4e00' <= c <= '\u9fff':
                    if (c in QQ_HOMOPHONE_RARE
                            and c not in _SAFE_COMMON_CHARS):
                        return True
                if (c in QQ_WEIRD_ANCHORS and c not in _ROMAN_UNICODE_CHARS
                        and c not in _DECOR_ANCHOR_CHARS):
                    return True
                if (self._chars.get(c) == 'number_symbol'
                        and c not in _DECOR_ANCHOR_CHARS):
                    return True
            _seg = text[lo:hi]
            if _qq_pinyin_digit_re().search(_seg):
                # 仅多音节拼串（>=2 音节）才是强信号
                for _m in _qq_pinyin_digit_re().finditer(_seg):
                    if _pinyin_component_count(_m.group(0)) >= 2:
                        return True
            if any(kw in _seg for kw in _STRONG_QQ_KW):
                return True
            return False

        def _single_pin_ctx(ps: int, pe: int, win: int = 3) -> bool:
            ctx = text[max(0, ps - win):min(n, pe + win)]
            if any(ch.isdigit() or '０' <= ch <= '９' for ch in ctx):
                return True
            if any(ch in QQ_WEIRD_ANCHORS for ch in ctx):
                return True
            if any(ch in QQ_HOMOPHONE_RARE and ch not in _SAFE_COMMON_CHARS for ch in ctx):
                return True
            if any(kw in ctx for kw in ('群', '裙', '峮', '备用', '中转', '小说',
                                        '号', '搜', '嗖', 'QUN', 'qun')):
                return True
            # 噪声符号/全角标点/引号等非 ASCII 非 CJK 语境（`‰…si×`、`wu「—`、
            # `0°″wu/`）：单拼音音节在这些乱码语境中就是 QQ 噪声碎段。
            if any((not ch.isascii()) and not ('\u4e00' <= ch <= '\u9fff')
                   and ch not in '，。！？；：、' for ch in ctx):
                return True
            return False

        for i, c in enumerate(text):
            # Unicode 罗马数字 Ⅰ-Ⅻ 只在附近有独立 QQ 信号时才算锚点；
            # `BeastⅢ/L` / `ⅠLOVECHINA` / `Ⅱ、Ⅲ` 等正文不被当广告。
            if c in _ROMAN_UNICODE_CHARS or c == '⊙':
                if _near_strong_qq_context(i, i + 1):
                    sig[i] = True
                    has_anchor = True
                continue
            if self._is_qq_anchor(c):
                sig[i] = True
                has_anchor = True
        # 【v1.58】拼音数字词分级：
        #   多音节拼串（qiba/sansi/baer）或同一行 ≥2 个相邻拼音词 → 强信号（广告）；
        #   单个音节仅在邻接数字/谐音字/怪异锚点/群号关键词时才算；
        #   英文句/中文注音(`（qian）`/`=san`/`/san`/`幽ling一样`)受保护。
        _pin_matches = list(_qq_pinyin_digit_re().finditer(text))
        _pin_info = [(m, _pinyin_component_count(m.group(0))) for m in _pin_matches]
        _pin_pos = [(m.start(), m.end()) for m, comp in _pin_info if comp >= 1]
        for _pm, _comp in _pin_info:
            s0, e0 = _pm.span()
            if _comp >= 2:
                _strong = True
            elif _comp == 1:
                _near_other = any((ps != s0 or pe != e0)
                                  and (abs(ps - e0) <= 20 or abs(s0 - pe) <= 20)
                                  for ps, pe in _pin_pos)
                _strong = _near_other or _single_pin_ctx(s0, e0)
            else:
                _strong = False
            if _strong:
                for i in range(s0, min(e0, n)):
                    sig[i] = True
                has_anchor = True
        # 【罗马数字串锚点】"爾VI  II"、"覇迩VIII" 等大写罗马串是广告专属数字桥
        # 【v1.58】必须近邻独立 QQ 信号，且数字/连字符边界防型号（VM-70/LD-3000/DVD-5）。
        for m in _qq_roman_anchor_re().finditer(text):
            s0, e0 = m.span(1)
            if m.group(1) in _QQ_ROMAN_EXCLUDE:
                continue
            _lctx = text[max(0, s0 - 6):s0]
            _rctx = text[e0:min(n, e0 + 4)]
            if (sum(1 for c in _lctx if c.isascii() and c.isalpha()) >= 4
                    or sum(1 for c in _rctx if c.isascii() and c.isalpha()) >= 3):
                continue
            if not _near_strong_qq_context(s0, e0, win=6):
                continue
            for i in range(s0, min(e0, n)):
                sig[i] = True
            has_anchor = True
        # 【v1.53】孤立拼音数字词「现代借词」保护：`掉san值` / `掉San的面条`
        # 里单个拼音音节嵌在正文汉字旁，不是广告数字桥 → 撤销其信号标记。
        # 广告拼音拼串（qiba/sansi）、紧邻数字/谐音字、或行首注入（`　　san将…`）
        # 不满足借词判据，照常删除。
        for _pm in _qq_pinyin_digit_re().finditer(text):
            if self._is_embedded_pinyin_loanword(text, _pm.start(), _pm.end(),
                                                 _pm.group(0)):
                for _pi in range(_pm.start(), _pm.end()):
                    sig[_pi] = False
        has_anchor = any(sig)
        # 预检：既无怪异锚点也无拼音数字词也无罗马串 → 直接返回
        if not has_anchor:
            return existing

        results = list(existing)
        delete = [False] * n
        for s, e in results:
            for i in range(max(0, s), min(n, e)):
                delete[i] = True

        def _is_sig(i: int) -> bool:
            """该位置是否 QQ 信号（谐音字/怪异锚点/拼音数字词/外部字库广告字）"""
            if sig[i]:
                return True
            if self._is_qq_homophone(text[i]):
                return True
            # 外部字库广告字（撩/漆/锍 等非 QQ 谐音字）也是广告信号：
            # 群号串常混入这类字做尾缀/装饰（'…留群/撩帕' 的 撩），
            # 锚点行内应一并纳入簇扩展与计数，否则簇在 撩 处断开残留。
            # 本函数仅在 has_anchor 行内运行，正文行不受影响。
            return text[i] in self._ad_active_chars

        # ---- 1&2&3：锚点簇 + 扩展 + 密度确认 ----
        anchors = [i for i, b in enumerate(sig) if b]
        clusters: List[List[int]] = []
        cur = [anchors[0]]
        for a in anchors[1:]:
            if a - cur[-1] <= 20:
                # 【v1.43】锚点间隙含正文汉字（非谐音/非桥的 CJK）→ 拆簇：
                # 高广告密度书（末日夫人）每句 2~3 处插入，锚点间隔 15~20
                # 字全是正文，旧逻辑整簇吞掉 `杨恒紧了`/`杨恒感觉到〇自己`。
                # 【v1.44】改用书频判定"正文"：书频 ≥3000 或与邻字成高频
                # 二元组(≥20)。否则广告链会被填充字（舞1002/酒476/思2304）
                # 打断成多段、各不足阈值 → 352 行残渣。
                _gap_body = False
                for _g in range(cur[-1] + 1, a):
                    _gc = text[_g]
                    if not ('\u4e00' <= _gc <= '\u9fff'):
                        continue
                    if _is_sig(_g) or _gc in _AD_BRIDGE_SYMBOLS:
                        continue
                    if self._is_body_cjk(text, _g):
                        _gap_body = True
                        break
                if not _gap_body:
                    cur.append(a)
                    continue
            clusters.append(cur)
            cur = [a]
        clusters.append(cur)

        confirmed: List[Tuple[int, int]] = []
        for cl in clusters:
            left = cl[0]
            while left > 0:
                c = text[left - 1]
                # 段落缩进（连续2个全角空格）是强边界：缩进后必是正文段落，
                # 广告簇不会跨越缩进延续（实测"…陾　　微"被吞过正文"微"）。
                if c == '\u3000' and left >= 2 and text[left - 2] == '\u3000':
                    break
                if (_is_sig(left - 1) or c in _AD_BRIDGE_SYMBOLS
                        or c.isascii() or self._is_ad_bridge_char(c)):
                    left -= 1
                else:
                    break
            right = cl[-1] + 1
            while right < n:
                c = text[right]
                if c == '\u3000' and right + 1 < n and text[right + 1] == '\u3000':
                    break
                if (_is_sig(right) or c in _AD_BRIDGE_SYMBOLS
                        or c.isascii() or self._is_ad_bridge_char(c)):
                    right += 1
                else:
                    break
            seg = text[left:right]
            seg_sig = sum(1 for i in range(left, right) if _is_sig(i))
            anchor_in = sum(1 for i in range(left, right) if sig[i])
            # 【v1.43】加严：需 ≥1 罕见层谐音字或 ≥2 锚点。圈号锚点紧贴
            # 行首正文（`⑤依旧是一`/`⒊"武器`）时，扩展穿过谐音表常用层
            # 成员（依/旧/是/一 全在表）凑满 seg_sig —— 罕见层（伊洱散泗
            # 伍溜妻坝玖，广告专用）才是广告证据。
            seg_rare = sum(1 for i in range(left, right)
                           if text[i] in QQ_HOMOPHONE_RARE)
            # 【v1.57】成对 `〖〗` 只是书名/技能名括号，不是强锚点：`拥有〖剑心通明〗`
            # 紧跟 `一`（数字谐音）时曾被 2 锚点+1 谐音确认删掉整个 `〖剑心通明〗一`。
            # 若范围内锚点全是 〖/〗 且无 RARE 字 → 不确认（残留清扫仍会跳过孤立括号）。
            _anchor_chars = [text[i] for i in range(left, right) if sig[i]]
            _only_corner_brackets = bool(_anchor_chars) and all(
                c in '〖〗' for c in _anchor_chars)
            if (seg_sig >= 3 and anchor_in >= 1
                    and (seg_rare >= 1 or (anchor_in >= 2
                                           and not _only_corner_brackets))):
                confirmed.append((left, right))

        # 【v1.43】SAFE 常用字保护（是/要/让… 这些谐音表成员的正文词）：
        # 两侧最近非 SAFE 邻字都是广告信号才删——v1.13 纯谐音分支同款规则
        def _sig_neighbor(k: int, step: int) -> bool:
            x = k + step
            while 0 <= x < n and text[x] in _SAFE_COMMON_CHARS:
                x += step
            return 0 <= x < n and _is_sig(x)

        for s, e in confirmed:
            # 【v1.45】范围无数字/无锚点且 CJK 全成书内高频二元组 → 正文
            # （`另一把武器` 类：全字谐音但组词连写）
            _seg_dig = any(text[k].isdigit() for k in range(max(0, s),
                                                           min(n, e)))
            _seg_anchor = any(sig[k] for k in range(max(0, s), min(n, e))
                              if 0 <= k < n)
            if (not _seg_dig and not _seg_anchor
                    and self._all_word_cjk(text, max(0, s), min(n, e))):
                continue
            for i in range(max(0, s), min(n, e)):
                # 仅 CJK 适用：ASCII/标点全在 SAFE 集，拼音锚点 si/liu
                # 会被误保护成广告残留
                if ('\u4e00' <= text[i] <= '\u9fff'
                        and text[i] in _SAFE_COMMON_CHARS
                        and not (_sig_neighbor(i, -1)
                                 and _sig_neighbor(i, 1))):
                    continue
                delete[i] = True

        # ---- 4：残留清扫（仅含锚点/拼音词的广告行内）----
        if has_anchor:
            i = 0
            while i < n:
                if delete[i]:
                    i += 1
                    continue
                if _is_sig(i):
                    j = i
                    qcount = 0
                    anccount = 0
                    while j < n and (_is_sig(j) or text[j] in _AD_BRIDGE_SYMBOLS
                                     or text[j].isascii()):
                        # 段落缩进（连续2个全角空格）→ 清扫到此为止，勿吞正文
                        if text[j] == '\u3000' and j + 1 < n \
                                and text[j + 1] == '\u3000':
                            break
                        if sig[j]:
                            anccount += 1
                        elif self._is_qq_homophone(text[j]):
                            qcount += 1
                        j += 1
                    # 【v1.58】纯装饰括号/波浪号（`〖0、移花接玉〗` / `〜SIREN〜` /
                    # `〖20份〗`）不是 QQ 广告：run 内没有任何谐音字/拼音/多锚点
                    # 实际锚点只有「但不含广告实义」的装饰符号时，交给正文保护。
                    _run_anchor_chars = [text[k2] for k2 in range(i, j) if sig[k2]]
                    _run_has_cjk_homo = any(
                        '\u4e00' <= text[k2] <= '\u9fff'
                        and self._is_qq_homophone(text[k2])
                        and text[k2] not in _SAFE_COMMON_CHARS
                        for k2 in range(i, j))
                    _run_has_pinyin = bool(_qq_pinyin_digit_re().search(text[i:j]))
                    _run_ctx = text[max(0, i - 8):min(n, j + 8)]
                    _run_has_kw = any(kw in _run_ctx for kw in _STRONG_QQ_KW)
                    if (_run_anchor_chars
                            and all(c in _DECOR_ANCHOR_CHARS for c in _run_anchor_chars)
                            and not _run_has_cjk_homo and not _run_has_pinyin
                            and not _run_has_kw):
                        i = j
                        continue
                    # 残留清扫必须含锚点（怪异符号/拼音数字词）才删除。
                    # 若仅 qcount>=2（纯 2 连谐音字）就删，会把正文常见词/人名
                    # （卢帕/波奇/是一/一起/微微/一丝…）误删——这些字恰是 QQ 谐音
                    # 字，但只要不是广告（无锚点），就绝不能删。锚点才是广告可靠信号。
                    # 【v1.57】孤立锚点（单字符 〖/〗/々 等）无其它广告信号 → 不删：
                    # `他的〖剑心通明〗…` 的成对括号曾被残留清扫各删一个。
                    if (anccount == 1 and qcount == 0
                            and not any(text[k2].isascii() and text[k2].isalnum()
                                        for k2 in range(i, j))):
                        i = j
                        continue
                    if anccount >= 1:
                        # 【v1.43】run 含非锚点 CJK（常用谐音字正文）时需
                        # ≥1 RARE 或 ≥2 锚点：`⑤依旧是一` 仅 1 锚+全常用层
                        # ≠ 广告；孤立纯 ASCII 拼音词（liu/si）不含 CJK 照删
                        _run_nonanchor_cjk = any(
                            '\u4e00' <= text[k2] <= '\u9fff' and not sig[k2]
                            for k2 in range(i, j))
                        _run_rare = sum(1 for k2 in range(i, j)
                                        if text[k2] in QQ_HOMOPHONE_RARE)
                        if (_run_nonanchor_cjk and _run_rare < 1
                                and anccount < 2):
                            i = j
                            continue
                        for k in range(i, j):
                            # 【v1.43】同款 SAFE 保护（仅 CJK）：`ba是` 的 是
                            if ('\u4e00' <= text[k] <= '\u9fff'
                                    and text[k] in _SAFE_COMMON_CHARS
                                    and not (_sig_neighbor(k, -1)
                                             and _sig_neighbor(k, 1))):
                                continue
                            delete[k] = True
                    i = j
                else:
                    i += 1

        # 收集删除范围并合并
        out: List[Tuple[int, int]] = []
        k = 0
        while k < n:
            if delete[k]:
                s = k
                while k < n and delete[k]:
                    k += 1
                out.append((s, k))
            else:
                k += 1
        out = self._merge_ranges(out)
        out = self._protect_words_in_ranges(text, out)
        if title_span:
            out = self._protect_spans_in_ranges(text, out, [title_span])
        return out

    def _find_pure_homophone_ads(self, text: str,
                                  existing: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
        """纯谐音密集串检测（无锚点场景，v1.02）。

        背景：QQ 群号广告并非总带怪异锚点——"带伊起刘疑掺侕貳（九）洱偏"
        整串都是谐音字（伊起刘疑掺侕貳九洱），无任何 々〥①拼音 锚点。旧逻辑
        may_contain_qq_ad 只看锚点 → 预检直接放行不了，即使进入检测，
        _find_qq_homophone_ads 也因无锚点直接返回 → 这类纯谐音广告整条漏删。

        判据（全部满足才删，极其保守，防正文误伤）：
          1. 连续段内谐音字 ≥ 5 个（桥符号/ASCII/空白/标点可穿插连接）；
          2. 段内至少 1 个 RARE 谐音字——"一二三四五"这类纯中文数字段
             0 个 RARE 字，正文计数/列表绝不误删；
          3. 谐音字占非桥字符比例 ≥ 60%（防稀松混排误判）。

        边界：范围首尾的桥符号（标点等）在 two_pass_confirm 末尾的
        _SENTINEL_STRIP_SET 剥离中会被去掉，不会吞正文句号/引号。
        SAFE 字（是/就/事/安/心…正文超高频）不算谐音信号，且会切断连续段
        ——"就是迩亦衤三舞鳍久…"的 是 是正文（SAFE），必须留下。
        """
        if not QQ_HOMOPHONE:
            return existing
        n = len(text)
        if n < 5:
            return existing
        results = list(existing)
        delete = [False] * n
        for s, e in results:
            for i in range(max(0, s), min(n, e)):
                delete[i] = True
        orig_delete = delete[:]   # 【v1.43】快照：区分上层既有/本分支新增

        # 【性能优化】与 `ch not in SAFE and ch in QQ_HOMOPHONE` 等价；
        # frozenset.__contains__ 为 C 调用，Web 级高频查询更快。
        is_homo = _QQ_HOMO_ACTIVE.__contains__
        _bridge_cache = _PURE_HOMO_BRIDGE_CACHE

        def is_bridge(ch: str) -> bool:
            v = _bridge_cache.get(ch)
            if v is not None:
                return v
            if ch in (' ', '\t', '\u3000', '\r', '\n'):
                r = True
            elif ch in '、，':
                # 【v1.58】允许跨过顿号/逗号分组谐音群号；跨标点候选后面按
                # 更严门槛（总谐音≥6+RARE≥1）判定。
                r = True
            elif ch in _AD_BRIDGE_SYMBOLS:
                r = True
            elif ch.isascii():
                r = True
            else:
                _o = ord(ch)
                r = (0x0250 <= _o <= 0x02af or 0x2100 <= _o <= 0x214f
                     or 0x2200 <= _o <= 0x22ff)
            _bridge_cache[ch] = r
            return r

        i = 0
        while i < n:
            # 段落缩进（连续2个全角空格）是强边界：缩进后必是正文段落，
            # 广告簇不会跨越缩进延续（实测 '…陾　　微风轻拂' 的 '微' 被吞）。
            # 这里直接跳过缩进本身（不进段、不被吞）。
            if text[i] == '\u3000' and i + 1 < n and text[i + 1] == '\u3000':
                i += 2
                continue
            if not (is_homo(text[i]) or is_bridge(text[i])):
                i += 1
                continue
            j = i
            while j < n:
                # 缩进同样截断段尾：段在 '　　' 前停止，缩进与后续正文都不入段
                if text[j] == '\u3000' and j + 1 < n and text[j + 1] == '\u3000':
                    break
                if is_homo(text[j]) or is_bridge(text[j]):
                    j += 1
                    continue
                # 【v1.59 / v1.61 / v1.62】单字谐音安全桥（务/就/事/物/无）：仅当其紧邻两侧均有谐音信号时
                # 允许穿过（如 `侕盈删务（七）玖（六）（三）倭`、`貳盈氵I物\u200e企氿榴叁贰`、`⓶仪伞无泣揪陆删児`），
                # 防止单字把整段广告腰斩；下方 delete 阶段仍要求左右两侧均为谐音字才删除。
                if j > i and text[j] in '务就事物无' and j + 1 < n:
                    _kn = j + 1
                    while _kn < n and (is_bridge(text[_kn]) or text[_kn] in '（('):
                        _kn += 1
                    if _kn < n and is_homo(text[_kn]):
                        j += 1
                        continue
                break
            seg = text[i:j]
            # 【v1.44/v1.58 性能】原 Counter(non_bridge).max()≥4 改为边扫边计数、
            # 任一字符到 4 立即停止（等价于 max(Counter)>=4，长拟声段首 4 字即停）。
            non_bridge = []
            _seen: dict = {}
            _dup4 = False
            for c in seg:
                if is_bridge(c):
                    continue
                non_bridge.append(c)
                _n = _seen.get(c, 0) + 1
                _seen[c] = _n
                if _n >= 4:
                    _dup4 = True
                    break
            if non_bridge:
                if _dup4:
                    i = j
                    continue
                hcount = sum(1 for c in non_bridge if is_homo(c))
                _punct_bridged = ('、' in seg or '，' in seg)
                _min_h = 6 if _punct_bridged else 5
                # 【性能优化】先检 O(1) 数量/罕见字/密度门槛，未达标直接跳过，
                # 避免对 95%+ 无害短段执行高成本的 jieba/正则正文保护。
                if hcount < _min_h or hcount * 5 < len(non_bridge) * 3:
                    i = j
                    continue
                rare_count = sum(1 for c in non_bridge
                                 if c in QQ_HOMOPHONE_RARE)
                if rare_count < 1:
                    i = j
                    continue
                # 【全中文数字段保护】含括号包数字（`（七）玖（六）（三）倭`）不是正文数词
                if not ('（' in seg and '）' in seg) and _is_cn_number_phrase(non_bridge):
                    i = j
                    continue
                # 【v1.57/v1.58】词典常用词 / 重复拟声词保护
                if self._should_protect_prose_span(text, i, j):
                    i = j
                    continue
                # 常用词+全角括号插入语保护
                if ('（' in seg and not self._near_ad_keyword(text, i, j)
                        and self._paren_follows_common_word(seg)):
                    _close = text.find('）', i, j)
                    _after_has_homo = (_close != -1 and any(
                        is_homo(text[_k]) for _k in range(_close + 1, j)))
                    if not _after_has_homo:
                        i = j
                        continue
                if True:
                    # 【v1.13】段内的 SAFE 字（事/务/的/也…）只作"桥"用于连接，
                    # 删除时必须再确认它**左右最近的非 SAFE 字都是谐音字**，
                    # 否则它是正文（实测 `…格林[广告]的面庞` 的 `的`、
                    # `…阿妮斯[广告]也困得不行` 的 `也` 曾被误删）。
                    def _homo_neighbor(k: int, step: int) -> bool:
                        x = k + step
                        while 0 <= x < n and (
                                text[x] in _SAFE_COMMON_CHARS
                                or text[x] == '物'
                                or is_bridge(text[x])):
                            x += step
                        return 0 <= x < n and is_homo(text[x])
                    for k in range(i, j):
                        if text[k] in _SAFE_COMMON_CHARS or text[k] == '物':
                            if not (_homo_neighbor(k, -1) and _homo_neighbor(k, 1)):
                                continue
                        delete[k] = True
            i = j
        runs = []
        k = 0
        while k < n:
            if delete[k]:
                s = k
                has_new = False
                while k < n and delete[k]:
                    if not orig_delete[k]:
                        has_new = True
                    k += 1
                runs.append((s, k, has_new))
            else:
                k += 1
        # 【挖保护词后的残段放弃】"卢帕微微一" 被判定为纯谐音段后，人名保护
        # （卢帕）挖掉，剩 "微微一" 3 字仍被删 → 误删正文。对 pure 结果先挖
        # 保护词（人名/词组白名单），剩余残段 <4 字即整条放弃——真实广告段
        # 挖掉边缘人名后必然还有 ≥4 字的谐音核心，不受影响。
        # 【v1.43】≥4 过滤只作用于本分支新增段：上层（QQ 锚点分支）传入的
        # 既有范围（如孤立拼音锚点 liu/si，2~3 字）不被此规则丢弃。
        # 【v1.45】纯 CJK 且全部成书内高频二元组 → 正文（另一把武器），丢弃。
        runs = [(s, e, h) for s, e, h in runs
                if not self._all_word_cjk(text, s, e)
                and not self._should_protect_prose_span(text, s, e)]
        _DICT_TRIM = self._get_jieba_dict()
        out: List[Tuple[int, int]] = []
        for s, e, has_new in runs:
            if not has_new:
                out.append((s, e))
                continue
            for s2, e2 in self._protect_words_in_ranges(text, [(s, e)]):
                # 【v1.59】剥离纯谐音段首尾搭界的 2 字高频正文词（如 `懂你意思印七硫意衤三二鸸疚陾`
                # 里的 `意思`：全为非罕见常见字且词频 ≥200，不得随广告误删）。
                if _DICT_TRIM:
                    while e2 - s2 >= 6:
                        _w2 = text[s2:s2 + 2]
                        if (all('\u4e00' <= c <= '\u9fff'
                                and c not in QQ_HOMOPHONE_RARE for c in _w2)
                                and _DICT_TRIM.get(_w2, 0) >= 200):
                            s2 += 2
                        else:
                            break
                    while e2 - s2 >= 6:
                        _w2 = text[e2 - 2:e2]
                        if (all('\u4e00' <= c <= '\u9fff'
                                and c not in QQ_HOMOPHONE_RARE for c in _w2)
                                and _DICT_TRIM.get(_w2, 0) >= 200):
                            e2 -= 2
                        else:
                            break
                if e2 - s2 >= 4:
                    out.append((s2, e2))
        return out

    def may_contain_dense_homophone(self, text: str, min_count: int = 5) -> bool:
        """纯谐音密集串预检（v1.02）：段落谐音字总数 ≥ min_count 才触发完整检测。"""
        if not text or not QQ_HOMOPHONE:
            return False
        cnt = 0
        _active = _QQ_HOMO_ACTIVE
        for c in text:
            if c in _active:
                cnt += 1
                if cnt >= min_count:
                    return True
        return False

    def _protect_spans_in_ranges(self, text: str,
                                 ranges: List[Tuple[int, int]],
                                 spans: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
        """从删除范围中剔除指定区间（章节标题本体等），避免误删标题编号。

        与 _protect_words_in_ranges 的区别：spans 是已知的字符区间列表
        （如"第十九章"匹配到的 (0,4)），不是按词查找。章节标题的编号本身
        用中文数字（一二三四…百千万）写成，与 QQ 谐音字重叠，字符检测会把
        标题编号当广告删掉。此处在生成删除范围后，把标题区间从范围里挖掉，
        只保护标题本体，标题之后的正文仍照常清理。
        """
        if not spans or not ranges:
            return ranges
        n = len(text)
        protected = [False] * n
        for s, e in spans:
            for i in range(max(0, s), min(n, e)):
                protected[i] = True

        new_delete = [False] * n
        for s, e in ranges:
            for i in range(max(0, s), min(n, e)):
                if not protected[i]:
                    new_delete[i] = True

        out: List[Tuple[int, int]] = []
        k = 0
        while k < n:
            if new_delete[k]:
                s = k
                while k < n and new_delete[k]:
                    k += 1
                out.append((s, k))
            else:
                k += 1
        # 【修复】不能用 _merge_ranges 合并：挖掉保护区间后，保护位两侧的范围
        # 恰好相邻（如 (4,8)+(9,22) 中间只隔被保护的"吉"），合并会把保护字
        # 重新吞回删除范围。这里保持拆分结果即可（本身有序不重叠）。
        return out

    def _protect_qq_name_chars(self, text: str,
                               protected: List[bool],
                               ranges: Optional[List[Tuple[int, int]]] = None
                               ) -> List[bool]:
        """人名成词保护（v1.02）。

        对多人保护词（波奇/伊地知/水野爱…），逐字检查：若该字能【跳过广告元素】
        （谐音字/怪异锚点/桥符号/ASCII/空白/括号/外部字库广告字/删除范围内字）
        在 ≤MAX_SCAN 字符内连到同词相邻字，说明它是"被广告切开的人名"的一部分
        → 保护（波[广告]奇 → 波/奇 各留，拼回"波奇"）。否则不保护——它只是
        广告里恰好用了人名同音字（'带伊起…' 的 伊 右侧连不到 地 → 是广告字，删）。
        单字人名/关键词（吉/凉）无条件保护。

        ranges: 待删除范围。范围内的字符视为广告成分（可跳过），因为正文词被
        广告切开时（'不?越UH+…安' 的 越 等），中间字必然在删除范围内。
        """
        if not _QQ_PROTECTED_WORDS:
            return protected
        n = len(text)
        # 删除范围掩码：范围内的字符是广告串成分，可跳过
        del_mask = [False] * n
        if ranges:
            for s, e in ranges:
                for idx in range(max(0, s), min(n, e)):
                    del_mask[idx] = True
        # 单字保护词：无条件保护（模块级预计算）
        if _QQ_NAME_SINGLE:
            for i, c in enumerate(text):
                if c in _QQ_NAME_SINGLE:
                    protected[i] = True
        name_adj = _QQ_NAME_ADJ
        if not name_adj:
            return protected

        def is_skippable_at(idx: int) -> bool:
            """广告元素：删除范围内字/谐音字/锚点/桥符号/ASCII/空白/外部字库字
            —— 可跳过（它们是广告串）。"""
            if del_mask[idx]:
                return True
            ch = text[idx]
            if ch in (' ', '\t', '\u3000'):
                return True
            if ch in _AD_BRIDGE_SYMBOLS:
                return True
            if ch.isascii():
                return True
            if self._is_qq_anchor(ch):
                return True
            if self._is_qq_homophone(ch):
                return True
            # 外部字库广告字（撩/龘 等非 QQ 谐音字）也是广告串成分
            # （实测 '卢栮⑼7熘（九）依衤三八留群/撩帕' 的 撩 阻断 卢→帕）
            if ch in self._ad_active_chars:
                return True
            return False

        MAX_SCAN = 24
        # 广告串里允许跨过的"乱码字"数：广告可能混入既非 QQ 谐音、又未入库的
        # 杂字（'不?越UH+仪起er陕O斯;韭起珊逝安' 的 越），它们不在删除范围
        # 内也不可跳过，若完全不放过会阻断 安→不 的连词保护。
        # 容差 2：保证跨过 1-2 个杂字仍能连词；超过即视为正文，停止扫描。
        MAX_JUNK = 2
        for i, c in enumerate(text):
            nxts = name_adj.get(c)
            if not nxts:
                continue
            # 向右：跳过广告元素找任一相邻人名成员
            j = i + 1
            limit = min(n, i + 1 + MAX_SCAN)
            junk = 0
            while j < limit:
                if text[j] in nxts:
                    protected[i] = True
                    break
                if is_skippable_at(j):
                    j += 1
                    continue
                junk += 1
                if junk > MAX_JUNK:
                    break
                j += 1
            if protected[i]:
                continue
            # 向左（对称）
            j = i - 1
            limit = max(0, i - MAX_SCAN)
            junk = 0
            while j >= limit:
                if text[j] in nxts:
                    protected[i] = True
                    break
                if is_skippable_at(j):
                    j -= 1
                    continue
                junk += 1
                if junk > MAX_JUNK:
                    break
                j -= 1
        return protected

    # ============================================================
    # 自动边界词发现（v1.12 新算法，独立于两遍筛选）
    # ------------------------------------------------------------
    # 问题：广告簇的"信号字"表里含大量正文常用字（意/三/五/已/酒/伊/万/千/陆/扫/
    # 维/羊/舞…），当这些字恰是正文词的一部分且紧贴广告串时，簇扩展会连它们一起
    # 删除 → 正文被吃。实测（长篇样本A）：
    #   时而横扫千[异崎刘壹叁爾ҽᚱ酒二∞]军般阻挡  → "横军"（丢了 扫千）
    #   他故[叁逝林旗洱迩是芭寺∆]意环视           → "他故"（丢了 意）
    #   我们大[陆酒“七七零”]店的立场              → "大"店（丢了 陆酒）
    #   “理想状态下，[四百八十亿。”安]迪想了想     → "迪"（丢了 四百八十亿。”安）
    #
    # 判据（纯本地、零训练）：用 jieba 词典判断"跨越删除边界的 2~4 字串是否为
    # 正常词"。是 → 该串落在删除范围内的字属正文，加入含隙重建词表予以保护。
    # 约束：候选必须跨越边界（同时含范围内+范围外字符），否则会把纯广告段里的
    # 词典词（如广告里的人名）也保护起来 → 漏删。
    # 本方法只产出"额外保护词"，不改变任何既有删除逻辑；无 jieba 时返回空集。
    # ============================================================
    _jieba_dict_cache = None

    @classmethod
    def _get_jieba_dict(cls):
        """惰性加载 jieba 词典（词 → 频次）。不可用时返回 None。"""
        if cls._jieba_dict_cache is not None:
            return cls._jieba_dict_cache or None
        try:
            import jieba
            jieba.setLogLevel(60)
            jieba.initialize()
            cls._jieba_dict_cache = jieba.dt.FREQ
        except Exception:
            cls._jieba_dict_cache = {}      # 空 dict = 已尝试且不可用
        return cls._jieba_dict_cache or None

    def _discover_boundary_words(self, text: str,
                                 ranges: List[Tuple[int, int]]) -> Set[str]:
        """发现"跨越删除边界且为词典正常词"的串（供含隙整词重建保护）。

        仅收频次 ≥ _BOUNDARY_WORD_MIN_FREQ 的词典词：过低频的词（如"异军"
        ——实测把广告字 异 当正文保护而残留）不可靠，低频专名（矢志田/喜羊羊）
        由 `_PRESET_BODY_ZH_WORDS` 固定词表兜底。
        """
        DICT = self._get_jieba_dict()
        if not DICT:
            return set()
        n = len(text)
        found: Set[str] = set()
        cjk = lambda c: '\u4e00' <= c <= '\u9fff'

        def _cjk_run_head(s: str) -> str:
            """取 s 开头连续的 CJK 段（最多 3 字）——跳过前导标点/空格。"""
            out = []
            for ch in s:
                if cjk(ch):
                    out.append(ch)
                    if len(out) >= 3:
                        break
                elif out:
                    break
            return ''.join(out)

        def _cjk_run_tail(s: str) -> str:
            """取 s 结尾连续的 CJK 段（最多 3 字）——跳过末尾标点/空格。"""
            out = []
            for ch in reversed(s):
                if cjk(ch):
                    out.append(ch)
                    if len(out) >= 3:
                        break
                elif out:
                    break
            return ''.join(reversed(out))

        for s, e in ranges:
            if s < 0 or e > n or e <= s:
                continue
            seg = text[s:e]
            # 跨度过大的广告段不参与（组合爆炸且无边界词可言）；
            # 跨度过小的（≤3 字，如 `⑶６师`/`思⑧Ⅹ` 这类圈号谐音残段）也跳过——
            # 实测教训：3 字段会被"师大"（师范大学）/“构思”这类词典词跨边界命中，
            # 反而把广告字（师/思）保护下来 → 漏删。短短语已由短语库覆盖。
            if len(seg) > 24 or len(seg) <= 3:
                continue
            l2 = text[max(0, s - 2):s]
            r2 = text[e:min(n, e + 2)]
            head = _cjk_run_head(seg)     # 范围内首部（跳过前导标点）
            tail = _cjk_run_tail(seg)     # 范围内尾部（跳过末尾标点）
            for a in range(0, len(l2) + 1):          # 左侧外侧取末尾 a 字
                for c in range(0, len(r2) + 1):      # 右侧外侧取开头 c 字
                    if a == 0 and c == 0:
                        continue                     # 必须跨越边界
                    for src, from_tail in ((head, False), (tail, True)):
                        if not src:
                            continue
                        for b in range(1, len(src) + 1):
                            part = src[-b:] if from_tail else src[:b]
                            w = l2[len(l2) - a:] + part + r2[:c]
                            if not (2 <= len(w) <= 4):
                                continue
                            if not all(cjk(ch) for ch in w):
                                continue
                            if DICT.get(w, 0) >= self._BOUNDARY_WORD_MIN_FREQ:
                                found.add(w)
            # 【范围内首尾组合】词的两端都落在删除范围内、中间整段是广告
            # （`伊[琦贰伞玲…∞]万` → 伊万；`舞[！意溜…Ⅹ”]`? ），上面按边界
            # 组合的枚举覆盖不到，这里补 head×tail 的拼接。
            if head and tail:
                for b1 in range(1, len(head) + 1):
                    for b2 in range(1, len(tail) + 1):
                        w = head[:b1] + tail[-b2:]
                        if not (2 <= len(w) <= 4):
                            continue
                        if not all(cjk(ch) for ch in w):
                            continue
                        if DICT.get(w, 0) >= self._BOUNDARY_WORD_MIN_FREQ:
                            found.add(w)
        return found

    # ============================================================
    # v1.12 实验性增强开关（默认关闭）
    # ------------------------------------------------------------
    # 【用户要求】新算法不得直接替代老算法，须独立、可选用。
    # 这两个增强在全量回归中表现出"处理不当会偏移删除区间"的风险
    # （实测第一本出现 `什么时候`→`什么一时候` 类插入错位 / 缩进丢失），
    # 故默认关闭；启用后由 GUI【断缝复核】页或 set_experimental(True) 打开，
    # 并**必须**用逐行 diff 复核输出（不可只看删除计数）。
    #   _ENABLE_BOUNDARY_WORDS  : 自动边界词发现（jieba 词典驱动，恢复被广告切开
    #                             的正文词，如 故意/大陆/伊万/横扫千军）
    #   _ENABLE_RESIDUAL_SWEEP  : 紧邻删除范围的广告残渣清扫（如 事扒（四）/吧溜）
    # ============================================================
    _ENABLE_BOUNDARY_WORDS = False
    _ENABLE_RESIDUAL_SWEEP = False

    @classmethod
    def set_experimental(cls, boundary_words: bool = True,
                         residual_sweep: bool = True) -> None:
        """启用/关闭 v1.12 实验性增强（默认全关）。"""
        cls._ENABLE_BOUNDARY_WORDS = bool(boundary_words)
        cls._ENABLE_RESIDUAL_SWEEP = bool(residual_sweep)

    # 自动发现的边界词最低词典频次（低于此视为不可靠，交由固定词表兜底）
    _BOUNDARY_WORD_MIN_FREQ = 200

    def _protect_boundary_cjk(self, text: str, ranges: List[Tuple[int, int]],
                              protected: List[bool]) -> None:
        """【v1.58 QA】删除范围边缘的正文单字保护。

        实测 two_pass 跨拼音/符号广告串会吞掉紧邻正文：
          `前线群BA WU ER 战YI LING SI 报？ER QI BA` → `战报？`
          `…欠身蒐索ｑ群:er…` → `欠身` 的 `身`
          `…变异蜂群！四～…` → `蜂群` 的 `群`
          `…教育和医er九…` → `医` / `…迎来了久er…` → `久` / `瞥了一引零…` → `一`
        仅在范围边缘 4 字内找 CJK 字符：紧邻正文虚词（的/了/和/在…）或与最近
        干净 CJK 组成词典词（DICT≥50）时保护该字；不扩大广告字保护范围。
        """
        if not ranges:
            return
        DICT = self._get_jieba_dict()
        if not DICT:
            return
        n = len(text)
        _PARTICLES = frozenset('的了着过地得是在和与及就都也而但把被给让从到向对为以于之其')
        def _cjk(ch: str) -> bool:
            return '\u4e00' <= ch <= '\u9fff'
        def _is_clean_cjk(idx: int) -> bool:
            ch = text[idx]
            if not _cjk(ch):
                return False
            if self._is_qq_homophone(ch) or ch in self._chars:
                return False
            return DICT.get(ch, 0) >= 80 or DICT.get(ch, 0) == 0
        for s, e in ranges:
            if s < 0 or e > n or e <= s:
                continue
            # 纯 CJK 谐音广告簇（`意笼疑起呜师久把` / `依淋依齐司吴就四咎巴`）不保护，
            # 只有夹带数字/ASCII/符号/标点的混排注入才做边界正文单字保护。
            if all('\u4e00' <= ch <= '\u9fff' for ch in text[s:e]):
                continue
            edge_idx = set(range(s, min(e, s + 8))) | set(range(max(s, e - 8), e))
            for i in sorted(edge_idx):
                c = text[i]
                if not _cjk(c):
                    continue
                # 1) 范围首字紧邻正文虚词/前面成词
                if i == s and s > 0:
                    prev = text[s - 1]
                    if _cjk(prev):
                        if prev in _PARTICLES or DICT.get(prev + c, 0) >= 50:
                            protected[i] = True
                            continue
                # 2) 范围末字与紧随其后 CJK 成词（身受/欠身等）
                if i == e - 1 and e < n and _cjk(text[e]):
                    if DICT.get(c + text[e], 0) >= 50:
                        protected[i] = True
                        continue
                # 3) 向右跳过 ASCII/标点/广告谐音字，找干净正文 CJK 成词（战报）
                j = i + 1
                while j < n and j - i <= 18:
                    ch = text[j]
                    if _cjk(ch):
                        if _is_clean_cjk(j):
                            if DICT.get(c + ch, 0) >= 50:
                                protected[i] = True
                        break
                    j += 1
                if protected[i]:
                    continue
                # 4) 向左同理
                j = i - 1
                while j >= 0 and i - j <= 18:
                    ch = text[j]
                    if _cjk(ch):
                        if _is_clean_cjk(j):
                            if DICT.get(ch + c, 0) >= 50:
                                protected[i] = True
                        break
                    j -= 1

    def _protect_words_in_ranges(self, text: str,
                                 ranges: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
        """从删除范围中剔除保护词（人名/词组白名单），避免 QQ 检测误删正文常用词。

        QQ 谐音字与正文人名重叠（卢/帕→"卢帕"），广告簇扩展或残留清扫会把紧邻
        广告的人名一起吞掉。此处在生成删除范围后，把包含保护词的子串从范围里挖掉。

        【词组白名单】除人名外，1239 词词组白名单（十万/万物/微风/风轻云淡…）
        也必须保护：中文数字（十万/百万）是广告谐音字簇的天然延伸，广告簇扩展
        会把"十万播放"的"十万"当广告字吞掉（实测：'箘⑹⑴⒎意er紦咝私疤十万
        播放' → '十万' 被误删）。人名保护只覆盖 QQ 人名，词组白名单原本只用于
        strict 切割与短语否决，这里统一纳入保护。
        """
        if not ranges:
            return ranges
        self._ensure_cache()
        n = len(text)
        protected = [False] * n
        # 0) 人名成词保护（v1.02）
        # 原 v1.01 静态逐字保护不分上下文：广告串里的 伊（测试姓氏）/八（八幡）/
        # 奇（波奇）…也被无条件保护 → 广告从人名用字处断开，残留半截广告
        # （'带伊起刘疑掺侕貳（九）洱偏' 的 伊、'（八<）' 的 八 残留）。
        # 改为【成词判据】：仅当该字能【跳过广告元素】（谐音/锚点/桥/ASCII/空白/
        # 外部字库字/删除范围内字）在左右有限距离内连到同人名词的相邻字（即它是
        # "被广告切开的人名"的一部分）才保护；广告本身使用的同名谐音字（两侧连
        # 不到人名成员）不保护。ranges 传入删除范围，正文词被广告切开时
        # （'不?越UH+…安'）中间字在范围内可跳过，人名/正文词成员能连回。
        protected = self._protect_qq_name_chars(text, protected, ranges)
        # 1) 人名白名单（仅检查首字出现在 text 中的条目）
        text_chars = set(text)
        for ch in text_chars:
            words_for_ch = _QQ_PROTECTED_BY_FIRST.get(ch)
            if not words_for_ch:
                continue
            for word in words_for_ch:
                start = 0
                wlen = len(word)
                while True:
                    idx = text.find(word, start)
                    if idx < 0:
                        break
                    for i in range(idx, min(idx + wlen, n)):
                        protected[i] = True
                    start = idx + wlen
        # 2) 词组白名单（十万/万物…，正则已按长词优先构建）
        # 【只保护含 CJK 的词】纯 ASCII 词（an/MV/CD/Livehouse 等）不能保护：
        # 拼音数字词（san/wan/liu…）的子串含 an/wan，保护它们会把广告簇从
        # 中间切开（实测 'san⒋' 的 'an' 被保护 → 簇裂成两段 → '⒋' 残留）。
        # 【两侧广告不保护】白名单词两侧若都是广告元素（谐音/锚点/桥/ascii），
        # 说明该词是广告谐音串的一部分（如 "吧似是⑻" 的 "似是" 是 44 谐音、
        # 而非正文"似是而非"），保护会切开广告簇导致残留；任一侧是正文则保护
        # （"疤十万播放" 的 "十万" 右邻正文"播" → 保护，避免误删）。
        if self._wl_regex_cache:
            def _is_strong_ad_elem(ch):
                # 中文引号（“”‘’）是正文标点，不是广告特征：
                # 否则 '“就是迩亦…' 的 '“' 会让 '就是' 左侧被判"广告"而不保护。
                if ch in '“”‘’':
                    return False
                # 强广告元素：谐音字/怪异锚点/桥字符/ASCII（不含外部字库弱标记）
                return (self._is_qq_homophone(ch) or self._is_qq_anchor(ch)
                        or ch in _AD_BRIDGE_SYMBOLS or ch.isascii())

            def _is_ad_elem_at(idx):
                """位置 idx 的字符是否广告元素（上下文感知）。

                句子终结符（。！？!?…）不一律排除：广告商会在广告字串里混入句号
                伪装成正文（如 '企e r叁灵思。 〕々诌霓〥散〖似' 的句号在广告中间）。
                判据：句号**两侧都是强广告元素**（谐音/锚点/桥/ascii）→ 广告内部
                句号，算广告元素；否则是正文句号（'污点。' 的 。不算）。
                注意用强判据（不含 active 字库弱标记）：'点'/'旦' 等正文字即使
                被外部字库误标，也不会让正文句号误判为广告。
                """
                ch = text[idx]
                if ch in _SENT_END_PUNCT:
                    left = idx > 0 and _is_strong_ad_elem(text[idx - 1])
                    right = idx + 1 < n and _is_strong_ad_elem(text[idx + 1])
                    return left and right
                return (_is_strong_ad_elem(ch)
                        or ch in self._ad_active_chars)

            for m in self._wl_regex_cache.finditer(text):
                w = m.group(0)
                if not any('\u4e00' <= c <= '\u9fff' for c in w):
                    continue
                s0, e0 = m.start(), m.end()
                prev_is_ad = s0 > 0 and _is_ad_elem_at(s0 - 1)
                next_is_ad = e0 < n and _is_ad_elem_at(e0)
                if prev_is_ad and next_is_ad:
                    continue
                for i in range(s0, min(e0, n)):
                    protected[i] = True

        # 【正文词整词保护 v1.05+v1.08】QQ 广告嵌在正文词中间或紧贴词边界
        # （自我“PUA亿妻…”、“Liveh[广告]ouse”、贝児亿叄…斯[贝斯]、"舞…台[舞台]"），
        # 删除范围会吞掉词的一部分乃至整词。正文词分成两类：
        #   1) 英文专名（_BODY_ENG_WORDS：PUA/Livehouse/CRYCHIC/MyGO/AveMujica…）
        #   2) 中文常用词（_body_zh_words：贝斯/舞台…，由 GUI"扫描常用词"维护）。
        # QQ 广告串（CJK 谐音+拼音数字词+罗马数字）绝不会完整拼出这些正文词。
        # 故用"含隙匹配"：在原文中匹配 W，允许相邻字之间夹删除范围内的广告字
        # （≤MAX_GAP），一旦整词跨过删除区匹配成功，就保护该词所有原字符 ——
        # Liveh[删]ouse → Liveh 与 ouse 各留拼回；"贝[删]斯"/"舞[删]台"同理恢复。
        _extra_boundary: Set[str] = set()
        if ranges and self._ENABLE_BOUNDARY_WORDS:
            try:
                for w in self._discover_boundary_words(text, ranges):
                    _extra_boundary.add(w)
            except Exception:
                pass
        if ranges:
            try:
                self._protect_boundary_cjk(text, ranges, protected)
            except Exception:
                pass
        if ranges and (self._rebuild_words_sorted or _extra_boundary):
            delmask = [False] * n
            for s, e in ranges:
                for i in range(max(0, s), min(n, e)):
                    delmask[i] = True
            _MAX_GAP = 40  # 广告最长约 30+ 字，放宽到 40 防漏，仍远小于整句
            def _try_protect(w: str) -> None:
                """在原文中做含隙匹配 w；匹配到则保护其全部字母位。"""
                L = len(w)
                w0 = w[0]
                s0 = text.find(w0)
                while s0 != -1:
                    match_pos = [s0]
                    p = s0 + 1
                    k = 1
                    while p < n and k < L:
                        if text[p] == w[k]:
                            match_pos.append(p)
                            k += 1
                        else:
                            if not delmask[p]:
                                if not (text[p].isascii() or text[p] in _AD_BRIDGE_SYMBOLS):
                                    break
                            if p - match_pos[-1] > _MAX_GAP:
                                break
                        p += 1
                    if k == L:
                        for idx in match_pos:
                            protected[idx] = True
                    s0 = text.find(w0, s0 + 1)
            # 仅扫描首字出现在 text 中的候选词（按长度降序）
            _candidates: List[str] = []
            _by_first = self._rebuild_words_by_first
            for ch in text_chars:
                wl_ch = _by_first.get(ch)
                if wl_ch:
                    _candidates.extend(wl_ch)
            if _extra_boundary:
                _seen_c = set(_candidates)
                for w in _extra_boundary:
                    if w and w[0] in text_chars and w not in _seen_c:
                        _candidates.append(w)
                        _seen_c.add(w)
            if len(_candidates) > 1:
                _candidates.sort(key=len, reverse=True)
            for w in _candidates:
                _try_protect(w)

        new_delete = [False] * n
        for s, e in ranges:
            for i in range(max(0, s), min(n, e)):
                if not protected[i]:
                    new_delete[i] = True

        out: List[Tuple[int, int]] = []
        k = 0
        while k < n:
            if new_delete[k]:
                s = k
                while k < n and new_delete[k]:
                    k += 1
                out.append((s, k))
            else:
                k += 1
        # 【v1.12】记录本次保护掩码，供 `_sweep_residual_ads` 尊重保护结果
        # （否则清扫会把刚保护回来的正文边缘字——伊万卡的"伊"、下午的"午"、
        #   横扫千军的"千/军"——当残渣再吞一次）。
        # 【必须累积】`_protect_words_in_ranges` 会在同一行被调用多次（QQ 检测内部
        # 一次 + two_pass_confirm 末尾一次），后一次的范围已缩小、可能不再包含
        # 早先被保护的字（如 `五[广告]星` 的 `五` 在第一次保护后移出范围）。
        # 若掩码只保留最后一次，清扫会把早先保护的字再吞掉（实测 五星→星）。
        prev_mask = getattr(self, '_last_protected_mask', None)
        if prev_mask is not None and len(prev_mask) == n:
            for _i in range(n):
                if prev_mask[_i]:
                    protected[_i] = True
        self._last_protected_mask = protected
        # 【修复】不能用 _merge_ranges 合并：保护词挖掉后，两侧范围相邻
        # （如 (4,8)+(9,22) 中间只隔被保护的"吉"），合并会把保护词吞回去。
        return out

    def two_pass_confirm(self, text: str, check_chars: bool = True,
                         max_gap: int = 2, min_phrase_len: int = 2,
                         absorb_adjacent_ad: bool = False) -> List[Tuple[int, int]]:
        """
        单次扫描 + 词组匹配 + 首尾标点剥离。

        check_chars=False : 跳过字符聚类检测，仅做短语匹配。
            用于"广告字不足阈值"的稀疏段落——此时不可能存在 5 连广告字，
            但整段仍可能嵌入"月漪免费外群"这类纯短语广告（旧版会整段漏检）。
        min_phrase_len    : 稀疏段落传 4，避免 2~3 字短语在正文里误伤。
        absorb_adjacent_ad: 稀疏段落为 True，把紧邻短语的广告字串一并吸收，
            避免出现"中转群"删掉而"壹贰叁"残留的半截清理。
        """
        # 章节标题保护：形如"第…章/卷"的标题行，其编号本身用中文数字写成
        # （一二三四…百千万），与 QQ 谐音字高度重叠。若做字符聚类/谐音删除，
        # 会把"第一百四十七章"里的"百四十七"当作广告删掉，标题退化成"第章"。
        # 【修复】旧逻辑(is_chapter_title)整行跳过字符检测，导致"第十九章
        #     吉翏61祁印侕疤⒋寺捌裙"这类标题后嵌广告的行整行漏检。现在正常
        #     跑全部字符检测（strict/symbol/QQ谐音），最后仅把标题本体区间
        #     （"第…章"匹配部分）从删除范围挖掉——既不破坏编号，也能清广告。
        self._last_protected_mask = None
        title_span: Tuple[int, int] | None = None
        # 【v1.58】英文正文句 / 作者感谢读者打赏用户名：不是广告，整行豁免。
        if _looks_like_english_sentence(text):
            return []
        if '感谢' in text and self._THANK_RE.search(text):
            return []
        # 【v1.56】整行拟声词保护：`咻！咻！咻！咻！咻......`
        _cjk_only = ''.join(ch for ch in text if '\u4e00' <= ch <= '\u9fff')
        if 2 <= len(_cjk_only) <= 20 and len(set(_cjk_only)) == 1:
            return []
        if '第' in text:
            _tm = self._TITLE_SPAN_RE.match(text)
            if _tm:
                title_span = (_tm.start(), _tm.end())
        if check_chars and self._chars:
            ranges_strict = self.find_all_ad_ranges(text, ignore_punct=False)
            # 【嵌入广告桥接填充】strict 模式下标点/空格/混淆字符会被当作"墙"，
            # 导致"貳医=〮3午起 （九）陸③倭〉玥〓——衣"这类内嵌标点的广告
            # 只删到中间段（残留 貳医=〮3午起 / 〓——衣 半截）。
            # 此处仅对已确认的 strict 范围做"桥接"扩展：只穿过 标点/空格/混淆字符，
            # 且只有当跨越后能重新连上广告字（信号被恢复）才采纳，
            # 不会跨界吞噬正文（"……冷"里 strict 无信号，不会误扩展）。
            ranges_strict = self._fill_punct_bridges(text, ranges_strict)
            # 【圈号数字触发检测】正文里几乎不会出现 ①⑵③④⑤⑥⑦⑧⑨⑩ 这类
            # 圈号/上标数字，而 QQ 群号谐音广告喜欢把它们当"数字桥"混排。
            # 一旦段落出现 number_symbol，就高度疑似嵌入的 QQ 谐音广告——
            # 即使广告字被打散（如"起n爾III⊙四玖 柒叁⑷"），strict 聚类够不到
            # 5 连信号而漏检。此处用较低阈值（≥3 信号）补抓这一类。
            ranges_strict = self._find_symbol_triggered_ads(text, ranges_strict)
            # 【QQ 群号谐音广告检测】怪异 CJK 兼容符号（々〥〭〲〼 等）正文几乎
            # 不会出现，是 QQ 群号谐音广告的可靠锚点。即使广告谐音字被打散成
            # 非标准字符（如 易七/洱⒐/叁灵思/诌霓），strict 聚类与 number_symbol
            # 检测都够不到，此处用"锚点簇 + 密集度≥3 + 残留清扫"补抓这一大类。
            ranges_strict = self._find_qq_homophone_ads(text, ranges_strict)
            # 【纯谐音密集串检测】无锚点场景：整串都是谐音字（伊起刘疑掺侕貳
            # （九）洱）时旧逻辑漏删——谐音字本身不做锚点，需按"≥5 谐音 +
            # ≥1 罕见字 + 密度≥60%"补抓（防误伤 一二三四五 类正文数字段）。
            ranges_strict = self._find_pure_homophone_ads(text, ranges_strict)
            # 【v1.57】严格聚类/QQ 谐音候选段里的正文拟声/重复/词典词过滤：
            #   · `妻妻妻妻妻妻……子`（口吃重复）被 strict custom 字库删
            #   · `咻咻咻咻咻....崊`（拟声+尾字）被 strict custom 删
            #   · `乒乒乓乓乒乒乓` / `乒乒乒乒乒乒`（db custom 乒/乓）被 strict 删
            confirmed = [r for r in ranges_strict
                         if not self._should_protect_prose_span(text, r[0], r[1])]
        else:
            confirmed = []

        if self._phrases:
            phrase_ranges = self.find_all_phrases_in_text(
                text, max_gap=max_gap, min_phrase_len=min_phrase_len)
            if absorb_adjacent_ad:
                phrase_ranges = self._absorb_adjacent_ad_chars(text, phrase_ranges)
            # 白名单只在"整段命中都是正常词"时才否决短语。
            # 【修复】此前只要范围内出现任一白名单词就丢弃整条，
            # 而"企鹅群""更多小说"这类广告短语本身含常见词（企鹅/更多），
            # 导致整条广告被放过（如"企鹅群：酒玲伞霸龄靶"漏检）。
            phrase_ranges = [r for r in phrase_ranges
                             if not self._is_fully_whitelisted(text, r)]
            confirmed = self._merge_ranges(confirmed + phrase_ranges)

        confirmed = self._expand_ranges_include_spaces(text, confirmed)
        confirmed = [r for r in confirmed
                     if not self._is_time_or_pure_number(text[r[0]:r[1]])
                     # 【纯中文数字段保护 v1.03】删除范围若全部由中文数字
                     # （零一二三四五六七八九十百千万）组成，是正文计数/列表
                     # （"一二三四五"），不是广告——广告串必混入非数字谐音字
                     # （翏/拔/爸/呜…）。在 strict/QQ 检测处一并排除，防误删。
                     and not self._is_pure_cn_number(text[r[0]:r[1]])
                     # 【v1.58】最终统一正文过滤：覆盖 symbol/qq/pure/phrase 所有来源
                     and not self._should_protect_prose_span(text, r[0], r[1])]
        # 【关键】合并后重新挖保护词/标题区间：_merge_ranges(confirmed+phrase_ranges)
        # 会把保护词两侧的相邻范围合并回去（如 (4,8)+(9,22) 中间只隔被保护的"吉"
        # → 合并成 (4,22) 吞掉"吉"）。必须等所有合并完成后再执行挖除，否则保护失效。
        # 【性能优化】仅在存在确认删除范围时才计算正文保护 span（绝大多数行 confirmed 为空）
        if confirmed:
            _body_spans = self._compute_body_protected_spans(text)
            if _body_spans:
                confirmed = self._protect_spans_in_ranges(text, confirmed, _body_spans)
            confirmed = self._protect_words_in_ranges(text, confirmed)
            # 章节标题本体保护：挖掉标题编号区间（"第…章"部分），标题后广告已在上方清理
            if title_span:
                confirmed = self._protect_spans_in_ranges(text, confirmed, [title_span])

        _S = _SENTINEL_STRIP_SET
        clean = []
        for s, e in confirmed:
            ns, ne = s, e
            while ns < ne and text[ns] in _S: ns += 1
            while ne > ns and text[ne-1] in _S: ne -= 1
            if ns < ne:
                clean.append((ns, ne))
        # 【广告填充空格清理】QQ 广告常在注入正文时用半角空格做分隔垫片
        # （如 正文`平 [广告] 静`、`发 [广告] 了好些`）。L2050 的
        # _expand_ranges_include_spaces 会把紧邻范围的空格并入删除，但随后
        # 上方哨兵剥离（空格在 _SENTINEL_STRIP_SET 内）又把首尾空格"剥回"，
        # 导致广告删除后正文残留 `字 字` 空格断层（`面 前`/`发 了`）。
        # 【修复】哨兵剥离完成后，对已确认范围【再吸收一次紧邻半角空格/制表符】，
        # 让广告两侧的垫片空格随广告一并删除。只处理 ASCII 空格，不碰全角 \u3000
        # （段落缩进），也不碰正文英文词间合法空格（非 CJK 上下文不误吸）。
        clean = self._expand_ranges_include_spaces(text, clean)
        # 【孤立括号吸附】广告常用括号/类括号字符（〈〉[]〔〕〘〙〖〗…）包裹或
        # 装饰谐音串。删除范围往往只覆盖括号内侧的广告字，外侧的括号字符变成
        # 孤立残渣（"。〈柳衣吧逝"删后留 〈、"露〉尹琦…出"删后留 〉）。
        # 仅在【紧邻删除范围】且【配对对象被删/全行不存在】时吸附，正文合法
        # 配对括号（如"（这不是一场游戏）"）绝不动。
        clean = self._absorb_orphan_brackets(text, clean)
        # 【孤立半角分号清扫】QQ 广告常以半角 `;` 作字间桥/分隔垫片注入正文，
        # 广告主体删除后，`;` 会残留在两个相邻汉字之间（`掩;饰`→应为`掩饰`、
        # `钻石;星尘`→应为`钻石星尘`）。合法中文正文用全角 `；` 做分句标点，
        # 半角 `;` 直接夹在两个汉字之间（无空格）几乎绝无可能，故可安全删除。
        # 仅处理"汉字;汉字"这种孤立形态，不碰 `;` 后接空格/英文的正常标点用法。
        clean = self._sweep_orphan_semicolon(text, clean)
        # 【v1.12 残留广告清扫】紧邻删除范围的广告残渣（前半被删、后半因 SAFE 字
        # 截断而残留，如 `事扒（四）`/`吧溜`/`就陾Ⅹ`/`衤三事`/`∞`/`∆`）一并吸收。
        # 判据见方法注释（三条全满足，且段内不含词典常用词）。
        clean = self._sweep_residual_ads(text, clean)
        # 【v1.60 / v1.61】two_pass 切口收尾：吸收紧贴删除范围的盗站变体残尾（含 `越已 吆冷`）、
        # 孤立下标 `₈`、孤立符号 `}`/`_`/`,`、单全角空格（夹在两汉字之间）、行首缩进前孤立 `吧`/`是`、
        # 及夹在两汉字与广告间的孤立单数字（`与7[貳氵...]暗梦`），不碰正文标点。
        if clean:
            _expanded = []
            _YUE_L_RE = re.compile(
                r'(?:越漪|悦怡|栎怡|阅漪|玥漪|越\$?已)'
                r'[\s\u3000\-·=:："\']{0,2}[吆冷易]{0,2}$')
            _YUE_R_RE = re.compile(
                r'^[\s\u3000\-·=:："\']{0,2}(?:越漪|悦怡|栎怡|阅漪|玥漪|越\$?已)e?')
            _INVIS_EDGE = frozenset('\u200b\u200c\u200d\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2060\u2061\u2062\u2063\u2064\ufeff')
            _n_txt = len(text)
            for _s, _e in clean:
                while _s > 0 and text[_s - 1] in _INVIS_EDGE:
                    _s -= 1
                while _e < _n_txt and text[_e] in _INVIS_EDGE:
                    _e += 1
                _ml = _YUE_L_RE.search(text[max(0, _s - 8):_s])
                if _ml:
                    _s = max(0, _s - 8) + _ml.start()
                _mr = _YUE_R_RE.match(text[_e:_e + 6])
                if _mr:
                    _e += _mr.end()
                while _e < _n_txt and text[_e] in '₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹':
                    _e += 1
                if (_e < _n_txt and text[_e] in '}_,'
                        and _s > 0 and '\u4e00' <= text[_s - 1] <= '\u9fff'
                        and _e + 1 < _n_txt
                        and ('\u4e00' <= text[_e + 1] <= '\u9fff' or text[_e + 1] in '。”？！」')):
                    _e += 1
                if (_s > 0 and text[_s - 1] in '}_,'
                        and _s >= 2 and '\u4e00' <= text[_s - 2] <= '\u9fff'
                        and _e < _n_txt and '\u4e00' <= text[_e] <= '\u9fff'):
                    _s -= 1
                # 夹在两汉字间的单全角空格（`吃[ad]　是` / `明　[ad]星`），不碰双全角缩进
                if (_e < _n_txt and text[_e] == '\u3000'
                        and _s > 0 and '\u4e00' <= text[_s - 1] <= '\u9fff'
                        and _e + 1 < _n_txt and '\u4e00' <= text[_e + 1] <= '\u9fff'):
                    _e += 1
                if (_s > 0 and text[_s - 1] == '\u3000'
                        and _s >= 2 and '\u4e00' <= text[_s - 2] <= '\u9fff'
                        and _e < _n_txt and '\u4e00' <= text[_e] <= '\u9fff'):
                    _s -= 1
                # 行首广告删后紧接双全角缩进前留孤立 `吧`/`是`/`把`（`[翼⊙...jiu]吧　　“大家`）
                if (_s == 0 and _e + 3 <= _n_txt and text[_e] in '吧是把'
                        and text[_e + 1:_e + 3] == '\u3000\u3000'):
                    _e += 1
                # 夹在汉字与已删广告间的单数字（`与7[貳氵另...]暗梦` → `与暗梦`）
                if (_s >= 2 and text[_s - 1].isascii() and text[_s - 1].isdigit()
                        and '\u4e00' <= text[_s - 2] <= '\u9fff'
                        and text[_s - 2] not in '第共约近逾满总超有剩达为成到在至'
                        and _e < _n_txt and '\u4e00' <= text[_e] <= '\u9fff'
                        and text[_e] not in '个只位名人家天岁次层等级章回节米斤元块万倍秒分时点号楼页项件套条张本'):
                    _s -= 1
                _expanded.append((_s, _e))
            clean = self._merge_ranges(_expanded)
        # 【v1.59】跨缝成词边字保护（在孤立括号吸收之后执行，确保 `附（六）...身` 的
        # `（` 已并入删除段，`text[_s-1]` 准确指向 `附` → 识别 `附身` 并保留 `身`）。
        if clean:
            _DICT_SEAM = self._get_jieba_dict()
            if _DICT_SEAM:
                _trimmed_seam = []
                for _s, _e in clean:
                    while (_e - _s >= 4 and _s > 0
                           and '\u4e00' <= text[_e - 1] <= '\u9fff'
                           and text[_e - 1] not in QQ_HOMOPHONE_RARE
                           and '\u4e00' <= text[_s - 1] <= '\u9fff'
                           and _DICT_SEAM.get(text[_s - 1] + text[_e - 1], 0) >= 50):
                        _e -= 1
                    while (_e - _s >= 4 and _e < len(text)
                           and '\u4e00' <= text[_s] <= '\u9fff'
                           and text[_s] not in QQ_HOMOPHONE_RARE
                           and '\u4e00' <= text[_e] <= '\u9fff'
                           and _DICT_SEAM.get(text[_s] + text[_e], 0) >= 50):
                        _s += 1
                    if _e > _s:
                        _trimmed_seam.append((_s, _e))
                clean = _trimmed_seam
        return clean

    # 括号/类括号配对表（吸附孤立括号用）
    _BRACKET_PAIRS = [
        ('(', ')'), ('（', '）'), ('[', ']'), ('【', '】'),
        ('〔', '〕'), ('〈', '〉'), ('《', '》'), ('「', '」'),
        ('『', '』'), ('〖', '〗'), ('〘', '〙'), ('〚', '〛'),
    ]
    _BRACKET_OPEN2CLOSE = dict(_BRACKET_PAIRS)
    _BRACKET_CLOSE2OPEN = {cl: op for op, cl in _BRACKET_PAIRS}
    _BRACKET_ALL_CHARS = frozenset(_BRACKET_OPEN2CLOSE) | frozenset(_BRACKET_CLOSE2OPEN)

    def _sweep_residual_ads(self, text: str,
                            ranges: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
        """【v1.12】清扫紧邻删除范围的"广告残渣"（无需锚点的尾巴）。

        现象（人在美漫实测 30 处）：广告串的后半段以 SAFE 字（事/吧/就/是）或
        桥符号开头时，簇扩展在那里被截断，前半被删、后半残留：
            手[删丝磷起陾еɾ]事扒（四）机响了起来   → 残留 `事扒（四）`
            矢[児咎弃ӏιụ疚一叄]吧溜志田信玄吼道    → 残留 `吧溜`
            还有 `就陾Ⅹ` `衤三事` `爾就` `捂鹨ↀ` `Ꮿ` `∆` `∞` …

        判据（三条全满足才吸收，宁残留勿误删正文）：
          1. 紧邻删除范围（左/右），允许中间夹空白；
          2. 段内每个字符都是"广告成分"：广告字表/QQ 谐音/怪异锚点/桥符号/
             圈号数字/SAFE 高频字（SAFE 字只在"两侧都是广告成分"时才算，防吞正文）；
          3. 段长 ≤ 8 且**不含词典正文词**（2~3 字 CJK 子串若为频次≥300 的
             常用词 → 判为正文，放弃本次吸收）。
        本方法只做"残留收尾"，不产生新的删除起点（必须有已确认范围才工作）。
        """
        if not ranges:
            return ranges
        if not self._ENABLE_RESIDUAL_SWEEP:
            return ranges          # v1.12 实验性增强，默认关闭（见类常量注释）
        n = len(text)
        chars = self._chars
        active = self._ad_active_chars
        DICT = self._get_jieba_dict()
        # 上次 `_protect_words_in_ranges` 的保护掩码（同长度才可用）
        pmask = getattr(self, '_last_protected_mask', None)
        if pmask is None or len(pmask) != n:
            pmask = None

        def _is_ad_component(ch: str, prev_ch: str = '', next_ch: str = '') -> bool:
            # 【v1.12 关键】换行符必须立即停止——`'\r\n'.isascii()` 为 True，
            # 若当成"广告混淆 ASCII"，清扫会跨行吸收 → 吞掉换行 → 行合并 →
            # 全篇行号错位（实测第一本 78507 行差异的根因）。
            if ch in ('\n', '\r'):
                return False
            if ch in (' ', '\t'):
                return True
            if ch in QQ_HOMOPHONE:
                return True
            if ch in chars or ch in active:
                return True
            if ch in _AD_BRIDGE_SYMBOLS:
                return True
            if self._is_qq_anchor(ch):
                return True
            if ch.isascii():
                return True
            if ch in _SAFE_COMMON_CHARS:
                # SAFE 字（事/就/是/吧…）仅当它夹在两个广告成分之间才算广告，
                # 避免把正文里正常的 SAFE 字吞掉。
                return (_is_ad_component(prev_ch) if prev_ch else False) or \
                       (_is_ad_component(next_ch) if next_ch else False)
            return False

        def _segment_is_residual(seg: str) -> bool:
            """段是否为可信的"广告残渣"。

            三条硬约束（缺一不可）—— 实测教训：只按"不含词典词"放行会把
            正文边缘字吞掉（横扫千[军]的 扫千、故[意]的 意、大[陆酒] 的 陆酒、
            伊[万] 的 伊万 都是纯 CJK，词典里查不到对应词）：
              1. 段内**至少 1 个非 CJK 字符**（符号/ASCII/圈号/拉丁扩展）——
                 纯 CJK 段一律不吸收（正文风险远超残留收益）；
              2. 段内所有 CJK 字都属"广告可见字集合"（广告字表/QQ 谐音/SAFE 高频字）
                 —— 出现任何"干净正文汉字"即放弃（如 `就司九（八）∆腾` 的 腾）；
              3. 不含词典常用词（频次 ≥300）。
            """
            has_non_cjk = False
            for ch in seg:
                if ch in ('\n', '\r', '\u3000'):
                    # 换行/全角空格（段落缩进）是正文结构，一律不可吸收
                    # （实测缩进被当残渣吸收 → 大量行首 `　　` 丢失）。
                    return False
                if '\u4e00' <= ch <= '\u9fff':
                    if not (ch in QQ_HOMOPHONE or ch in chars
                            or ch in active or ch in _SAFE_COMMON_CHARS
                            or self._is_qq_anchor(ch)):
                        return False
                else:
                    # 句读标点（，。！？；：、…—～）是正文标志：一段里出现它们
                    # 说明这是正文而非广告残渣（实测 `祥子迟到没来[，]经理…`
                    # 的逗号曾被当残渣吸收，把正文断句删掉）。
                    if ch in _BODY_PUNCT:
                        return False
                    has_non_cjk = True
            if not has_non_cjk:
                return False
            if DICT:
                L = len(seg)
                for i in range(L):
                    for ln in (2, 3):
                        if i + ln > L:
                            continue
                        w = seg[i:i + ln]
                        if all('\u4e00' <= c <= '\u9fff' for c in w) \
                                and DICT.get(w, 0) >= 300:
                            return False
            return True

        out = []
        for s, e in ranges:
            ns, ne = s, e
            # 向左吸收（遇保护位即停）
            j = ns - 1
            while j >= 0 and ns - j <= 8:
                if pmask is not None and pmask[j]:
                    break
                ch = text[j]
                if not _is_ad_component(ch, text[j - 1] if j > 0 else '',
                                        text[j + 1] if j + 1 < n else ''):
                    break
                j -= 1
            if j + 1 < ns and _segment_is_residual(text[j + 1:ns]):
                ns = j + 1
            # 向右吸收（遇保护位即停）
            k = ne
            while k < n and k - ne <= 8:
                if pmask is not None and pmask[k]:
                    break
                ch = text[k]
                if not _is_ad_component(ch, text[k - 1] if k > 0 else '',
                                        text[k + 1] if k + 1 < n else ''):
                    break
                k += 1
            if k > ne and _segment_is_residual(text[ne:k]):
                ne = k
            out.append((ns, ne))
        return self._merge_ranges(out)

    def _absorb_orphan_brackets(self, text: str,
                                ranges: List[Tuple[int, int]]
                                ) -> List[Tuple[int, int]]:
        """把紧邻删除范围的【孤立括号】吸附进删除范围。

        孤立判据（满足其一即吸附）：
          1. 配对对象全行不存在（"〈柳衣吧逝"的 〈 无 〉 配对）；
          2. 配对对象在删除范围**内部**（被广告一起删除的配对）；
          3. 紧邻左侧/右侧是配对对象（空括号对 [] / （）…整体吸附）。

        正文合法括号（配对完整且不在删除范围内）不受影响。
        """
        if not ranges:
            return ranges
        _bracket_chars = self._BRACKET_ALL_CHARS
        _open2close = self._BRACKET_OPEN2CLOSE
        _close2open = self._BRACKET_CLOSE2OPEN
        n = len(text)
        out = []
        for s, e in ranges:
            ns, ne = s, e
            # 向左吸附（可跳过紧邻空白：广告常写作"（ 六 ）"括号与字间夹空格）
            while ns > 0:
                j = ns - 1
                while j >= 0 and text[j] in (' ', '\t', '\u3000'):
                    j -= 1
                if j < 0:
                    break
                c = text[j]
                partner = _close2open.get(c) or _open2close.get(c)
                if c not in _bracket_chars or partner is None:
                    break
                # 空括号对：仅当 c 是右括号且紧邻左侧是对应左括号时整体吸附（防误吸 `)(`）
                if c in _close2open and j >= 1 and text[j - 1] == _close2open[c]:
                    ns = j - 1
                    continue
                in_del = (partner in text[ns:ne]) if ne > ns else False
                if in_del or (partner not in text):
                    ns = j
                    continue
                break  # 配对存在且未被删 → 正文合法括号 → 停
            # 向右吸附（对称）
            while ne < n:
                j = ne
                while j < n and text[j] in (' ', '\t', '\u3000'):
                    j += 1
                if j >= n:
                    break
                c = text[j]
                partner = _close2open.get(c) or _open2close.get(c)
                if c not in _bracket_chars or partner is None:
                    break
                # 空括号对：仅当 c 是左括号且紧邻右侧是对应右括号时整体吸附（防误吸 `)(`）
                if c in _open2close and j + 1 < n and text[j + 1] == _open2close[c]:
                    ne = j + 2
                    continue
                in_del = (partner in text[ns:ne]) if ne > ns else False
                if in_del or (partner not in text):
                    ne = j + 1
                    continue
                break
            out.append((ns, ne))
        return self._merge_ranges(out)

    def _is_fully_whitelisted(self, text: str, rng: Tuple[int, int]) -> bool:
        """
        判断 [start, end) 是否**整段**都由白名单词组覆盖。

        只有整段都是正常词才判定为误报并否决；
        局部出现常见词（"企鹅群"里的"企鹅"）不应放过整条广告。
        """
        s, e = rng
        if e <= s:
            return True
        self._ensure_cache()
        if self._wl_regex_cache is None:
            return False
        pos = s
        for m in self._wl_regex_cache.finditer(text, s, e):
            if m.start() > pos:
                return False      # 有未被白名单覆盖的片段
            pos = m.end()
        return pos >= e

    @staticmethod
    def _sweep_orphan_semicolon(text: str, ranges: List[Tuple[int, int]]
                                 ) -> List[Tuple[int, int]]:
        """清扫 QQ 广告残留的孤立半角分号 `;`。

        QQ 广告常以半角 `;` 做"字间桥"把谐音串注入正文，形态为
        `正文汉字;广告字串`（如 `掩; 医祁@流尹…`、`钻石;韭?龄⑹…星尘`）或
        `正文汉字;广告` 删除后残留 `汉字;汉字`（`掩;饰`/`钻石;星尘`）。
        广告主体删除后，开头的 `;` 会残留在两个相邻汉字之间。
        合法中文正文用全角 `；` 分句，半角 `;` 直接无空格地夹在两个汉字中间
        几乎绝无可能，故这种 `;` 一定是 QQ 广告残留。
        两种形态都处理：
          1) `;` 紧邻在某删除范围【左侧】（且其左邻是 CJK 汉字）→ 并入该范围；
          2) 无广告范围的孤立 `汉字;汉字` → 单独删除该 `;`。
        """
        if ';' not in text or not ranges:
            return ranges
        def _cjk(ch: str) -> bool:
            return '\u4e00' <= ch <= '\u9fff'
        out: List[Tuple[int, int]] = []
        covered = set()
        # 先并入紧邻删除范围左侧的 `;`
        for s, e in ranges:
            ns = s
            if s > 0 and text[s - 1] == ';' and s - 2 >= 0 and _cjk(text[s - 2]):
                ns = s - 1           # 吸收 `汉字;` 的开头分号
            if s > 0 and text[s - 1] == ' ' and s - 2 >= 0 \
                    and text[s - 2] == ';' and s - 3 >= 0 and _cjk(text[s - 3]):
                ns = s - 2           # 吸收 `汉字; ` 的分号（空格随后一并删除）
            for i in range(ns, e):
                covered.add(i)
            out.append((ns, e))
        # 处理孤立 `汉字;汉字`（无广告范围覆盖）
        for m in re.finditer('[\u4e00-\u9fff];[\u4e00-\u9fff]', text):
            p = m.start() + 1
            if p in covered:
                continue
            if not any(s <= p < e for s, e in out):
                out.append((p, p + 1))
        # 排序去重叠
        out.sort()
        merged: List[Tuple[int, int]] = []
        for s, e in out:
            if merged and s <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e))
            else:
                merged.append((s, e))
        return merged

    def _absorb_adjacent_ad_chars(self, text: str, ranges: List[Tuple[int, int]]
                                  ) -> List[Tuple[int, int]]:
        """
        把紧邻短语范围的广告字串吸收进删除范围，避免"半截清理"。

        典型场景：稀疏段落"欢迎加入中转群壹贰叁"里，短语库只认识"中转群"，
        删除后残留"壹贰叁"。此时把紧随其后的广告字串一并纳入。
        允许穿过少量标点/空白，但两端必须是真正的广告字才吸收。
        """
        if not ranges or not self._chars:
            return ranges
        chars = self._chars
        n = len(text)
        bridge = PUNCT_SET | {' ', '\u3000', '\t'}
        out = []
        for s, e in ranges:
            # 向左吸收
            i = s - 1
            while i >= 0 and (text[i] in chars or text[i] in bridge):
                i -= 1
            ns = i + 1
            while ns < s and text[ns] not in chars:
                ns += 1          # 去掉左侧多余的桥接标点
            if ns >= s:
                ns = s           # 紧邻处无广告字，保持原边界
            # 向右吸收
            k = e
            while k < n and (text[k] in chars or text[k] in bridge):
                k += 1
            ne = k
            while ne > e and text[ne - 1] not in chars:
                ne -= 1          # 去掉右侧多余的桥接标点
            if ne <= e:
                ne = e
            out.append((ns, ne))
        return self._merge_ranges(out)

    def _expand_ranges_include_spaces(self, text, ranges):
        SPACE_SET = {' ', '\t'}
        expanded = []
        for start, end in ranges:
            while start > 0 and text[start - 1] in SPACE_SET:
                start -= 1
            while end < len(text) and text[end] in SPACE_SET:
                end += 1
            if end > start:
                expanded.append((start, end))
        return self._merge_ranges(expanded)

    def _merge_ranges(self, ranges):
        if not ranges:
            return []
        sorted_ranges = sorted(ranges, key=lambda x: x[0])
        merged = [sorted_ranges[0]]
        for curr_start, curr_end in sorted_ranges[1:]:
            prev_start, prev_end = merged[-1]
            if curr_start <= prev_end + 1:
                merged[-1] = (prev_start, max(prev_end, curr_end))
            else:
                merged.append((curr_start, curr_end))
        return merged

    _TIME_RE = re.compile(r'^[0-9]{1,2}:[0-9]{2}$')
    _NOT_AD_PATTERN = re.compile(
        r'^[0-9]+$'
        r'|^[a-zA-Z]+$'
        r'|^[a-zA-Z]+[一-鿿]?[a-zA-Z]*$'
        r'|^[0-9]+[+\-*/=><][0-9]+$'
        r'|^[0-9]+\.[0-9]+$'
        r'|^[0-9]+\.$'
        r'|^[a-zA-Z0-9]+$'
        r'|^[a-zA-Z]+[0-9]+[a-zA-Z]*$'
        r'|^[0-9]+[^' + chr(0x4E00) + '-' + chr(0x9FFF) + r'0-9]?[0-9]*$'
        r'|^[0-9]+([\-/])[0-9]+(\1[0-9]+)*$'
        r'|^[0-9]+[：:][0-9]+[～\~\-][0-9]+[：:][0-9]+$'
        r'|^[0-9]+[：:][0-9]+[～\~\-][0-9]+' + chr(0x70B9) + r'$'
        r'|几点几分'
        r'|几点$'
        r'|^[0-9]+[点:：][0-9]+分?$'
        r'|^[0-9]+[点:：]半$'
        r'|^[0-9]+时[0-9]+分?$'
        r'|^[0-9]+点$'
        r'|^[0-9]+分$'
        r'|^第.+'
        r'|^[0-9]+[卷章节回]'
        r'|^.卷'
        r'|^[^一-鿿0-9]+$'
    )

    def _is_time_or_pure_number(self, text):
        if not text:
            return False
        stripped = text.strip()
        if not stripped:
            return False
        # 【v1.12 修复】含广告锚点符号的段不是"纯符号正文"。
        # `_NOT_AD_PATTERN` 的 `^[^一-鿿0-9]+$`（整段非 CJK 非 ASCII 数字）
        # 会把圈号/全角数字段（`⑶６`/`⑧Ⅹ`/`Ⅹ`）判为正文而过滤掉 → 漏删
        # （长篇样本A `巨⑶６师大的不确定性`、`架构思⑧Ⅹ下`）。
        # 这些符号在正文出现 0 次（三本 21 万行实测），必属广告。
        for c in stripped:
            # 注意排除 々/〆：日文叠字/记号在正文歌词里合法（`粉々`），
            # 不能因为它们在锚点集合里就把 `々になる` 判为广告（实测回归）。
            if self._chars.get(c) == 'number_symbol':
                return False
            if c in QQ_WEIRD_ANCHORS and c not in ('々', '〆'):
                return False
        # 【v1.12】短语库条目不过滤：用户/维护者显式入库的串（如纯 ASCII 的 `er`
        # ——"夹在汉字之间的拼音数字词"）必须能命中，否则短语规则形同虚设。
        if stripped in self._phrases:
            return False
        if self._TIME_RE.match(stripped):
            return True
        # 【v1.43】含拼音数字词（liu/san/si…）的段不是"纯非 CJK 正文"——
        # 那是 QQ 广告锚点（`。"liu`/`si"` 曾被 _NOT_AD_PATTERN 整段放行）
        if _qq_pinyin_digit_re().search(stripped):
            return False
        if self._NOT_AD_PATTERN.match(stripped):
            return True
        return False

    def _is_pure_cn_number(self, text: str) -> bool:
        """是否纯中文数字段（零一二三四五六七八九十百千万两）——正文计数/列表，
        非广告。广告串必混入非数字谐音字（翏/拔/爸/呜/漪…），不受此保护。

        【v1.12 修复】改用 PRESET_CN_DIGITS_FULL（含"亿/拾/佰/仟"），
        与 _find_pure_homophone_ads 的口径一致。此前用 QQ_HOMOPHONE_NUM
        （不含"亿"），导致金额段"四百八十亿"不被识别为正文数字段而被误删
        （人在美漫 `“理想状态下，四百八十亿。”安迪想了想` → 金额被吞）。
        """
        if not text:
            return False
        stripped = text.strip()
        if not stripped:
            return False
        # 允许穿插桥字符（空白/标点），但主体必须是中文数字
        core = [c for c in stripped
                if c not in _AD_BRIDGE_SYMBOLS and c not in PUNCT_SET
                and not c.isascii()]
        if not core:
            return False
        # 【v1.12】要求 ≥4 字：正文计数/金额（一二三四五 / 四百八十亿 / 一百六十八亿）
        # 都有 4 字以上；而 3 字以内纯数字段在广告上下文里更可能是群号片段
        # （长篇样本A `大陆酒“七七零”店` 的 “七七零” 是广告，误判为正文会漏删）。
        if len(core) < 4:
            return False
        # 【v1.53】与 _find_pure_homophone_ads 同口径：数字串 + 至多一个首/尾
        # 谐音修饰字（`师一五一十` / `师一百零六`）也算正文数字表达。
        return _is_cn_number_phrase(core)

    def to_dict(self):
        cats = {}
        for ch, cat in self._chars.items():
            if cat not in cats:
                cats[cat] = []
            cats[cat].append(ch)
        if self._phrases:
            normal = []
            custom_p = []
            for phrase, cat in self._phrases.items():
                if cat == 'custom_phrase':
                    custom_p.append({'text': phrase, 'category': cat})
                else:
                    normal.append({'text': phrase, 'category': cat})
            if normal:
                cats['_phrases'] = normal
            if custom_p:
                cats['custom_phrases'] = custom_p
        if self._whitelist:
            cats['_whitelist'] = list(self._whitelist)
        if self._user_phrase_whitelist:
            cats['_user_phrase_whitelist'] = list(self._user_phrase_whitelist)
        if self._high_freq_custom_chars:
            cats['high_freq_custom'] = list(self._high_freq_custom_chars)
        # 用户扫描/手动维护的正文中文保护词（不含预置种子，种子在代码里无需持久化）
        user_zh = self._body_zh_words - _PRESET_BODY_ZH_WORDS
        if user_zh:
            cats['_body_zh_words'] = sorted(user_zh)
        return cats

    def save_to_file(self, path):
        if getattr(self, '_disable_disk_save', False):
            return
        parent = os.path.dirname(os.path.abspath(path)) or '.'
        os.makedirs(parent, exist_ok=True)
        payload = json.dumps(self.to_dict(), ensure_ascii=False, indent=2)
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                'w', encoding='utf-8', dir=parent,
                prefix='.ad_word_db_', suffix='.tmp', delete=False,
            ) as f:
                tmp_path = f.name
                f.write(payload)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, path)
            tmp_path = None
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    def load_from_file(self, path):
        if not os.path.exists(path):
            return
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        for cat, items in data.items():
            if cat == '_phrases':
                for entry in items:
                    if isinstance(entry, dict):
                        phrase = entry.get('text', '')
                        ph_cat = entry.get('category', 'group_name')
                        # 【v1.58】普通高频词不当作站广告短语（曾误删作者话/免责声明）
                        if phrase in ('每日更新', '请在下载'):
                            self._preset_phrase_whitelist.add(phrase)
                            continue
                        if phrase and phrase not in self._phrases:
                            self._phrases[phrase] = ph_cat
            elif cat == '_whitelist':
                for ch in items:
                    # 历史数据把白名单词也塞进了这里；先原样收下，加载末尾统一迁移
                    if isinstance(ch, str) and ch.strip():
                        self._whitelist.add(ch.strip())
            elif cat == '_phrase_whitelist':
                for phrase in items:
                    if isinstance(phrase, str) and len(phrase.strip()) >= 2:
                        self._user_phrase_whitelist.add(phrase.strip())
            elif cat == '_user_phrase_whitelist':
                for phrase in items:
                    if isinstance(phrase, str) and len(phrase.strip()) >= 2:
                        self._user_phrase_whitelist.add(phrase.strip())
            elif cat == 'custom_phrases':
                # 【v1.11 修复】此前此处为 pass——用户自定义短语（cat='custom_phrase'）
                # 保存后在重新加载时被静默丢弃，重启软件即丢失全部自定义短语。
                for entry in items:
                    if isinstance(entry, dict):
                        phrase = entry.get('text', '')
                        ph_cat = entry.get('category', 'group_name')
                        if phrase and phrase not in self._phrases:
                            self._phrases[phrase] = ph_cat
            elif cat == 'high_freq_custom':
                for ch in items:
                    if isinstance(ch, str) and ch.strip():
                        self._high_freq_custom_chars.append(ch)
            elif cat == '_body_zh_words':
                # 用户维护的正文中文保护词
                for w in items:
                    if isinstance(w, str) and w.strip():
                        self._body_zh_words.add(w.strip())
            elif cat == 'group_name':
                pass
            else:
                for ch in items:
                    if ch and ch not in self._chars:
                        self._chars[ch] = cat
        # 【词库迁移】兼容历史数据：`_whitelist` 中混入的白名单词归位到
        # `_user_phrase_whitelist`。幂等，新数据文件无影响。
        self.migrate_legacy_whitelist()
        self._touch()

    def clear_custom(self):
        custom_chars = [ch for ch, cat in self._chars.items() if cat == 'custom']
        for ch in custom_chars:
            del self._chars[ch]
        custom_phrases = [ph for ph, cat in self._phrases.items() if cat == 'custom']
        for ph in custom_phrases:
            del self._phrases[ph]
        if custom_chars or custom_phrases:
            self._touch()

    def enable_high_freq(self):
        count = 0
        self._high_freq_added = set()
        for ch in HIGH_FREQ_NUMBER:
            if ch not in self._chars:
                self._chars[ch] = 'number_homophone'
                self._high_freq_added.add(ch)
                count += 1
        for phrase in HIGH_FREQ_PHRASES:
            if phrase not in self._phrases:
                self._phrases[phrase] = 'high_freq'
        self._touch()
        return count

    def disable_high_freq(self):
        for ch in getattr(self, '_high_freq_added', set()):
            self._chars.pop(ch, None)
        self._high_freq_added = set()
        for phrase in HIGH_FREQ_PHRASES:
            self._phrases.pop(phrase, None)
        self._touch()

    def is_high_freq_enabled(self):
        return any(ch in self._chars for ch in HIGH_FREQ_NUMBER)

    def enable_high_freq_custom(self):
        count = 0
        self._high_freq_custom_added = set()
        for ch in self._high_freq_custom_chars:
            if ch not in self._chars:
                self._chars[ch] = 'high_freq_custom'
                self._high_freq_custom_added.add(ch)
                count += 1
        self._touch()
        return count

    def disable_high_freq_custom(self):
        for ch in getattr(self, '_high_freq_custom_added', set()):
            self._chars.pop(ch, None)
        self._high_freq_custom_added = set()
        self._touch()

    def is_high_freq_custom_enabled(self):
        return any(ch in self._chars for ch in self._high_freq_custom_chars)
