"""
章节解析器 - 从小说文本中识别和提取章节
Chapter Parser - Identify and extract chapters from novel text
"""

import re
from dataclasses import dataclass, field
from typing import List, Optional, Tuple


@dataclass
class Chapter:
    """章节数据结构"""
    title: str           # 章节标题（如 "第一卷：081：xxx"）
    number: int          # 章节序号
    start_line: int      # 起始行号（0-based）
    end_line: int        # 结束行号（不包含）
    content_lines: List[str] = field(default_factory=list)


# ============================================================
# 章节识别器
# ============================================================

class ChapterParser:
    """从小说文本中解析章节"""

    # 优先格式：第一卷：081：标题（冒号分隔的三段式，最可靠；兼容 1-4 位章节号）
    VOLUME_CHAPTER_PATTERN = re.compile(
        r'^[\s　]{0,5}第\s*[零一二两三四五六七八九十百千万\d]+\s*卷\s*[：:]\s*(\d{1,4})\s*[：:]'
    )

    # 备选：第X章 标题（兼容独立“第一章”无副标题行）
    SIMPLE_CHAPTER_PATTERN = re.compile(
        r'^[\s　]{0,5}第\s*[零一二两三四五六七八九十百千万\d]+\s*章(?:[：:\s]|$)'
    )

    # 第X节（但要排除"第X节课"之类的词）
    SECTION_PATTERN = re.compile(
        r'^[\s　]{0,5}第\s*[零一二两三四五六七八九十百千万\d]+\s*节(?!课)'
    )

    # Chapter X
    ENG_CHAPTER_PATTERN = re.compile(
        r'^[\s　]{0,5}[Cc]hapter\s*\d+'
    )

    # 中文数字映射
    CN_NUM_MAP = {
        '零': 0, '〇': 0, '一': 1, '二': 2, '两': 2, '三': 3, '四': 4,
        '五': 5, '六': 6, '七': 7, '八': 8, '九': 9,
        '十': 10, '百': 100, '千': 1000, '万': 10000,
    }

    def __init__(self, lines: List[str]):
        self.lines = lines
        self.chapters: List[Chapter] = []

    @classmethod
    def from_file(cls, filepath: str, encoding: str = 'utf-8') -> 'ChapterParser':
        """从文件加载"""
        with open(filepath, 'r', encoding=encoding, errors='replace') as f:
            lines = f.readlines()
        return cls(lines)

    @classmethod
    def from_text(cls, text: str) -> 'ChapterParser':
        """从文本字符串加载"""
        lines = text.splitlines(keepends=True)
        return cls(lines)

    @staticmethod
    def _clean_title(title: str) -> str:
        """
        清理章节标题中的广告尾字符
        如 "第一卷：082：初遇星辰守卫者六" -> "第一卷：082：初遇星辰守卫者"
        部分书源标题末尾会被注入单个竖排广告字符
        """
        title = title.strip()
        # 去除BOM
        title = title.lstrip('﻿')

        # 检测并移除标题末尾的竖排广告注入
        # 模式：标题末尾有看起来像广告插入的单字符
        # 常见广告字符：数字、拼成群号的字符
        ad_tail_chars = set('六小0转苍群8灵7二2五3一48转49三52680灵')
        ad_tail_chars.update('就酒玖九零另令玲伞散把巴霸')

        # 移除标题末尾的换行类字符标记
        title = re.sub(r'[\r\n]+$', '', title)

        # 尝试识别并剥离末尾的广告字符
        # 通常广告字符在标题末尾以一个空格或直接粘在标题末尾
        # 检查最后一个字符（非中文标点结尾的话，可能是广告字符）
        if title and len(title) > 15:
            last_char = title[-1]
            # 如果是单数字或单汉字，且标题以常见中文标点结尾才移除
            # 更保守的做法：检查是否有 "）数字" 或 "}数字" 这样的模式
            match = re.search(r'[）\)】\]\}」』]\s*([一-鿿\d])\s*$', title)
            if match and match.group(1) in ad_tail_chars:
                title = title[:match.start() + 1]
            # 也处理 "W数字" "K数字" 模式（即字数标记后的广告字符，只剥末尾单字，不删原数字）
            match = re.search(r'[WwKk］】][）\)]?\s*([一-鿿\d])\s*$', title)
            if match and match.group(1) in ad_tail_chars:
                title = title[:match.start(1)].rstrip()

        return title

    def _extract_number(self, title: str) -> Optional[int]:
        """从章节标题中提取章节序号（从清理后的标题提取）"""
        # 优先：冒号包裹的3-4位数字，如 :001: :081:（最可靠）
        match = re.search(r'[：:]\s*(\d{3,4})\s*[：:]', title)
        if match:
            return int(match.group(1))

        # 其次：第XX章格式
        match = re.search(r'第\s*([零〇一二两三四五六七八九十百千万\d]+)\s*章', title)
        if match:
            return self._parse_number_str(match.group(1))

        # 再次：第XX节格式
        match = re.search(r'第\s*([零〇一二两三四五六七八九十百千万\d]+)\s*节(?!课)', title)
        if match:
            return self._parse_number_str(match.group(1))

        # Chapter X
        match = re.search(r'[Cc]hapter\s*(\d+)', title)
        if match:
            return int(match.group(1))

        # 纯数字章节标题：如行首 "001：标题" 或 "081：标题"
        match = re.search(r'^[\s　]*(\d{3,4})\s*[：:：]', title)
        if match:
            return int(match.group(1))

        return None

    def _parse_number_str(self, num_str: str) -> Optional[int]:
        """解析混合数字字符串（阿拉伯数字+中文数字）"""
        # 先尝试纯阿拉伯数字
        try:
            return int(num_str)
        except ValueError:
            pass
        # 尝试中文数字
        return self._parse_cn_number(num_str)

    def _parse_cn_number(self, cn_str: str) -> Optional[int]:
        """解析中文数字（正确处理 十万/二十万/两百 等大数段）"""
        if not cn_str:
            return None
        total = 0
        section = 0
        current = 0
        has_digit = False

        for char in cn_str:
            if char in self.CN_NUM_MAP:
                val = self.CN_NUM_MAP[char]
                has_digit = True
                if val == 10000:
                    section += current
                    if section == 0:
                        section = 1
                    total += section * val
                    section = 0
                    current = 0
                elif val >= 10:
                    if current == 0:
                        current = 1
                    section += current * val
                    current = 0
                else:
                    current = val
            elif char.isdigit():
                has_digit = True
                current = current * 10 + int(char) if current else int(char)
            else:
                return None

        result = total + section + current
        return result if has_digit and result > 0 else None

    def _match_chapter_title(self, line: str) -> Tuple[bool, str]:
        """
        判断一行是否为章节标题，返回 (是否匹配, 清理后的标题)
        使用严格的匹配规则避免假阳性
        """
        stripped = line.strip()
        if not stripped:
            return False, stripped

        # 去除BOM
        stripped = stripped.lstrip('﻿')

        # 1. 优先匹配 "第X卷：DDD：" 格式（最可靠）
        match = self.VOLUME_CHAPTER_PATTERN.match(stripped)
        if match:
            # 要求章节号在合理范围内
            ch_num = int(match.group(1))
            if 1 <= ch_num <= 9999:
                cleaned = self._clean_title(stripped)
                return True, cleaned

        # 2. 匹配 "第X章 "
        match = self.SIMPLE_CHAPTER_PATTERN.match(stripped)
        if match:
            cleaned = self._clean_title(stripped)
            return True, cleaned

        # 3. 匹配 "第X节"（排除"第X节课"）
        match = self.SECTION_PATTERN.match(stripped)
        if match:
            cleaned = self._clean_title(stripped)
            return True, cleaned

        # 4. 匹配 "Chapter X"
        match = self.ENG_CHAPTER_PATTERN.match(stripped)
        if match:
            return True, stripped

        return False, stripped

    def parse(self) -> List[Chapter]:
        """解析所有章节（改进版，过滤假章节）"""
        # 收集候选章节起始行
        candidates = []  # [(line_index, cleaned_title)]

        for i, line in enumerate(self.lines):
            is_ch, cleaned_title = self._match_chapter_title(line)
            if is_ch:
                candidates.append((i, cleaned_title))

        if not candidates:
            ch = Chapter(
                title="全文", number=0,
                start_line=0, end_line=len(self.lines),
                content_lines=self.lines[:]
            )
            self.chapters = [ch]
            return self.chapters

        # 提取章节序号
        numbered = []
        for line_idx, title in candidates:
            num = self._extract_number(title)
            numbered.append((line_idx, title, num))

        # ===== 过滤假章节 =====
        # 策略：如果一个章节同时满足以下条件，标记为可疑：
        # 1. 序号与前后章节断档（如前后是81-82，中间冒出一个1）
        # 2. 内容太少（如只有几行）
        filtered = []
        for i, (line_idx, title, num) in enumerate(numbered):
            if num is None:
                continue

            # 计算内容行数（到下一章或文件末尾）
            if i + 1 < len(numbered):
                content_len = numbered[i + 1][0] - line_idx
            else:
                content_len = len(self.lines) - line_idx

            # 跳过太短的"章节"（可能是误判，如请假条、作者吐槽等）
            if content_len <= 3:
                continue

            filtered.append((line_idx, title, num, content_len))

        # 进一步过滤：如果某章节序号跳变异常（如从82突然跳到1），标记为可疑
        if len(filtered) >= 3:
            clean_list = []
            for i, (line_idx, title, num, content_len) in enumerate(filtered):
                # 计算预期的下一个序号
                if i > 0 and i < len(filtered) - 1:
                    prev_num = filtered[i - 1][2]
                    next_num = filtered[i + 1][2]
                    # 如果前后都是>80的章节，而这个章是<10的，可能是误判
                    if prev_num > 60 and next_num > 60 and num <= 10:
                        continue  # 跳过这个假章节
                clean_list.append((line_idx, title, num, content_len))
            filtered = clean_list

        # 去重：同一个序号只保留第一个
        seen_numbers = set()
        deduped = []
        for line_idx, title, num, content_len in filtered:
            if num not in seen_numbers:
                seen_numbers.add(num)
                deduped.append((line_idx, title, num))
            # 如果重复，跳过（保留先出现的）

        # 构建章节对象
        self.chapters = []
        for i, (line_idx, title, num) in enumerate(deduped):
            if i + 1 < len(deduped):
                end_line = deduped[i + 1][0]
            else:
                end_line = len(self.lines)

            content = self.lines[line_idx:end_line]

            ch = Chapter(
                title=title,
                number=num,
                start_line=line_idx,
                end_line=end_line,
                content_lines=content
            )
            self.chapters.append(ch)

        return self.chapters

    def get_chapter_range(self) -> Tuple[int, int]:
        """获取章节范围 (first_chapter_num, last_chapter_num)"""
        if not self.chapters:
            return (0, 0)
        nums = [ch.number for ch in self.chapters if ch.number > 0]
        if not nums:
            return (0, 0)
        return (min(nums), max(nums))

    def find_overlap(self, other: 'ChapterParser') -> Tuple[Optional[int], Optional[int]]:
        """找到两个解析器的重叠章节范围"""
        my_range = self.get_chapter_range()
        other_range = other.get_chapter_range()

        # 使用更精确的方法：取两个解析器中都存在的章节号
        my_nums = {ch.number for ch in self.chapters if ch.number > 0}
        other_nums = {ch.number for ch in other.chapters if ch.number > 0}
        common = my_nums & other_nums

        if not common:
            # 回退到范围方法
            start = max(my_range[0], other_range[0])
            end = min(my_range[1], other_range[1])
            if start > end:
                return (None, None)
            return (start, end)

        return (min(common), max(common))

    def get_chapters_in_range(self, start_num: int, end_num: int) -> List[Chapter]:
        """获取指定范围内的章节"""
        return [ch for ch in self.chapters if start_num <= ch.number <= end_num]
