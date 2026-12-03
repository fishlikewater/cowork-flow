#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline single-file HTML snapshot rendering for the project board.

The page is fully self-contained (no external font/script/CSS fetches): the
snapshot rides inline as JSON inside a `<script type="application/json">`
element, and every dynamic value is rendered through DOM `textContent` so a
hostile task title can never inject markup. The same template serves both
the offline `--html` export and the live `--serve` mode; the body carries
`data-live="1"` only in live mode, where "刷新" re-fetches `/api/board`
instead of reloading the stale file.
"""

from __future__ import annotations

import json
from html import escape as html_escape
from typing import Any

# Escaped first so an original `&` (as in `&lt;`) is not double-escaped, and
# `</script>` can never terminate the data element early. U+2028/U+2029 are
# legal JSON but terminate a JS string literal, so they get escaped too.
_JSON_ESCAPES = (
    ("&", "\\u0026"),
    ("<", "\\u003c"),
    (">", "\\u003e"),
    ("\u2028", "\\u2028"),
    ("\u2029", "\\u2029"),
)


def safe_inline_json(data: Any) -> str:
    """JSON text that is safe to embed inside a <script> element."""
    text = json.dumps(data, ensure_ascii=False, indent=2)
    for raw, escaped in _JSON_ESCAPES:
        text = text.replace(raw, escaped)
    return text


_CSS = """
:root { --bg:#f6f7f9; --card:#fff; --fg:#1c2330; --muted:#647089; --line:#e3e7ee; --accent:#2563eb; --ok:#15803d; --warn:#b45309; --bad:#b91c1c; }
body[data-theme="dark"] { --bg:#12161d; --card:#1b212b; --fg:#e6eaf2; --muted:#8d97ab; --line:#2a323f; --accent:#5b9dff; --ok:#4ade80; --warn:#fbbf24; --bad:#f87171; }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--fg); font:14px/1.55 "Segoe UI",system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif; }
header { position:sticky; top:0; z-index:2; background:var(--card); border-bottom:1px solid var(--line); padding:14px 20px 10px; }
h1 { font-size:18px; margin:0 0 4px; }
.meta { color:var(--muted); display:flex; flex-wrap:wrap; gap:10px; font-size:12.5px; }
.chip { background:var(--bg); border:1px solid var(--line); border-radius:10px; padding:1px 9px; }
.chip.warn { color:var(--warn); border-color:var(--warn); }
.chip.bad { color:var(--bad); border-color:var(--bad); }
.toolbar, .filters { display:flex; flex-wrap:wrap; gap:8px; margin-top:10px; align-items:center; }
button, select, input { font:inherit; color:inherit; background:var(--bg); border:1px solid var(--line); border-radius:6px; padding:4px 10px; }
button { cursor:pointer; }
button:hover { border-color:var(--accent); color:var(--accent); }
input[type="text"] { min-width:150px; }
main { max-width:1080px; margin:0 auto; padding:18px 20px 40px; }
h2 { font-size:15px; margin:22px 0 10px; color:var(--muted); }
.card { background:var(--card); border:1px solid var(--line); border-radius:10px; margin-bottom:10px; }
.card-head { display:flex; align-items:center; gap:8px; padding:10px 14px; cursor:pointer; flex-wrap:wrap; }
.chev { color:var(--muted); transition:transform .15s; }
.card.open .chev { transform:rotate(90deg); }
.name { font-weight:600; }
.badge { border-radius:9px; padding:1px 8px; font-size:12px; border:1px solid var(--line); color:var(--muted); }
.st-planning { color:var(--muted); } .st-in_progress { color:var(--accent); border-color:var(--accent); }
.st-review { color:var(--warn); border-color:var(--warn); } .st-completed { color:var(--ok); border-color:var(--ok); }
.pill { border-radius:9px; padding:1px 8px; font-size:12px; background:var(--bg); border:1px solid var(--line); }
.pill.bad { color:var(--bad); border-color:var(--bad); }
.pill.ok { color:var(--ok); }
.spacer { flex:1; }
.mini { font-size:12px; padding:2px 8px; }
.card-body { display:none; padding:0 14px 12px; color:var(--muted); }
.card.open .card-body { display:block; }
.card-body .line { margin:3px 0; }
.card-body .strong { color:var(--fg); }
ul.rejects, ul.acs { margin:4px 0 4px 18px; padding:0; }
.muted { color:var(--muted); }
footer { text-align:center; color:var(--muted); font-size:12px; padding:18px 0 26px; }
.empty { color:var(--muted); padding:26px 0; text-align:center; }
"""

# Static client script. Renders everything from the embedded JSON via
# textContent, toggles live/offline refresh behavior on the body's
# data-live flag, and never performs a non-GET request.
_JS = """
(function () {
  'use strict';
  var board = JSON.parse(document.getElementById('board-data').textContent);
  var live = document.body.getAttribute('data-live') === '1';
  var autoTimer = null;
  var filters = { q: '', status: '', assignee: '', conflictOnly: false };

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }
  function byId(id) { return document.getElementById(id); }

  function copyText(text, btn) {
    function done() { flash(btn); }
    function fallback() {
      var ta = el('textarea');
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand('copy'); } catch (err) {}
      document.body.removeChild(ta);
      done();
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, fallback);
    } else { fallback(); }
  }
  function flash(btn) {
    if (!btn) return;
    var old = btn.textContent;
    btn.textContent = '✓';
    setTimeout(function () { btn.textContent = old; }, 1000);
  }

  function refresh() {
    if (live) {
      fetch('/api/board', { cache: 'no-store' })
        .then(function (resp) { return resp.json(); })
        .then(function (next) { board = next; render(); })
        .catch(function () {});
    } else {
      location.reload();
    }
  }

  function setAuto(on) {
    if (autoTimer) { clearInterval(autoTimer); autoTimer = null; }
    if (on && live) autoTimer = setInterval(refresh, 5000);
    byId('btn-auto').textContent = on ? '自动刷新: 开' : '自动刷新: 关';
  }

  function applyTheme(theme) {
    document.body.setAttribute('data-theme', theme);
    try { localStorage.setItem('cwf-board-theme', theme); } catch (err) {}
    byId('btn-theme').textContent = theme === 'dark' ? '☀ 浅色' : '🌙 深色';
  }

  function matches(card) {
    if (filters.status && card.status !== filters.status) return false;
    if (filters.assignee && (card.assignee || '').indexOf(filters.assignee) < 0) return false;
    if (filters.conflictOnly && !card.leaseConflict) return false;
    if (filters.q) {
      var hay = [card.name, card.title, card.goal, card.assignee]
        .map(function (v) { return String(v || ''); }).join(' ').toLowerCase();
      if (hay.indexOf(filters.q) < 0) return false;
    }
    return true;
  }

  function copyButtons(card) {
    var wrap = el('span');
    wrap.className = 'spacer';
    var mk = function (label, text) {
      var btn = el('button', 'mini', label);
      btn.addEventListener('click', function (event) {
        event.stopPropagation();
        copyText(text, btn);
      });
      return btn;
    };
    wrap.appendChild(mk('复制路径', card.taskPath));
    wrap.appendChild(mk('复制 task next', './.cowork-flow/run task next ' + card.taskPath));
    wrap.appendChild(mk('复制 state', './.cowork-flow/run state ' + card.taskPath + ' --json'));
    return wrap;
  }

  function taskCard(card) {
    var node = el('div', 'card');
    var head = el('div', 'card-head');
    head.appendChild(el('span', 'chev', '▸'));
    head.appendChild(el('span', 'name', card.name));
    head.appendChild(el('span', 'badge st-' + card.status, card.status));
    if (card.assignee) head.appendChild(el('span', 'pill', card.assignee));
    if (card.gateProfile) head.appendChild(el('span', 'pill', card.gateProfile));
    if (card.leaseConflict) head.appendChild(el('span', 'pill bad', '租约冲突'));
    if (card.blocked) head.appendChild(el('span', 'pill bad', '依赖阻断'));
    if (card.review && card.review.count && card.review.latest) {
      var rev = el('span', 'pill ' + (card.review.latest.result === 'pass' ? 'ok' : 'bad'),
        '复核 ' + card.review.latest.result);
      head.appendChild(rev);
    }
    head.appendChild(copyButtons(card));

    var bodyEl = el('div', 'card-body');
    if (card.title) bodyEl.appendChild(line('标题', card.title));
    if (card.goal) bodyEl.appendChild(line('目标', card.goal));
    if (card.leaseConflict) bodyEl.appendChild(line('租约冲突', card.leaseConflict, true));
    if (card.completedAt) bodyEl.appendChild(line('完成于', card.completedAt));
    if (card.acceptance && card.acceptance.total) {
      bodyEl.appendChild(line('验收', card.acceptance.checked + '/' + card.acceptance.total + ' 已勾选'));
      var acs = el('ul', 'acs');
      (card.acceptance.items || []).forEach(function (item) {
        acs.appendChild(el('li', null, (item.checked ? '[x] ' : '[ ] ') + item.id + ': ' + item.text));
      });
      bodyEl.appendChild(acs);
    }
    if (card.evidence && card.evidence.coverage) {
      var cov = card.evidence.coverage;
      bodyEl.appendChild(line('证据', cov.withEvidence + '/' + cov.total +
        (cov.missing && cov.missing.length ? '（缺 ' + cov.missing.join(', ') + '）' : '')));
    }
    if (card.rejectedOptions && card.rejectedOptions.length) {
      bodyEl.appendChild(line('已否决', '', true));
      var rej = el('ul', 'rejects');
      card.rejectedOptions.forEach(function (item) { rej.appendChild(el('li', null, item)); });
      bodyEl.appendChild(rej);
    }
    node.appendChild(head);
    node.appendChild(bodyEl);
    head.addEventListener('click', function () { node.classList.toggle('open'); });
    return node;
  }

  function line(label, value, strong) {
    var div = el('div', 'line');
    div.appendChild(el('span', null, label + ': '));
    div.appendChild(el('span', strong ? 'strong' : null, value));
    return div;
  }

  function section(title, cards, emptyText) {
    var root = el('div');
    root.appendChild(el('h2', null, title));
    if (!cards.length) {
      root.appendChild(el('div', 'empty', emptyText));
      return root;
    }
    cards.forEach(function (card) { root.appendChild(taskCard(card)); });
    return root;
  }

  function renderMeta() {
    var meta = byId('meta');
    meta.textContent = '';
    var add = function (text, cls) { meta.appendChild(el('span', cls ? 'chip ' + cls : 'chip', text)); };
    add('分支 ' + (board.currentBranch || '(unknown)'));
    add('活动 ' + board.summary.activeCount);
    Object.keys(board.summary.byStatus || {}).sort().forEach(function (st) {
      add(st + ' ' + board.summary.byStatus[st]);
    });
    if (board.summary.leaseConflicts) add('租约冲突 ' + board.summary.leaseConflicts, 'bad');
    if (board.summary.blockedCount) add('依赖阻断 ' + board.summary.blockedCount, 'warn');
    add('归档 ' + board.summary.archivedShown + '/' + board.summary.archivedTotal);
    add(board.generatedAt);
    byId('page-title').textContent = 'cowork-flow 看板 — ' + board.projectName;
  }

  function render() {
    renderMeta();
    var app = byId('app');
    app.textContent = '';
    var active = (board.active || []).filter(matches);
    var archived = (board.archived || []).filter(matches);
    app.appendChild(section('活动任务 (' + active.length + ')', active, '没有匹配的活动任务'));
    app.appendChild(section(
      '归档任务 (' + archived.length + ' / 共 ' + board.summary.archivedTotal + ')',
      archived,
      '没有匹配的归档任务'
    ));
  }

  function bindToolbar() {
    byId('btn-refresh').addEventListener('click', refresh);
    byId('btn-copy-cmd').addEventListener('click', function () {
      copyText('./.cowork-flow/run board --html', this);
    });
    byId('btn-expand').addEventListener('click', function () {
      document.querySelectorAll('.card').forEach(function (c) { c.classList.add('open'); });
    });
    byId('btn-collapse').addEventListener('click', function () {
      document.querySelectorAll('.card').forEach(function (c) { c.classList.remove('open'); });
    });
    byId('btn-reset').addEventListener('click', function () {
      byId('filter-q').value = '';
      byId('filter-status').value = '';
      byId('filter-assignee').value = '';
      byId('filter-conflict').checked = false;
      filters = { q: '', status: '', assignee: '', conflictOnly: false };
      render();
    });
    var themeBtn = byId('btn-theme');
    themeBtn.addEventListener('click', function () {
      applyTheme(document.body.getAttribute('data-theme') === 'dark' ? 'light' : 'dark');
    });
    byId('btn-copy-json').addEventListener('click', function () {
      copyText(JSON.stringify(board, null, 2), this);
    });
    byId('btn-download-json').addEventListener('click', function () {
      var blob = new Blob([JSON.stringify(board, null, 2)], { type: 'application/json' });
      var link = el('a');
      link.href = URL.createObjectURL(blob);
      link.download = 'board-' + (board.generatedAt || '').replace(/[:T]/g, '-') + '.json';
      link.click();
      URL.revokeObjectURL(link.href);
    });
    if (!live) byId('btn-auto').disabled = true;
    byId('btn-auto').addEventListener('click', function () {
      setAuto(byId('btn-auto').textContent.indexOf('关') >= 0);
    });
    byId('filter-q').addEventListener('input', function () { filters.q = this.value.trim().toLowerCase(); render(); });
    byId('filter-status').addEventListener('change', function () { filters.status = this.value; render(); });
    byId('filter-assignee').addEventListener('input', function () { filters.assignee = this.value.trim(); render(); });
    byId('filter-conflict').addEventListener('change', function () { filters.conflictOnly = this.checked; render(); });
  }

  var saved = 'light';
  try { saved = localStorage.getItem('cwf-board-theme') || 'light'; } catch (err) {}
  applyTheme(saved);
  bindToolbar();
  render();
})();
"""

_TOOLBAR_HTML = """
<div class="toolbar">
  <button id="btn-refresh" title="重新加载看板数据">⟳ 刷新</button>
  <button id="btn-auto" title="每 5 秒自动刷新（仅实时模式）">自动刷新: 关</button>
  <button id="btn-copy-cmd" title="复制更新快照的命令">复制更新命令</button>
  <button id="btn-expand">展开全部</button>
  <button id="btn-collapse">折叠全部</button>
  <button id="btn-reset">重置筛选</button>
  <button id="btn-theme">🌙 深色</button>
  <button id="btn-copy-json">复制 JSON</button>
  <button id="btn-download-json">下载 JSON</button>
