# -*- coding: utf-8 -*-
"""设置透传回归测试（复核/断缝路径与主清洗一致）。

覆盖：
  1) 删除复核预览 `review_analyze` 透传首字广告开关；
  2) 复核重清洗 `review_clean` 与直接调用引擎 `clean_single_file_v2`
     在 first_char × toc × symbol_lines 共 8 种组合下产物逐字节一致；
  3) 断缝重清洗 `seam_apply` 透传 first_char / toc / symbol_lines，
     并与相同设置的直接清洗一致；
  4) `db_remove('body_word', 预置词)` 不得谎报成功（预置正文保护词不可删）。

所有用例在临时目录内运行，词库从种子文件复制，不修改项目 data/。
运行（Python 3.12 + jieba）：
    python \
        -X utf8 -m unittest tests.test_settings_parity -v
"""
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
ENGINE_DIR = ROOT / 'engine'
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import app  # noqa: E402
from ad_word_db import _PRESET_BODY_ZH_WORDS  # noqa: E402

SEED_DB = ROOT / 'data' / 'ad_word_db.json'


def _fixture_text() -> str:
    """小夹具：同时让目录重排、符号行清理、首字广告删除生效，并含一处断缝。"""
    lines = []
    for index in range(1, 6):
        lines.append(f'{index} 标题{index}')
        lines.append(
            f'　　“这是第{index}章的正文内容，他推开门看见院子里的老槐树落了一地花。”')
    lines.append('……')
    # 断缝：甲乙[魃啜韭鲮岜]丙丁 → 删除后接缝 bigram「乙丙」在源书从未相邻
    # （v1.57：单字重复如 眦眦眦眦眦 现按拟声/口吃正文保护，夹具改用 5 个不同广告字）
    lines.append('　　甲乙魃啜韭鲮岜丙丁走在小路上，风吹过树梢。')
    # 首字广告：行首「乒乓亻仈仨」命中种子字库首字删除；正文刻意选非谐音字
    # 且整行 >100 字，使两遍筛选比例预检跳过 → 仅 first_char 开关能删掉它
    prose = '小路上风吹过树梢，他们走在小路上，看见老树和花。'
    lines.append('　　乒乓亻仈仨' + prose * 4 + '这是普通正文。')
    return '\n'.join(lines) + '\n'


def _decode(data: bytes) -> str:
    """按引擎输出解码并统一换行（Windows 上写文件是 CRLF）。"""
    return data.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')


class _IsolatedApiCase(unittest.TestCase):
    """把 app 的 DATA_DIR / DB_PATH / TMP_DIR 重定向到临时目录。"""

    def setUp(self):
        self._saved_paths = (app.DATA_DIR, app.DB_PATH, app.TMP_DIR)
        self.addCleanup(self._restore_paths)

        tmp = tempfile.TemporaryDirectory(prefix='ncstudio_settings_')
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)

        app.DATA_DIR = root / 'data'
        app.DB_PATH = app.DATA_DIR / 'ad_word_db.json'
        app.TMP_DIR = root / 'tmp'
        app.DATA_DIR.mkdir(parents=True, exist_ok=True)
        app.TMP_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SEED_DB, app.DB_PATH)

        self.work = root / 'work'
        self.work.mkdir(parents=True, exist_ok=True)
        self.src = self.work / 'fixture.txt'
        self.src.write_text(_fixture_text(), encoding='utf-8')

        self.api = app.Api()
        self.eng = app._engine()

    def _restore_paths(self):
        app.DATA_DIR, app.DB_PATH, app.TMP_DIR = self._saved_paths

    def _wait_aux(self, task_id, timeout=30.0):
        deadline = time.time() + timeout
        last = {}
        while time.time() < deadline:
            last = self.api.aux_state(task_id)
            if last.get('ok') and not last.get('running'):
                return last
            time.sleep(0.02)
        self.fail(f'辅助任务超时未完成：{task_id} state={last}')

    def _direct_clean(self, out_path, first_char, toc, symbol_lines,
                      ad_db=None, exclude_ranges=None):
        self.eng['clean'](
            str(self.src), str(out_path),
            ad_db=ad_db if ad_db is not None else self.api._copy_db(),
            enable_first_char_ad=bool(first_char),
            enable_paragraph_check=False,
            min_ad_cluster=5,
            exclude_ranges=exclude_ranges,
            enable_toc_reorder=bool(toc),
            enable_scatter_sweep=True,
            enable_symbol_line_clean=bool(symbol_lines),
        )
        return Path(out_path).read_bytes()


