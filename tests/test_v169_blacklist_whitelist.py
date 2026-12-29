# -*- coding: utf-8 -*-
"""Studio v1.17 / engine v1.69 回归测试：
  1. 白名单字（wl_char）立即失效缓存并在全流程生效
  2. 白名单词（wl_phrase）跨 _strip_yue_embedded / pre_clean / sweep_junk_insert / two_pass 全管线生效
  3. 自定义黑名单词（custom_phrase）精确强制删除，且在 analyze_only 同步体现
  4. 预览划词加入白名单/黑名单 API + review_clean 手动标记删除（词 + 整行）
  5. 安全校验：open_output 拒绝 UNC 共享路径
"""
from __future__ import annotations

import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / 'engine') not in sys.path:
    sys.path.insert(0, str(ROOT / 'engine'))

import ad_word_db  # noqa: E402
import app as studio_app  # noqa: E402
import cleaner_v4  # noqa: E402


def _wait_aux(api: studio_app.Api, task_id: str, timeout: float = 15.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        st = api.aux_state(task_id)
        if not st.get('running'):
            return st
        time.sleep(0.05)
    raise TimeoutError(f'aux task {task_id} timed out')


class TestBlacklistWhitelistAndManualDelete(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.orig_db_path = studio_app.DB_PATH
        studio_app.DB_PATH = self.root / 'test_ad_word_db.json'
        self.api = studio_app.Api()

    def tearDown(self):
        studio_app.DB_PATH = self.orig_db_path
        self.tmp.cleanup()

    def _fresh_db(self):
        db = ad_word_db.AdWordDB()
        db.load_from_file(str(ROOT / 'data' / 'ad_word_db.json'))
        db._disable_disk_save = True
        db.save_to_file = lambda *a, **k: None
        return db

    def test_wl_char_immediately_protects_and_revokes(self):
        db = self._fresh_db()
        src = self.root / 'wl_char.txt'
        dst = self.root / 'wl_char_out.txt'
        text = '第1章 测试\n　　她拿着魃啜韭鲮岜走了过来。\n'
        src.write_text(text, encoding='utf-8')

        db.add_whitelist(['魃', '啜', '韭', '鲮', '岜'])
        cleaner_v4.clean_single_file_v2(str(src), str(dst), ad_db=db,
                                        enable_first_char_ad=False, enable_paragraph_check=False)
        self.assertIn('魃啜韭鲮岜', dst.read_text(encoding='utf-8'))

        for ch in ['魃', '啜', '韭', '鲮', '岜']:
            db.remove_whitelist(ch)
        cleaner_v4.clean_single_file_v2(str(src), str(dst), ad_db=db,
                                        enable_first_char_ad=False, enable_paragraph_check=False)
        self.assertNotIn('魃啜韭鲮岜', dst.read_text(encoding='utf-8'))

    def test_wl_phrase_protects_across_all_passes(self):
        db = self._fresh_db()
        for w in ('魃啜韭鲮岜', '欢迎加入测试书友群123456789', '月漪剑', '贰盈氵I物企氿榴叁贰'):
            db.add_phrase_whitelist(w)
        src = self.root / 'wl_phrase.txt'
        dst = self.root / 'wl_phrase_out.txt'
        raw = (
            '第1章 测试\n'
            '　　主角推开魃啜韭鲮岜大门走了进去。\n'
            '　　欢迎加入测试书友群123456789大家一起聊天。\n'
            '　　她挥舞着月漪剑冲向敌人。\n'
            '　　主角挥出贰盈氵I物企氿榴叁贰发动了攻击。\n'
        )
        src.write_text(raw, encoding='utf-8')
        cleaner_v4.clean_single_file_v2(str(src), str(dst), ad_db=db,
                                        enable_first_char_ad=False, enable_paragraph_check=False)
        out = dst.read_text(encoding='utf-8')
        self.assertEqual(out.splitlines(), raw.splitlines())

        an = cleaner_v4.analyze_only(str(src), ad_db=db,
                                     enable_first_char_ad=False, enable_paragraph_check=False)
        self.assertEqual(an['deletions'], [])

    def test_custom_blacklist_phrase_enforced_in_clean_and_analyze(self):
        db = self._fresh_db()
        db.add_phrase('番茄防盗水印', 'custom_phrase')
        src = self.root / 'bl_phrase.txt'
        dst = self.root / 'bl_phrase_out.txt'
        src.write_text(
            '第1章 测试\n'
            '　　这是正常正文，中间插了一个番茄防盗水印在里面。\n'
            '　　番茄防盗水印\n',
            encoding='utf-8',
        )
        cleaner_v4.clean_single_file_v2(str(src), str(dst), ad_db=db,
                                        enable_first_char_ad=False, enable_paragraph_check=False)
        out = dst.read_text(encoding='utf-8')
        self.assertNotIn('番茄防盗水印', out)
        self.assertIn('这是正常正文，中间插了一个在里面。', out)

        an = cleaner_v4.analyze_only(str(src), ad_db=db,
                                     enable_first_char_ad=False, enable_paragraph_check=False)
        self.assertTrue(any(d.get('type') == 'user_blacklist' for d in an['deletions']))

    def test_preview_api_whitelist_blacklist_and_manual_delete(self):
        r_bl = self.api.review_add_blacklist_text('测试漏网广告词')
        self.assertTrue(r_bl['ok'], r_bl)
        r_wl = self.api.review_add_whitelist_text('专属保护词组')
        self.assertTrue(r_wl['ok'], r_wl)

        src = self.root / 'manual_sample.txt'
        src.write_text(
            '第1章 测试\n'
            '　　这里有测试漏网广告词和专属保护词组共存。\n'
            '　　还有一段单次手删标记混在正文里。\n'
            '　　这是一整行需要手动删掉的废话广告。\n'
            '　　最后一句正常保留。\n',
            encoding='utf-8',
        )
        an = self.api.review_analyze(str(src), 5, False, False)
        self.assertTrue(an['ok'], an)
        _wait_aux(self.api, an['task_id'])

        out_dir = self.root / 'out'
        res = self.api.review_clean(
            str(src), str(out_dir), [], 5, False, an['task_id'],
            False, False, True,
            ['单次手删标记'],
            ['这是一整行需要手动删掉的废话广告。'],
        )
        self.assertTrue(res['ok'], res)
        self.assertEqual(res['manual_phrases'], 1)
        self.assertEqual(res['manual_lines'], 1)
        out = Path(res['out_path']).read_text(encoding='utf-8')
        self.assertNotIn('测试漏网广告词', out)
        self.assertIn('专属保护词组', out)
        self.assertNotIn('单次手删标记', out)
        self.assertNotIn('需要手动删掉的废话广告', out)
        self.assertIn('最后一句正常保留。', out)

    def test_open_output_rejects_unc(self):
        res = self.api.open_output(r'\\evil-server\share\dir')
        self.assertFalse(res['ok'])


if __name__ == '__main__':
    unittest.main()
