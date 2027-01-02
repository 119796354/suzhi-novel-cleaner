# -*- coding: utf-8 -*-
"""Studio v1.16 / engine v1.68 回归与新特性测试：
  1. 人工复核合一（删除 + 自动接缝风险标记 + 删前/删后对照 + seam 视图）
  2. 书库整理：目录校验 validate_folder & 开头/结尾片段预览 preview_file_excerpt
  3. 长篇样本 盲测变体：月椅 / 越r已 / y/u*e-已
  4. app_info 版本号对齐（1.16 / v1.68）
"""
from __future__ import annotations

import os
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


class TestStudioV116UnifiedReviewAndPreview(unittest.TestCase):
    def setUp(self):
        self.api = studio_app.Api()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_app_info_versions(self):
        info = self.api.app_info()
        self.assertTrue(info['ok'])
        self.assertEqual(info['version'], '1.01')
        self.assertIn('v1.70', info['engine'])

    def test_unified_review_marks_seam_risk_and_excerpts(self):
        # 构造一段包含「行内嵌入广告且删后接缝在原书从未相邻」的文本
        src = self.root / 'seam_sample.txt'
        src.write_text(
            '第1章 测试开始\n'
            '　　林默缓缓抬起头，看着远处的灯火，心中暗自思索。\n'
            '　　他转身走向窗边，忽然发现桌上的信封被人动过了。\n'
            '　　风雪漫天飞舞，他伸手推开魃啜韭鲮岜大门走了进去。\n'
            '　　院子里静悄悄的，只有檐角积雪偶尔滑落的声音。\n',
            encoding='utf-8',
        )
        started = self.api.review_analyze(str(src), 5, False, False)
        self.assertTrue(started['ok'], started)
        st = _wait_aux(self.api, started['task_id'])
        self.assertFalse(st.get('error'), st)

        res_all = self.api.review_result(started['task_id'], 0, 50, 'all')
        self.assertTrue(res_all['ok'])
        self.assertGreaterEqual(res_all['counts']['total'], 1)
        self.assertIn('seam', res_all['counts'])

        # 确认至少有一条带删前/删后对照，且 `开大` 接缝在书中从未相邻而被标为 seam_risk
        res_seam = self.api.review_result(started['task_id'], 0, 50, 'seam')
        self.assertTrue(res_seam['ok'])
        self.assertGreaterEqual(res_seam['counts']['seam'], 1)
        item = res_seam['items'][0]
        self.assertTrue(item['seam_risk'])
        self.assertEqual(item['seam'], '开大')
        self.assertIn('【', item['before_excerpt'])
        self.assertIn('推开大门', item['after_excerpt'])

        # 拼接可疑项必须同时进入 suspicious（重点关注）视图
        res_susp = self.api.review_result(started['task_id'], 0, 50, 'suspicious')
        self.assertTrue(any(it['idx'] == item['idx'] for it in res_susp['items']))

        # review_context 也返回删前/删后对照与接缝标记
        ctx = self.api.review_context(started['task_id'], item['idx'], 4)
        self.assertTrue(ctx['ok'])
        self.assertTrue(ctx['seam_risk'])
        self.assertEqual(ctx['seam'], '开大')
        self.assertIn('【', ctx['before_excerpt'])

    def test_auto_mine_body_words_high_precision(self):
        db = self.api._copy_db()
        # 构造 >=30,000 字长篇文本，反复出现带谐音边界字的真词（如 队伍 / 多久）
        filler = '　　这支队伍缓缓穿过山谷，不知道还要走多久，大家安静地等待着黎明到来。\n'
        long_text = filler * 1000
        mined = cleaner_v4._auto_mine_body_words(long_text, db)
        self.assertIn('队伍', mined)
        self.assertIn('多久', mined)


class TestEngineV168BrandVariants(unittest.TestCase):
    def test_yue_brand_variants_cleaned(self):
        cases = [
            ('　　她轻轻点头月椅，随后转身离去。', '　　她轻轻点头，随后转身离去。'),
            ('　　苏晴举起枪越r已，冷静地瞄准目标。', '　　苏晴举起枪，冷静地瞄准目标。'),
            ('　　指挥官站在门口y/u*e-已看着大家。', '　　指挥官站在门口看着大家。'),
        ]
        api = studio_app.Api()
        db = api._copy_db()
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / 'brand_variants.txt'
            dst = Path(td) / 'brand_variants_out.txt'
            src.write_text('\n'.join(raw for raw, _ in cases) + '\n', encoding='utf-8')
            cleaner_v4.clean_single_file_v2(
                str(src), str(dst), ad_db=db,
                enable_first_char_ad=False,
                enable_paragraph_check=False,
                min_ad_cluster=5,
                enable_toc_reorder=True,
                enable_scatter_sweep=True,
            )
            out_lines = dst.read_text(encoding='utf-8').splitlines()
        self.assertEqual(out_lines, [exp for _, exp in cases])


if __name__ == '__main__':
    unittest.main()