</div>
<div class="filters">
  <input id="filter-q" type="text" placeholder="搜索名称 / 标题 / 目标">
  <select id="filter-status"><option value="">全部状态</option>{{status_options}}</select>
  <input id="filter-assignee" type="text" placeholder="负责人">
  <label><input id="filter-conflict" type="checkbox"> 只看租约冲突</label>
</div>
"""


def render_board_html(snapshot: dict[str, Any], *, live: bool = False) -> str:
    """Render the self-contained board page for one snapshot."""
    statuses = ("planning", "in_progress", "review", "completed")
    known = {
        card["status"]
        for card in list(snapshot.get("active") or []) + list(snapshot.get("archived") or [])
    }
    options = list(dict.fromkeys(statuses + tuple(sorted(known))))
    filter_options = "".join(
        f'<option value="{html_escape(status)}">{html_escape(status)}</option>'
        for status in options
    )
    live_attr = ' data-live="1"' if live else ""
    page = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>cowork-flow 看板 — {html_escape(str(snapshot.get('projectName') or ''))}</title>
<style>{_CSS}</style>
</head>
<body data-theme="light"{live_attr}>
<header>
  <h1 id="page-title">cowork-flow 看板</h1>
  <div class="meta" id="meta"></div>
  {_TOOLBAR_HTML.format(status_options=filter_options)}
</header>
<main id="app"></main>
<footer>只读视图 · 数据来自项目内 .cowork-flow/ 事实层 · 由 .cowork-flow/run board 生成</footer>
<script id="board-data" type="application/json">
{safe_inline_json(snapshot)}
</script>
<script>{_JS}</script>
</body>
</html>
"""
    return page
