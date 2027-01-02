#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""素纸（SuZhi）— 小说文本去广告净化工具（pywebview 桌面宿主）。

职责划分：
  * engine/   : 核心清洗引擎（多级乱码/谐音/反爬水印识别 + 自动正文保护）
  * ui/       : 纯原生前端（HTML + CSS + 原生 JS，离线可用，5 套低饱和主题）
  * app.py    : 本文件 —— 路径解析、JS API 桥、沉浸式窗口、任务队列、后台线程

设计原则：
  1. 全精度优先：无缩水轻量通道，全管线保护正文词组、人名、对白与标点。
  2. 所有暴露给 JS 的方法绝不抛异常，统一返回 dict。
  3. 共享状态一律由 threading.Lock 保护；进度回调只写 dict 字段，不碰 webview。
  4. 支持 `--selftest`：不开窗口跑一遍引擎并输出 JSON，供自检/冒烟使用。
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import platform
import re
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# 1. 路径解析（PyInstaller onefile 关键）
# ---------------------------------------------------------------------------

FROZEN: bool = bool(getattr(sys, 'frozen', False))

# 资源目录：打包后是临时解压目录（_MEIPASS），开发态是项目根目录
RES_DIR: Path = Path(getattr(sys, '_MEIPASS', '')) if FROZEN else Path(__file__).resolve().parent
if not str(RES_DIR):
    RES_DIR = Path(__file__).resolve().parent

# 应用目录：打包后是 exe 所在目录（可写、用户可见），开发态是项目根目录
APP_DIR: Path = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent

DATA_DIR: Path = APP_DIR / 'data'
DB_PATH: Path = DATA_DIR / 'ad_word_db.json'
TMP_DIR: Path = APP_DIR / 'tmp'

ENGINE_DIR: Path = RES_DIR / 'engine'
UI_INDEX: Path = RES_DIR / 'ui' / 'index.html'

APP_NAME: str = '素纸'
APP_SUBTITLE: str = '小说文本去广告净化工具'
APP_VERSION: str = '1.01'
ENGINE_VERSION: str = 'v1.70'

MAX_QUEUE_SCAN: int = 500          # scan_folder 上限
MAX_LOG_ENTRIES: int = 400         # 日志环形缓冲上限
OUTPUT_SUFFIX: str = '_已清洗'      # 输出文件名后缀

MAX_AUX_TASKS: int = 3             # 辅助任务结果内存保留上限
AUX_PAGE_DEFAULT: int = 200        # 删除清单默认分页大小
AUX_PAGE_THRESHOLD: int = 800      # 超过该条数才强制分页
AUX_TEXT_CLIP: int = 240           # 回传前端的删除文本截断长度
AUX_LINE_CLIP: int = 400           # 上下文行截断长度

# 让 `import cleaner_v4` / `import ad_word_db` 可用（打包态与开发态同一套逻辑）
_engine_path = str(ENGINE_DIR)
if _engine_path not in sys.path:
    sys.path.insert(0, _engine_path)
# 【v1.55/任务 #7】资源目录加入 sys.path，供 `import organize`（文件级整理）
_root_path = str(RES_DIR)
if _root_path not in sys.path:
    sys.path.insert(0, _root_path)

# ---------------------------------------------------------------------------
# 2. 引擎惰性加载
# ---------------------------------------------------------------------------

_ENGINE_CACHE: Dict[str, Any] = {}
_ENGINE_LOCK = threading.Lock()


def _engine() -> Dict[str, Any]:
    """惰性导入引擎模块，返回常用入口的字典。

    延迟导入有两个好处：`--selftest` 与纯 UI 调试都不必先付导入代价；
    打包态下也不会因为顶层 import 被 PyInstaller 静态分析成模块（我们用
    datas 提供源码文件 + sys.path 注入）。
    """
    with _ENGINE_LOCK:
        if _ENGINE_CACHE:
            return _ENGINE_CACHE
        import cleaner_v4  # noqa: WPS433 (延迟导入)
        import ad_word_db  # noqa: WPS433

        # 【路径收敛】引擎内部会把"学习到的新广告字"落盘到 _ad_db_path()，
        # 其默认实现指向 exe 同目录 / engine/ 目录。我们希望统一存到
        # APP_DIR/data/ad_word_db.json，避免在 engine/ 里生成游离文件。
        # 仅重定向落盘路径，不改动任何清洗算法。
        try:
            cleaner_v4._ad_db_path = lambda: str(DB_PATH)  # type: ignore[attr-defined]
        except Exception:
            pass

        _ENGINE_CACHE['clean'] = cleaner_v4.clean_single_file_v2
        _ENGINE_CACHE['analyze'] = cleaner_v4.analyze_only
        _ENGINE_CACHE['analyze_seams'] = cleaner_v4.analyze_seams
        _ENGINE_CACHE['apply_seam_restores'] = cleaner_v4.apply_seam_restores
        _ENGINE_CACHE['AdWordDB'] = ad_word_db.AdWordDB
        _ENGINE_CACHE['module'] = cleaner_v4
        _ENGINE_CACHE['db_module'] = ad_word_db
        return _ENGINE_CACHE


def _human_now() -> str:
    return time.strftime('%H:%M:%S')


def _safe_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def _unique_output_path(outdir: str, base_name: str) -> str:
    """生成不覆盖已有文件的输出路径：原名_已清洗.txt / _已清洗_2.txt ..."""
    candidate = os.path.join(outdir, f'{base_name}{OUTPUT_SUFFIX}.txt')
    if not os.path.exists(candidate):
        return candidate
    index = 2
    while index < 100000:
        candidate = os.path.join(outdir, f'{base_name}{OUTPUT_SUFFIX}_{index}.txt')
        if not os.path.exists(candidate):
            return candidate
        index += 1
    # 极端情况兜底：带时间戳
    return os.path.join(
        outdir, f'{base_name}{OUTPUT_SUFFIX}_{int(time.time())}.txt')


def _make_item(path: str) -> Optional[Dict[str, Any]]:
    """把绝对路径规范化为队列条目；非 .txt / 不存在则返回 None。"""
    try:
        p = Path(path).expanduser()
        if not p.exists() or not p.is_file():
            return None
        if p.suffix.lower() != '.txt':
            return None
        rp = p.resolve()
        resolved = str(rp)
        stat = rp.stat()
        return {
            'id': resolved,
            'path': resolved,
            'name': rp.name,
            'size': int(stat.st_size),
            'dir': str(rp.parent),
        }
    except Exception:
        return None


# ---------------------------------------------------------------------------
# 2.5 辅助分析（删除复核 / 断缝 / 扫描）共用工具
# ---------------------------------------------------------------------------

_CJK_RUN_RE = re.compile(r'[\u4e00-\u9fff]{2,}')
_CJK_ANY_RE = re.compile(r'[\u4e00-\u9fff]')
_NON_SPACE_RE = re.compile(r'\S')

# 引擎 monkeypatch 与执行互斥锁：cleaner_v4 含模块级缓存，同一时刻只允许一个引擎调用
_ENGINE_PATCH_LOCK = threading.RLock()
_ENGINE_EXEC_LOCK = threading.RLock()


def _clip(text: Any, limit: int) -> str:
    """安全截断字符串（None → ''）。"""
    value = '' if text is None else str(text)
    if limit > 0 and len(value) > limit:
        return value[:limit] + '…'
    return value


def _cjk_len(text: str) -> int:
    return len(_CJK_ANY_RE.findall(text or ''))


# 「疑似误删」判据（v1.02 收紧版）：
#   旧判据是「一条广告特征都不命中 → 疑似」，实测 21/21 全命中，筛选器等于没有。
#   新判据要求**同时满足**：无广告强特征 + 有正文虚词/标点 + 中文占比 ≥ 60%。
_PROSE_HINTS = set('的了是在我他她它们这不就都也和与说道着过把被让给对很太更最吗呢吧啊')
_AD_STRONG = re.compile(
    r'qun|Q群|群号|微信|公众号|备用|中转|首发|小说网|www\.|https?:'
    r'|[0-9]{5,}|[A-Za-z]{4,}', re.IGNORECASE)


def _is_suspicious(text: str, db: Any) -> bool:
    """是否为「疑似误删」：像正文、而不像广告。

    Args:
        text: 一条删除项的 deleted_text。
        db: AdWordDB（保留参数以便将来扩展；当前判据不依赖它）。

    Returns:
        True 表示「值得人工看一眼」。
    """
    body = (text or '').strip()
    if len(body) < 4:
        return False
    cjk = _cjk_len(body)
    total = len(_NON_SPACE_RE.findall(body))
    if not cjk or total == 0:
        return False
    # 广告强特征命中 → 不疑似
    if _AD_STRONG.search(body):
        return False
    # 正文虚词或正文标点出现 → 疑似
    prose = any(ch in _PROSE_HINTS for ch in body) or any(
        ch in '。，、！？；："“”' for ch in body)
    return prose and cjk * 10 >= total * 6       # 中文占比 ≥ 60%


def _squash_ws(text: str) -> str:
    """去掉所有空白（含全角空格），用于产物级"这条到底回来了没有"的比对。"""
    if not text:
        return ''
    return ''.join(ch for ch in str(text)
                   if ch not in ' \t\r\n\u3000\u00a0\u200b')


def _keep_fragments(deleted_text: str) -> List[str]:
    """把一条删除项拆成「可加入词组白名单」的中文片段。

    规则（与旧版 GUI 的 `_restore_deletion` 同源，但更保守）：
      1. 按行拆开；每行 strip()；
      2. 丢弃纯符号 / 纯数字 / 纯 ASCII 的碎块（它们不是正文，加白名单也无效）；
      3. 只保留连续中文且长度 ≥ 2 的片段。
    """
    fragments: List[str] = []
    for raw_line in str(deleted_text or '').split('\n'):
        line = raw_line.strip()
        if not line:
            continue
        for run in _CJK_RUN_RE.findall(line):
            if run not in fragments:
                fragments.append(run)
    return fragments


def _map_ranges_to_clean(src: str, dst: str, ranges: Sequence[Tuple[int, int]]):
    """把 `src` 坐标系里的区间映射到 `dst` 坐标系。

    背景（必须理解，否则会删错正文）：`analyze_seams` 的偏移基准是
    「预清洗后、散点清扫前」的文本；而 `clean_single_file_v2` 的
    `exclude_ranges` 基准是它自己内部的 `text_for_clean`（散点清扫 + 两次
    强话术复检之后）。两者长度不同（实测 22267 行样本差 293 字符），
    直接把前者的偏移喂给后者会**恢复错位置**。

    由于后者只是在前者基础上「删字符/删行」得到的（无插入、无改写），
    后者必为前者的子序列，用一个双指针线性对齐即可精确换算。
    只记录被请求的那些下标，不建全量映射表（省内存）。
    """
    if not src or not dst or not ranges:
        return []
    if src == dst:
        return [(int(s), int(e)) for s, e in ranges]

    wanted = set()
    for start, end in ranges:
        wanted.add(int(start))
        wanted.add(int(end) - 1)
    if not wanted:
        return []

    found: Dict[int, int] = {}
    i = 0
    j = 0
    n_src = len(src)
    n_dst = len(dst)
    need = len(wanted)
    while i < n_src and j < n_dst and len(found) < need:
        if src[i] == dst[j]:
            if i in wanted:
                found[i] = j
            i += 1
            j += 1
        else:
            i += 1

    mapped: List[Tuple[int, int]] = []
    for start, end in ranges:
        start = int(start)
        end = int(end)
        m_start = found.get(start)
        m_end = found.get(end - 1)
        if m_start is None or m_end is None or m_end < m_start:
            continue
        mapped.append((m_start, m_end + 1))
    return mapped


class _HeartBeat:
    """给没有进度回调的引擎函数提供一个「看起来在动」的伪进度。

    用法::

        with _HeartBeat(lambda pct, msg: ...):
            res = engine_call()

    每 1.2s 把百分比往上推一点，上限 90，退出时停表。真进度回调会覆盖它。
    """

    def __init__(self, emit: Callable[[int, str], None], ceiling: int = 90) -> None:
        self._emit = emit
        self._ceiling = ceiling
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._percent = 3

    def __enter__(self) -> '_HeartBeat':
        def run() -> None:
            while not self._stop.wait(1.2):
                if self._stop.is_set():
                    break
                self._percent = min(self._ceiling, self._percent + 3)
                try:
                    self._emit(self._percent, '处理中…')
                except Exception:
                    break

        self._thread = threading.Thread(target=run, name='aux-heartbeat', daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc_info: Any) -> bool:
        self._stop.set()
        return False


