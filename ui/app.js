/* ==========================================================================
 * 素纸（SuZhi）V1.01 — 小说文本去广告净化工具前端控制器
 * Pure Vanilla JS · Zero Dependencies · Offline file:// Safe
 * ========================================================================== */
(function () {
  'use strict';

  var STORAGE_SETTINGS = 'ncstudio.settings.v2';
  var STORAGE_THEME = 'ncstudio.theme.v1';
  var POLL_FAST = 420;
  var POLL_IDLE = 1800;
  var AUX_POLL = 340;
  var REV_PAGE = 50;

  var $ = function (sel, root) { return (root || document).querySelector(sel); };
  var $$ = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };

  var VALID_THEMES = { light: true, dark: true, paper: true, slate: true, graphite: true };

  var STATUS_LABEL = {
    pending: '等待中',
    running: '清理中',
    done: '已完成',
    error: '失败',
    skipped: '已跳过'
  };

  var DEL_TYPE_LABEL = {
    two_pass: '行内清理',
    first_char: '首字清理',
    paragraph: '段落清理',
    pre_clean: '结构过滤',
    user_blacklist: '黑名单',
    manual_delete: '手动删除'
  };

  var DB_META = {
    phrase: { hint: '自定义黑名单词精确强制删除（白名单词优先级更高，至少 2 个字）', showCat: true, placeholder: '输入要屏蔽的广告词/水印，如：测试防盗水印 备用中转' },
    char: { hint: '广告特征单字（输入会自动拆分为单字并去重）', showCat: true, placeholder: '输入要加入的广告字，如：岜 魃 啜' },
    wl_phrase: { hint: '用户自定义白名单词（全管线生效；内置 1,340+ 常见词与自动正文保护已在后台生效）', showCat: false, placeholder: '输入需保护的专名或词组，如：林默 青云宗' },
    wl_char: { hint: '用户自定义白名单字（全管线豁免，输入会自动拆为单字）', showCat: false, placeholder: '输入受保护单字' }
  };

  var CAT_NAME = {
    custom_phrase: '自定义黑名单',
    custom: '自定义',
    number_homophone: '数字谐音',
    number_symbol: '数字/圈号',
    group_name: '群名/站点'
  };

  var S = {
    view: 'clean',
    theme: 'light',
    queue: [],
    queueSig: '',
    running: false,
    logSeq: 0,
    logCount: 0,
    pollTimer: null,
    stateReqSeq: 0,
    hideTimers: Object.create(null),
    dbSearchTimer: null,
    summary: {},
    lastOutDir: '',
    settings: {
      sameDir: true,
      outdir: '',
      minCluster: 5,
      firstChar: false,
      toc: true,
      symbolLines: false
    },
    rev: {
      taskId: '', path: '', items: [], total: 0, offset: 0,
      keep: Object.create(null), mode: 'suspicious', focus: -1,
      counts: {}, busy: false, outDir: '', totalLines: 0,
      pageSeq: 0, ctxSeq: 0,
      selectedText: '',
      manualPhrases: [],
      manualLines: Object.create(null)
    },
    db: { kind: 'phrase', data: null, query: '', busy: false },
    overlay: { drawer: false, ledger: false, confirm: false },
    confirmResolve: null
  };

  var el = {};

  function cacheDom() {
    var ids = [
      'railDrag', 'titlebar', 'titlebarDrag', 'winMinBtn', 'winMaxBtn', 'winCloseBtn', 'resizeGrips',
      'brandSub', 'navQueueBadge', 'btnDbLedger', 'railDbChars', 'railDbPhrases', 'railDbMeta',
      'themeSelect', 'themeCards', 'btnSettings', 'sbDot', 'sbText', 'sbEngine',
      'btnOpenOut', 'btnCancel', 'btnScanFirst', 'btnStart', 'btnStartLabel', 'btnSpinner',
      'wfStep1', 'wfStep2', 'wfStep3',
      'statFiles', 'statLinesIn', 'statRemoved', 'statElapsed',
      'progressLabel', 'progressPercent', 'barTrack', 'barFill',
      'btnQuickSettings', 'cfgCluster', 'cfgToc', 'cfgFirstChar', 'cfgSymbol', 'runHint',
      'dropzone', 'btnPickFiles', 'btnPickFolder', 'queueCount', 'btnClearQueue', 'queueEmpty', 'queueList',
      'btnClearLog', 'log',
      'revSource', 'revPick', 'revSrcState',
      'revAnalyze', 'revAnalyzeLabel', 'revFilterBar',
      'revCntSusp', 'revCntSeam', 'revCntCjk', 'revCntAll',
      'revSelAll', 'revKeepAll', 'revListMeta',
      'revProgWrap', 'revProg', 'revProgText', 'revList', 'revPager', 'revPrev', 'revPageInfo', 'revNext',
      'revCtxMeta', 'revSelBar', 'revSelPreview', 'revSelWhitelist', 'revSelBlacklist', 'revSelManualDel',
      'revDiffStrip', 'revDiffBefore', 'revDiffAfter', 'revCtx',
      'revManualStrip', 'revManualChips', 'revClearManual',
      'revCounts', 'revOutHint', 'revOpenDir', 'revClean', 'revCleanLabel',
      'dbBuiltinNote', 'dbSaveState', 'dbCntChar', 'dbCntPhrase', 'dbCntWlChar', 'dbCntWlPhrase',
      'dbCatSelect', 'dbAddInput', 'dbAddBtn', 'dbSearch', 'dbKindHint', 'dbFileMeta', 'dbCloud',
      'scrim', 'drawer', 'btnCloseDrawer', 'outSameDir', 'outCustomDir', 'outDirPreview', 'btnPickOutDir',
      'minCluster', 'minClusterValue', 'optToc', 'optFirstChar', 'optSymbolLines',
      'aboutVersion', 'aboutEngine', 'aboutRuntime', 'dbPath',
      'ledgerBackdrop', 'ledgerModal', 'btnCloseLedger', 'dbChars', 'dbPhrases', 'dbWhite', 'dbSize',
      'ledgerPath', 'btnGoDbView', 'btnOkLedger',
      'confirmBackdrop', 'confirmModal', 'confirmTitle', 'confirmDesc', 'confirmCancel', 'confirmOk',
      'toasts'
    ];
    for (var i = 0; i < ids.length; i += 1) {
      el[ids[i]] = document.getElementById(ids[i]);
    }
  }

  /* ---------------------------------------------------------------- API 桥接 */

  function apiReady() {
    return !!(window.pywebview && window.pywebview.api);
  }

  function invoke(name) {
    var args = Array.prototype.slice.call(arguments, 1);
    if (!apiReady() || typeof window.pywebview.api[name] !== 'function') {
      return Promise.resolve({ ok: false, msg: '桌面桥接尚未就绪' });
    }
    try {
      return Promise.resolve(window.pywebview.api[name].apply(window.pywebview.api, args))
        .catch(function (err) {
          return { ok: false, msg: (err && err.message) ? err.message : String(err || '调用异常') };
        });
    } catch (err) {
      return Promise.resolve({ ok: false, msg: (err && err.message) ? err.message : String(err) });
    }
  }

  function waitTask(taskId, onTick) {
    return new Promise(function (resolve) {
      function step() {
        invoke('aux_state', taskId).then(function (st) {
          if (!st || st.ok === false) {
            resolve(st || { ok: false, error: '查询任务状态失败' });
            return;
          }
          if (onTick) { onTick(st); }
          if (st.running) {
            window.setTimeout(step, AUX_POLL);
          } else {
            resolve(st);
          }
        });
      }
      step();
    });
  }

  /* ---------------------------------------------------------------- 工具函数 */

  function fmtInt(n) { return (Number(n) || 0).toLocaleString('zh-CN'); }
  function fmtSec(n) { return (Number(n) || 0).toFixed(1); }
  function fmtBytes(b) {
    var n = Number(b) || 0;
    if (n < 1024) { return n + ' B'; }
    if (n < 1048576) { return (n / 1024).toFixed(1) + ' KB'; }
    return (n / 1048576).toFixed(2) + ' MB';
  }
  function pathBase(p) {
    var s = String(p || '');
    var i = Math.max(s.lastIndexOf('/'), s.lastIndexOf('\\'));
    return i >= 0 ? s.slice(i + 1) : s;
  }
  function dirnameOf(p) {
    if (!p) { return ''; }
    var i = Math.max(p.lastIndexOf('\\'), p.lastIndexOf('/'));
    if (i === 2 && p.charAt(1) === ':') { return p.slice(0, 3); }
    return i > 0 ? p.slice(0, i) : '';
  }

  function toast(tone, title, detail) {
    if (!el.toasts) { return; }
    var card = document.createElement('div');
    card.className = 'toast ' + (tone || 'info');
    var h = document.createElement('strong');
    h.textContent = title || '';
    card.appendChild(h);
    if (detail) {
      var p = document.createElement('p');
      p.textContent = detail;
      card.appendChild(p);
    }
    el.toasts.appendChild(card);
    window.setTimeout(function () {
      if (card.parentNode) { card.parentNode.removeChild(card); }
    }, tone === 'error' ? 4600 : 3200);
  }

  function setBusy(btn, labelNode, busy, busyText, idleText) {
    if (btn) {
      btn.disabled = !!busy;
      btn.classList.toggle('is-busy', !!busy);
      if (busy) { btn.setAttribute('aria-busy', 'true'); }
      else { btn.removeAttribute('aria-busy'); }
    }
    if (labelNode) { labelNode.textContent = busy ? (busyText || '处理中…') : idleText; }
  }

  function paintProg(barEl, textEl, st, fallback) {
    var pct = Math.max(0, Math.min(100, Number(st && st.percent) || 0));
    if (barEl) { barEl.style.width = pct + '%'; }
    if (textEl) {
      textEl.textContent = (st && (st.error || st.msg)) || fallback || (pct + '%');
    }
  }

  function hideProgSoon(key, wrap, ms) {
    cancelHideProg(key);
    if (!wrap) { return; }
    S.hideTimers[key] = window.setTimeout(function () {
      delete S.hideTimers[key];
      wrap.hidden = true;
    }, ms);
  }
  function cancelHideProg(key) {
    if (S.hideTimers[key]) {
      window.clearTimeout(S.hideTimers[key]);
      delete S.hideTimers[key];
    }
  }

  function setEmpty(container, title, sub, small) {
    container.textContent = '';
    var box = document.createElement('div');
    box.className = 'empty-state' + (small ? ' sm' : '');
    var p = document.createElement('p');
    p.textContent = title;
    box.appendChild(p);
    if (sub) {
      var sp = document.createElement('span');
      sp.textContent = sub;
      box.appendChild(sp);
    }
    container.appendChild(box);
  }

  function closeConfirm(yes) {
    if (!S.overlay.confirm) { return; }
    S.overlay.confirm = false;
    el.confirmBackdrop.hidden = true;
    var fn = S.confirmResolve;
    S.confirmResolve = null;
    if (fn) { fn(!!yes); }
  }

  function resolveOutdir() {
    if (S.settings.sameDir) { return { ok: true, outdir: '' }; }
    var d = String(S.settings.outdir || '').trim();
    if (!d) {
      toast('warn', '尚未选择自定义输出目录', '请先在「设置」中选择输出目录，或切回「源文件同目录」');
      return { ok: false, outdir: '' };
    }
    return { ok: true, outdir: d };
  }

  /* ---------------------------------------------------------------- 主题 & 设置 */

  function applyTheme(theme) {
    S.theme = VALID_THEMES[theme] ? theme : 'light';
    document.documentElement.setAttribute('data-theme', S.theme);
    if (el.themeSelect) { el.themeSelect.value = S.theme; }
    if (el.themeCards) {
      $$('.theme-card', el.themeCards).forEach(function (card) {
        var on = card.dataset.themePick === S.theme;
        card.classList.toggle('is-active', on);
      });
    }
    try { window.localStorage.setItem(STORAGE_THEME, S.theme); } catch (e) { /* ignore */ }
    if (apiReady()) { invoke('win_set_theme', S.theme); }
  }

  function loadSettings() {
    try {
      var savedTheme = window.localStorage.getItem(STORAGE_THEME);
      applyTheme(VALID_THEMES[savedTheme] ? savedTheme : 'light');
    } catch (e) { applyTheme('light'); }

    try {
      var raw = window.localStorage.getItem(STORAGE_SETTINGS) || window.localStorage.getItem('ncstudio.settings.v1');
      if (!raw) { return; }
      var d = JSON.parse(raw);
      if (!d || typeof d !== 'object') { return; }
      if (typeof d.sameDir === 'boolean') { S.settings.sameDir = d.sameDir; }
      if (typeof d.outdir === 'string') { S.settings.outdir = d.outdir; }
      if (typeof d.minCluster === 'number' && isFinite(d.minCluster)) {
        S.settings.minCluster = Math.max(3, Math.min(10, Math.round(d.minCluster)));
      }
      if (typeof d.firstChar === 'boolean') { S.settings.firstChar = d.firstChar; }
      if (typeof d.toc === 'boolean') { S.settings.toc = d.toc; }
      if (typeof d.symbolLines === 'boolean') { S.settings.symbolLines = d.symbolLines; }
    } catch (e) { /* ignore */ }
  }

  function saveSettings() {
    try { window.localStorage.setItem(STORAGE_SETTINGS, JSON.stringify(S.settings)); } catch (e) { /* ignore */ }
  }

  function syncSettingsUI() {
    el.outSameDir.checked = !!S.settings.sameDir;
    el.outCustomDir.checked = !S.settings.sameDir;
    el.btnPickOutDir.disabled = !!S.settings.sameDir;
    el.outDirPreview.textContent = S.settings.outdir || '尚未选择目录';
    el.minCluster.value = String(S.settings.minCluster);
    el.minClusterValue.textContent = String(S.settings.minCluster);
    el.optToc.checked = !!S.settings.toc;
    el.optFirstChar.checked = !!S.settings.firstChar;
    el.optSymbolLines.checked = !!S.settings.symbolLines;

    el.cfgCluster.textContent = '簇阈值 ' + S.settings.minCluster;
    el.cfgToc.hidden = !S.settings.toc;
    el.cfgFirstChar.hidden = !S.settings.firstChar;
    el.cfgSymbol.hidden = !S.settings.symbolLines;

    var outText = S.settings.sameDir
      ? '输出：源文件同目录'
      : (S.settings.outdir ? ('输出：' + S.settings.outdir) : '输出：未指定目录');
    el.runHint.textContent = outText;
    el.runHint.title = outText;
    if (!S.rev.outDir) {
      el.revOutHint.textContent = outText + ' · 绝不覆盖原稿';
      el.revOutHint.title = el.revOutHint.textContent;
    }
  }

  /* ---------------------------------------------------------------- 抽屉 / 弹层 */

  function openDrawer() {
    S.overlay.drawer = true;
    el.scrim.hidden = false;
    el.drawer.inert = false;
    window.requestAnimationFrame(function () {
      el.scrim.classList.add('is-open');
      el.drawer.classList.add('is-open');
    });
    el.drawer.setAttribute('aria-hidden', 'false');
    el.btnSettings.setAttribute('aria-expanded', 'true');
    window.setTimeout(function () { el.btnCloseDrawer.focus(); }, 90);
  }

  function closeDrawer() {
    if (!S.overlay.drawer) { return; }
    S.overlay.drawer = false;
    el.scrim.classList.remove('is-open');
    el.drawer.classList.remove('is-open');
    el.drawer.setAttribute('aria-hidden', 'true');
    el.drawer.inert = true;
    el.btnSettings.setAttribute('aria-expanded', 'false');
    window.setTimeout(function () { if (!S.overlay.drawer) { el.scrim.hidden = true; } }, 240);
    el.btnSettings.focus();
  }

  function openLedger() {
    S.overlay.ledger = true;
    el.ledgerBackdrop.hidden = false;
    el.btnDbLedger.setAttribute('aria-expanded', 'true');
    el.btnCloseLedger.focus();
  }

  function closeLedger() {
    if (!S.overlay.ledger) { return; }
    S.overlay.ledger = false;
    el.ledgerBackdrop.hidden = true;
    el.btnDbLedger.setAttribute('aria-expanded', 'false');
    el.btnDbLedger.focus();
  }

  /* ---------------------------------------------------------------- 导航与元信息 */

  function switchView(name) {
    S.view = name;
    $$('.nav-item').forEach(function (btn) {
      var on = btn.dataset.view === name;
      btn.classList.toggle('is-active', on);
      btn.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    $$('.view').forEach(function (sec) {
      var map = { clean: 'viewClean', review: 'viewReview', db: 'viewDb' };
      var show = sec.id === map[name];
      sec.hidden = !show;
      sec.classList.toggle('is-active', show);
    });
    if (name === 'db' && !S.db.data) { loadDb(false); }
  }

  function loadMeta() {
    invoke('app_info').then(function (res) {
      if (!res || res.ok === false) { return; }
      var ver = res.version || '1.0';
      el.brandSub.textContent = '小说文本净化 · V' + ver;
      el.aboutVersion.textContent = 'V' + ver;
      el.aboutRuntime.textContent = 'Python ' + (res.py || '') + ' · ' + (res.platform || '');
      if (res.engine) {
        el.aboutEngine.textContent = res.engine;
        el.sbEngine.textContent = String(res.engine).split('·').pop().trim();
      }
    });
    invoke('db_info').then(function (res) {
      if (!res || res.ok === false) { return; }
      var c = Number(res.chars) || 0;
      var p = Number(res.phrases) || 0;
      var w = Number(res.whitelist) || 0;
      el.railDbChars.textContent = fmtInt(c);
      el.railDbPhrases.textContent = fmtInt(p);
      el.railDbMeta.textContent = '自定义白名单 ' + fmtInt(w) + ' · 内置保护开启';
      el.dbChars.textContent = fmtInt(c);
      el.dbPhrases.textContent = fmtInt(p);
      el.dbWhite.textContent = fmtInt(w);
      el.dbSize.textContent = fmtBytes(res.size);
      el.dbPath.textContent = res.path || '—';
      el.ledgerPath.textContent = res.path || '—';
    });
  }

  /* ---------------------------------------------------------------- 队列与轮询 */

  function schedulePoll(ms) {
    if (S.pollTimer) { window.clearTimeout(S.pollTimer); }
    S.pollTimer = window.setTimeout(pollLoop, ms);
  }

  function pollLoop() {
    refreshState().then(function () {
      schedulePoll(S.running ? POLL_FAST : POLL_IDLE);
    }, function () {
      schedulePoll(POLL_IDLE);
    });
  }

  function refreshState() {
    var seq = ++S.stateReqSeq;
    return invoke('state', S.logSeq).then(function (res) {
      if (seq !== S.stateReqSeq || !res || res.ok === false) { return; }
      S.running = !!res.running;
      S.queue = Array.isArray(res.items) ? res.items : [];
      S.summary = res.summary || {};
      renderQueue();
      renderSummary();
      appendLog(res.log || []);
      if (typeof res.log_seq === 'number' && res.log_seq > S.logSeq) { S.logSeq = res.log_seq; }
      updateRunControls();
      syncSelects(false);
    });
  }

  function renderSummary() {
    el.statFiles.textContent = fmtInt(S.summary.files || 0);
    el.statLinesIn.textContent = fmtInt(S.summary.lines_in || 0);
    el.statRemoved.textContent = fmtInt(S.summary.removed || 0);
    el.statElapsed.textContent = fmtSec(S.summary.elapsed || 0);

    var outDir = S.summary.last_out_dir || '';
    if (!outDir) {
      for (var i = S.queue.length - 1; i >= 0; i -= 1) {
        if (S.queue[i].status === 'done' && S.queue[i].out_path) {
          outDir = dirnameOf(S.queue[i].out_path);
          break;
        }
      }
    }
    S.lastOutDir = outDir;
    el.btnOpenOut.hidden = !S.lastOutDir;
  }

  function updateRunControls() {
    var total = S.queue.length;
    el.queueCount.textContent = total + ' 本';
    el.navQueueBadge.textContent = String(total);
    el.navQueueBadge.hidden = total === 0;
    el.btnClearQueue.disabled = S.running || total === 0;
    el.btnScanFirst.disabled = S.running || total === 0;
    el.btnStart.disabled = S.running || total === 0;
    el.btnStart.classList.toggle('is-busy', S.running);
    el.btnStartLabel.textContent = S.running ? '清理进行中…' : (total ? ('直接清理 (' + total + ')') : '直接清理');
    el.btnCancel.hidden = !S.running;
    el.sbDot.className = 'status-dot' + (S.running ? ' is-busy' : '');
    el.sbText.textContent = S.running ? '正在清理队列' : '就绪';

    var sumPct = 0;
    var doneCount = 0;
    for (var i = 0; i < total; i += 1) {
      var st = S.queue[i].status;
      if (st === 'done' || st === 'error' || st === 'skipped') {
        sumPct += 100;
        doneCount += 1;
      } else if (st === 'running') {
        sumPct += Number(S.queue[i].percent) || 0;
      }
    }
    var overall = total ? Math.round(sumPct / total) : 0;
    el.barFill.style.width = overall + '%';
    el.progressPercent.textContent = overall + '%';
    el.barTrack.setAttribute('data-active', S.running ? '1' : '0');
    if (el.wfStep1 && el.wfStep2 && el.wfStep3) {
      el.wfStep1.classList.toggle('is-active', !S.running && doneCount === 0);
      el.wfStep2.classList.toggle('is-active', total > 0 && !S.running && doneCount === 0);
      el.wfStep3.classList.toggle('is-active', S.running || (doneCount > 0 && doneCount === total));
    }
    if (!total) {
      el.progressLabel.textContent = '等待加入书稿';
    } else if (S.running) {
      el.progressLabel.textContent = '正在清理队列 · 已完成 ' + doneCount + ' / ' + total + ' 本';
    } else if (doneCount === total && doneCount > 0) {
      el.progressLabel.textContent = '本批清理已完成（共 ' + total + ' 本）';
    } else {
      el.progressLabel.textContent = '已导入 ' + total + ' 本 · 可先扫描复核，或直接清理';
    }
  }

  function openInReview(path, autoAnalyze) {
    switchView('review');
    syncSelects(true);
    var changed = S.rev.path !== path;
    el.revSource.value = path;
    el.revSource.dispatchEvent(new Event('change'));
    if (autoAnalyze && !S.running && !S.rev.busy && (changed || !S.rev.taskId)) {
      revAnalyze();
    }
  }

  function renderQueue() {
    el.queueEmpty.hidden = S.queue.length > 0;
    el.queueList.textContent = '';
    if (!S.queue.length) { return; }
    var frag = document.createDocumentFragment();
    S.queue.forEach(function (item) {
      var li = document.createElement('li');
      li.className = 'q-item';
      li.dataset.status = item.status || 'pending';

      var info = document.createElement('div');
      info.className = 'q-info';
      var name = document.createElement('div');
      name.className = 'q-name';
      name.textContent = item.name || pathBase(item.path);
      name.title = item.path || '';

      var meta = document.createElement('div');
      meta.className = 'q-meta';
      if (item.status === 'done') {
        meta.textContent = fmtInt(item.lines_in) + ' → ' + fmtInt(item.lines_out) + ' 行 · 删 '
          + fmtInt(item.removed) + ' 行 · ' + fmtSec(item.elapsed) + 's';
      } else if (item.status === 'error') {
        meta.textContent = item.error || '处理失败';
      } else if (item.status === 'running') {
        meta.textContent = fmtBytes(item.size) + ' · 进度 ' + (Number(item.percent) || 0) + '%';
      } else {
        meta.textContent = fmtBytes(item.size) + ' · ' + (item.dir || '');
      }
      info.appendChild(name);
      info.appendChild(meta);

      if (item.status === 'running') {
        var bar = document.createElement('div');
        bar.className = 'q-bar';
        var fill = document.createElement('span');
        fill.style.width = (Number(item.percent) || 0) + '%';
        bar.appendChild(fill);
        info.appendChild(bar);
      }

      var right = document.createElement('div');
      right.className = 'q-right';
      var badge = document.createElement('span');
      badge.className = 'q-badge is-' + (item.status || 'pending');
      badge.textContent = STATUS_LABEL[item.status] || '等待中';
      right.appendChild(badge);

      var revBtn = document.createElement('button');
      revBtn.type = 'button';
      revBtn.className = 'q-act is-primary';
      revBtn.textContent = '扫描复核';
      revBtn.title = '先扫描此书删除明细并进入人工复核';
      revBtn.addEventListener('click', function () {
        openInReview(item.path, true);
      });
      right.appendChild(revBtn);

      var delBtn = document.createElement('button');
      delBtn.type = 'button';
      delBtn.className = 'q-act del';
      delBtn.textContent = '移除';
      delBtn.disabled = S.running;
      delBtn.addEventListener('click', function () {
        if (S.running) { return; }
        invoke('remove_items', [item.id]).then(function (r) {
          if (!r || r.ok === false) { toast('warn', '移除失败', (r && r.msg) || ''); return; }
          refreshState();
        });
      });
      right.appendChild(delBtn);

      li.appendChild(info);
      li.appendChild(right);
      frag.appendChild(li);
    });
    el.queueList.appendChild(frag);
  }

  function appendLog(entries) {
    if (!entries || !entries.length) { return; }
    var nearBottom = (el.log.scrollHeight - el.log.scrollTop - el.log.clientHeight) < 60;
    var frag = document.createDocumentFragment();
    var added = 0;
    for (var i = 0; i < entries.length; i += 1) {
      var e = entries[i];
      if (typeof e.seq === 'number' && e.seq <= S.logSeq) { continue; }
      var row = document.createElement('div');
      row.className = 'log-line';
      row.dataset.level = e.level || 'info';
      var t = document.createElement('span');
      t.className = 'lt';
      t.textContent = '[' + (e.t || '') + ']';
      var m = document.createElement('span');
      m.className = 'lm';
      m.textContent = e.msg || '';
      row.appendChild(t);
      row.appendChild(m);
      frag.appendChild(row);
      S.logCount += 1;
      added += 1;
    }
    if (!added) { return; }
    var empty = el.log.querySelector('.log-empty');
    if (empty) { empty.parentNode.removeChild(empty); }
    el.log.appendChild(frag);
    while (S.logCount > 400 && el.log.firstChild) {
      el.log.removeChild(el.log.firstChild);
      S.logCount -= 1;
    }
    if (nearBottom) { el.log.scrollTop = el.log.scrollHeight; }
  }

  function addPaths(paths) {
    if (!paths || !paths.length) { return Promise.resolve(); }
    return invoke('add_paths', paths).then(function (res) {
      if (!res || res.ok === false) {
        toast('error', '添加失败', (res && res.msg) || '');
        return;
      }
      var added = (res.items || []).length;
      var rejected = Number(res.rejected) || 0;
      if (added > 0) {
        toast('ok', '已导入 ' + added + ' 本书稿', rejected ? ('跳过 ' + rejected + ' 个非 txt 文件') : '');
      } else if (rejected > 0) {
        toast('warn', '未发现可导入的 .txt 文件', '已跳过 ' + rejected + ' 个');
      } else {
        toast('info', '所选文件已在书单中');
      }
      return refreshState();
    });
  }

  function fillSelect(sel, preferred) {
    if (!sel) { return; }
    var prev = sel.value || preferred || '';
    var keep = '';
    for (var i = 0; i < S.queue.length; i += 1) {
      if (S.queue[i].path === prev) { keep = prev; break; }
    }
    sel.textContent = '';
    var first = document.createElement('option');
    first.value = '';
    first.textContent = S.queue.length ? '请选择待审书稿…' : '（书单为空 · 请点击右侧选文件）';
    sel.appendChild(first);
    S.queue.forEach(function (it) {
      var opt = document.createElement('option');
      opt.value = it.path;
      opt.textContent = it.name;
      opt.title = it.path;
      sel.appendChild(opt);
    });
    sel.value = keep;
  }

  function syncSelects(force) {
    var sig = S.queue.map(function (x) { return x.path; }).join('\u0000');
    if (!force && sig === S.queueSig) { return; }
    S.queueSig = sig;
    fillSelect(el.revSource, S.rev.path);
  }

  function pickIntoSelect(sel) {
    if (S.running) {
      toast('warn', '批量清理运行中，请结束后再导入文件');
      return;
    }
    invoke('pick_files').then(function (res) {
      if (!res || res.ok === false || !(res.paths || []).length) { return; }
      addPaths(res.paths).then(function () {
        var picked = res.paths[0];
        var norm = String(picked).toLowerCase().replace(/\//g, '\\');
        for (var i = 0; i < S.queue.length; i += 1) {
          if (String(S.queue[i].path).toLowerCase().replace(/\//g, '\\') === norm) {
            picked = S.queue[i].path;
            break;
          }
        }
        syncSelects(true);
        sel.value = picked;
        sel.dispatchEvent(new Event('change'));
      });
    });
  }

  /* ---------------------------------------------------------------- 扫描与清理事件 */

  function bindCleanView() {
    el.btnPickFiles.addEventListener('click', function (ev) {
      ev.stopPropagation();
      if (S.running) { toast('warn', '任务运行中，暂不可添加'); return; }
      invoke('pick_files').then(function (r) { if (r && r.ok && r.paths.length) { addPaths(r.paths); } });
    });
    el.btnPickFolder.addEventListener('click', function (ev) {
      ev.stopPropagation();
      if (S.running) { toast('warn', '任务运行中，暂不可添加'); return; }
      invoke('pick_folder').then(function (r) {
        if (!r || !r.ok || !r.path) { return; }
        invoke('scan_folder', r.path).then(function (s) {
          if (!s || !s.ok) { toast('error', '扫描目录失败', (s && s.msg) || ''); return; }
          var paths = (s.files || []).map(function (f) { return f.path; }).filter(Boolean);
          if (!paths.length) { toast('warn', '该目录内没有 .txt 文件'); return; }
          addPaths(paths);
        });
      });
    });
    el.btnClearQueue.addEventListener('click', function () {
      if (S.running || !S.queue.length) { return; }
      invoke('clear_items').then(function (r) {
        if (r && r.ok) { toast('info', '已清空待处理书单'); refreshState(); }
      });
    });
    el.btnClearLog.addEventListener('click', function () {
      el.log.textContent = '';
      var d = document.createElement('div');
      d.className = 'log-empty';
      d.textContent = '视图日志已清空（服务端仍保留最近 400 条记录）。';
      el.log.appendChild(d);
      S.logCount = 0;
    });
    el.btnScanFirst.addEventListener('click', function () {
      if (S.running || !S.queue.length) { return; }
      openInReview(S.queue[0].path, true);
    });
    el.btnStart.addEventListener('click', function () {
      if (S.running || !S.queue.length) { return; }
      var outCfg = resolveOutdir();
      if (!outCfg.ok) { return; }
      invoke('start', {
        same_dir: !!S.settings.sameDir,
        outdir: outCfg.outdir,
        min_cluster: S.settings.minCluster,
        first_char: !!S.settings.firstChar,
        toc: !!S.settings.toc,
        symbol_lines: !!S.settings.symbolLines
      }).then(function (r) {
        if (!r || r.ok === false) {
          toast('error', '无法启动清理', (r && r.msg) || '');
          return;
        }
        S.running = true;
        refreshState();
        schedulePoll(POLL_FAST);
      });
    });
    el.btnCancel.addEventListener('click', function () {
      invoke('cancel').then(function (r) {
        if (r && r.ok) { toast('warn', '已请求停止', '当前书稿完成后停止队列'); }
      });
    });
    el.btnOpenOut.addEventListener('click', function () {
      if (!S.lastOutDir) { toast('warn', '暂无可打开的输出目录'); return; }
      invoke('open_output', S.lastOutDir).then(function (r) {
        if (r && r.ok === false) { toast('error', '打开失败', r.msg || ''); }
      });
    });
    el.btnQuickSettings.addEventListener('click', openDrawer);

    /* 拖拽导入 */
    var dz = el.dropzone;
    var stop = function (ev) { ev.preventDefault(); ev.stopPropagation(); };
    ['dragenter', 'dragover'].forEach(function (evName) {
      dz.addEventListener(evName, function (ev) { stop(ev); dz.classList.add('is-over'); });
    });
    ['dragleave', 'dragend'].forEach(function (evName) {
      dz.addEventListener(evName, function (ev) { stop(ev); dz.classList.remove('is-over'); });
    });
    dz.addEventListener('drop', function (ev) {
      stop(ev);
      dz.classList.remove('is-over');
      if (S.running) { toast('warn', '任务运行中，暂不可拖入文件'); return; }
      var files = ev.dataTransfer && ev.dataTransfer.files;
      if (!files || !files.length) { return; }
      var paths = [];
      for (var i = 0; i < files.length; i += 1) {
        if (files[i].pywebviewFullPath) { paths.push(files[i].pywebviewFullPath); }
      }
      if (!paths.length) { toast('warn', '无法读取拖拽路径', '请使用「选择文件」按钮导入'); return; }
      addPaths(paths);
    });
    dz.addEventListener('click', function (ev) {
      if (ev.target && ev.target.closest && ev.target.closest('button')) { return; }
      el.btnPickFiles.click();
    });
    dz.addEventListener('keydown', function (ev) {
      if (ev.target !== dz) { return; }
      if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); el.btnPickFiles.click(); }
    });
    ['dragover', 'drop'].forEach(function (evName) {
      document.addEventListener(evName, function (ev) {
        if (dz.contains(ev.target)) { return; }
        ev.preventDefault();
      });
    });
  }

  /* ---------------------------------------------------------------- 人工复核 */

  function setRevFilterChip(mode) {
    S.rev.mode = mode;
    $$('.filter-chip', el.revFilterBar).forEach(function (btn) {
      var on = btn.dataset.mode === mode;
      btn.classList.toggle('is-active', on);
      btn.setAttribute('aria-selected', on ? 'true' : 'false');
    });
  }

  function resetReviewForPath(path) {
    S.rev.taskId = '';
    S.rev.path = path;
    S.rev.items = [];
    S.rev.total = 0;
    S.rev.offset = 0;
    S.rev.keep = Object.create(null);
    S.rev.focus = -1;
    S.rev.counts = {};
    S.rev.outDir = '';
    S.rev.totalLines = 0;
    S.rev.selectedText = '';
    S.rev.manualPhrases = [];
    S.rev.manualLines = Object.create(null);
    el.revOpenDir.hidden = true;
    el.revPager.hidden = true;
    el.revDiffStrip.hidden = true;
    updateSelToolbar('');
    renderManualStrip();
    setRevFilterChip('suspicious');
    setEmpty(el.revList, '选择书稿后点击右上角「开始扫描」', '系统会自动筛出疑似误删与拼接可疑项，复核完点击底部「确认清理」即可输出');
    setEmpty(el.revCtx, '点击左侧条目查看删除前后效果与 ±8 行上下文', '可直接在原文中划词加入白名单/黑名单，或手动标记漏删的广告片段/整行');
    el.revCtxMeta.textContent = '';
    updateRevCounts();
    syncSettingsUI();
  }

  function updateSelToolbar(txt) {
    var s = String(txt || '').trim();
    S.rev.selectedText = s;
    var ok = s.length >= 2;
    el.revSelWhitelist.disabled = !ok;
    el.revSelBlacklist.disabled = !ok;
    el.revSelManualDel.disabled = !ok;
    if (ok) {
      el.revSelPreview.classList.add('has-sel');
      el.revSelPreview.textContent = '已选中：' + (s.length > 28 ? (s.slice(0, 28) + '…') : s);
      el.revSelPreview.title = s;
    } else {
      el.revSelPreview.classList.remove('has-sel');
      el.revSelPreview.textContent = '划选下方原文可加黑白名单或标记删除，也可点行尾「删此行」';
      el.revSelPreview.title = '';
    }
  }

  function renderManualStrip() {
    var lineKeys = Object.keys(S.rev.manualLines);
    var totalM = S.rev.manualPhrases.length + lineKeys.length;
    el.revManualStrip.hidden = totalM === 0;
    el.revManualChips.textContent = '';
    if (!totalM) { return; }
    var frag = document.createDocumentFragment();
    S.rev.manualPhrases.forEach(function (ph, idx) {
      var chip = document.createElement('span');
      chip.className = 'manual-chip';
      chip.title = '本次删除片段：' + ph;
      var t = document.createElement('span');
      t.textContent = '词：' + (ph.length > 14 ? (ph.slice(0, 14) + '…') : ph);
      var rm = document.createElement('button');
      rm.type = 'button';
      rm.textContent = '×';
      rm.title = '撤销此项手动删除';
      rm.addEventListener('click', function () {
        S.rev.manualPhrases.splice(idx, 1);
        renderManualStrip();
        updateRevCounts();
      });
      chip.appendChild(t);
      chip.appendChild(rm);
      frag.appendChild(chip);
    });
    lineKeys.forEach(function (ln) {
      var chip = document.createElement('span');
      chip.className = 'manual-chip';
      chip.title = '本次删除整行：' + ln;
      var t = document.createElement('span');
      t.textContent = '行：' + (ln.length > 14 ? (ln.slice(0, 14) + '…') : ln);
      var rm = document.createElement('button');
      rm.type = 'button';
      rm.textContent = '×';
      rm.title = '撤销此行删除';
      rm.addEventListener('click', function () {
        delete S.rev.manualLines[ln];
        renderManualStrip();
        updateRevCounts();
        if (S.rev.focus >= 0) { renderRevContext(S.rev.focus, false); }
      });
      chip.appendChild(t);
      chip.appendChild(rm);
      frag.appendChild(chip);
    });
    el.revManualChips.appendChild(frag);
  }

  function updateRevCounts() {
    var c = S.rev.counts || {};
    var total = Number(c.total) || 0;
    var susp = Number(c.suspicious) || 0;
    var seam = Number(c.seam) || 0;
    var cjk = Number(c.cjk) || 0;
    var kept = Object.keys(S.rev.keep).length;
    var manualN = S.rev.manualPhrases.length + Object.keys(S.rev.manualLines).length;

    el.revCntSusp.textContent = String(susp);
    el.revCntSeam.textContent = String(seam);
    el.revCntCjk.textContent = String(cjk);
    el.revCntAll.textContent = String(total);

    el.revCounts.textContent = '共 ' + total + ' 条 · 保留 ' + kept + ' 条'
      + (manualN ? (' · 手动加删 ' + manualN + ' 处') : '');
    el.revListMeta.textContent = total
      ? ('共 ' + total + ' 处' + (susp ? (' · 重点 ' + susp) : '') + (seam ? (' · 拼接 ' + seam) : ''))
      : (S.rev.taskId ? '未检出删除项' : '尚未扫描');
    var labelExtras = [];
    if (kept) { labelExtras.push('保留 ' + kept); }
    if (manualN) { labelExtras.push('加删 ' + manualN); }
    el.revCleanLabel.textContent = labelExtras.length
      ? ('确认清理（' + labelExtras.join(' / ') + '）')
      : '确认清理';
    el.revClean.disabled = S.rev.busy || !S.rev.taskId;
  }

  function revAnalyze() {
    if (S.rev.busy) { return; }
    var path = el.revSource.value;
    if (!path) { toast('warn', '请先选择要扫描的书稿'); return; }
    cancelHideProg('rev');
    S.rev.busy = true;
    S.rev.path = path;
    S.rev.keep = Object.create(null);
    S.rev.focus = -1;
    el.revDiffStrip.hidden = true;
    setBusy(el.revAnalyze, el.revAnalyzeLabel, true, '扫描中…', '重新扫描');
    el.revProgWrap.hidden = false;
    paintProg(el.revProg, el.revProgText, { percent: 2, msg: '读取并全精度扫描全书…' });
    setEmpty(el.revList, '正在扫描删除明细与接缝风险…', '', true);

    invoke('review_analyze', path, S.settings.minCluster, !!S.settings.symbolLines, !!S.settings.firstChar)
      .then(function (res) {
        if (!res || res.ok === false) {
          S.rev.busy = false;
          setBusy(el.revAnalyze, el.revAnalyzeLabel, false, '', '开始扫描');
          setEmpty(el.revList, '无法启动扫描', (res && res.msg) || '', true);
          hideProgSoon('rev', el.revProgWrap, 1800);
          toast('error', '扫描失败', (res && res.msg) || '');
          return;
        }
        S.rev.taskId = res.task_id;
        waitTask(res.task_id, function (st) { paintProg(el.revProg, el.revProgText, st, '扫描中…'); })
          .then(function (st) {
            S.rev.busy = false;
            setBusy(el.revAnalyze, el.revAnalyzeLabel, false, '', '重新扫描');
            if (!st || st.ok === false || st.error) {
              setEmpty(el.revList, '扫描失败', (st && st.error) || '', true);
              hideProgSoon('rev', el.revProgWrap, 2000);
              toast('error', '扫描失败', (st && st.error) || '');
              return;
            }
            paintProg(el.revProg, el.revProgText, { percent: 100, msg: '扫描完成' });
            hideProgSoon('rev', el.revProgWrap, 700);
            invoke('review_result', S.rev.taskId, 0, 1, 'suspicious').then(function (probe) {
              var suspN = Number(probe && probe.counts && probe.counts.suspicious) || 0;
              var autoMode = suspN > 0 ? 'suspicious' : 'all';
              setRevFilterChip(autoMode);
              loadRevPage(0);
            });
          });
      });
  }

  function loadRevPage(offset) {
    if (!S.rev.taskId) { return; }
    var mode = S.rev.mode || 'suspicious';
    var seq = ++S.rev.pageSeq;
    var tid = S.rev.taskId;
    invoke('review_result', tid, offset, REV_PAGE, mode).then(function (res) {
      if (seq !== S.rev.pageSeq || tid !== S.rev.taskId) { return; }
      if (!res || res.ok === false) { toast('error', '读取分析结果失败', (res && res.msg) || ''); return; }
      S.rev.items = res.items || [];
      S.rev.total = Number(res.total) || 0;
      S.rev.offset = Number(res.offset) || 0;
      S.rev.counts = res.counts || {};
      S.rev.totalLines = Number(res.total_lines) || 0;
      renderRevList();
      renderRevPager();
      updateRevCounts();
      if (S.rev.items.length) {
        focusRevItem(S.rev.items[0].idx, false);
      } else {
        S.rev.focus = -1;
        el.revDiffStrip.hidden = true;
        setEmpty(el.revCtx, '当前筛选下没有可显示的条目', '可切换其他筛选标签查看', true);
        el.revCtxMeta.textContent = '';
      }
    });
  }

  function renderRevPager() {
    var filtered = Number(S.rev.counts.filtered) || 0;
    if (filtered <= REV_PAGE) { el.revPager.hidden = true; return; }
    el.revPager.hidden = false;
    var page = Math.floor(S.rev.offset / REV_PAGE) + 1;
    var pages = Math.max(1, Math.ceil(filtered / REV_PAGE));
    el.revPageInfo.textContent = page + ' / ' + pages;
    el.revPrev.disabled = page <= 1;
    el.revNext.disabled = page >= pages;
  }

  function renderRevList() {
    el.revList.textContent = '';
    if (!S.rev.items.length) {
      var emptyMsg = S.rev.taskId
        ? (S.rev.mode === 'suspicious' ? '未发现疑似误删或拼接异常' : '当前筛选下没有条目')
        : '请先点击「开始扫描」';
      setEmpty(el.revList, emptyMsg, S.rev.taskId ? '清洗结果很干净，可直接点「确认清理」或切到「全部删除」抽查' : '', true);
      return;
    }
    var frag = document.createDocumentFragment();
    S.rev.items.forEach(function (item) {
      var keep = !!S.rev.keep[item.idx];
      var card = document.createElement('div');
      card.className = 'del-card' + (S.rev.focus === item.idx ? ' is-focus' : '') + (keep ? ' is-keep' : '');
      card.dataset.idx = String(item.idx);
      card.tabIndex = 0;

      var top = document.createElement('div');
      top.className = 'del-top';
      var ln = document.createElement('span');
      ln.className = 'del-ln';
      ln.textContent = item.line_start === item.line_end ? ('L' + item.line_start) : ('L' + item.line_start + '-' + item.line_end);
      top.appendChild(ln);

      var tTag = document.createElement('span');
      tTag.className = 'tag';
      tTag.textContent = DEL_TYPE_LABEL[item.type] || '行内清理';
      top.appendChild(tTag);

      if (item.suspicious) {
        var sTag = document.createElement('span');
        sTag.className = 'tag susp';
        sTag.textContent = '疑似误删';
        top.appendChild(sTag);
      }
      if (item.seam_risk) {
        var smTag = document.createElement('span');
        smTag.className = 'tag seam';
        smTag.textContent = item.seam ? ('拼接可疑 · ' + item.seam) : '拼接可疑';
        top.appendChild(smTag);
      }
      if (!item.restorable) {
        var lTag = document.createElement('span');
        lTag.className = 'tag lock';
        lTag.textContent = item.reason === 'pre_clean' ? '结构判定' : '过短不可留';
        top.appendChild(lTag);
      }
      if (keep) {
        var kTag = document.createElement('span');
        kTag.className = 'tag keep';
        kTag.textContent = '已选保留';
        top.appendChild(kTag);
      }
      card.appendChild(top);

      var snip = document.createElement('div');
      snip.className = 'del-snippet';
      snip.textContent = item.deleted_text || '';
      card.appendChild(snip);

      if (item.after_excerpt) {
        var mini = document.createElement('div');
        mini.className = 'del-ctx-mini';
        mini.textContent = '删后：' + item.after_excerpt;
        card.appendChild(mini);
      } else if (item.prev_context || item.next_context) {
        var miniCtx = document.createElement('div');
        miniCtx.className = 'del-ctx-mini';
        miniCtx.textContent = (item.prev_context || '') + ' / ' + (item.next_context || '');
        card.appendChild(miniCtx);
      }

      var acts = document.createElement('div');
      acts.className = 'del-acts';
      var btnKeep = document.createElement('button');
      btnKeep.type = 'button';
      btnKeep.className = 'btn btn-xs ' + (keep ? 'btn-outline' : 'btn-primary');
      btnKeep.textContent = keep ? '改回删除' : '保留正文';
      btnKeep.disabled = !item.restorable;
      btnKeep.addEventListener('click', function (ev) {
        ev.stopPropagation();
        if (S.rev.keep[item.idx]) { delete S.rev.keep[item.idx]; }
        else { S.rev.keep[item.idx] = true; }
        renderRevList();
        updateRevCounts();
        if (S.rev.focus === item.idx) { renderRevContext(item.idx, false); }
      });
      acts.appendChild(btnKeep);

      var btnWl = document.createElement('button');
      btnWl.type = 'button';
      btnWl.className = 'btn btn-xs btn-outline';
      btnWl.textContent = '加白名单';
      btnWl.title = '把此条未截断原文永久加入自定义白名单词';
      btnWl.addEventListener('click', function (ev) {
        ev.stopPropagation();
        btnWl.disabled = true;
        invoke('review_add_whitelist', S.rev.taskId, item.idx).then(function (r) {
          btnWl.disabled = false;
          if (!r || r.ok === false) { toast('warn', '加白失败', (r && r.msg) || ''); return; }
          toast('ok', '已加入白名单（全管线生效）', '共 ' + (r.added || 0) + ' 项 · 已本地保存');
          loadDb(true);
          loadMeta();
        });
      });
      acts.appendChild(btnWl);
      card.appendChild(acts);

      card.addEventListener('click', function () { focusRevItem(item.idx, true); });
      card.addEventListener('keydown', function (ev) {
        if (ev.target !== card) { return; }
        if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); focusRevItem(item.idx, true); }
      });
      frag.appendChild(card);
    });
    el.revList.appendChild(frag);
  }

  function focusRevItem(idx, scrollCtx) {
    S.rev.focus = idx;
    $$('.del-card', el.revList).forEach(function (node) {
      node.classList.toggle('is-focus', Number(node.dataset.idx) === idx);
    });
    renderRevContext(idx, !!scrollCtx);
  }

  function paintDiffBefore(container, excerpt, deleting) {
    container.textContent = '';
    var txt = String(excerpt || '');
    var open = txt.indexOf('【');
    var close = open >= 0 ? txt.indexOf('】', open + 1) : -1;
    if (open >= 0 && close > open) {
      container.appendChild(document.createTextNode(txt.slice(0, open)));
      var hl = document.createElement('span');
      hl.className = deleting ? 'hl-cut' : 'hl-keep';
      hl.textContent = txt.slice(open + 1, close);
      container.appendChild(hl);
      container.appendChild(document.createTextNode(txt.slice(close + 1)));
    } else {
      container.textContent = txt;
    }
  }

  function renderRevContext(idx, scrollCtx) {
    if (!S.rev.taskId) { return; }
    var seq = ++S.rev.ctxSeq;
    var tid = S.rev.taskId;
    var found = null;
    for (var i = 0; i < S.rev.items.length; i += 1) {
      if (S.rev.items[i].idx === idx) { found = S.rev.items[i]; break; }
    }
    el.revCtxMeta.textContent = found
      ? ('L' + found.line_start + (found.line_end !== found.line_start ? ('-' + found.line_end) : '')
        + (found.seam_risk && found.seam ? (' · 接缝「' + found.seam + '」') : '')
        + ' · 共 ' + (S.rev.totalLines || '—') + ' 行')
      : '';
    invoke('review_context', tid, idx, 8).then(function (res) {
      if (seq !== S.rev.ctxSeq || tid !== S.rev.taskId) { return; }
      if (!res || res.ok === false) {
        el.revDiffStrip.hidden = true;
        setEmpty(el.revCtx, '读取上下文失败', (res && res.msg) || '', true);
        return;
      }
      var deleting = !S.rev.keep[idx];

      if (res.before_excerpt) {
        el.revDiffStrip.hidden = false;
        paintDiffBefore(el.revDiffBefore, res.before_excerpt, deleting);
        el.revDiffAfter.textContent = deleting ? (res.after_excerpt || '（整行清除）') : '（已选保留，原样输出）';
      } else {
        el.revDiffStrip.hidden = true;
      }

      el.revCtx.textContent = '';
      var probe = String(res.deleted_text || '').split('\n')[0];
      var frag = document.createDocumentFragment();
      (res.lines || []).forEach(function (line) {
        var txt = line.text || '';
        var trimTxt = txt.trim();
        var manualCut = !!(trimTxt && S.rev.manualLines[trimTxt]);
        var row = document.createElement('div');
        row.className = 'ctx-line'
          + (line.is_target ? (' is-target' + (deleting ? ' is-cut' : '')) : '')
          + (manualCut ? ' is-manual-cut' : '');
        var no = document.createElement('span');
        no.className = 'ctx-no';
        no.textContent = String(line.no);
        var body = document.createElement('span');
        body.className = 'ctx-body';
        var at = (line.is_target && probe && probe.length >= 2) ? txt.indexOf(probe) : -1;
        if (at >= 0) {
          body.appendChild(document.createTextNode(txt.slice(0, at)));
          var mk = document.createElement('span');
          mk.className = 'mark';
          mk.textContent = txt.slice(at, at + probe.length);
          if (deleting) { mk.style.textDecoration = 'line-through'; }
          body.appendChild(mk);
          body.appendChild(document.createTextNode(txt.slice(at + probe.length)));
        } else {
          body.textContent = txt;
        }
        row.appendChild(no);
        row.appendChild(body);
        if (trimTxt) {
          var delLineBtn = document.createElement('button');
          delLineBtn.type = 'button';
          delLineBtn.className = 'ctx-line-del';
          delLineBtn.textContent = manualCut ? '撤销' : '删此行';
          delLineBtn.title = manualCut ? '取消删除此行' : '标记此整行在清理时删除';
          delLineBtn.addEventListener('click', function (ev) {
            ev.stopPropagation();
            if (S.rev.manualLines[trimTxt]) { delete S.rev.manualLines[trimTxt]; }
            else { S.rev.manualLines[trimTxt] = true; }
            renderManualStrip();
            updateRevCounts();
            renderRevContext(idx, false);
          });
          row.appendChild(delLineBtn);
        } else {
          row.appendChild(document.createElement('span'));
        }
        frag.appendChild(row);
      });
      el.revCtx.appendChild(frag);
      if (scrollCtx) {
        var target = el.revCtx.querySelector('.ctx-line.is-target');
        if (target && target.scrollIntoView) { target.scrollIntoView({ block: 'center', behavior: 'smooth' }); }
      }
    });
  }

  function revClean() {
    if (S.rev.busy) { return; }
    var selPath = el.revSource.value;
    if (!S.rev.taskId || (selPath && S.rev.path && selPath !== S.rev.path)) {
      toast('warn', '请先对当前书稿点击「开始扫描」');
      return;
    }
    var outCfg = resolveOutdir();
    if (!outCfg.ok) { return; }
    var keepList = Object.keys(S.rev.keep).map(Number);
    var manPhrases = S.rev.manualPhrases.slice();
    var manLines = Object.keys(S.rev.manualLines);
    cancelHideProg('rev');
    S.rev.busy = true;
    setBusy(el.revClean, el.revCleanLabel, true, '清理中…', '确认清理');
    el.revProgWrap.hidden = false;
    paintProg(el.revProg, el.revProgText, { percent: 2, msg: '正在按当前选择执行全精度清理…' });
    el.revOpenDir.hidden = true;

    var stopped = false;
    var timer = null;
    function pollAux() {
      if (stopped) { return; }
      invoke('aux_active').then(function (st) {
        if (stopped) { return; }
        if (st && st.ok) { paintProg(el.revProg, el.revProgText, st, '清理中…'); }
        timer = window.setTimeout(pollAux, AUX_POLL);
      });
    }
    timer = window.setTimeout(pollAux, AUX_POLL);

    invoke('review_clean', S.rev.path, outCfg.outdir, keepList, S.settings.minCluster, false,
      S.rev.taskId, !!S.settings.symbolLines, !!S.settings.firstChar, !!S.settings.toc,
      manPhrases, manLines)
      .then(function (res) {
        stopped = true;
        if (timer) { window.clearTimeout(timer); }
        S.rev.busy = false;
        setBusy(el.revClean, el.revCleanLabel, false, '', '确认清理');
        updateRevCounts();
        if (!res || res.ok === false) {
          paintProg(el.revProg, el.revProgText, { percent: 0, error: (res && res.msg) || '清理失败' });
          hideProgSoon('rev', el.revProgWrap, 2200);
          toast('error', '清理失败', (res && res.msg) || '');
          return;
        }
        paintProg(el.revProg, el.revProgText, { percent: 100, msg: '完成' });
        hideProgSoon('rev', el.revProgWrap, 800);
        S.rev.outDir = res.out_dir || dirnameOf(res.out_path);
        el.revOpenDir.hidden = false;
        el.revOutHint.textContent = '已输出：' + (res.out_path || '');
        el.revOutHint.title = res.out_path || '';
        var refN = Number(res.kept_refused) || 0;
        var manN = (Number(res.manual_phrases) || 0) + (Number(res.manual_lines) || 0);
        toast(refN ? 'warn' : 'ok', '清理完成',
          (res.lines_in || 0) + ' → ' + (res.lines_out || 0) + ' 行'
          + ((res.kept_requested || 0) ? (' · 保留生效 ' + (res.kept_applied || 0) + '/' + (res.kept_requested || 0)) : '')
          + (manN ? (' · 手动加删 ' + manN + ' 处') : '')
          + (refN ? (' · 未生效 ' + refN) : ''));
        refreshState();
      });
  }

  function bindReviewView() {
    el.revPick.addEventListener('click', function () { pickIntoSelect(el.revSource); });
    el.revSource.addEventListener('change', function () {
      var p = el.revSource.value;
      if (p !== S.rev.path) { resetReviewForPath(p); }
      if (!p) { el.revSrcState.textContent = '未选择文件'; return; }
      var found = null;
      for (var i = 0; i < S.queue.length; i += 1) {
        if (S.queue[i].path === p) { found = S.queue[i]; break; }
      }
      el.revSrcState.textContent = found ? (found.name + ' · ' + fmtBytes(found.size)) : pathBase(p);
    });

    $$('.filter-chip', el.revFilterBar).forEach(function (btn) {
      btn.addEventListener('click', function () {
        var mode = btn.dataset.mode || 'all';
        setRevFilterChip(mode);
        if (S.rev.taskId) { loadRevPage(0); }
      });
    });

    el.revAnalyze.addEventListener('click', revAnalyze);
    el.revSelAll.addEventListener('click', function () {
      S.rev.keep = Object.create(null);
      renderRevList();
      updateRevCounts();
      if (S.rev.focus >= 0) { renderRevContext(S.rev.focus, false); }
    });
    el.revKeepAll.addEventListener('click', function () {
      S.rev.items.forEach(function (it) { if (it.restorable) { S.rev.keep[it.idx] = true; } });
      renderRevList();
      updateRevCounts();
      if (S.rev.focus >= 0) { renderRevContext(S.rev.focus, false); }
    });
    el.revPrev.addEventListener('click', function () { loadRevPage(Math.max(0, S.rev.offset - REV_PAGE)); });
    el.revNext.addEventListener('click', function () { loadRevPage(S.rev.offset + REV_PAGE); });
    el.revClean.addEventListener('click', revClean);
    el.revOpenDir.addEventListener('click', function () {
      if (S.rev.outDir) { invoke('open_output', S.rev.outDir); }
    });

    /* 原文预览划词监听：支持手动加白名单 / 加黑名单 / 标记本次删除 */
    function capturePreviewSelection() {
      var sel = window.getSelection ? window.getSelection() : null;
      if (!sel || sel.isCollapsed) { return; }
      var anchor = sel.anchorNode;
      var focus = sel.focusNode;
      var inPreview = (anchor && (el.revCtx.contains(anchor) || el.revDiffStrip.contains(anchor)))
        || (focus && (el.revCtx.contains(focus) || el.revDiffStrip.contains(focus)));
      if (!inPreview) { return; }
      var txt = String(sel.toString() || '').replace(/\r?\n/g, ' ').trim();
      if (txt.length >= 2) { updateSelToolbar(txt); }
    }
    el.revCtx.addEventListener('mouseup', capturePreviewSelection);
    el.revCtx.addEventListener('keyup', capturePreviewSelection);
    el.revDiffStrip.addEventListener('mouseup', capturePreviewSelection);

    el.revSelWhitelist.addEventListener('click', function () {
      var txt = S.rev.selectedText;
      if (txt.length < 2) { return; }
      el.revSelWhitelist.disabled = true;
      invoke('review_add_whitelist_text', txt).then(function (r) {
        updateSelToolbar(txt);
        if (!r || r.ok === false) { toast('warn', '加入白名单失败', (r && r.msg) || ''); return; }
        toast('ok', '已加入白名单（全管线生效）', '「' + txt + '」已保存，确认清理或重新扫描即生效');
        loadDb(true);
        loadMeta();
      });
    });

    el.revSelBlacklist.addEventListener('click', function () {
      var txt = S.rev.selectedText;
      if (txt.length < 2) { return; }
      el.revSelBlacklist.disabled = true;
      invoke('review_add_blacklist_text', txt).then(function (r) {
        updateSelToolbar(txt);
        if (!r || r.ok === false) { toast('warn', '加入黑名单失败', (r && r.msg) || ''); return; }
        toast('ok', '已加入自定义黑名单', '「' + txt + '」已保存，确认清理时将强制清除');
        loadDb(true);
        loadMeta();
      });
    });

    el.revSelManualDel.addEventListener('click', function () {
      var txt = S.rev.selectedText;
      if (txt.length < 2) { return; }
      if (S.rev.manualPhrases.indexOf(txt) < 0) {
        S.rev.manualPhrases.push(txt);
        renderManualStrip();
        updateRevCounts();
        toast('info', '已标记本次删除', '「' + txt + '」将在本次清理中清除（不写入全局词库）');
      } else {
        toast('info', '该片段已在本次手动删除清单中');
      }
    });

    el.revClearManual.addEventListener('click', function () {
      S.rev.manualPhrases = [];
      S.rev.manualLines = Object.create(null);
      renderManualStrip();
      updateRevCounts();
      if (S.rev.focus >= 0) { renderRevContext(S.rev.focus, false); }
    });
  }

  /* ---------------------------------------------------------------- 黑白名单 */

  function loadDb(silent) {
    invoke('db_dump').then(function (res) {
      if (!res || res.ok === false) {
        if (!silent) { toast('error', '读取词库失败', (res && res.msg) || ''); }
        return;
      }
      S.db.data = res;
      var c = res.counts || {};
      el.dbCntChar.textContent = String(c.chars || 0);
      el.dbCntPhrase.textContent = String(c.phrases || 0);
      el.dbCntWlChar.textContent = String(c.wl_chars || 0);
      el.dbCntWlPhrase.textContent = String(c.wl_phrases || 0);
      el.dbFileMeta.textContent = (res.path || '') + ' · ' + fmtBytes(res.size || 0);
      if (el.dbBuiltinNote && c.preset_wl) {
        el.dbBuiltinNote.textContent = '已内置 ' + fmtInt(c.preset_wl) + ' 个预设白名单词并开启单书正文自动保护，以下白名单分区仅供您按需自定义。';
      }
      renderDbKind();
    });
  }

  function renderDbKind() {
    var kind = S.db.kind;
    var meta = DB_META[kind] || DB_META.phrase;
    $$('.db-tab').forEach(function (btn) {
      var on = btn.dataset.kind === kind;
      btn.classList.toggle('is-active', on);
      btn.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    el.dbCatSelect.hidden = !meta.showCat;
    el.dbAddInput.placeholder = meta.placeholder;
    el.dbKindHint.textContent = meta.hint;
    renderDbCloud();
  }

  function renderDbCloud() {
    var d = S.db.data;
    el.dbCloud.textContent = '';
    if (!d) { setEmpty(el.dbCloud, '正在加载词库…', '', true); return; }
    var kind = S.db.kind;
    var q = String(S.db.query || '').trim().toLowerCase();
    var entries = [];
    if (kind === 'char') {
      Object.keys(d.chars || {}).sort().forEach(function (k) { entries.push({ text: k, cat: d.chars[k] }); });
    } else if (kind === 'phrase') {
      Object.keys(d.phrases || {}).sort().forEach(function (k) { entries.push({ text: k, cat: d.phrases[k] }); });
    } else if (kind === 'wl_char') {
      (d.wl_chars || []).forEach(function (k) { entries.push({ text: k, cat: '' }); });
    } else if (kind === 'wl_phrase') {
      (d.wl_phrases || []).forEach(function (k) { entries.push({ text: k, cat: '' }); });
    }
    if (q) {
      entries = entries.filter(function (e) { return e.text.toLowerCase().indexOf(q) >= 0; });
    }
    if (!entries.length) {
      var emptySub = (kind === 'wl_phrase' || kind === 'wl_char')
        ? '内置保护词库已在后台生效；如需额外保护特定人名或专有名词，可在此添加或在复核预览中划词加入'
        : '';
      setEmpty(el.dbCloud, q ? '没有匹配的词条' : '当前分区暂无自定义词条', emptySub, true);
      return;
    }
    var frag = document.createDocumentFragment();
    entries.forEach(function (entry) {
      var chip = document.createElement('span');
      chip.className = 'token-chip';
      var lbl = document.createElement('span');
      lbl.textContent = entry.text;
      chip.appendChild(lbl);
      if (entry.cat && Object.prototype.hasOwnProperty.call(CAT_NAME, entry.cat)) {
        var ct = document.createElement('span');
        ct.className = 'token-cat';
        ct.textContent = CAT_NAME[entry.cat];
        chip.appendChild(ct);
      }
      var del = document.createElement('button');
      del.type = 'button';
      del.className = 'token-del';
      del.title = '移除词条';
      del.setAttribute('aria-label', '移除 ' + entry.text);
      del.textContent = '×';
      del.addEventListener('click', function () {
        if (S.db.busy) { return; }
        S.db.busy = true;
        invoke('db_remove', kind, entry.text).then(function (r) {
          S.db.busy = false;
          if (!r || r.ok === false) { toast('warn', '无法移除', (r && r.msg) || ''); return; }
          el.dbSaveState.textContent = '已保存 · 移除 ' + entry.text;
          loadDb(true);
          loadMeta();
        });
      });
      chip.appendChild(del);
      frag.appendChild(chip);
    });
    el.dbCloud.appendChild(frag);
  }

  function addDbEntry() {
    if (S.db.busy) { return; }
    var text = String(el.dbAddInput.value || '').trim();
    if (!text) { toast('warn', '请输入要添加的内容'); return; }
    S.db.busy = true;
    el.dbAddBtn.disabled = true;
    invoke('db_add', S.db.kind, text, el.dbCatSelect.value || 'custom_phrase').then(function (r) {
      S.db.busy = false;
      el.dbAddBtn.disabled = false;
      if (!r || r.ok === false) { toast('warn', '添加未生效', (r && r.msg) || ''); return; }
      el.dbAddInput.value = '';
      el.dbSaveState.textContent = '已保存 · 新增 ' + (r.added || 0) + ' 项';
      toast('ok', '词库已更新', '新增 ' + (r.added || 0) + ' 项并本地保存');
      loadDb(true);
      loadMeta();
    });
  }

  function bindDbView() {
    $$('.db-tab').forEach(function (btn) {
      btn.addEventListener('click', function () {
        S.db.kind = btn.dataset.kind || 'phrase';
        renderDbKind();
      });
    });
    el.dbSearch.addEventListener('input', function () {
      S.db.query = el.dbSearch.value || '';
      if (S.dbSearchTimer) { window.clearTimeout(S.dbSearchTimer); }
      S.dbSearchTimer = window.setTimeout(function () {
        S.dbSearchTimer = null;
        renderDbCloud();
      }, 130);
    });
    el.dbAddBtn.addEventListener('click', addDbEntry);
    el.dbAddInput.addEventListener('keydown', function (ev) {
      if (ev.key === 'Enter') { ev.preventDefault(); addDbEntry(); }
    });
  }

  /* ---------------------------------------------------------------- 全局绑定与启动 */

  function bindGlobal() {
    $$('.nav-item').forEach(function (btn) {
      btn.addEventListener('click', function () { switchView(btn.dataset.view || 'clean'); });
    });
    el.themeSelect.addEventListener('change', function () {
      applyTheme(el.themeSelect.value);
    });
    if (el.themeCards) {
      $$('.theme-card', el.themeCards).forEach(function (card) {
        card.addEventListener('click', function () {
          applyTheme(card.dataset.themePick || 'light');
        });
      });
    }
    el.btnSettings.addEventListener('click', function () {
      if (S.overlay.drawer) { closeDrawer(); } else { openDrawer(); }
    });
    el.btnCloseDrawer.addEventListener('click', closeDrawer);
    el.scrim.addEventListener('click', closeDrawer);

    el.btnDbLedger.addEventListener('click', openLedger);
    el.btnCloseLedger.addEventListener('click', closeLedger);
    el.btnOkLedger.addEventListener('click', closeLedger);
    el.btnGoDbView.addEventListener('click', function () { closeLedger(); switchView('db'); });
    el.ledgerBackdrop.addEventListener('click', function (ev) {
      if (ev.target === el.ledgerBackdrop) { closeLedger(); }
    });

    el.confirmCancel.addEventListener('click', function () { closeConfirm(false); });
    el.confirmOk.addEventListener('click', function () { closeConfirm(true); });
    el.confirmBackdrop.addEventListener('click', function (ev) {
      if (ev.target === el.confirmBackdrop) { closeConfirm(false); }
    });

    /* 设置项绑定 */
    el.outSameDir.addEventListener('change', function () {
      S.settings.sameDir = true;
      saveSettings();
      syncSettingsUI();
    });
    el.outCustomDir.addEventListener('change', function () {
      S.settings.sameDir = false;
      saveSettings();
      syncSettingsUI();
    });
    el.btnPickOutDir.addEventListener('click', function () {
      invoke('pick_folder').then(function (r) {
        if (!r || !r.ok || !r.path) { return; }
        S.settings.outdir = r.path;
        S.settings.sameDir = false;
        saveSettings();
        syncSettingsUI();
        toast('ok', '已设置输出目录', r.path);
      });
    });
    el.minCluster.addEventListener('input', function () {
      S.settings.minCluster = Number(el.minCluster.value) || 5;
      saveSettings();
      syncSettingsUI();
    });
    el.optToc.addEventListener('change', function () {
      S.settings.toc = !!el.optToc.checked;
      saveSettings();
      syncSettingsUI();
    });
    el.optFirstChar.addEventListener('change', function () {
      S.settings.firstChar = !!el.optFirstChar.checked;
      saveSettings();
      syncSettingsUI();
    });
    el.optSymbolLines.addEventListener('change', function () {
      S.settings.symbolLines = !!el.optSymbolLines.checked;
      saveSettings();
      syncSettingsUI();
    });

    /* 键盘 Escape 与弹层焦点循环 */
    document.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape') {
        if (S.overlay.confirm) { closeConfirm(false); return; }
        if (S.overlay.ledger) { closeLedger(); return; }
        if (S.overlay.drawer) { closeDrawer(); return; }
      }
      if (ev.key === 'Tab' && S.overlay.drawer) {
        var focusables = $$('button:not(:disabled), input:not(:disabled), [tabindex="0"]', el.drawer);
        if (focusables.length) {
          var first = focusables[0];
          var last = focusables[focusables.length - 1];
          if (ev.shiftKey && document.activeElement === first) {
            ev.preventDefault();
            last.focus();
          } else if (!ev.shiftKey && document.activeElement === last) {
            ev.preventDefault();
            first.focus();
          }
        }
      }
    });
  }

  function syncMaxBtn(isMax) {
    document.body.classList.toggle('is-maximized', !!isMax);
    if (el.winMaxBtn) {
      el.winMaxBtn.title = isMax ? '向下还原' : '最大化';
      el.winMaxBtn.setAttribute('aria-label', isMax ? '向下还原' : '最大化');
    }
  }

  function toggleMaximize() {
    invoke('win_toggle_maximize').then(function (r) {
      if (r && r.ok) { syncMaxBtn(!!r.maximized); }
    });
  }

  function bindWindowChrome() {
    if (el.winMinBtn) {
      el.winMinBtn.addEventListener('click', function () { invoke('win_minimize'); });
    }
    if (el.winMaxBtn) {
      el.winMaxBtn.addEventListener('click', toggleMaximize);
    }
    if (el.winCloseBtn) {
      el.winCloseBtn.addEventListener('click', function () { invoke('win_close'); });
    }
    if (el.titlebarDrag) {
      el.titlebarDrag.addEventListener('dblclick', toggleMaximize);
    }
    if (el.railDrag) {
      el.railDrag.addEventListener('dblclick', toggleMaximize);
    }
    if (el.resizeGrips) {
      $$('.resize-grip', el.resizeGrips).forEach(function (grip) {
        grip.addEventListener('mousedown', function (ev) {
          if (ev.button !== 0) { return; }
          ev.preventDefault();
          invoke('win_start_resize', grip.dataset.edge || 'se');
        });
      });
    }
  }

  function startApp() {
    invoke('win_set_theme', S.theme);
    loadMeta();
    refreshState();
    schedulePoll(POLL_IDLE);
  }

  function boot() {
    cacheDom();
    loadSettings();
    syncSettingsUI();
    syncSelects(true);
    bindWindowChrome();
    bindGlobal();
    bindCleanView();
    bindReviewView();
    bindDbView();

    if (apiReady()) {
      startApp();
    } else {
      window.addEventListener('pywebviewready', startApp, { once: true });
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
