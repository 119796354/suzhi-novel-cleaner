# -*- coding: utf-8 -*-
"""词库白名单归属迁移回归测试（Studio v1.04 / Kit v0.03）。

背景：历史数据把 9 个白名单词误存进单字白名单字段 `_whitelist`，
导致词库页「白名单字」显示成词、「白名单词」为空，且这些词从未进入
词组白名单保护通道。本测试覆盖：

1. 旧格式数据加载后自动迁移：词进 `_user_phrase_whitelist`，
   `_whitelist` 只留真正的单字；迁移幂等；保存写成新键。
2. `is_user_phrase_whitelisted()` 对这些词返回 True。
11. 3. 默认清洗输出不变：小样本与 v1.03 口径逐字节一致，
   长篇基线整书 md5 基线为 `b8dbc3917910ce550d6e362e6b1ccc60`（v1.67 跨书通用化后，20669 → 20625 行；
   相对 v1.66 基线 `bc9e982bbe7ebac0c84041a2580ff8e8`：保留误删正文 `猛禽007` / `北纬72度` 2 行，
   并清除 SXSY 同源噪声 34 处 `5.6`；更早 v1.63 `d340bd93...` 等基线归档）。

运行（必须 Python 3.12，含 jieba）：
    python \
        -m unittest tests.test_wordlist_migration -v
"""
import hashlib
import json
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

# 历史误存入 `_whitelist` 的 9 个白名单词
LEGACY_WORDS = [
    '一次', '三次', '这把武器', '两次', '就是武器',
    '一把武器', '一把刀', '另一把武器', '另一把刀',
]

BOOK_DIR = Path(os.environ.get(
    'NC_TEST_BOOK_DIR', ''))
BOOK_MARVEL = Path(os.environ.get('NC_TEST_MARVEL_FILE', '')) if os.environ.get('NC_TEST_MARVEL_FILE') else (BOOK_DIR / os.environ.get('NC_TEST_MARVEL_NAME', '__disabled__.txt'))
EXPECTED_MARVEL_MD5 = 'b8dbc3917910ce550d6e362e6b1ccc60'

SAMPLE = """第一章 开端
本书来自笔趣阁，最新网址 www.example.com
　　这是一次普通的冒险，一把刀挂在墙上。
加入书友群 852104278 一起讨论
　　他拿起这把武器，走向门外。
"""


def _write_legacy_db(path: Path) -> None:
    """写出旧格式词库：白名单词混在 `_whitelist` 里，另有一个真实单字。"""
    payload = {
        'custom': ['加', '群'],
        '_whitelist': list(LEGACY_WORDS) + ['爱'],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                    encoding='utf-8')


def _base_db() -> AdWordDB:
    """加载当前仓库种子词库（已是新格式）。"""
    db = AdWordDB()
    if SEED_DB.exists():
        db.load_from_file(str(SEED_DB))
    return db


def _clean_file(src: Path, out: Path, db: AdWordDB) -> str:
    """按默认参数清洗一个文件，返回输出内容的 md5。"""
    cv.clean_single_file_v2(
        str(src), str(out), ad_db=db,
        enable_paragraph_check=False, enable_symbol_line_clean=False)
    return hashlib.md5(out.read_bytes()).hexdigest()


class TestLegacyWhitelistMigration(unittest.TestCase):
    """旧格式数据加载时的自动迁移。"""

    def test_migration_on_load(self):
        with tempfile.TemporaryDirectory() as td:
            legacy = Path(td) / 'legacy.json'
            _write_legacy_db(legacy)
            db = AdWordDB()
            db.load_from_file(str(legacy))

            self.assertEqual(set(db.get_whitelist()), {'爱'},
                             '单字白名单只应保留真正的单字')
            self.assertEqual(set(db.get_phrase_whitelist()), set(LEGACY_WORDS),
                             '历史混入的白名单词应全部迁到用户词组白名单')

            saved = db.to_dict()
            self.assertIn('_user_phrase_whitelist', saved)
            self.assertEqual(set(saved['_user_phrase_whitelist']), set(LEGACY_WORDS))
            self.assertEqual(saved.get('_whitelist'), ['爱'],
                             '保存时 `_whitelist` 只应含真正的单字')

    def test_migration_is_idempotent(self):
        db = AdWordDB()
        db._whitelist.update(LEGACY_WORDS)
        first = db.migrate_legacy_whitelist()
        self.assertEqual(set(first), set(LEGACY_WORDS))
        second = db.migrate_legacy_whitelist()
        self.assertEqual(second, [], '重复迁移不应产生任何变更')
        self.assertEqual(set(db.get_whitelist()), set())
        self.assertEqual(set(db.get_phrase_whitelist()), set(LEGACY_WORDS))

    def test_seed_db_shape(self):
        """V1.0 种子词库：常见词已内置到引擎预设白名单，用户自定义白名单默认干净为空。"""
        if not SEED_DB.exists():
            self.skipTest('种子词库不存在')
        db = AdWordDB()
        db.load_from_file(str(SEED_DB))
        self.assertFalse(set(db.get_whitelist()) & set(LEGACY_WORDS))
        self.assertTrue(set(LEGACY_WORDS).issubset(set(db.get_preset_phrase_whitelist())))
        self.assertEqual(set(db.get_phrase_whitelist()), set())


class TestUserPhraseWhitelistHit(unittest.TestCase):
    """迁移后的词真正进入「人工保留」通道。"""

    def test_hit_for_migrated_words(self):
        db = AdWordDB()
        db._whitelist.update(LEGACY_WORDS)
        db.migrate_legacy_whitelist()
        for word in LEGACY_WORDS:
            with self.subTest(word=word):
                self.assertTrue(db.is_user_phrase_whitelisted(word))
                self.assertTrue(db.is_user_phrase_whitelisted('前文' + word + '后文'))

    def test_no_hit_for_unrelated_text(self):
        db = AdWordDB()
        db._whitelist.update(LEGACY_WORDS)
        db.migrate_legacy_whitelist()
        self.assertFalse(db.is_user_phrase_whitelisted(''))
        self.assertFalse(db.is_user_phrase_whitelisted('与白名单毫无关系的段落'))


class TestDefaultCleanOutputUnchanged(unittest.TestCase):
    """迁移只改数据归属，绝不改清洗判据。"""

    def test_small_sample_md5_identical(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / 'sample.txt'
            src.write_text(SAMPLE, encoding='utf-8')

            # 两份词库除了白名单归属外完全一致
            legacy_db = _base_db()
            legacy_db._whitelist.update(legacy_db._user_phrase_whitelist)
            legacy_db._user_phrase_whitelist.clear()  # 还原 v1.03 的错分状态
            legacy_md5 = _clean_file(src, Path(td) / 'legacy.txt', legacy_db)

            migrated_db = _base_db()
            migrated_md5 = _clean_file(src, Path(td) / 'migrated.txt', migrated_db)

            self.assertEqual(migrated_md5, legacy_md5,
                             '默认清洗输出不应因词库归属迁移而变化')

    @unittest.skipUnless(BOOK_MARVEL.exists(), '长篇基线整书样本不存在')
    def test_marvel_default_md5(self):
        db = _base_db()
        with tempfile.TemporaryDirectory() as td:
            digest = _clean_file(BOOK_MARVEL, Path(td) / 'marvel.txt', db)
        self.assertEqual(digest, EXPECTED_MARVEL_MD5,
                         '长篇基线样本默认输出 md5 必须与 v1.03 基线一致')


if __name__ == '__main__':
    unittest.main()