class AuxTasks:
    """后台辅助任务注册表。

    约束：
      * 同一时刻只允许 1 个任务运行（避免两个 5 万行清洗抢 CPU）；
      * 结果留在内存里，最多保留 `MAX_AUX_TASKS` 个，超出淘汰最旧的；
      * 所有状态字段的读写都在 `self._lock` 内完成。
    """

    KIND_LABELS: Dict[str, str] = {
        'review': '删除分析',
        'review_clean': '按选择清洗',
        'seam': '断缝扫描',
        'seam_apply': '断缝重清洗',
        'names': '人名扫描',
        'words': '正文词扫描',
        'dedup': '查重扫描',
        'versions': '版本对比',
    }

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._tasks: Dict[str, Dict[str, Any]] = {}
        self._order: List[str] = []
        self._seq: int = 0
        self._active: str = ''

    # -- 生命周期 ---------------------------------------------------------

    def reserve(self, kind: str) -> Dict[str, Any]:
        """登记一个新任务（不启动线程）。忙时返回 ok=False。"""
        with self._lock:
            if self._active:
                running = self._tasks.get(self._active)
                if running is not None and running.get('running'):
                    label = self.KIND_LABELS.get(running['kind'], '分析')
                    return {'ok': False, 'msg': f'已有{label}任务在运行', 'task_id': ''}
                self._active = ''
            self._seq += 1
            task_id = f'{kind}-{self._seq}'
            self._tasks[task_id] = {
                'id': task_id,
                'kind': kind,
                'kind_label': self.KIND_LABELS.get(kind, '分析'),
                'running': True,
                'percent': 0,
                'stage': 'start',
                'msg': '准备中…',
                'error': '',
                'result': None,
                'started_at': time.time(),
                'cancel': False,
            }
            self._order.append(task_id)
            self._active = task_id
            self._evict_locked()
            return {'ok': True, 'task_id': task_id}

    def launch(self, task_id: str, worker: Callable[[str], None]) -> None:
        """在后台线程里跑 `worker(task_id)`。"""
        thread = threading.Thread(
            target=self._run_worker, args=(task_id, worker),
            name=f'aux-{task_id}', daemon=True)
        thread.start()

    def _run_worker(self, task_id: str, worker: Callable[[str], None]) -> None:
        try:
            worker(task_id)
        except Exception as exc:  # worker 内部兜底，绝不把异常抛到线程外
            self.finish(task_id, error=f'{type(exc).__name__}: {exc}')
            if os.environ.get('NCSTUDIO_DEBUG'):
                traceback.print_exc()

    def progress(self, task_id: str, stage: str, percent: Any, msg: str) -> None:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None or not task.get('running'):
                return
            task['stage'] = str(stage or '')
            task['percent'] = _clamp(_safe_int(percent, 0), 0, 100)
            task['msg'] = str(msg or '')

    def finish(self, task_id: str, result: Any = None, error: str = '') -> None:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                return
            task['running'] = False
            task['percent'] = 100 if not error else task.get('percent', 0)
            task['error'] = str(error or '')
            task['result'] = result
            if error:
                task['msg'] = f'失败：{error}'
                task['stage'] = 'error'
            else:
                task['msg'] = '完成'
                task['stage'] = 'done'
            if self._active == task_id:
                self._active = ''

    def cancelled(self, task_id: str) -> bool:
        with self._lock:
            task = self._tasks.get(task_id)
            return bool(task and task.get('cancel'))

    def request_cancel(self, task_id: str) -> bool:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None or not task.get('running'):
                return False
            task['cancel'] = True
            task['msg'] = '正在取消…'
            return True

    # -- 查询 -------------------------------------------------------------

    def get(self, task_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            task = self._tasks.get(task_id)
            return dict(task) if task is not None else None

    def result_of(self, task_id: str) -> Any:
        with self._lock:
            task = self._tasks.get(task_id)
            return None if task is None else task.get('result')

    def find_latest(self, kind: str, path: str) -> Optional[str]:
        """按「种类 + 源文件」找最近一个任务 id（供同步清洗复用分析结果）。"""
        with self._lock:
            for task_id in reversed(self._order):
                task = self._tasks.get(task_id)
                if task is None or task.get('kind') != kind:
                    continue
                result = task.get('result')
                if isinstance(result, dict) and result.get('path') == path:
                    return task_id
            return None

    def active_id(self) -> str:
        """当前正在运行的任务 id（没有则为空串）。"""
        with self._lock:
            task = self._tasks.get(self._active)
            if task is not None and task.get('running'):
                return self._active
            return ''

    def state(self, task_id: str) -> Dict[str, Any]:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                return {'ok': False, 'msg': '任务不存在', 'kind': '', 'running': False,
                        'percent': 0, 'stage': '', 'error': ''}
            return {
                'ok': True,
                'id': task['id'],
                'kind': task['kind'],
                'kind_label': task['kind_label'],
                'running': bool(task['running']),
                'percent': int(task.get('percent', 0)),
                'stage': task.get('stage', ''),
                'msg': task.get('msg', ''),
                'error': task.get('error', ''),
                'elapsed': round(time.time() - task.get('started_at', time.time()), 2),
            }

    def _evict_locked(self) -> None:
        while len(self._order) > MAX_AUX_TASKS:
            victim = ''
            for task_id in self._order:
                if task_id == self._active:
                    continue
                record = self._tasks.get(task_id)
                if record is None:
                    victim = task_id
                    break
                if record.get('running'):
                    continue
                victim = task_id
                break
            if not victim:
                return
            self._order.remove(victim)
            self._tasks.pop(victim, None)


# ---------------------------------------------------------------------------
# 2.6 扫描词表（移植自旧版 gui_app.py，仅剥掉 Tkinter 部分）
# ---------------------------------------------------------------------------

# 人名扫描的「功能字」集合：整词全部由这些字构成 → 不是人名/专名。
_NAME_FUNC_CHARS = frozenset(
    '的了是在不就都一这和有会能要让给对从说想看透过来自去'
    '很太更最但而或与及并又再只还才已曾将正使用被把等于其'
    '之所以为因果若虽个你我他她它们中上下前后左右'
    '着带种像些话出真人点头笑听走回往现面当被问起叫手身'
    '眼里脸心头边口时后间意思样点物东西事情办做法样给吃'
    '想觉得以为没们吧呢啊哦嗯啥怎么什么如何哪那这里那儿'
    '正已经将要可以应该必须能够需要得所样被让我是')

# 扫描常用词的「强虚词」集合：整词全是这些字 → 语义太弱，不适合当保护词。
_FUNC_SET = frozenset(
    '的了是在不就都一这和有会能要让给对从说想看透过来自去'
    '很太更最但而或与及并又再只还才已曾将正使用被把等于其'
    '之所以为因果若虽个你我他她它们中上下前后左右'
    '着带种像些话出真人点头笑听走回往现面当被问起叫手身'
    '眼里脸心头边口时后间意思样点物东西事情办做法样给吃'
    '想觉得以为没们吧呢啊哦嗯啥怎么什么如何哪那这里那儿'
    '正已经将要可以应该必须能够需要得所样被让我是')

# 扫描常用词的「弱虚词」集合：整词过半是这些字 → 降级为普通词。
_FUNC_WEAK = frozenset(
    '地得都也很还又再才只就被让把将要能会可以需要因为所以如果那么怎么什么'
    '这那这这那那这里那里这边那边们个一次一起有些一些很多不多很少大多多半几乎'
    '于是然后接着接着跟着随之同时一边一方面的时候的话的地方的事的人的时间')

# 题材高价值词表（演出/艺能/名物）：命中即归入「高价值」组，默认勾选保护。
_HIGH_VALUE_WORDS = frozenset("""
    演出 表演 舞台 观众 乐队 音乐 歌曲 歌声 旋律 和弦 节奏 歌词 专辑 单曲 巡演
    演唱会 音乐会 练习 排练 彩排 乐器 吉他 贝斯 贝司 鼓手 键盘 钢琴 话筒 麦克风
    音箱 音响 灯光 灯光师 舞台灯光 效果器 调音 伴奏 演奏 主唱 吉他手 贝斯手
    键盘手 经纪人 制作人 编曲 作曲 作词 编舞 偶像 事务所 签约 合同 出道 舞台剧
    掌声 安可 应援 歌迷 粉丝 原创 翻唱 主打歌 人气 热度 首秀 死忠 应援物
    """.split()) | {'舞台', '贝斯'}


def _word_is_weak(word: str) -> bool:
    """语义太弱的词（全虚词，或过半是弱虚字）不适合做保护词。"""
    if not word:
        return True
    if all(ch in _FUNC_SET for ch in word):
        return True
    return sum(1 for ch in word if ch in _FUNC_WEAK) > len(word) // 2


# ---------------------------------------------------------------------------
# 3. JS API
# ---------------------------------------------------------------------------


class Api:
    """暴露给前端 `window.pywebview.api` 的全部方法。

    所有方法必须永不抛异常给 JS：内部 try/except 后返回 {'ok': False, 'msg': ...}。
    """

    def __init__(self) -> None:
        self._window: Any = None
        self._is_maximized: bool = False
        self._normal_bounds: Optional[Tuple[int, int, int, int]] = None
        self._theme: str = 'light'
        self._lock = threading.RLock()
        self._db_lock = threading.RLock()
        self._db: Any = None

        # 后台辅助任务注册表（删除复核 / 断缝 / 扫描共用）
        self._aux = AuxTasks()

        # 复核结果的独立缓存：AuxTasks 只保留最近 3 个任务，而用户在复核页会
        # 反复「改勾选 → 重新清洗」（每次都 reserve 一个新任务），最初的分析任务
        # 很快被挤掉。这里按 task_id 与 path 双索引长期保存，最多 8 本（LRU）。
        self._review_cache: Dict[str, Dict[str, Any]] = {}
        self._review_by_path: 'collections.OrderedDict[str, str]' = collections.OrderedDict()
        self._review_lock = threading.RLock()

        # 断缝扫描结果同理由独立缓存兜底（同一次复核里反复「改勾选 → 重清洗」
        # 会不断 reserve 新任务，把最初的 seam_scan 任务挤出 AuxTasks 窗口）。
        self._seam_cache: Dict[str, Dict[str, Any]] = {}
        self._seam_by_path: 'collections.OrderedDict[str, str]' = collections.OrderedDict()
        self._seam_lock = threading.RLock()

        # 队列（master list，UI 上的顺序即此顺序）
        self._items: List[Dict[str, Any]] = []
        # 日志环形缓冲
        self._log: List[Dict[str, Any]] = []
        self._log_seq: int = 0
        # 运行状态
        self._running: bool = False
        self._cancel: bool = False
        self._current_index: int = -1
        self._thread: Optional[threading.Thread] = None
        self._run_started_at: float = 0.0
        self._summary: Dict[str, Any] = self._empty_summary()

    # -- 内部工具 ---------------------------------------------------------

    @staticmethod
    def _empty_summary() -> Dict[str, Any]:
        return {
            'files': 0,
            'lines_in': 0,
            'lines_out': 0,
            'removed': 0,
            'elapsed': 0.0,
            'last_out_dir': '',
        }

    def _log_line(self, level: str, msg: str) -> None:
        """线程安全地追加一条日志。"""
        with self._lock:
            self._log_seq += 1
            self._log.append({
                'seq': self._log_seq,
                't': _human_now(),
                'level': level,
                'msg': str(msg),
            })
            if len(self._log) > MAX_LOG_ENTRIES:
                del self._log[:len(self._log) - MAX_LOG_ENTRIES]

    def _ensure_db(self) -> Any:
        """单例广告字词库；首次使用时从 data/ad_word_db.json 载入。

        打包态下随包的种子库在 RES_DIR/data（_MEIPASS 内、只读），
        而运行时持久化位置是 APP_DIR/data。首次运行把种子**复制**过去，
        避免退化成「只有代码内置预设」的空库（实测会从 314 字掉到 130 字）。
        """
        with self._db_lock:
            if self._db is not None:
                return self._db
            eng = _engine()
            db = eng['AdWordDB']()
            try:
                DATA_DIR.mkdir(parents=True, exist_ok=True)
            except Exception:
                pass

            seed_path = RES_DIR / 'data' / 'ad_word_db.json'
            try:
                if not DB_PATH.exists():
                    if seed_path.exists() and seed_path.resolve() != DB_PATH.resolve():
                        import shutil

                        shutil.copyfile(seed_path, DB_PATH)
                        self._log_line('info', f'已从随包种子初始化词库：{DB_PATH}')
                    else:
                        db.save_to_file(str(DB_PATH))
                        self._log_line('info', f'已创建词库：{DB_PATH}')
                db.load_from_file(str(DB_PATH))
            except Exception as exc:  # 损坏则先备份旧文件，再退回内置预设防静默覆盖丢失用户词
                if DB_PATH.exists():
                    try:
                        import shutil

                        corrupt_bak = DB_PATH.with_name(
                            f'{DB_PATH.name}.corrupt_{int(time.time())}')
                        shutil.copy2(DB_PATH, corrupt_bak)
                        self._log_line('warn', f'损坏词库已备份至：{corrupt_bak}')
                    except Exception:
                        pass
                self._log_line('warn', f'词库载入失败，使用内置预设：{exc}')
            self._db = db
            return db

    # -- 窗口绑定与沉浸式窗口控制 -----------------------------------------

    # 5 套主题对应的窗口背景与 Win11 DWM 边框色（COLORREF = 0x00BBGGRR）
    _THEME_CHROME: Dict[str, Tuple[str, int, int]] = {
        'light': ('#FAFAFA', 0x00E7E4E4, 0),
        'dark': ('#09090B', 0x002A2727, 1),
        'paper': ('#F5F4EF', 0x00D3DDDF, 0),
        'slate': ('#0F172A', 0x004F392B, 1),
        'graphite': ('#101413', 0x002C3027, 1),
    }

    _RESIZE_HT: Dict[str, int] = {
        'w': 10, 'e': 11, 'n': 12, 'nw': 13,
        'ne': 14, 's': 15, 'sw': 16, 'se': 17,
    }

    def attach_window(self, window: Any) -> None:
        self._window = window
        try:
            window.events.shown += lambda: self._apply_window_chrome(self._theme)
        except Exception:
            pass

    def _win_form(self) -> Any:
        """获取底层 WinForms BrowserForm（仅 Windows 桌面运行态可用）。"""
        if self._window is None:
            return None
        try:
            from webview.platforms import winforms
            return winforms.BrowserView.instances.get(self._window.uid)
        except Exception:
            return None

    def _apply_window_chrome(self, theme: str) -> None:
        """同步 Win11 圆角、暗色模式、1px 外边框色与窗口底色。"""
        form = self._win_form()
        if form is None:
            return
        bg_hex, border_ref, dark_flag = self._THEME_CHROME.get(
            theme, self._THEME_CHROME['light'])
        try:
            import ctypes
            hwnd = int(form.Handle.ToInt64())
            dwm = ctypes.windll.dwmapi
            # DWMWA_USE_IMMERSIVE_DARK_MODE (20)
            v_dark = ctypes.c_int(dark_flag)
            dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(v_dark), 4)
            # DWMWA_WINDOW_CORNER_PREFERENCE (33): 2=ROUND, 1=DONOTROUND (最大化时贴边)
            v_corner = ctypes.c_int(1 if self._is_maximized else 2)
            dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(v_corner), 4)
            # DWMWA_BORDER_COLOR (34): 同步主题边框色，彻底融入
            v_border = ctypes.c_uint32(border_ref)
            dwm.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(v_border), 4)
        except Exception:
            pass
        try:
            from System import Action
            from System.Drawing import ColorTranslator

            def _set_bg() -> None:
                try:
                    form.BackColor = ColorTranslator.FromHtml(bg_hex)
                except Exception:
                    pass

            form.BeginInvoke(Action(_set_bg))
        except Exception:
            pass

    def win_set_theme(self, theme: str = 'light') -> Dict[str, Any]:
        """前端切换主题时同步系统窗口边框与底色。"""
        try:
            t = str(theme or 'light')
            if t not in self._THEME_CHROME:
                t = 'light'
            self._theme = t
            self._apply_window_chrome(t)
            return {'ok': True, 'theme': t}
        except Exception as exc:
            return {'ok': False, 'msg': str(exc)}

    def win_minimize(self) -> Dict[str, Any]:
        """最小化窗口。"""
        try:
            if self._window is None:
                return {'ok': False, 'msg': '窗口未就绪'}
            self._window.minimize()
            return {'ok': True}
        except Exception as exc:
            return {'ok': False, 'msg': str(exc)}

    def win_toggle_maximize(self) -> Dict[str, Any]:
        """切换最大化/还原（严格适配当前显示器工作区，绝不遮挡任务栏）。"""
        try:
            if self._window is None:
                return {'ok': False, 'msg': '窗口未就绪', 'maximized': False}
            form = self._win_form()
            if form is None:
                if self._is_maximized:
                    self._window.restore()
                    self._is_maximized = False
                else:
                    self._window.maximize()
                    self._is_maximized = True
                return {'ok': True, 'maximized': self._is_maximized}

            from System import Action
            from System.Drawing import Rectangle
            from System.Windows.Forms import Screen

            def _toggle() -> None:
                if not self._is_maximized:
                    self._normal_bounds = (
                        int(form.Left), int(form.Top),
                        int(form.Width), int(form.Height),
                    )
                    wa = Screen.FromHandle(form.Handle).WorkingArea
                    form.Bounds = Rectangle(wa.X, wa.Y, wa.Width, wa.Height)
                    self._is_maximized = True
                else:
                    if self._normal_bounds:
                        x, y, w, h = self._normal_bounds
                        form.Bounds = Rectangle(x, y, w, h)
                    else:
                        form.WindowState = form.WindowState.Normal
                    self._is_maximized = False

            form.Invoke(Action(_toggle))
            self._apply_window_chrome(self._theme)
            return {'ok': True, 'maximized': self._is_maximized}
        except Exception as exc:
            return {'ok': False, 'msg': str(exc), 'maximized': self._is_maximized}

    def win_start_resize(self, edge: str = 'se') -> Dict[str, Any]:
        """触发原生 Windows 8 向边缘/角落拖拽缩放（无边框窗口专用）。"""
        try:
            if self._is_maximized:
                return {'ok': False, 'msg': '最大化状态不可拖拽缩放'}
            ht = self._RESIZE_HT.get(str(edge or '').lower())
            if not ht:
                return {'ok': False, 'msg': '无效缩放方向'}
            form = self._win_form()
            if form is None:
                return {'ok': False, 'msg': '窗口未就绪'}
            import ctypes
            from System import Action

            def _do_resize() -> None:
                try:
                    hwnd = int(form.Handle.ToInt64())
                    ctypes.windll.user32.ReleaseCapture()
                    ctypes.windll.user32.SendMessageW(hwnd, 0x00A1, ht, 0)
                except Exception:
                    pass

            form.BeginInvoke(Action(_do_resize))
            return {'ok': True}
        except Exception as exc:
            return {'ok': False, 'msg': str(exc)}

    def win_close(self) -> Dict[str, Any]:
        """关闭窗口。"""
        try:
            if self._window is None:
                return {'ok': False, 'msg': '窗口未就绪'}
            self._window.destroy()
            return {'ok': True}
        except Exception as exc:
            return {'ok': False, 'msg': str(exc)}

    # -- 文件选择 ---------------------------------------------------------

    def pick_files(self) -> Dict[str, Any]:
        """打开多选文件对话框，返回绝对路径列表。"""
        try:
            if self._window is None:
                return {'ok': False, 'msg': '窗口未就绪', 'paths': []}
            import webview  # 延迟导入，避免 selftest 时触碰 GUI 依赖

            result = self._window.create_file_dialog(
                webview.OPEN_DIALOG,
                allow_multiple=True,
                file_types=('文本文件 (*.txt)', '所有文件 (*.*)'),
            )
            if not result:
                return {'ok': True, 'paths': []}
            if isinstance(result, str):
                paths = [result]
            else:
                paths = [str(p) for p in result]
            return {'ok': True, 'paths': paths}
        except Exception as exc:
            return {'ok': False, 'msg': str(exc), 'paths': []}

    def pick_folder(self) -> Dict[str, Any]:
        """打开文件夹选择对话框，返回单个路径字符串。"""
        try:
            if self._window is None:
                return {'ok': False, 'msg': '窗口未就绪', 'path': ''}
            import webview

            result = self._window.create_file_dialog(webview.FOLDER_DIALOG)
            if not result:
                return {'ok': True, 'path': ''}
            if isinstance(result, str):
                return {'ok': True, 'path': result}
            return {'ok': True, 'path': str(result[0])}
        except Exception as exc:
            return {'ok': False, 'msg': str(exc), 'path': ''}

    def scan_folder(self, path: str) -> Dict[str, Any]:
        """递归扫描目录下的 *.txt（最多 500 个）。"""
        try:
            root = Path(path)
            if not root.exists() or not root.is_dir():
                return {'ok': False, 'msg': '目录不存在', 'files': []}
            found: List[Dict[str, Any]] = []
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames.sort()
                for filename in sorted(filenames):
                    if not filename.lower().endswith('.txt'):
                        continue
                    full = os.path.join(dirpath, filename)
                    try:
                        size = os.path.getsize(full)
                    except OSError:
                        continue
                    found.append({'path': full, 'name': filename, 'size': int(size)})
                    if len(found) >= MAX_QUEUE_SCAN:
                        return {'ok': True, 'files': found, 'truncated': True}
            return {'ok': True, 'files': found, 'truncated': False}
        except Exception as exc:
            return {'ok': False, 'msg': str(exc), 'files': []}

    def add_paths(self, paths: List[str]) -> Dict[str, Any]:
        """把路径加入队列（规范化 + 去重 + 过滤），返回新增条目。"""
        try:
            if not paths:
                return {'ok': True, 'items': [], 'rejected': 0}
            with self._lock:
                existing = {it['id'] for it in self._items}
                added: List[Dict[str, Any]] = []
                rejected = 0
                for raw in paths:
                    item = _make_item(str(raw))
                    if item is None:
                        rejected += 1
                        continue
                    if item['id'] in existing:
                        continue
                    item.update({
                        'status': 'pending',
                        'percent': 0,
                        'lines_in': 0,
                        'lines_out': 0,
                        'removed': 0,
                        'elapsed': 0.0,
                        'out_path': '',
                        'error': '',
                    })
                    self._items.append(item)
                    existing.add(item['id'])
                    added.append(dict(item))
            return {'ok': True, 'items': added, 'rejected': rejected}
        except Exception as exc:
            return {'ok': False, 'msg': str(exc), 'items': [], 'rejected': 0}

    def remove_items(self, ids: List[str]) -> Dict[str, Any]:
        """从队列移除条目（保持前后端状态一致）。运行期间整体拒绝。"""
        try:
            wanted = set(ids or [])
            with self._lock:
                if self._running:
                    return {'ok': False, 'msg': '任务运行中，无法移除文件', 'removed': []}
                kept: List[Dict[str, Any]] = []
                removed: List[str] = []
                for item in self._items:
                    if item['id'] in wanted:
                        removed.append(item['id'])
                        continue
                    kept.append(item)
                self._items = kept
            return {'ok': True, 'removed': removed}
        except Exception as exc:
            return {'ok': False, 'msg': str(exc), 'removed': []}

    def clear_items(self) -> Dict[str, Any]:
        """清空队列（运行中拒绝）。"""
        try:
            with self._lock:
                if self._running:
                    return {'ok': False, 'msg': '任务运行中，无法清空队列'}
                self._items = []
            return {'ok': True}
        except Exception as exc:
            return {'ok': False, 'msg': str(exc)}

    # -- 任务控制 ---------------------------------------------------------

    def start(self, job_options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """启动清洗队列（后台线程）；已在运行则拒绝。"""
        try:
            options = job_options or {}
            with self._lock:
                if self._running:
                    return {'ok': False, 'msg': '已有任务在运行'}
                active_aux = self._aux.active_id()
                if active_aux:
                    st = self._aux.state(active_aux)
                    if st.get('running') and st.get('kind') in (
                            'review', 'review_clean', 'seam', 'seam_apply'):
                        return {'ok': False,
                                'msg': f'已有{st.get("kind_label", "分析")}任务在运行，请稍候'}

                ids = options.get('ids') or []
                wanted = set(ids)
                targets = [it for it in self._items
                           if (not wanted or it['id'] in wanted)]
                if not targets:
                    return {'ok': False, 'msg': '队列为空，请先添加文件'}

                same_dir = bool(options.get('same_dir', True))
                outdir = str(options.get('outdir') or '').strip()
                if not same_dir:
                    if not outdir:
                        return {'ok': False, 'msg': '请先选择输出目录'}
                    try:
                        os.makedirs(outdir, exist_ok=True)
                    except Exception as exc:
                        return {'ok': False, 'msg': f'输出目录不可用：{exc}'}

                settings = {
                    'same_dir': same_dir,
                    'outdir': outdir,
                    'min_cluster': _clamp(_safe_int(options.get('min_cluster'), 5), 3, 10),
                    'first_char': bool(options.get('first_char', False)),
                    'toc': bool(options.get('toc', True)),
                    # 【v1.55/任务 #6】纯符号/省略号分隔行清理，默认关
                    'symbol_lines': bool(options.get('symbol_lines', False)),
                }

                # 重置被选中的条目
                for item in targets:
                    item.update({
                        'status': 'pending',
                        'percent': 0,
                        'lines_in': 0,
                        'lines_out': 0,
                        'removed': 0,
                        'elapsed': 0.0,
                        'out_path': '',
                        'error': '',
                    })

                self._running = True
                self._cancel = False
                self._current_index = -1
                self._run_started_at = time.time()
                self._summary = self._empty_summary()

                self._thread = threading.Thread(
                    target=self._run_queue,
                    args=(list(targets), dict(settings)),
                    name='novel-cleaner-worker',
                    daemon=True,
                )
                self._thread.start()
                count = len(targets)
            self._log_line('info', f'开始处理 {count} 个文件')
            return {'ok': True, 'msg': f'已开始，共 {count} 个文件'}
        except Exception as exc:
            with self._lock:
                self._running = False
            return {'ok': False, 'msg': str(exc)}

    def cancel(self) -> Dict[str, Any]:
        """请求取消：置标志位，当前文件跑完后不再继续（不强杀线程）。"""
        try:
            with self._lock:
                if not self._running:
                    return {'ok': False, 'msg': '当前没有运行中的任务'}
                self._cancel = True
            self._log_line('warn', '已请求取消：当前文件处理完后停止')
            return {'ok': True, 'msg': '正在取消…'}
        except Exception as exc:
            return {'ok': False, 'msg': str(exc)}

    # -- 后台工作线程 -----------------------------------------------------

    def _run_queue(self, targets: List[Dict[str, Any]], settings: Dict[str, Any]) -> None:
        """逐个清洗；引擎同步阻塞，故全程独占本线程。"""
        summary = {'files': 0, 'lines_in': 0, 'lines_out': 0, 'removed': 0,
                   'elapsed': 0.0, 'last_out_dir': ''}
        try:
            eng = _engine()
            db = self._ensure_db()
            clean_fn = eng['clean']
            total = len(targets)

            for index, item in enumerate(targets):
                with self._lock:
                    if self._cancel:
                        item['status'] = 'skipped'
                        item['percent'] = 0
                        self._current_index = index
                        continue
                    self._current_index = index
                    item['status'] = 'running'
                    item['percent'] = 0
                name = item['name']
                self._log_line('info', f'[{index + 1}/{total}] {name}')

                started = time.time()
                try:
                    outdir = item['dir'] if settings['same_dir'] else settings['outdir']
                    os.makedirs(outdir, exist_ok=True)
                    base_name = Path(item['name']).stem
                    out_path = _unique_output_path(outdir, base_name)

                    last_stage = {'value': ''}

                    def _on_progress(stage: str, percent: Any, msg: str,
                                     _item: Dict[str, Any] = item,
                                     _last: Dict[str, str] = last_stage,
                                     _name: str = name) -> None:
                        """引擎进度回调：只写 dict 字段，绝不触碰 webview。"""
                        try:
                            pct = _clamp(_safe_int(percent, 0), 0, 100)
                        except Exception:
                            pct = 0
                        with self._lock:
                            if _item['status'] == 'running':
                                _item['percent'] = pct
                        if stage != _last['value']:
                            _last['value'] = stage
                            if stage not in ('done',):
                                self._log_line('info', f'  ↳ {msg}')

                    with _ENGINE_EXEC_LOCK:
                        result = clean_fn(
                            item['path'],
                            out_path,
                            ad_db=db,
                            enable_first_char_ad=settings['first_char'],
                            enable_paragraph_check=False,
                            min_ad_cluster=settings['min_cluster'],
                            progress_callback=_on_progress,
                            enable_toc_reorder=settings['toc'],
                            enable_scatter_sweep=True,
                            enable_symbol_line_clean=settings['symbol_lines'],
                        )

                    lines_in = _safe_int(result.get('lines_in'), 0)
                    lines_out = _safe_int(result.get('lines_out'), 0)
                    removed = max(0, lines_in - lines_out)
                    elapsed = round(time.time() - started, 2)

                    with self._lock:
                        item.update({
                            'status': 'done',
                            'percent': 100,
                            'lines_in': lines_in,
                            'lines_out': lines_out,
                            'removed': removed,
                            'elapsed': elapsed,
                            'out_path': out_path,
                            'error': '',
                        })
                        summary['files'] += 1
                        summary['lines_in'] += lines_in
                        summary['lines_out'] += lines_out
                        summary['removed'] += removed
                        # 「打开输出目录」按钮的落点：最后一个成功产物的目录
                        summary['last_out_dir'] = os.path.dirname(out_path)
                        summary['elapsed'] = round(time.time() - self._run_started_at, 2)
                        self._summary = dict(summary)

                    self._log_line(
                        'ok',
                        f'  完成：{lines_in} → {lines_out} 行（删除 {removed} 行，{elapsed}s）')
                except Exception as exc:
                    elapsed = round(time.time() - started, 2)
                    detail = f'{type(exc).__name__}: {exc}'
                    with self._lock:
                        item.update({
                            'status': 'error',
                            'percent': 100,
                            'elapsed': elapsed,
                            'error': detail,
                        })
                        summary['elapsed'] = round(time.time() - self._run_started_at, 2)
                    self._log_line('error', f'  失败：{detail}')
                    if os.environ.get('NCSTUDIO_DEBUG'):
                        traceback.print_exc()
        except Exception as exc:  # 引擎导入失败等致命错误
            self._log_line('error', f'任务异常终止：{type(exc).__name__}: {exc}')
            if os.environ.get('NCSTUDIO_DEBUG'):
                traceback.print_exc()
        finally:
            with self._lock:
                cancelled = self._cancel
                for item in targets:
                    if item['status'] == 'pending':
                        item['status'] = 'skipped'
                self._running = False
                self._cancel = False
                self._current_index = -1
                summary['elapsed'] = round(
                    time.time() - self._run_started_at, 2) if self._run_started_at else 0.0
                self._summary = dict(summary)
            if cancelled:
                self._log_line('warn', '任务已取消')
            self._log_line(
                'ok' if summary['files'] else 'info',
                f'队列结束：成功 {summary["files"]} 个，共删除 {summary["removed"]} 行，'
                f'耗时 {summary["elapsed"]}s')

    # -- 复核：删除预览（P0-1） -------------------------------------------

    def _copy_db(self) -> Any:
        """复制一份**不落盘**的词库副本，供人工筛选「保留」与并发只读分析使用。

        通过 `_disable_disk_save = True` 同时禁用 `save_to_file` 与引擎 `_learn_ad_chars`
        落盘，保证预览/复核/自检绝不会改写生产 `ad_word_db.json`。
        """
        eng = _engine()
        tmp_db = eng['AdWordDB']()
        payload: Optional[Dict[str, Any]] = None
        try:
            with self._db_lock:
                payload = self._ensure_db().to_dict()
        except Exception:
            payload = None
        if payload is not None:
            scratch: Optional[Path] = None
            try:
                TMP_DIR.mkdir(parents=True, exist_ok=True)
                scratch = TMP_DIR / f'.dbcopy_{os.getpid()}_{threading.get_ident()}.json'
                with open(scratch, 'w', encoding='utf-8') as handle:
                    json.dump(payload, handle, ensure_ascii=False)
                tmp_db.load_from_file(str(scratch))
            except Exception:
                pass
            finally:
                if scratch is not None:
                    try:
                        scratch.unlink()
                    except OSError:
                        pass
        try:
            tmp_db._disable_disk_save = True  # type: ignore[attr-defined]
            tmp_db.save_to_file = lambda *a, **k: None  # type: ignore[assignment]
        except Exception:
            pass
        return tmp_db

    def _make_progress(self, task_id: str) -> Callable[[str, Any, str], None]:
        def _cb(stage: str, percent: Any, msg: str) -> None:
            self._aux.progress(task_id, stage, percent, msg)

        return _cb

    # -- 复核结果缓存 -----------------------------------------------------

    def _cache_review(self, task_id: str, payload: Dict[str, Any]) -> None:
        """把分析结果写进独立缓存（不受 AuxTasks 淘汰影响；同书重扫时释放旧快照防内存泄漏）。"""
        with self._review_lock:
            tid = str(task_id or '')
            path = str(payload.get('path') or '')
            if path:
                prev_tid = self._review_by_path.pop(path, '')
                if prev_tid and prev_tid != tid and prev_tid not in self._review_by_path.values():
                    self._review_cache.pop(prev_tid, None)
                self._review_by_path[path] = tid
            if tid:
                self._review_cache[tid] = payload
            # 真 LRU：最多保留 8 本
            while len(self._review_by_path) > 8:
                _, old_tid = self._review_by_path.popitem(last=False)
                if old_tid and old_tid not in self._review_by_path.values():
                    self._review_cache.pop(old_tid, None)

    def _review_payload(self, task_id: str = '',
                        path: str = '') -> Optional[Dict[str, Any]]:
        """取复核结果：先 AuxTasks，再独立缓存（按 task_id，再按 path）。"""
        tid = str(task_id or '')
        if tid:
            payload = self._aux.result_of(tid)
            if isinstance(payload, dict):
                return payload
            with self._review_lock:
                payload = self._review_cache.get(tid)
                if isinstance(payload, dict):
                    p = str(payload.get('path') or '')
                    if p in self._review_by_path:
                        self._review_by_path.move_to_end(p)
                    return payload
        if path:
            with self._review_lock:
                cached_tid = self._review_by_path.get(path, '')
                payload = self._review_cache.get(cached_tid) if cached_tid else None
                if isinstance(payload, dict):
                    self._review_by_path.move_to_end(path)
                    return payload
        return None

    def _cache_seam(self, task_id: str, payload: Dict[str, Any]) -> None:
        """把断缝扫描结果写进独立缓存（同书重扫时释放旧快照防内存泄漏）。"""
        with self._seam_lock:
            tid = str(task_id or '')
            path = str(payload.get('path') or '')
            if path:
                prev_tid = self._seam_by_path.pop(path, '')
                if prev_tid and prev_tid != tid and prev_tid not in self._seam_by_path.values():
                    self._seam_cache.pop(prev_tid, None)
                self._seam_by_path[path] = tid
            if tid:
                self._seam_cache[tid] = payload
            while len(self._seam_by_path) > 8:
                _, old_tid = self._seam_by_path.popitem(last=False)
                if old_tid and old_tid not in self._seam_by_path.values():
                    self._seam_cache.pop(old_tid, None)

    def _seam_payload(self, task_id: str = '',
                      path: str = '') -> Optional[Dict[str, Any]]:
        """取断缝结果：先 AuxTasks，再独立缓存（按 task_id，再按 path）。"""
        tid = str(task_id or '')
        if tid:
            payload = self._aux.result_of(tid)
            if isinstance(payload, dict):
                return payload
            with self._seam_lock:
                payload = self._seam_cache.get(tid)
                if isinstance(payload, dict):
                    p = str(payload.get('path') or '')
                    if p in self._seam_by_path:
                        self._seam_by_path.move_to_end(p)
                    return payload
        if path:
            with self._seam_lock:
                cached_tid = self._seam_by_path.get(path, '')
                payload = self._seam_cache.get(cached_tid) if cached_tid else None
                if isinstance(payload, dict):
                    self._seam_by_path.move_to_end(path)
                    return payload
        return None

    def review_analyze(self, path: str, min_cluster: Any = 5,
                       symbol_lines: Any = False,
                       first_char: Any = False) -> Dict[str, Any]:
        """后台分析一本书的删除明细，供「删除复核」页逐条查看。"""
        try:
            item = _make_item(str(path or ''))
            if item is None:
                return {'ok': False, 'msg': '文件不存在或不是 .txt 文件', 'task_id': ''}
            if self._running:
                return {'ok': False, 'msg': '批量净化任务正在运行，请结束后再分析', 'task_id': ''}
            cluster = _clamp(_safe_int(min_cluster, 5), 3, 10)
            reserved = self._aux.reserve('review')
            if not reserved.get('ok'):
                return {'ok': False, 'msg': reserved.get('msg', ''), 'task_id': ''}
            task_id = str(reserved['task_id'])

            def worker(tid: str) -> None:
                self._aux.progress(tid, 'analyze', 2, '读取并分析全书…')
                eng = _engine()
                db = self._copy_db()

                def tick(percent: int, msg: str) -> None:
                    self._aux.progress(tid, 'analyze', percent, msg)

                with _HeartBeat(tick):
                    with _ENGINE_EXEC_LOCK:
                        result = eng['analyze'](
                            item['path'], db,
                            enable_first_char_ad=bool(first_char),
                            enable_paragraph_check=False,
                            min_ad_cluster=cluster,
                            enable_symbol_line_clean=bool(symbol_lines),
                        )
                if self._aux.cancelled(tid):
                    self._aux.finish(tid, error='已取消')
                    return

                preview = str(result.get('cleaned_preview') or '')
                preview_lines = preview.split('\n') if preview else []
                deletions = list(result.get('deletions') or [])
                flags: List[Dict[str, Any]] = []
                views: Dict[str, List[int]] = {
                    'all': [], 'suspicious': [], 'seam': [], 'cjk': []
                }

                # 自动接缝风险检测（零额外引擎耗时）：在删除分析同一次遍历里
                # 计算「删后两侧汉字在原书从未相邻」的接缝风险与删前/删后对照片段。
                n_prev = len(preview)
                cand_seams: List[str] = []
                excerpts: List[Tuple[str, str]] = []
                for deletion in deletions:
                    text = str(deletion.get('deleted_text') or '')
                    seam_bg = ''
                    before_ex = ''
                    after_ex = ''
                    cr = deletion.get('char_range')
                    if isinstance(cr, (list, tuple)) and len(cr) >= 2:
                        s_pos = _safe_int(cr[0], -1)
                        e_pos = _safe_int(cr[1], -1)
                        if 0 <= s_pos < e_pos <= n_prev:
                            ls = preview.rfind('\n', 0, s_pos) + 1
                            le = preview.find('\n', e_pos)
                            if le < 0:
                                le = n_prev
                            left_ctx = preview[max(ls, s_pos - 18):s_pos]
                            right_ctx = preview[e_pos:min(le, e_pos + 18)]
                            clip_del = _clip(text.replace('\n', ' '), 60)
                            before_ex = f'{left_ctx}【{clip_del}】{right_ctx}'
                            after_ex = f'{left_ctx}{right_ctx}'
                            if (s_pos > ls and e_pos < le
                                    and '\u4e00' <= preview[s_pos - 1] <= '\u9fff'
                                    and '\u4e00' <= preview[e_pos] <= '\u9fff'):
                                seam_bg = preview[s_pos - 1] + preview[e_pos]
                    if not before_ex:
                        ln_s = _safe_int(deletion.get('line_start'), -1)
                        ln_e = _safe_int(deletion.get('line_end'), -1)
                        if (ln_s == ln_e and 0 <= ln_s < len(preview_lines)
                                and text and '\n' not in text):
                            line_str = preview_lines[ln_s]
                            at = line_str.find(text)
                            if at >= 0:
                                end_at = at + len(text)
                                left_ctx = line_str[max(0, at - 18):at]
                                right_ctx = line_str[end_at:min(len(line_str), end_at + 18)]
                                before_ex = f'{left_ctx}【{_clip(text, 60)}】{right_ctx}'
                                after_ex = f'{left_ctx}{right_ctx}'
                                if (at > 0 and end_at < len(line_str)
                                        and '\u4e00' <= line_str[at - 1] <= '\u9fff'
                                        and '\u4e00' <= line_str[end_at] <= '\u9fff'):
                                    seam_bg = line_str[at - 1] + line_str[end_at]
                    cand_seams.append(seam_bg)
                    excerpts.append((before_ex, after_ex))

                uniq_seams = {bg for bg in cand_seams if bg}
                seam_freqs = {bg: preview.count(bg) for bg in uniq_seams} if uniq_seams else {}

                susp_priority: List[Tuple[int, int]] = []
                for idx, deletion in enumerate(deletions):
                    text = str(deletion.get('deleted_text') or '')
                    kind = str(deletion.get('type') or 'two_pass')
                    stripped = text.strip()
                    has_cjk = bool(_CJK_ANY_RE.search(text))
                    # 可恢复性：v1.53 起「整条 deleted_text 进词组白名单」即生效，
                    # 所以只需要 `len(strip) >= 2`；两类例外不可恢复：
                    #   · pre_clean —— 预清洗的整行结构判定（HTML/乱码行），发生在
                    #     词库比对之前，白名单在引擎层面无插嘴余地；
                    #   · 长度 < 2 的碎片 —— 词组白名单最小长度就是 2。
                    if kind == 'pre_clean':
                        restorable, reason = False, 'pre_clean'
                    elif len(stripped) < 2:
                        restorable, reason = False, 'too_short'
                    else:
                        restorable, reason = True, ''
                    seam_bg = cand_seams[idx]
                    seam_freq = seam_freqs.get(seam_bg, -1) if seam_bg else -1
                    seam_risk = bool(seam_bg and seam_freq == 0)
                    is_susp = _is_suspicious(text, db)
                    before_ex, after_ex = excerpts[idx]
                    flag = {
                        'has_cjk': has_cjk,
                        'cjk_len': _cjk_len(text),
                        'suspicious': is_susp,
                        'seam_risk': seam_risk,
                        'seam': seam_bg if seam_risk else '',
                        'seam_freq': seam_freq,
                        'before_excerpt': _clip(before_ex, 240),
                        'after_excerpt': _clip(after_ex, 240),
                        'restorable': restorable,
                        'reason': reason,
                    }
                    flags.append(flag)
                    views['all'].append(idx)
                    if seam_risk:
                        views['seam'].append(idx)
                    if is_susp or seam_risk:
                        prio = 0 if (is_susp and seam_risk) else (1 if is_susp else 2)
                        susp_priority.append((prio, idx))
                    if has_cjk:
                        views['cjk'].append(idx)

                susp_priority.sort()
                views['suspicious'] = [idx for _prio, idx in susp_priority]

                payload = {
                    'path': item['path'],
                    'name': item['name'],
                    'dir': item['dir'],
                    'min_cluster': cluster,
                    'total_lines': _safe_int(result.get('total_lines'), 0),
                    'deletions': deletions,
                    'flags': flags,
                    'views': views,
                    'lines': preview_lines,
                }
                self._aux.finish(tid, result=payload)
                self._cache_review(tid, payload)
                self._log_line(
                    'ok',
                    f'删除分析完成：{item["name"]} · {len(deletions)} 处待复核'
                    f'（疑似误删 {len(views["suspicious"])} 处，拼接可疑 {len(views["seam"])} 处）')

            self._aux.launch(task_id, worker)
            return {'ok': True, 'task_id': task_id}
        except Exception as exc:
            return {'ok': False, 'msg': f'{type(exc).__name__}: {exc}', 'task_id': ''}

    def review_result(self, task_id: str, offset: Any = 0, limit: Any = 0,
                      mode: str = 'all') -> Dict[str, Any]:
        """取删除清单（支持分页 server 端过滤，避免整本回传）。"""
        try:
            tid = str(task_id or '')
            state = self._aux.state(tid)
            payload = self._review_payload(tid)
            if not isinstance(payload, dict) and not state.get('ok'):
                return {'ok': False, 'msg': '任务不存在', 'items': [], 'counts': {},
                        'running': False}
            if not isinstance(payload, dict):
                if state.get('running'):
                    return {'ok': False, 'msg': '分析尚未完成', 'items': [],
                            'counts': {}, 'running': True}
                return {'ok': False, 'msg': state.get('error') or '没有可用的分析结果',
                        'items': [], 'counts': {}, 'running': False}

            deletions: List[Dict[str, Any]] = payload.get('deletions') or []
            flags: List[Dict[str, Any]] = payload.get('flags') or []
            views: Dict[str, List[int]] = payload.get('views') or {'all': []}
            key = str(mode or 'all')
            idx_list = views.get(key)
            if idx_list is None:
                idx_list = views.get('all', [])

            total = len(idx_list)
            start = _clamp(_safe_int(offset, 0), 0, total)
            take = _safe_int(limit, 0)
            end = total if take <= 0 else min(total, start + max(0, take))

            items: List[Dict[str, Any]] = []
            for pos in range(start, end):
                idx = idx_list[pos]
                deletion = deletions[idx] if 0 <= idx < len(deletions) else {}
                flag = flags[idx] if 0 <= idx < len(flags) else {}
                items.append({
                    'idx': idx,
                    'line_start': _safe_int(deletion.get('line_start'), 0) + 1,
                    'line_end': _safe_int(deletion.get('line_end'), 0) + 1,
                    'deleted_text': _clip(deletion.get('deleted_text'), AUX_TEXT_CLIP),
                    'prev_context': _clip(deletion.get('prev_context'), 80),
                    'next_context': _clip(deletion.get('next_context'), 80),
                    'type': str(deletion.get('type') or 'two_pass'),
                    'has_cjk': bool(flag.get('has_cjk')),
                    'cjk_len': _safe_int(flag.get('cjk_len'), 0),
                    'suspicious': bool(flag.get('suspicious')),
                    'seam_risk': bool(flag.get('seam_risk')),
                    'seam': str(flag.get('seam') or ''),
                    'before_excerpt': str(flag.get('before_excerpt') or ''),
                    'after_excerpt': str(flag.get('after_excerpt') or ''),
                    'restorable': bool(flag.get('restorable')),
                    'reason': str(flag.get('reason') or ''),
                })

            all_count = len(views.get('all', []))
            return {
                'ok': True,
                'items': items,
                'offset': start,
                'total': total,
                'running': bool(state.get('running')),
                'counts': {
                    'total': all_count,
                    'deleted': all_count,
                    'kept': 0,
                    'suspicious': len(views.get('suspicious', [])),
                    'seam': len(views.get('seam', [])),
                    'cjk': len(views.get('cjk', [])),
                    'filtered': total,
                    'threshold': AUX_PAGE_THRESHOLD,
                    'page': AUX_PAGE_DEFAULT,
                },
                'path': payload.get('path', ''),
                'name': payload.get('name', ''),
                'dir': payload.get('dir', ''),
                'total_lines': _safe_int(payload.get('total_lines'), 0),
                'min_cluster': _safe_int(payload.get('min_cluster'), 5),
            }
        except Exception as exc:
            return {'ok': False, 'msg': f'{type(exc).__name__}: {exc}', 'items': [],
                    'counts': {}, 'running': False}

    def review_context(self, task_id: str, idx: Any, span: Any = 8) -> Dict[str, Any]:
        """只回传某条删除附近 ±span 行，绝不整本回传。"""
        try:
            payload = self._review_payload(str(task_id or ''))
            if not isinstance(payload, dict):
                return {'ok': False, 'msg': '分析结果已失效，请重新分析', 'lines': []}
            deletions: List[Dict[str, Any]] = payload.get('deletions') or []
            lines: List[str] = payload.get('lines') or []
            index = _safe_int(idx, -1)
            if index < 0 or index >= len(deletions):
                return {'ok': False, 'msg': '条目不存在', 'lines': []}
            deletion = deletions[index]
            line_start = _safe_int(deletion.get('line_start'), 0)
            line_end = _safe_int(deletion.get('line_end'), line_start)
            window = _clamp(_safe_int(span, 8), 1, 40)
            lo = max(0, line_start - window)
            hi = min(len(lines) - 1, line_end + window)
            out: List[Dict[str, Any]] = []
            for number in range(lo, hi + 1):
                out.append({
                    'no': number + 1,
                    'text': _clip(lines[number] if number < len(lines) else '',
                                  AUX_LINE_CLIP),
                    'is_target': line_start <= number <= line_end,
                })
            flags: List[Dict[str, Any]] = payload.get('flags') or []
            flag = flags[index] if 0 <= index < len(flags) else {}
            return {
                'ok': True,
                'lines': out,
                'line_start': line_start + 1,
                'line_end': line_end + 1,
                'deleted_text': _clip(deletion.get('deleted_text'), 2000),
                'seam_risk': bool(flag.get('seam_risk')),
                'seam': str(flag.get('seam') or ''),
                'before_excerpt': str(flag.get('before_excerpt') or ''),
                'after_excerpt': str(flag.get('after_excerpt') or ''),
                'total_lines': len(lines),
            }
        except Exception as exc:
            return {'ok': False, 'msg': f'{type(exc).__name__}: {exc}', 'lines': []}

    def review_add_whitelist(self, task_id: str, idx: Any) -> Dict[str, Any]:
        """按分析结果中的原始未截断文本加入词组白名单（避免前端 240 字截断串入库）。"""
        try:
            payload = self._review_payload(str(task_id or ''))
            if not isinstance(payload, dict):
                return {'ok': False, 'added': 0, 'msg': '分析结果已过期，请重新分析'}
            deletions = payload.get('deletions') or []
            index = _safe_int(idx, -1)
            if not (0 <= index < len(deletions)):
                return {'ok': False, 'added': 0, 'msg': '条目索引超出范围'}
            raw_text = str(deletions[index].get('deleted_text') or '').strip()
            if len(raw_text) < 2:
                return {'ok': False, 'added': 0, 'msg': '内容太短，至少 2 个字符才能加入白名单'}
            return self.db_add('wl_phrase', raw_text)
        except Exception as exc:
            return {'ok': False, 'added': 0, 'msg': f'{type(exc).__name__}: {exc}'}

    def review_add_whitelist_text(self, text: str) -> Dict[str, Any]:
        """在复核预览中手动划词加入白名单词库（支持含空格的原始片段）。"""
        try:
            raw_text = str(text or '').strip()
            if len(raw_text) < 2:
                return {'ok': False, 'added': 0, 'msg': '请至少选中 2 个字符再加入白名单'}
            with self._db_lock:
                db = self._ensure_db()
                present = set(db.get_phrase_whitelist() or set())
                if raw_text in present:
                    return {'ok': False, 'added': 0, 'msg': '该片段已在白名单中'}
                db.add_phrase_whitelist(raw_text)
                try:
                    db.save_to_file(str(DB_PATH))
                except Exception as exc:
                    self._db = None
                    return {'ok': False, 'added': 0, 'msg': f'保存失败：{exc}'}
            self._log_line('ok', f'预览划词加入白名单：{_clip(raw_text, 40)}')
            return {'ok': True, 'added': 1, 'msg': '已加入白名单词库'}
        except Exception as exc:
            return {'ok': False, 'added': 0, 'msg': f'{type(exc).__name__}: {exc}'}

    def review_add_blacklist_text(self, text: str) -> Dict[str, Any]:
        """在复核预览中手动划词加入自定义广告词黑名单（立即精确生效）。"""
        try:
            raw_text = str(text or '').strip()
            if len(raw_text) < 2:
                return {'ok': False, 'added': 0, 'msg': '请至少选中 2 个字符再加入黑名单'}
            with self._db_lock:
                db = self._ensure_db()
                known = db.get_all_phrases() or {}
                if raw_text in known and known.get(raw_text) in ('custom', 'custom_phrase'):
                    return {'ok': False, 'added': 0, 'msg': '该片段已在自定义黑名单中'}
                # 若先前误入白名单则同步移出，避免冲突
                if raw_text in (db.get_phrase_whitelist() or set()):
                    db.remove_phrase_whitelist(raw_text)
                if raw_text in known:
                    db.remove_phrase(raw_text)
                db.add_phrase(raw_text, 'custom_phrase')
                try:
                    db.save_to_file(str(DB_PATH))
                except Exception as exc:
                    self._db = None
                    return {'ok': False, 'added': 0, 'msg': f'保存失败：{exc}'}
            self._log_line('ok', f'预览划词加入黑名单：{_clip(raw_text, 40)}')
            return {'ok': True, 'added': 1, 'msg': '已加入自定义黑名单'}
        except Exception as exc:
            return {'ok': False, 'added': 0, 'msg': f'{type(exc).__name__}: {exc}'}

    def review_clean(self, path: str, outdir: str = '',
                     keep_idxs: Any = None, min_cluster: Any = 5,
                     persist_whitelist: Any = False,
                     task_id: str = '', symbol_lines: Any = False,
                     first_char: Any = False, toc: Any = True,
                     manual_phrases: Any = None,
                     manual_lines: Any = None) -> Dict[str, Any]:
        """按「保留」勾选重新清洗（同步执行，进度通过 aux_state 暴露）。

        技术核心：不重新实现删除逻辑，而是把勾选保留的片段加入**临时副本**
        的词组白名单，让引擎原生的「词组白名单保护」把它们留住。
        """
        tid = ''
        try:
            item = _make_item(str(path or ''))
            if item is None:
                return {'ok': False, 'msg': '文件不存在或不是 .txt 文件'}
            target_tid = str(task_id or '') or (
                self._aux.find_latest('review', item['path']) or '')
            payload = self._review_payload(target_tid, item['path'])
            if not isinstance(payload, dict):
                return {'ok': False,
                        'msg': '找不到该书的删除分析结果，请先点「分析删除」'}

            if self._running:
                return {'ok': False, 'msg': '批量净化任务正在运行，请结束后再操作'}
            reserved = self._aux.reserve('review_clean')
            if not reserved.get('ok'):
                return {'ok': False, 'msg': reserved.get('msg', '')}
            tid = str(reserved['task_id'])

            deletions: List[Dict[str, Any]] = payload.get('deletions') or []
            wanted: List[int] = []
            for raw in (keep_idxs or []):
                value = _safe_int(raw, -1)
                if 0 <= value < len(deletions) and value not in wanted:
                    wanted.append(value)

            tmp_db = self._copy_db()
            # 被请求保留的「整条文本」（strip 后）→ 用于清洗后核对是否真的生效
            requested_pairs: List[Tuple[int, str]] = []
            refused: List[Dict[str, Any]] = []
            phrase_added = 0
            fragment_added = 0
            for index in wanted:
                raw_text = str(deletions[index].get('deleted_text') or '')
                whole = raw_text.strip()
                kind = str(deletions[index].get('type') or 'two_pass')
                if kind == 'pre_clean':
                    refused.append({
                        'idx': index,
                        'text': _clip(whole, 40),
                        'reason': '结构判定（pre_clean）无法单独保留',
                    })
                    continue
                added = False
                if len(whole) >= 2:
                    try:
                        tmp_db.add_phrase_whitelist(whole)
                        phrase_added += 1
                        added = True
                    except Exception:
                        added = False
                if not added:
                    # 兜底：整条加不进去（长度 1 等）时才退回中文片段
                    for fragment in _keep_fragments(raw_text):
                        try:
                            tmp_db.add_phrase_whitelist(fragment)
                            fragment_added += 1
                            added = True
                        except Exception:
                            pass
                if not added:
                    refused.append({
                        'idx': index,
                        'text': _clip(whole, 40),
                        'reason': '内容过短，无法加入词组白名单',
                    })
                    continue
                requested_pairs.append((index, whole))

            if persist_whitelist and requested_pairs:
                try:
                    self._persist_whitelist([text for _i, text in requested_pairs])
                except Exception as exc:
                    self._log_line('warn', f'写入永久白名单失败：{exc}')

            cluster = _clamp(_safe_int(min_cluster, 5), 3, 10)
            out_dir = str(outdir or '').strip() or item['dir']
            try:
                os.makedirs(out_dir, exist_ok=True)
            except Exception as exc:
                self._aux.finish(tid, error=f'输出目录不可用：{exc}')
                return {'ok': False, 'msg': f'输出目录不可用：{exc}'}
            out_path = _unique_output_path(out_dir, Path(item['name']).stem)

            self._aux.progress(tid, 'clean', 2,
                               f'按选择清洗（保留 {len(wanted)} 处）…')
            eng = _engine()

            # —— 基线对照（仅当用户勾了「保留」时）——
            # 只凭"产物里有没有这个串"判断生效会误报：同一串广告在别的行也存在。
            # 所以先按不保留跑一遍基线，再逐行 diff，只认"这一行真的变了"。
            baseline_lines: List[str] = []
            baseline_dir = ''
            if requested_pairs:
                try:
                    baseline_dir = tempfile.mkdtemp(prefix='ncstudio_verify_')
                    baseline_tmp = os.path.join(baseline_dir, 'baseline.txt')
                    self._aux.progress(tid, 'verify', 4, '生成对照基线（不保留）…')
                    with _ENGINE_EXEC_LOCK:
                        eng['clean'](
                            item['path'], baseline_tmp,
                            ad_db=self._copy_db(),
                            enable_first_char_ad=bool(first_char),
                            enable_paragraph_check=False,
                            min_ad_cluster=cluster,
                            progress_callback=lambda *_a, **_k: None,
                            enable_toc_reorder=bool(toc),
                            enable_scatter_sweep=True,
                            enable_symbol_line_clean=bool(symbol_lines),
                        )
                    with open(baseline_tmp, encoding='utf-8', errors='replace') as fh:
                        baseline_lines = fh.read().split('\n')
                except Exception as exc:
                    self._log_line('warn', f'基线对照失败（不影响清洗）：{exc}')
                    baseline_lines = []
                finally:
                    if baseline_dir:
                        import shutil

                        shutil.rmtree(baseline_dir, ignore_errors=True)

            man_phrases_clean = [
                str(x).strip() for x in (manual_phrases or [])
                if len(str(x or '').strip()) >= 2
            ]
            man_lines_clean = [
                str(x).strip() for x in (manual_lines or [])
                if str(x or '').strip()
            ]
            started = time.time()
            with _ENGINE_EXEC_LOCK:
                result = eng['clean'](
                    item['path'], out_path,
                    ad_db=tmp_db,
                    enable_first_char_ad=bool(first_char),
                    enable_paragraph_check=False,
                    min_ad_cluster=cluster,
                    progress_callback=self._make_progress(tid),
                    enable_toc_reorder=bool(toc),
                    enable_scatter_sweep=True,
                    enable_symbol_line_clean=bool(symbol_lines),
                    manual_delete_phrases=man_phrases_clean or None,
                    manual_delete_lines=man_lines_clean or None,
                )
            lines_in = _safe_int(result.get('lines_in'), 0)
            lines_out = _safe_int(result.get('lines_out'), 0)
            elapsed = round(time.time() - started, 2)

            # —— 真实生效核对（读产物，逐条确认内容是否真的回来了）——
            # 判据以「产物里有没有这段内容」为准，而不是「删除明细里还有没有这个串」：
            # 后者会被"更大的合并区间/ pre_clean 整行"误伤成假失败（实测 每日更新 明明
            # 已回到产物里，却因为某条更长的删除记录含这个子串被判 refused）。
            try:
                with open(out_path, encoding='utf-8', errors='replace') as handle:
                    produced = handle.read()
            except Exception:
                produced = ''
            new_dels = result.get('deletions') or []
            new_flats = [_squash_ws(str(d.get('deleted_text') or '')) for d in new_dels]
            src_lines: List[str] = payload.get('lines') or []
            produced_lines = produced.split('\n') if produced else []
            # 逐行对照：只有"相对基线真的变了、且这一行包含被保留串"才算生效。
            # 基线不可用（跑失败或行数不等）时退化为全文包含判定，并在结果里标注。
            if baseline_lines and len(baseline_lines) == len(produced_lines):
                changed_flats = [_squash_ws(new_line)
                                 for old_line, new_line in zip(baseline_lines,
                                                               produced_lines)
                                 if old_line != new_line]
                verify_mode = 'diff'
            elif baseline_lines and produced_lines:
                # 整行恢复导致行数变化时，用 Counter 差集定位新增/变更行，避免退化为全文误报
                extra_counts = collections.Counter(produced_lines) - collections.Counter(baseline_lines)
                changed_flats = [_squash_ws(ln) for ln in extra_counts.elements()]
                verify_mode = 'diff'
            else:
                changed_flats = [_squash_ws(produced)] if produced else []
                verify_mode = 'contains'
            applied_list: List[Dict[str, Any]] = []
            still: List[Dict[str, Any]] = []
            partial: List[Dict[str, Any]] = []
            for index, text in requested_pairs:
                seg_flat = _squash_ws(text)
                seg_ok = bool(seg_flat) and any(seg_flat in flat
                                                for flat in changed_flats)
                still_del = any(seg_flat and seg_flat in flat for flat in new_flats)
                if seg_ok:
                    applied_list.append({'idx': index, 'text': _clip(text, 40)})
                    if still_del:
                        # 内容回来了，但书里还有包含同一串的删除记录（多是别的位置
                        # 的同类广告行，或 pre_clean 结构判定行）→ 如实标注
                        partial.append({
                            'idx': index,
                            'text': _clip(text, 40),
                            'note': '内容已恢复，但仍有包含该文本的删除记录（可能是其它位置的同类行）',
                        })
                else:
                    deletion = deletions[index] if 0 <= index < len(deletions) else {}
                    line_no = _safe_int(deletion.get('line_start'), -1)
                    line_text = src_lines[line_no] if 0 <= line_no < len(src_lines) else ''
                    rest = _squash_ws(line_text).replace(seg_flat, '', 1) if seg_flat else ''
                    line_gone = bool(rest) and len(rest) >= 4 and not any(
                        rest in flat for flat in changed_flats)
                    still.append({
                        'idx': index,
                        'text': _clip(text, 40),
                        'reason': ('所在行被整行判定删除，保住片段无法保留该行'
                                   if line_gone and verify_mode == 'diff' else
                                   '产物中仍无该内容（引擎仍判为广告）'),
                    })
            kept_applied = len(applied_list)
            all_refused = refused + still
            self._aux.finish(tid, result={'out_path': out_path})
            self._log_line(
                'ok',
                f'按选择清洗完成：{item["name"]} · 保留生效 {kept_applied}/{len(wanted)} 处'
                f'（{lines_in} → {lines_out} 行，{elapsed}s）')
            return {
                'ok': True,
                'task_id': tid,
                'out_path': out_path,
                'out_dir': os.path.dirname(out_path),
                'lines_in': lines_in,
                'lines_out': lines_out,
                'removed': max(0, lines_in - lines_out),
                'kept_requested': len(wanted),
                'kept_applied': kept_applied,
                'kept_refused': len(all_refused),
                'kept_partial': len(partial),
                'verify_mode': verify_mode,
                'refused': all_refused[:40],
                'partial': partial[:40],
                'phrases_added': phrase_added,
                'fragments_added': fragment_added,
                'manual_phrases': len(man_phrases_clean),
                'manual_lines': len(man_lines_clean),
                'elapsed': elapsed,
            }
        except Exception as exc:
            if tid:
                self._aux.finish(tid, error=f'{type(exc).__name__}: {exc}')
            return {'ok': False, 'msg': f'{type(exc).__name__}: {exc}'}

    def _persist_whitelist(self, fragments: Sequence[str]) -> int:
        """把片段写入主库词组白名单并立即落盘。"""
        added = 0
        with self._db_lock:
            db = self._ensure_db()
            for fragment in fragments:
                try:
                    db.add_phrase_whitelist(fragment)
                    added += 1
                except Exception:
                    pass
            if added:
                try:
                    db.save_to_file(str(DB_PATH))
                except Exception as exc:
                    self._log_line('warn', f'词库保存失败：{exc}')
        return added

    # -- 复核：断缝（P0-3） -----------------------------------------------

    def seam_scan(self, path: str, min_cluster: Any = 5) -> Dict[str, Any]:
        """后台扫描「删除后接缝在源书从未相邻」的可疑段。"""
        try:
            item = _make_item(str(path or ''))
            if item is None:
                return {'ok': False, 'msg': '文件不存在或不是 .txt 文件', 'task_id': ''}
            if self._running:
                return {'ok': False, 'msg': '批量净化任务正在运行，请结束后再扫描', 'task_id': ''}
            cluster = _clamp(_safe_int(min_cluster, 5), 3, 10)
            reserved = self._aux.reserve('seam')
            if not reserved.get('ok'):
                return {'ok': False, 'msg': reserved.get('msg', ''), 'task_id': ''}
            task_id = str(reserved['task_id'])

            def worker(tid: str) -> None:
                eng = _engine()
                db = self._copy_db()
                module = eng['module']
                captured: List[str] = []
                cb = self._make_progress(tid)
                with _ENGINE_EXEC_LOCK:
                    with _ENGINE_PATCH_LOCK:
                        original = getattr(module, '_apply_two_pass_cleaning')

                        def patched(text: str, ad_db: Any, **kwargs: Any) -> Any:
                            captured.append(text)
                            return original(text, ad_db, **kwargs)

                        setattr(module, '_apply_two_pass_cleaning', patched)
                        try:
                            result = eng['analyze_seams'](
                                item['path'], db,
                                min_ad_cluster=cluster,
                                progress_callback=cb,
                            )
                        finally:
                            setattr(module, '_apply_two_pass_cleaning', original)

                if self._aux.cancelled(tid):
                    self._aux.finish(tid, error='已取消')
                    return
                suspects = list(result.get('suspects') or [])
                payload = {
                    'path': item['path'],
                    'name': item['name'],
                    'dir': item['dir'],
                    'min_cluster': cluster,
                    'total_ranges': _safe_int(result.get('total_ranges'), 0),
                    'suspect_count': _safe_int(result.get('suspect_count'), len(suspects)),
                    'suspects': suspects,
                    'seam_text': captured[0] if captured else '',
                }
                self._aux.finish(tid, result=payload)
                self._cache_seam(tid, payload)
                self._log_line(
                    'ok',
                    f'断缝扫描完成：{item["name"]} · 删除段 {payload["total_ranges"]} 处，'
                    f'接缝可疑 {payload["suspect_count"]} 处')

            self._aux.launch(task_id, worker)
            return {'ok': True, 'task_id': task_id}
        except Exception as exc:
            return {'ok': False, 'msg': f'{type(exc).__name__}: {exc}', 'task_id': ''}

    def seam_result(self, task_id: str, offset: Any = 0, limit: Any = 100) -> Dict[str, Any]:
        """取断缝可疑段清单（分页）。"""
        try:
            tid = str(task_id or '')
            state = self._aux.state(tid)
            payload = self._seam_payload(tid)
            if not state.get('ok') and not isinstance(payload, dict):
                return {'ok': False, 'msg': '任务不存在', 'suspects': [], 'running': False}
            if not isinstance(payload, dict):
                if state.get('running'):
                    return {'ok': False, 'msg': '扫描尚未完成', 'suspects': [],
                            'running': True}
                return {'ok': False, 'msg': state.get('error') or '没有扫描结果',
                        'suspects': [], 'running': False}
            suspects: List[Dict[str, Any]] = payload.get('suspects') or []
            total = len(suspects)
            start = _clamp(_safe_int(offset, 0), 0, total)
            take = _safe_int(limit, 100)
            end = total if take <= 0 else min(total, start + max(0, take))
            items: List[Dict[str, Any]] = []
            for pos in range(start, end):
                suspect = suspects[pos]
                char_range = suspect.get('char_range') or (0, 0)
                deleted_text = str(suspect.get('deleted_text') or '')
                cjk = _cjk_len(deleted_text)
                chars = len(_NON_SPACE_RE.findall(deleted_text))
                items.append({
                    'idx': pos,
                    'line': _safe_int(suspect.get('line'), 0),
                    'seam': str(suspect.get('seam') or ''),
                    'seam_freq': _safe_int(suspect.get('seam_freq'), 0),
                    'deleted_text': _clip(deleted_text, AUX_TEXT_CLIP),
                    'before_text': _clip(suspect.get('before_text'), AUX_LINE_CLIP),
                    'after_text': _clip(suspect.get('after_text'), AUX_LINE_CLIP),
                    'excerpt_before': _clip(suspect.get('excerpt_before'), AUX_LINE_CLIP),
                    'excerpt_after': _clip(suspect.get('excerpt_after'), AUX_LINE_CLIP),
                    'char_range': [_safe_int(char_range[0], 0),
                                   _safe_int(char_range[1], 0)],
                    'has_cjk': cjk > 0,
                    # 引擎回填复检会拒绝"纯符号/纯 ASCII 碎块"（正文汉字占比 < 1/3），
                    # 提前算出来，让用户一眼知道哪些勾了也不会生效。
                    'restorable': chars > 0 and cjk * 3 >= chars,
                })
            return {
                'ok': True,
                'suspects': items,
                'offset': start,
                'total': total,
                'running': bool(state.get('running')),
                'total_ranges': _safe_int(payload.get('total_ranges'), 0),
                'suspect_count': _safe_int(payload.get('suspect_count'), total),
                'path': payload.get('path', ''),
                'name': payload.get('name', ''),
                'dir': payload.get('dir', ''),
                'min_cluster': _safe_int(payload.get('min_cluster'), 5),
            }
        except Exception as exc:
            return {'ok': False, 'msg': f'{type(exc).__name__}: {exc}',
                    'suspects': [], 'running': False}

    def seam_apply(self, path: str, outdir: str = '', ranges: Any = None,
                   min_cluster: Any = 5, task_id: str = '',
                   first_char: Any = False, toc: Any = True,
                   symbol_lines: Any = False) -> Dict[str, Any]:
        """按勾选恢复接缝段并重新清洗（同步执行）。

        偏移换算说明见 `_map_ranges_to_clean` 的文档字符串 —— 断缝分析用的
        基准文本与清洗用的 `text_for_clean` 不是同一份，必须换算后再交给
        引擎清洗，否则会恢复错位置（实测会静默无效）。
        """
        tid = ''
        try:
            item = _make_item(str(path or ''))
            if item is None:
                return {'ok': False, 'msg': '文件不存在或不是 .txt 文件'}
            target_tid = str(task_id or '') or (
                self._aux.find_latest('seam', item['path']) or '')
            payload = self._seam_payload(target_tid, item['path'])
            if not isinstance(payload, dict):
                return {'ok': False,
                        'msg': '找不到该书的断缝扫描结果，请先点「开始断缝扫描」'}

            selected: List[Tuple[int, int]] = []
            for raw in (ranges or []):
                try:
                    if isinstance(raw, (list, tuple)) and len(raw) >= 2:
                        selected.append((int(raw[0]), int(raw[1])))
                except (TypeError, ValueError):
                    continue
            if not selected:
                return {'ok': False, 'msg': '没有勾选任何要恢复的段'}

            if self._running:
                return {'ok': False, 'msg': '批量净化任务正在运行，请结束后再操作'}
            reserved = self._aux.reserve('seam_apply')
            if not reserved.get('ok'):
                return {'ok': False, 'msg': reserved.get('msg', '')}
            tid = str(reserved['task_id'])

            cluster = _clamp(_safe_int(min_cluster, 5), 3, 10)
            out_dir = str(outdir or '').strip() or item['dir']
            try:
                os.makedirs(out_dir, exist_ok=True)
            except Exception as exc:
                self._aux.finish(tid, error=f'输出目录不可用：{exc}')
                return {'ok': False, 'msg': f'输出目录不可用：{exc}'}
            out_path = _unique_output_path(out_dir, Path(item['name']).stem)

            seam_text = str(payload.get('seam_text') or '')
            eng = _engine()
            module = eng['module']

            self._aux.progress(tid, 'clean', 2,
                               f'对齐坐标并重清洗（恢复 {len(selected)} 段）…')
            mapped: List[Tuple[int, int]] = []
            recheck_stats = {'kept': 0, 'refused': 0}
            started = time.time()

            def tick(percent: int, msg: str) -> None:
                self._aux.progress(tid, 'clean', percent,
                                   f'重清洗中（恢复 {len(selected)} 段）…')

            with _HeartBeat(tick):
                with _ENGINE_EXEC_LOCK:
                    with _ENGINE_PATCH_LOCK:
                        original = getattr(module, '_recheck_exclude_ranges')

                        def patched(text: str, inner_ranges: Any, ad_db: Any = None,
                                    min_ad_cluster: int = 5) -> Any:
                            mapped_list = _map_ranges_to_clean(
                                seam_text, text, list(inner_ranges or []))
                            mapped.extend(mapped_list)
                            res_tuple = original(text, mapped_list, ad_db=ad_db,
                                                 min_ad_cluster=min_ad_cluster)
                            if isinstance(res_tuple, tuple) and len(res_tuple) >= 2:
                                recheck_stats['kept'] += len(res_tuple[0] or [])
                                recheck_stats['refused'] += len(res_tuple[1] or [])
                            return res_tuple

                        setattr(module, '_recheck_exclude_ranges', patched)
                        try:
                            result = eng['clean'](
                                item['path'], out_path,
                                ad_db=self._copy_db(),
                                enable_first_char_ad=bool(first_char),
                                enable_paragraph_check=False,
                                min_ad_cluster=cluster,
                                exclude_ranges=selected,
                                enable_toc_reorder=bool(toc),
                                enable_scatter_sweep=True,
                                enable_symbol_line_clean=bool(symbol_lines),
                            )
                        finally:
                            setattr(module, '_recheck_exclude_ranges', original)

            lines_in = _safe_int(result.get('lines_in'), 0)
            lines_out = _safe_int(result.get('lines_out'), 0)
            elapsed = round(time.time() - started, 2)
            actual_restored = recheck_stats['kept']
            self._aux.finish(tid, result={'out_path': out_path})
            self._log_line(
                'ok',
                f'断缝恢复完成：{item["name"]} · 恢复 {actual_restored}/{len(selected)} 段'
                f'（{lines_in} → {lines_out} 行，{elapsed}s）')
            return {
                'ok': True,
                'task_id': tid,
                'out_path': out_path,
                'out_dir': os.path.dirname(out_path),
                'lines_in': lines_in,
                'lines_out': lines_out,
                'removed': max(0, lines_in - lines_out),
                'requested': len(selected),
                'mapped': len(mapped),
                'restored': actual_restored,
                'refused': recheck_stats['refused'],
                'skipped': max(0, len(selected) - actual_restored),
                'elapsed': elapsed,
            }
        except Exception as exc:
            if tid:
                self._aux.finish(tid, error=f'{type(exc).__name__}: {exc}')
            return {'ok': False, 'msg': f'{type(exc).__name__}: {exc}'}

    # -- 词库管理（P0-2） -------------------------------------------------

    def db_dump(self) -> Dict[str, Any]:
        """导出完整词库内容，供「词库」视图分组展示与增删。"""
        try:
            with self._db_lock:
                db = self._ensure_db()
                chars: Dict[str, str] = {}
                phrases: Dict[str, str] = {}
                wl_chars: List[str] = []
                wl_phrases: List[str] = []
                body_words: List[str] = []
                try:
                    for char in (db.get_all_chars() or set()):
                        chars[str(char)] = str(db.get_category(char) or 'custom')
                except Exception:
                    chars = {}
                try:
                    phrases = {str(k): str(v)
                               for k, v in (db.get_all_phrases() or {}).items()}
                except Exception:
                    phrases = {}
                try:
                    wl_chars = sorted(db.get_whitelist() or set())
                except Exception:
                    wl_chars = []
                try:
                    wl_phrases = sorted(db.get_phrase_whitelist() or set())
                except Exception:
                    wl_phrases = []
                try:
                    body_words = sorted(db.get_body_zh_words() or set())
                except Exception:
                    body_words = []
                try:
                    preset_wl_count = len(db.get_preset_phrase_whitelist() or set())
                except Exception:
                    preset_wl_count = 0
            size = 0
            try:
                if DB_PATH.exists():
                    size = int(DB_PATH.stat().st_size)
            except Exception:
                size = 0
            return {
                'ok': True,
                'chars': chars,
                'phrases': phrases,
                'wl_chars': wl_chars,
                'wl_phrases': wl_phrases,
                'body_words': body_words,
                'counts': {
                    'chars': len(chars),
                    'phrases': len(phrases),
                    'wl_chars': len(wl_chars),
                    'wl_phrases': len(wl_phrases),
                    'body_words': len(body_words),
                    'preset_wl': preset_wl_count,
                },
                'path': str(DB_PATH),
                'size': size,
            }
        except Exception as exc:
            return {'ok': False, 'msg': f'{type(exc).__name__}: {exc}', 'chars': {},
                    'phrases': {}, 'wl_chars': [], 'wl_phrases': [], 'body_words': [],
                    'counts': {'chars': 0, 'phrases': 0, 'wl_chars': 0,
                               'wl_phrases': 0, 'body_words': 0},
                    'path': str(DB_PATH), 'size': 0}

    @staticmethod
    def _split_tokens(text: Any, single: bool = False) -> List[str]:
        """把输入拆成待处理单元：single=True 时按单字拆分。"""
        raw = str(text or '')
        if single:
            seen: List[str] = []
            for ch in raw:
                if ch.isspace() or ch in '，,、;；|/':
                    continue
                if ch not in seen:
                    seen.append(ch)
            return seen
        parts = re.split(r'[\s,，、;；|/]+', raw)
        out: List[str] = []
        for part in parts:
            token = part.strip()
            if token and token not in out:
                out.append(token)
        return out

    def db_add(self, kind: str, text: Any, category: Any = 'custom') -> Dict[str, Any]:
        """新增词库条目并立即落盘。kind ∈ char/phrase/wl_char/wl_phrase/body_word。"""
        try:
            kind_key = str(kind or '')
            cat = str(category or 'custom').strip() or 'custom'
            added = 0
            with self._db_lock:
                db = self._ensure_db()
                if kind_key == 'char':
                    tokens = self._split_tokens(text, single=True)
                    known = db.get_all_chars() or set()
                    fresh = [t for t in tokens if t not in known]
                    if fresh:
                        db.add_chars(fresh, cat)
                        added = len(fresh)
                elif kind_key == 'phrase':
                    known_phrases = db.get_all_phrases() or {}
                    tokens = [t for t in self._split_tokens(text)
                              if len(t) >= 2 and t not in known_phrases]
                    for token in tokens:
                        db.add_phrase(token, cat)
                    added = len(tokens)
                elif kind_key == 'wl_char':
                    present = set(db.get_whitelist() or set())
                    tokens = [t for t in self._split_tokens(text, single=True)
                              if t not in present]
                    if tokens:
                        db.add_whitelist(tokens)
                        added = len(tokens)
                elif kind_key == 'wl_phrase':
                    present = set(db.get_phrase_whitelist() or set())
                    tokens = [t for t in self._split_tokens(text)
                              if len(t) >= 2 and t not in present]
                    for token in tokens:
                        db.add_phrase_whitelist(token)
                    added = len(tokens)
                elif kind_key == 'body_word':
                    present = set(db.get_body_zh_words() or set())
                    tokens = [t for t in self._split_tokens(text)
                              if len(t) >= 2 and t not in present]
                    for token in tokens:
                        db.add_body_zh_word(token)
                    added = len(tokens)
                else:
                    return {'ok': False, 'added': 0, 'msg': f'未知类型：{kind_key}'}
                if added:
                    try:
                        db.save_to_file(str(DB_PATH))
                    except Exception as exc:
                        # 落盘失败时重置内存单例，下次访问从磁盘重新加载，避免内存与磁盘分叉
                        self._db = None
                        return {'ok': False, 'added': 0, 'msg': f'保存失败：{exc}'}
            if not added:
                return {'ok': False, 'added': 0, 'msg': '没有可添加的内容（词组至少 2 个字）'}
            self._log_line('ok', f'词库新增 {added} 项（{kind_key}）')
            return {'ok': True, 'added': added, 'msg': f'已添加 {added} 项'}
        except Exception as exc:
            return {'ok': False, 'added': 0, 'msg': f'{type(exc).__name__}: {exc}'}

    def db_remove(self, kind: str, text: Any) -> Dict[str, Any]:
        """删除词库条目并立即落盘。"""
        try:
            kind_key = str(kind or '')
            removed = 0
            blocked = 0
            with self._db_lock:
                db = self._ensure_db()
                if kind_key == 'char':
                    tokens = self._split_tokens(text, single=True)
                    # 引擎的 remove_char 会「删除 + 加入白名单」，对不存在的字也会
                    # 静默加白；所以先检查存在性，保证计数与实际改动一致。
                    known = db.get_all_chars() or set()
                    candidates = [t for t in tokens if t in known]
                    for token in candidates:
                        try:
                            db.remove_char(token)
                        except Exception:
                            pass
                    after = db.get_all_chars() or set()
                    removed = sum(1 for t in candidates if t not in after)
                elif kind_key == 'phrase':
                    known_phrases = db.get_all_phrases() or {}
                    candidates = [t for t in self._split_tokens(text)
                                  if t in known_phrases]
                    for token in candidates:
                        try:
                            db.remove_phrase(token)
                        except Exception:
                            pass
                    after = db.get_all_phrases() or {}
                    removed = sum(1 for t in candidates if t not in after)
                elif kind_key == 'wl_char':
                    tokens = self._split_tokens(text, single=True)
                    present = set(db.get_whitelist() or set())
                    candidates = [t for t in tokens if t in present]
                    remover = getattr(db, 'remove_whitelist', None)
                    for token in candidates:
                        try:
                            if callable(remover):
                                remover(token)
                            else:
                                # 引擎未提供 remove_whitelist：直接操作底层集合
                                # + 触发缓存失效（等价效果，不改 engine/ 文件）
                                db._whitelist.discard(token)  # type: ignore[attr-defined]
                                db._touch()  # type: ignore[attr-defined]
                        except Exception:
                            pass
                    after = set(db.get_whitelist() or set())
                    removed = sum(1 for t in candidates if t not in after)
                elif kind_key == 'wl_phrase':
                    present = set(db.get_phrase_whitelist() or set())
                    candidates = [t for t in self._split_tokens(text)
                                  if t in present]
                    for token in candidates:
                        try:
                            db.remove_phrase_whitelist(token)
                        except Exception:
                            pass
                    after = set(db.get_phrase_whitelist() or set())
                    removed = sum(1 for t in candidates if t not in after)
                elif kind_key == 'body_word':
                    present = set(db.get_body_zh_words() or set())
                    candidates = [t for t in self._split_tokens(text)
                                  if t in present]
                    for token in candidates:
                        try:
                            db.remove_body_zh_word(token)
                        except Exception:
                            pass
                    # 预置正文保护词被引擎拒绝删除：只有真正从集合里消失才计数
                    after = set(db.get_body_zh_words() or set())
                    removed = sum(1 for t in candidates if t not in after)
                    blocked = len(candidates) - removed
                else:
                    return {'ok': False, 'removed': 0, 'msg': f'未知类型：{kind_key}'}
                if removed:
                    try:
                        db.save_to_file(str(DB_PATH))
                    except Exception as exc:
                        self._db = None
                        return {'ok': False, 'removed': 0, 'msg': f'保存失败：{exc}'}
            if not removed:
                if kind_key == 'body_word' and blocked:
                    return {'ok': False, 'removed': 0,
                            'msg': '预置正文保护词不可删除'}
                return {'ok': False, 'removed': 0, 'msg': '没有匹配到可删除的条目'}
            self._log_line('info', f'词库删除 {removed} 项（{kind_key}）')
            return {'ok': True, 'removed': removed, 'msg': f'已删除 {removed} 项'}
        except Exception as exc:
            return {'ok': False, 'removed': 0, 'msg': f'{type(exc).__name__}: {exc}'}

    def db_add_bulk(self, kind: str, words: Any) -> Dict[str, Any]:
        """批量新增词库条目。"""
        try:
            tokens = [str(w) for w in (words or []) if str(w).strip()]
            if not tokens:
                return {'ok': False, 'added': 0, 'msg': '没有要添加的词'}
            return self.db_add(kind, '\n'.join(tokens))
        except Exception as exc:
            return {'ok': False, 'added': 0, 'msg': f'{type(exc).__name__}: {exc}'}

    # -- 通用任务进度 -----------------------------------------------------

    def aux_state(self, task_id: str) -> Dict[str, Any]:
        try:
            return self._aux.state(str(task_id or ''))
        except Exception as exc:
            return {'ok': False, 'msg': f'{type(exc).__name__}: {exc}', 'kind': '',
                    'running': False, 'percent': 0, 'stage': '', 'error': ''}

    def aux_active(self) -> Dict[str, Any]:
        """当前正在跑的任务（供同步清洗类调用轮询进度用）。"""
        try:
            task_id = self._aux.active_id()
            if not task_id:
                return {'ok': False, 'msg': '当前没有运行中的任务', 'task_id': '',
                        'running': False}
            state = self._aux.state(task_id)
            state['task_id'] = task_id
            return state
        except Exception as exc:
            return {'ok': False, 'msg': f'{type(exc).__name__}: {exc}', 'task_id': '',
                    'running': False}

    def aux_cancel(self, task_id: str) -> Dict[str, Any]:
        try:
            done = self._aux.request_cancel(str(task_id or ''))
            return {'ok': bool(done), 'msg': '' if done else '任务不在运行中'}
        except Exception as exc:
            return {'ok': False, 'msg': f'{type(exc).__name__}: {exc}'}

    # -- 状态查询 ---------------------------------------------------------

    def state(self, since: Any = None) -> Dict[str, Any]:
        """返回完整状态快照；since 用于增量取日志（log 项带 seq）。"""
        try:
            since_seq = _safe_int(since, 0) if since is not None else 0
            with self._lock:
                items = [dict(it) for it in self._items]
                running = self._running
                current_index = self._current_index
                summary = dict(self._summary)
                if running and self._run_started_at:
                    summary['elapsed'] = round(time.time() - self._run_started_at, 2)
                log_all = list(self._log)
                log_seq = self._log_seq
                if running:
                    started = self._run_started_at
                else:
                    started = 0.0

            if since_seq:
                log_out = [entry for entry in log_all if entry['seq'] > since_seq]
            else:
                log_out = log_all[-120:]

            return {
                'ok': True,
                'running': running,
                'current_index': current_index,
                'total': len(items),
                'items': items,
                'log': log_out,
                'log_seq': log_seq,
                'summary': summary,
                'started_at': started,
            }
        except Exception as exc:
            return {
                'ok': False, 'msg': str(exc), 'running': False, 'current_index': -1,
                'total': 0, 'items': [], 'log': [], 'log_seq': 0,
                'summary': self._empty_summary(), 'started_at': 0.0,
            }

    # -- 杂项 -------------------------------------------------------------

    def open_output(self, path: str) -> Dict[str, Any]:
        """在资源管理器中打开输出目录（或定位文件）。"""
        try:
            target = str(path or '').strip()
            if not target:
                return {'ok': False, 'msg': '路径为空'}
            if target.startswith(('\\\\', '//')):
                return {'ok': False, 'msg': '安全限制：不支持打开网络共享路径'}
            real = os.path.realpath(target)
            if real.startswith(('\\\\', '//')):
                return {'ok': False, 'msg': '安全限制：不支持打开网络共享路径'}
            if os.path.isfile(real):
                real = os.path.dirname(real)
            if not os.path.isdir(real):
                return {'ok': False, 'msg': '目录不存在'}
            os.startfile(real)  # type: ignore[attr-defined]  # Windows 专用
            return {'ok': True}
        except Exception as exc:
            return {'ok': False, 'msg': str(exc)}

    def db_info(self) -> Dict[str, Any]:
        """词库规模信息。字段名做多路探测，取不到就给 0。"""
        try:
            chars = 0
            phrases = 0
            whitelist = 0
            with self._db_lock:
                db = self._ensure_db()
                for getter, name in (('size', 'chars'), ('phrase_count', 'phrases')):
                    try:
                        value = getattr(db, getter)
                        value = value() if callable(value) else value
                        if name == 'chars':
                            chars = _safe_int(value, 0)
                        else:
                            phrases = _safe_int(value, 0)
                    except Exception:
                        pass
                try:
                    whitelist = len(getattr(db, '_whitelist', set()) or set())
                except Exception:
                    whitelist = 0
                try:
                    whitelist += len(getattr(db, '_user_phrase_whitelist', set()) or set())
                except Exception:
                    pass
            size = 0
            try:
                if DB_PATH.exists():
                    size = int(DB_PATH.stat().st_size)
            except Exception:
                size = 0
            return {
                'ok': True,
                'chars': chars,
                'phrases': phrases,
                'whitelist': whitelist,
                'path': str(DB_PATH),
                'size': size,
            }
        except Exception as exc:
            return {
                'ok': False, 'msg': str(exc), 'chars': 0, 'phrases': 0,
                'whitelist': 0, 'path': str(DB_PATH), 'size': 0,
            }

    def app_info(self) -> Dict[str, Any]:
        """应用元信息，用于顶栏/底栏展示。"""
        try:
            return {
                'ok': True,
                'name': APP_NAME,
                'version': APP_VERSION,
                'engine': f'cleaner_v4 · {ENGINE_VERSION}',
                'py': platform.python_version(),
                'platform': f'{platform.system()} {platform.release()}',
                'frozen': FROZEN,
                'data_dir': str(DATA_DIR),
            }
        except Exception as exc:
            return {'ok': False, 'msg': str(exc), 'name': APP_NAME,
                    'version': APP_VERSION, 'engine': f'cleaner_v4 · {ENGINE_VERSION}',
                    'py': '', 'platform': '', 'frozen': FROZEN, 'data_dir': ''}


# ---------------------------------------------------------------------------
# 4. 自检模式（--selftest）
# ---------------------------------------------------------------------------

# 自检夹具：一段真实形态的「书源水印 + 广告群号」头块 + 两行正文。
# 引擎在 min_ad_cluster=5 下会删掉中间 7 行广告，保留正文，因此
# lines_out < lines_in 是稳定可复现的断言。
SELFTEST_TEXT = """本文件来自测试书源。
发布页1：example.org
发布页2：example.net
＝＝＝＝＝＝＝＝＝＝＝＝＝＝
欢迎加入『测试小说群』
（测试书库）网盘地址
（测试小说外群一群：852104278）
（中转群371729119）
以上群号搜不到可以加qq264235286
＝＝＝＝＝＝＝＝＝＝＝＝＝＝
1 清晨出发
　　清晨的薄雾缓缓散去，少年背起行囊沿着青石小路向镇外走去。
　　远处山峦起伏，微风拂过树梢，带来一阵清凉的草木气息。
"""


def _ensure_console_output() -> None:
    """windowed 打包后 sys.stdout 为 None；自检时接回父控制台。

    这样 `"素纸 V1.01.exe" --selftest` 在 cmd/PowerShell 里
    依然能看到 JSON 输出（QA 冒烟必需）。
    """
    if sys.stdout is not None and sys.stderr is not None:
        return
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        # ATTACH_PARENT_PROCESS = -1
        if kernel32.AttachConsole(-1):
            # 用控制台当前代码页打开 CONOUT$，否则中文会变乱码
            code_page = 0
            try:
                code_page = int(kernel32.GetConsoleOutputCP())
            except Exception:
                code_page = 0
            encoding = f'cp{code_page}' if code_page else 'utf-8'
            try:
                sys.stdout = open('CONOUT$', 'w', encoding=encoding,
                                  errors='replace', buffering=1)  # noqa: SIM115
                sys.stderr = open('CONOUT$', 'w', encoding=encoding,
                                  errors='replace', buffering=1)  # noqa: SIM115
            except Exception:
                pass
    except Exception:
        pass
    if sys.stdout is None:
        try:  # 兜底：写入空洞以避免 print 抛异常
            sys.stdout = open(os.devnull, 'w', encoding='utf-8')  # noqa: SIM115
        except Exception:
            pass
    if sys.stderr is None:
        try:
            sys.stderr = open(os.devnull, 'w', encoding='utf-8')  # noqa: SIM115
        except Exception:
            pass


def run_selftest() -> int:
    """不打开窗口，跑完整引擎并输出 JSON。成功 exit 0，失败 exit 1。"""
    _ensure_console_output()
    payload: Dict[str, Any] = {'ok': False}
    workdir = tempfile.mkdtemp(prefix='ncstudio_selftest_')
    try:
        eng = _engine()
        db = eng['AdWordDB']()
        if DB_PATH.exists():
            db.load_from_file(str(DB_PATH))
        # 自检禁止改写生产词库
        db._disable_disk_save = True  # type: ignore[attr-defined]
        db.save_to_file = lambda *a, **k: None  # type: ignore[assignment]
        src = os.path.join(workdir, 'selftest_input.txt')
        dst = os.path.join(workdir, 'selftest_output.txt')
        with open(src, 'w', encoding='utf-8') as handle:
            handle.write(SELFTEST_TEXT)

        result = eng['clean'](
            src,
            dst,
            ad_db=db,
            enable_first_char_ad=False,
            enable_paragraph_check=False,
            min_ad_cluster=5,
            enable_toc_reorder=True,
            enable_scatter_sweep=True,
        )
        lines_in = _safe_int(result.get('lines_in'), 0)
        lines_out = _safe_int(result.get('lines_out'), 0)

        # jieba 词典可用性（打包后 dict.txt 是否进包）——引擎的中词注入判据依赖它
        jieba_info: Dict[str, Any] = {'ok': False, 'terms': 0}
        try:
            import jieba  # noqa: WPS433

            jieba.setLogLevel(60)
            jieba.initialize()
            terms = len(jieba.dt.FREQ)
            jieba_info = {'ok': terms > 1000, 'terms': terms}
        except Exception as exc:
            jieba_info = {'ok': False, 'terms': 0, 'error': f'{type(exc).__name__}: {exc}'}

        payload = {
            'ok': bool(lines_out > 0 and lines_out < lines_in and jieba_info['ok']),
            'lines_in': lines_in,
            'lines_out': lines_out,
            'removed': max(0, lines_in - lines_out),
            'out': dst,
            'jieba': jieba_info,
        }
        if not jieba_info['ok']:
            payload['error'] = 'jieba 词典不可用，中词注入判据会退化'
        elif not payload['ok']:
            payload['error'] = '清洗结果未产生行数变化，请检查引擎与词库'
    except Exception as exc:
        payload = {
            'ok': False,
            'error': f'{type(exc).__name__}: {exc}',
            'trace': traceback.format_exc(limit=6),
        }
    finally:
        try:
            import shutil

            shutil.rmtree(workdir, ignore_errors=True)
        except Exception:
            pass
    text = json.dumps(payload, ensure_ascii=False)
    try:
        print(text, flush=True)
    except Exception:
        pass
    # 同时落一份文件：windowed exe 在无控制台环境下也能被 QA 读取
    try:
        TMP_DIR.mkdir(parents=True, exist_ok=True)
        with open(TMP_DIR / 'selftest_result.json', 'w', encoding='utf-8') as handle:
            handle.write(text)
    except Exception:
        pass
    return 0 if payload.get('ok') else 1


# ---------------------------------------------------------------------------
# 5. 入口
# ---------------------------------------------------------------------------


def _resolve_ui_url() -> str:
    if not UI_INDEX.exists():
        raise FileNotFoundError(f'找不到界面文件：{UI_INDEX}')
    return UI_INDEX.as_uri()


def _enable_dpi_awareness() -> None:
    """让本进程成为 DPI 感知进程。

    必须在创建窗口前调用：否则 `SystemParametersInfoW(SPI_GETWORKAREA)` 与
    `GetDpiForSystem()` 返回的是被系统虚拟化过的值（1920×1080@125% 会报成
    1536×864 + 96dpi），算出来的"逻辑尺寸"会被 WebView2 再乘一次 1.25，
    窗口就超出屏幕底部（状态条被任务栏切掉）。
    """
    try:
        import ctypes
        # PROCESS_PER_MONITOR_DPI_AWARE = 2（Win8.1+），失败再退回老 API
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def _screen_fit(pref_w: int = 1240, pref_h: int = 820):
    """按当前显示器工作区收敛窗口尺寸并居中（逻辑像素）。

    前提：先调 `_enable_dpi_awareness()`，这样拿到的是真实物理像素 + 真实 DPI。
    """
    try:
        import ctypes
        from ctypes import wintypes

        class _RECT(ctypes.Structure):
            _fields_ = [('l', wintypes.LONG), ('t', wintypes.LONG),
                        ('r', wintypes.LONG), ('b', wintypes.LONG)]

        rect = _RECT()
        # SPI_GETWORKAREA = 0x0030：不含任务栏的可用区域
        ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0)
        try:
            dpi = int(ctypes.windll.user32.GetDpiForSystem() or 96)
        except Exception:
            dpi = 96
        scale = max(dpi, 96) / 96.0
        wa_w = (rect.r - rect.l) / scale
        wa_h = (rect.b - rect.t) / scale
        w = int(min(pref_w, max(900, wa_w - 40)))
        # -60 是给标题栏/边框留的余量：pywebview 的 height 是**含非客户区**的外框高度，
        # 不留余量在 125% 缩放下仍会压到任务栏。
        h = int(min(pref_h, max(600, wa_h - 60)))
        x = int(rect.l / scale + (wa_w - w) / 2)
        # 垂直居中：h 已是外框高度，不能再减边框，否则整体会往上飘约 55px
        y = int(rect.t / scale + max(0, (wa_h - h) / 2))
        return w, h, x, y
    except Exception:
        return pref_w, pref_h, None, None


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=f'{APP_NAME} {APP_VERSION}')
    parser.add_argument('--selftest', action='store_true',
                        help='不打开窗口，跑一遍引擎并输出 JSON 自检结果')
    args = parser.parse_args(argv)

    if args.selftest:
        return run_selftest()

    # 先声明 DPI 感知，再量屏幕（顺序不能反，见 _enable_dpi_awareness 注释）
    _enable_dpi_awareness()

    try:
        import webview
    except Exception as exc:
        print(f'[fatal] pywebview 不可用: {exc}', file=sys.stderr)
        return 2

    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        TMP_DIR.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass

    api = Api()
    # 预热词库（失败不影响启动，界面上会显示 0）
    try:
        api._ensure_db()
    except Exception:
        pass

    _w, _h, _x, _y = _screen_fit()
    window = webview.create_window(
        f'{APP_NAME} · {APP_SUBTITLE} V{APP_VERSION}',
        url=_resolve_ui_url(),
        js_api=api,
        width=_w,
        height=_h,
        x=_x,
        y=_y,
        min_size=(min(960, _w), min(620, _h)),
        frameless=True,
        easy_drag=False,
        shadow=True,
        resizable=True,
        background_color='#FAFAFA',
        text_select=True,
    )
    api.attach_window(window)
    webview.start(debug=bool(os.environ.get('NCSTUDIO_DEBUG')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