class TestReviewSettingsParity(_IsolatedApiCase):
    """review_clean 必须与主流程相同设置下的直接清洗逐字节一致。"""

    def test_review_clean_matches_direct_clean_for_all_setting_combos(self):
        analyzed = self.api.review_analyze(str(self.src), 5, False, False)
        self.assertTrue(analyzed.get('ok'), analyzed)
        tid = analyzed['task_id']
        state = self._wait_aux(tid)
        self.assertEqual(state.get('error'), '', state)

        outputs = {}
        for first_char in (False, True):
            for toc in (False, True):
                for symbol_lines in (False, True):
                    key = (first_char, toc, symbol_lines)
                    out_dir = self.work / (
                        f'rev_{int(first_char)}{int(toc)}{int(symbol_lines)}')
                    res = self.api.review_clean(
                        str(self.src), str(out_dir), [], 5, False, tid,
                        symbol_lines, first_char, toc)
                    self.assertTrue(res.get('ok'), f'{key}: {res}')
                    rev_bytes = Path(res['out_path']).read_bytes()

                    direct_out = self.work / (
                        f'direct_{int(first_char)}{int(toc)}{int(symbol_lines)}.txt')
                    direct_bytes = self._direct_clean(
                        direct_out, first_char, toc, symbol_lines)
                    self.assertEqual(
                        rev_bytes, direct_bytes,
                        f'review_clean 与直接清洗不一致：{key}')
                    outputs[key] = rev_bytes

        # 夹具必须让三个开关各自产生可见差异
        self.assertNotEqual(outputs[(True, True, False)],
                            outputs[(False, True, False)],
                            'first_char 开关未改变产物')
        base = _decode(outputs[(False, True, False)])
        self.assertIn('乒乓亻仈仨小路上风吹过树梢', base)
        fc_out = _decode(outputs[(True, True, False)])
        self.assertNotIn('乒乓亻仈仨', fc_out)
        self.assertIn('　　小路上风吹过树梢', fc_out)
        self.assertIn('这是普通正文。', fc_out)

        toc_on = _decode(outputs[(False, True, False)])
        toc_off = _decode(outputs[(False, False, False)])
        self.assertIn('第1章 标题1', toc_on)
        self.assertNotIn('第1章 标题1', toc_off)
        self.assertIn('1 标题1', toc_off)

        sym_off = _decode(outputs[(False, True, False)])
        sym_on = _decode(outputs[(False, True, True)])
        self.assertIn('\n……\n', sym_off)
        self.assertNotIn('……', sym_on)

        # 旧实现硬编码 first_char=False / toc=True：对请求的设置 (True, False, True)
        # 会跑成 (False, True, True) 的产物 → 必须与新实现产物不同
        self.assertNotEqual(outputs[(True, False, True)],
                            outputs[(False, True, True)],
                            '旧硬编码口径与新设置产物相同，用例缺乏回归意义')
        self.assertNotEqual(outputs[(False, False, False)],
                            outputs[(False, True, False)],
                            '旧硬编码 toc=True 与新 toc=False 产物相同')

    def test_review_analyze_forwards_first_char(self):
        analyzed_on = self.api.review_analyze(str(self.src), 5, False, True)
        self.assertTrue(analyzed_on.get('ok'), analyzed_on)
        state = self._wait_aux(analyzed_on['task_id'])
        self.assertEqual(state.get('error'), '', state)
        res_on = self.api.review_result(analyzed_on['task_id'], 0, 0, 'all')
        self.assertTrue(res_on.get('ok'), res_on)
        fc_items = [it for it in res_on['items'] if it.get('type') == 'first_char']
        self.assertTrue(fc_items, 'first_char=True 时分析结果缺少 first_char 删除项')
        self.assertEqual(fc_items[0].get('deleted_text'), '乒乓亻仈仨')
        self.assertTrue(all(it.get('restorable') for it in fc_items
                            if len(str(it.get('deleted_text') or '').strip()) >= 2))

        analyzed_off = self.api.review_analyze(str(self.src), 5, False, False)
        self.assertTrue(analyzed_off.get('ok'), analyzed_off)
        state = self._wait_aux(analyzed_off['task_id'])
        self.assertEqual(state.get('error'), '', state)
        res_off = self.api.review_result(analyzed_off['task_id'], 0, 0, 'all')
        self.assertTrue(res_off.get('ok'), res_off)
        fc_off = [it for it in res_off['items'] if it.get('type') == 'first_char']
        self.assertEqual(fc_off, [], 'first_char=False 时不应出现 first_char 删除项')

        # 保留首字广告条目：走临时词组白名单 + 带 first_char=True 的基线对照
        target_idx = fc_items[0]['idx']
        out_dir = self.work / 'rev_keep'
        kept = self.api.review_clean(
            str(self.src), str(out_dir), [target_idx], 5, False,
            analyzed_on['task_id'], False, True, True)
        self.assertTrue(kept.get('ok'), kept)
        self.assertGreaterEqual(kept.get('kept_applied', 0), 1, kept)
        text = Path(kept['out_path']).read_text(encoding='utf-8')
        self.assertIn('乒乓亻仈仨小路上风吹过树梢', text)


class TestSeamApplySettingsParity(_IsolatedApiCase):
    """seam_apply 必须透传设置，并与直接清洗口径一致。"""

    def test_seam_apply_forwards_settings(self):
        scanned = self.api.seam_scan(str(self.src), 5)
        self.assertTrue(scanned.get('ok'), scanned)
        state = self._wait_aux(scanned['task_id'])
        self.assertEqual(state.get('error'), '', state)
        seams = self.api.seam_result(scanned['task_id'], 0, 100)
        self.assertTrue(seams.get('ok'), seams)
        self.assertTrue(seams.get('suspects'), '夹具未产出断缝可疑段')
        suspect = seams['suspects'][0]
        selected = [suspect['char_range']]

        out_dir = self.work / 'seam_out'
        res = self.api.seam_apply(
            str(self.src), str(out_dir), selected, 5, scanned['task_id'],
            True, False, True)
        self.assertTrue(res.get('ok'), res)
        self.assertGreaterEqual(res.get('mapped', 0), 1, res)
        self.assertEqual(res.get('restored', 0) + res.get('refused', 0),
                         res.get('mapped', 0), res)
        seam_bytes = Path(res['out_path']).read_bytes()
        seam_text = _decode(seam_bytes)

        # toc=False：不做第N章重排
        self.assertIn('1 标题1', seam_text)
        self.assertNotIn('第1章 标题1', seam_text)
        # symbol_lines=True：纯符号分隔行被清掉
        self.assertNotIn('……', seam_text)
        # first_char=True：首字广告被删
        self.assertNotIn('乒乓亻仈仨', seam_text)
        self.assertIn('　　小路上风吹过树梢', seam_text)

        direct_out = self.work / 'seam_direct_same.txt'
        direct_bytes = self._direct_clean(
            direct_out, True, False, True,
            ad_db=self.api._ensure_db(), exclude_ranges=selected)
        self.assertEqual(seam_bytes, direct_bytes,
                         'seam_apply 与相同设置的直接清洗不一致')

        old_out = self.work / 'seam_direct_old_defaults.txt'
        old_bytes = self._direct_clean(
            old_out, False, True, False,
            ad_db=self.api._ensure_db(), exclude_ranges=selected)
        self.assertNotEqual(seam_bytes, old_bytes,
                            'seam_apply 输出与旧引擎默认设置相同，设置未生效')
        old_text = _decode(old_bytes)
        self.assertIn('第1章 标题1', old_text)
        self.assertIn('……', old_text)
        self.assertIn('乒乓亻仈仨小路上风吹过树梢', old_text)


class TestDbRemove(_IsolatedApiCase):
    """db_remove 不得把引擎拒绝删除的预置正文保护词计为已删除。"""

    def test_remove_preset_body_word_reports_failure(self):
        preset = sorted(_PRESET_BODY_ZH_WORDS)[0]
        self.assertIn(preset, self.api.db_dump()['body_words'])

        res = self.api.db_remove('body_word', preset)
        self.assertFalse(res.get('ok'), res)
        self.assertEqual(res.get('removed'), 0, res)
        self.assertIn('预置', res.get('msg', ''), res)
        self.assertIn(preset, self.api.db_dump()['body_words'])

    def test_remove_missing_body_word_keeps_old_message(self):
        res = self.api.db_remove('body_word', '这个词库里绝对没有')
        self.assertFalse(res.get('ok'), res)
        self.assertEqual(res.get('removed'), 0, res)
        self.assertEqual(res.get('msg'), '没有匹配到可删除的条目')

    def test_remove_user_body_word_still_works(self):
        added = self.api.db_add('body_word', '测试正文保护词')
        self.assertTrue(added.get('ok'), added)
        self.assertIn('测试正文保护词', self.api.db_dump()['body_words'])

        removed = self.api.db_remove('body_word', '测试正文保护词')
        self.assertTrue(removed.get('ok'), removed)
        self.assertEqual(removed.get('removed'), 1)
        self.assertNotIn('测试正文保护词', self.api.db_dump()['body_words'])

        preset = sorted(_PRESET_BODY_ZH_WORDS)[0]
        self.api.db_add('body_word', '测试正文保护词二')
        mixed = self.api.db_remove('body_word', f'{preset} 测试正文保护词二')
        self.assertTrue(mixed.get('ok'), mixed)
        self.assertEqual(mixed.get('removed'), 1, mixed)
        dump = self.api.db_dump()['body_words']
        self.assertIn(preset, dump)
        self.assertNotIn('测试正文保护词二', dump)


if __name__ == '__main__':
    unittest.main()
