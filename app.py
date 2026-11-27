from flask import Flask, request, render_template_string, jsonify
import json
import os
import shlex
import shutil
import time

app = Flask(__name__)

CONFIG_FILE = '/app/settings.env'
STATUS_FILE = '/app/status.json'
HISTORY_FILE = '/app/history.jsonl'
STATS_FILE = '/app/stats.json'
DATA_DIR = '/data'
ALLOWED_KEYS = (
    'APP_MODE',
    'ARCHIVE_PASSWORD',
    'SPLIT_SIZE',
    'CPU_THREADS',
    'COMPRESS_LEVEL',
    'DELETE_AFTER_UNPACK',
)

HTML = """
<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Archiver Web</title>
<style>
  :root {
    --bg: #090d16;
    --bg-card: rgba(17, 24, 39, 0.72);
    --bg-input: rgba(15, 23, 42, 0.85);
    --border: rgba(148, 163, 184, 0.14);
    --border-focus: rgba(99, 102, 241, 0.65);
    --text: #f1f5f9;
    --text-muted: #94a3b8;
    --accent: #6366f1;
    --accent-2: #8b5cf6;
    --ok: #10b981;
    --warn: #f59e0b;
    --err: #ef4444;
    --radius: 16px;
  }

  * { box-sizing: border-box; margin: 0; padding: 0; }

  body {
    font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, sans-serif;
    background: var(--bg);
    background-image:
      radial-gradient(ellipse 80% 50% at 15% -10%, rgba(99, 102, 241, 0.18), transparent),
      radial-gradient(ellipse 60% 40% at 85% 0%, rgba(139, 92, 246, 0.12), transparent);
    color: var(--text);
    min-height: 100vh;
    padding: 24px 16px 48px;
    line-height: 1.5;
  }

  .container { max-width: 1140px; margin: 0 auto; }

  header {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    margin-bottom: 24px;
  }

  .brand { display: flex; align-items: center; gap: 14px; }

  .brand-icon {
    width: 44px;
    height: 44px;
    border-radius: 12px;
    background: linear-gradient(135deg, var(--accent), var(--accent-2));
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: 0 8px 24px rgba(99, 102, 241, 0.35);
  }

  .brand-title {
    display: flex;
    align-items: center;
    gap: 10px;
  }

  .brand h1 { font-size: 1.35rem; font-weight: 700; letter-spacing: -0.02em; }
  .brand p { font-size: 0.82rem; color: var(--text-muted); }

  .mode-pill {
    font-size: 0.72rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    padding: 3px 9px;
    border-radius: 999px;
    background: rgba(99, 102, 241, 0.18);
    color: #a5b4fc;
    border: 1px solid rgba(99, 102, 241, 0.35);
  }

  .mode-pill.unpacker {
    background: rgba(16, 185, 129, 0.16);
    color: #6ee7b7;
    border-color: rgba(16, 185, 129, 0.35);
  }

  .status-pill {
    display: inline-flex;
    align-items: center;
    gap: 10px;
    padding: 8px 16px;
    border-radius: 999px;
    background: var(--bg-card);
    border: 1px solid var(--border);
    backdrop-filter: blur(12px);
    font-size: 0.85rem;
    font-weight: 500;
    max-width: 100%;
  }

  .dot {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    flex-shrink: 0;
    background: var(--ok);
    box-shadow: 0 0 10px var(--ok);
  }

  .dot.active {
    background: var(--accent);
    box-shadow: 0 0 12px var(--accent);
    animation: pulse 1.3s infinite;
  }

  .dot.waiting {
    background: var(--warn);
    box-shadow: 0 0 12px var(--warn);
    animation: pulse 1.6s infinite;
  }

  @keyframes pulse {
    0%, 100% { opacity: 1; transform: scale(1); }
    50% { opacity: 0.45; transform: scale(1.25); }
  }

  .status-text {
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    max-width: 360px;
  }

  .stats-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 16px;
    margin-bottom: 24px;
  }

  .stat-card {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 18px 20px;
    backdrop-filter: blur(14px);
  }

  .stat-label {
    font-size: 0.78rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--text-muted);
    margin-bottom: 6px;
  }

  .stat-value { font-size: 1.45rem; font-weight: 700; letter-spacing: -0.02em; }
  .stat-sub { font-size: 0.8rem; color: var(--text-muted); margin-top: 4px; }

  .progress-track {
    height: 6px;
    background: rgba(148, 163, 184, 0.15);
    border-radius: 999px;
    overflow: hidden;
    margin-top: 10px;
  }

  .progress-fill {
    height: 100%;
    border-radius: 999px;
    background: linear-gradient(90deg, var(--accent), var(--accent-2));
    transition: width 0.4s ease;
  }

  .progress-fill.warn { background: var(--warn); }
  .progress-fill.danger { background: var(--err); }

  .main-grid {
    display: grid;
    grid-template-columns: 370px 1fr;
    gap: 20px;
    align-items: start;
  }

  .card {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 22px;
    backdrop-filter: blur(14px);
  }

  .card + .card { margin-top: 18px; }

  .card-title {
    font-size: 1rem;
    font-weight: 600;
    margin-bottom: 16px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }

  .segmented {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 6px;
    padding: 4px;
    border-radius: 12px;
    background: var(--bg-input);
    border: 1px solid var(--border);
    margin-bottom: 18px;
  }

  .seg-btn {
    border: none;
    background: transparent;
    color: var(--text-muted);
    padding: 9px 10px;
    border-radius: 9px;
    font-size: 0.86rem;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.18s;
  }

  .seg-btn.active {
    background: linear-gradient(135deg, var(--accent), var(--accent-2));
    color: #fff;
    box-shadow: 0 4px 14px rgba(99, 102, 241, 0.32);
  }

  .field { margin-bottom: 16px; }

  .field label {
    display: flex;
    justify-content: space-between;
    font-size: 0.83rem;
    color: var(--text-muted);
    margin-bottom: 6px;
  }

  .field label span.val-badge { color: var(--text); font-weight: 600; }

  .input-wrap { position: relative; display: flex; align-items: center; }

  input[type="text"],
  input[type="password"],
  input[type="number"],
  input[type="search"] {
    width: 100%;
    background: var(--bg-input);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 10px 13px;
    color: var(--text);
    font-size: 0.92rem;
    outline: none;
    transition: border-color 0.2s, box-shadow 0.2s;
  }

  input:focus {
    border-color: var(--border-focus);
    box-shadow: 0 0 0 3px rgba(99, 102, 241, 0.16);
  }

  .eye-btn {
    position: absolute;
    right: 10px;
    background: none;
    border: none;
    color: var(--text-muted);
    cursor: pointer;
    padding: 4px;
    display: flex;
    align-items: center;
  }

  .eye-btn:hover { color: var(--text); }

  .chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }

  .chip {
    background: rgba(148, 163, 184, 0.1);
    border: 1px solid var(--border);
    color: var(--text-muted);
    font-size: 0.76rem;
    padding: 4px 10px;
    border-radius: 999px;
    cursor: pointer;
    transition: all 0.15s;
  }

  .chip:hover {
    color: var(--text);
    border-color: var(--border-focus);
    background: rgba(99, 102, 241, 0.18);
  }

  input[type="range"] { width: 100%; accent-color: var(--accent); cursor: pointer; }

  .toggle-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 12px 14px;
    border-radius: 12px;
    background: var(--bg-input);
    border: 1px solid var(--border);
    margin-bottom: 16px;
  }

  .toggle-row .t-title { font-size: 0.88rem; font-weight: 500; color: var(--text); }
  .toggle-row .t-desc { font-size: 0.76rem; color: var(--text-muted); margin-top: 2px; }

  .switch {
    position: relative;
    display: inline-block;
    width: 44px;
    height: 24px;
    flex-shrink: 0;
  }

  .switch input { opacity: 0; width: 0; height: 0; }

  .slider {
    position: absolute;
    inset: 0;
    cursor: pointer;
    background: rgba(148, 163, 184, 0.28);
    border-radius: 999px;
    transition: 0.2s;
  }

  .slider:before {
    content: "";
    position: absolute;
    height: 18px;
    width: 18px;
    left: 3px;
    bottom: 3px;
    background: #fff;
    border-radius: 50%;
    transition: 0.2s;
  }

  .switch input:checked + .slider { background: var(--accent); }
  .switch input:checked + .slider:before { transform: translateX(20px); }

  .folder-hint {
    font-size: 0.78rem;
    color: var(--text-muted);
    background: rgba(148, 163, 184, 0.06);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 10px 12px;
    margin-bottom: 16px;
  }

  .folder-hint code {
    color: #c7d2fe;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 0.76rem;
  }

  .btn-primary {
    width: 100%;
    padding: 11px 16px;
    border: none;
    border-radius: 10px;
    background: linear-gradient(135deg, var(--accent), var(--accent-2));
    color: #fff;
    font-size: 0.94rem;
    font-weight: 600;
    cursor: pointer;
    transition: transform 0.12s, opacity 0.2s, box-shadow 0.2s;
    box-shadow: 0 6px 20px rgba(99, 102, 241, 0.32);
    margin-top: 4px;
  }

  .btn-primary:hover { opacity: 0.94; box-shadow: 0 8px 24px rgba(99, 102, 241, 0.45); }
  .btn-primary:active { transform: scale(0.99); }

  .maint-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
  }

  .btn-ghost {
    padding: 10px 12px;
    border-radius: 10px;
    border: 1px solid var(--border);
    background: rgba(148, 163, 184, 0.08);
    color: var(--text);
    font-size: 0.83rem;
    font-weight: 500;
    cursor: pointer;
    transition: all 0.15s;
  }

  .btn-ghost:hover {
    border-color: rgba(239, 68, 68, 0.45);
    background: rgba(239, 68, 68, 0.12);
    color: #fca5a5;
  }

  .toast {
    margin-top: 12px;
    padding: 10px 14px;
    border-radius: 10px;
    font-size: 0.85rem;
    background: rgba(16, 185, 129, 0.14);
    border: 1px solid rgba(16, 185, 129, 0.32);
    color: #6ee7b7;
    display: none;
  }

  .toast.show { display: block; }

  .search-box { margin-bottom: 14px; }

  .table-wrap { overflow-x: auto; max-height: 580px; overflow-y: auto; }

  table { width: 100%; border-collapse: collapse; font-size: 0.86rem; }

  th {
    text-align: left;
    font-size: 0.74rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--text-muted);
    padding: 10px 10px;
    border-bottom: 1px solid var(--border);
    position: sticky;
    top: 0;
    background: #111827;
  }

  td {
    padding: 11px 10px;
    border-bottom: 1px solid rgba(148, 163, 184, 0.08);
    vertical-align: middle;
  }

  tr:hover td { background: rgba(255, 255, 255, 0.02); }

  .mono {
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    font-size: 0.8rem;
  }

  .archive-cell { display: flex; align-items: center; gap: 6px; }

  .copy-btn {
    background: rgba(148, 163, 184, 0.12);
    border: 1px solid transparent;
    color: var(--text-muted);
    border-radius: 6px;
    padding: 3px 7px;
    font-size: 0.72rem;
    cursor: pointer;
    flex-shrink: 0;
  }

  .copy-btn:hover { color: var(--text); border-color: var(--border-focus); }

  .badge {
    display: inline-block;
    padding: 3px 9px;
    border-radius: 999px;
    font-size: 0.73rem;
    font-weight: 600;
  }

  .badge-ok {
    background: rgba(16, 185, 129, 0.15);
    color: #34d399;
    border: 1px solid rgba(16, 185, 129, 0.3);
  }

  .badge-err {
    background: rgba(239, 68, 68, 0.15);
    color: #f87171;
    border: 1px solid rgba(239, 68, 68, 0.3);
  }

  .mode-tag {
    display: inline-block;
    font-size: 0.68rem;
    padding: 1px 6px;
    border-radius: 6px;
    margin-right: 5px;
    background: rgba(99, 102, 241, 0.15);
    color: #a5b4fc;
  }

  .mode-tag.unpacker {
    background: rgba(16, 185, 129, 0.15);
    color: #6ee7b7;
  }

  .err-hint {
    display: block;
    font-size: 0.75rem;
    color: #fca5a5;
    margin-top: 3px;
    max-width: 240px;
    word-break: break-word;
  }

  .empty-state {
    text-align: center;
    padding: 40px 16px;
    color: var(--text-muted);
    font-size: 0.9rem;
  }

  .hidden { display: none !important; }

  .modal-backdrop {
    position: fixed;
    inset: 0;
    background: rgba(0, 0, 0, 0.65);
    backdrop-filter: blur(6px);
    display: none;
    align-items: center;
    justify-content: center;
    padding: 16px;
    z-index: 100;
  }

  .modal-backdrop.show { display: flex; }

  .modal {
    background: #111827;
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 22px;
    max-width: 400px;
    width: 100%;
    box-shadow: 0 20px 50px rgba(0, 0, 0, 0.5);
  }

  .modal h3 { font-size: 1.05rem; margin-bottom: 8px; }
  .modal p { font-size: 0.88rem; color: var(--text-muted); margin-bottom: 18px; }

  .modal-actions { display: flex; justify-content: flex-end; gap: 10px; }

  .btn-danger {
    padding: 9px 16px;
    border: none;
    border-radius: 9px;
    background: var(--err);
    color: #fff;
    font-size: 0.86rem;
    font-weight: 600;
    cursor: pointer;
  }

  @media (max-width: 900px) {
    .stats-grid { grid-template-columns: 1fr; }
    .main-grid { grid-template-columns: 1fr; }
  }
</style>
</head>
<body>
<div class="container">
  <header>
    <div class="brand">
      <div class="brand-icon">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M21 8v13H3V8"/><path d="M1 3h22v5H1z"/><path d="M10 12h4"/>
        </svg>
      </div>
      <div>
        <div class="brand-title">
          <h1>Folder Archiver</h1>
          <span class="mode-pill" id="headerModePill">Packer</span>
        </div>
        <p id="headerSub">Упаковка 7z + SHA-256 · CasaOS</p>
      </div>
    </div>
    <div class="status-pill">
      <span class="dot" id="statusDot"></span>
      <span class="status-text" id="statusText">Загрузка статуса…</span>
    </div>
  </header>

  <section class="stats-grid">
    <div class="stat-card">
      <div class="stat-label">Свободно на диске (/data)</div>
      <div class="stat-value" id="diskFree">—</div>
      <div class="stat-sub" id="diskSub">Проверка диска…</div>
      <div class="progress-track"><div class="progress-fill" id="diskBar" style="width: 0%"></div></div>
    </div>
    <div class="stat-card">
      <div class="stat-label" id="okLabel">Упаковано архивов</div>
      <div class="stat-value" id="okCount">0</div>
      <div class="stat-sub" id="okSize">Всего обработано: 0 Б</div>
    </div>
    <div class="stat-card">
      <div class="stat-label">Ошибки</div>
      <div class="stat-value" id="errCount">0</div>
      <div class="stat-sub" id="errSub">Сбойные файлы → /data/failed</div>
    </div>
  </section>

  <section class="main-grid">
    <div>
      <div class="card">
        <div class="card-title">Режим и настройки</div>
        <form id="settingsForm" method="POST">
          <input type="hidden" id="APP_MODE" name="APP_MODE" value="{{ config.get('APP_MODE', 'packer') }}">
          <div class="segmented">
            <button type="button" class="seg-btn" id="btnPacker" onclick="setMode('packer')">Packer (Упаковка)</button>
            <button type="button" class="seg-btn" id="btnUnpacker" onclick="setMode('unpacker')">Unpacker (Распаковка)</button>
          </div>

          <div class="folder-hint" id="folderHint"></div>

          <div class="field">
            <label for="ARCHIVE_PASSWORD">
              <span id="passLabel">Пароль архива</span>
              <span class="val-badge" id="passBadge">mhe=on</span>
            </label>
            <div class="input-wrap">
              <input type="password" id="ARCHIVE_PASSWORD" name="ARCHIVE_PASSWORD"
                     value="{{ config.get('ARCHIVE_PASSWORD', '12345') }}"
                     placeholder="Пусто — без пароля" style="padding-right: 38px;">
              <button type="button" class="eye-btn" onclick="togglePass()" title="Показать/скрыть">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                  <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/>
                </svg>
              </button>
            </div>
          </div>

          <div id="packerFields">
            <div class="field">
              <label for="SPLIT_SIZE">Размер тома</label>
              <input type="text" id="SPLIT_SIZE" name="SPLIT_SIZE"
                     value="{{ config.get('SPLIT_SIZE', '100m') }}"
                     placeholder="Пусто — одним файлом">
              <div class="chips">
                <button type="button" class="chip" onclick="setSplit('100m')">100m</button>
                <button type="button" class="chip" onclick="setSplit('500m')">500m</button>
                <button type="button" class="chip" onclick="setSplit('2g')">2g</button>
                <button type="button" class="chip" onclick="setSplit('')">Без разбивки</button>
              </div>
            </div>

            <div class="field">
              <label for="CPU_THREADS">Потоки CPU <span class="val-badge" id="cpuVal">{{ config.get('CPU_THREADS', '1') }}</span></label>
              <input type="range" id="CPU_THREADS" name="CPU_THREADS" min="1" max="16"
                     value="{{ config.get('CPU_THREADS', '1') }}"
                     oninput="document.getElementById('cpuVal').textContent=this.value">
            </div>

            <div class="field">
              <label for="COMPRESS_LEVEL">Уровень сжатия <span class="val-badge" id="compVal">{{ config.get('COMPRESS_LEVEL', '5') }}</span></label>
              <input type="range" id="COMPRESS_LEVEL" name="COMPRESS_LEVEL" min="0" max="9"
                     value="{{ config.get('COMPRESS_LEVEL', '5') }}"
                     oninput="updateCompLabel(this.value)">
            </div>
          </div>

          <div id="unpackerFields" class="hidden">
            <div class="toggle-row">
              <div>
                <div class="t-title">Удалять архивы после распаковки</div>
                <div class="t-desc">Если выкл. — .7z и .sha256 переносятся в /data/done</div>
              </div>
              <label class="switch">
                <input type="checkbox" id="DELETE_AFTER_UNPACK_CB"
                       {% if config.get('DELETE_AFTER_UNPACK', 'false') == 'true' %}checked{% endif %}>
                <span class="slider"></span>
              </label>
              <input type="hidden" id="DELETE_AFTER_UNPACK" name="DELETE_AFTER_UNPACK"
                     value="{{ config.get('DELETE_AFTER_UNPACK', 'false') }}">
            </div>
          </div>

          <button type="submit" class="btn-primary">Сохранить настройки</button>
          <div class="toast {% if saved %}show{% endif %}" id="saveToast">Настройки сохранены.</div>
        </form>
      </div>

      <div class="card">
        <div class="card-title">Обслуживание</div>
        <div class="maint-grid">
          <button type="button" class="btn-ghost" onclick="confirmReset('stats')">Сбросить статистику</button>
          <button type="button" class="btn-ghost" onclick="confirmReset('history')">Сбросить журнал</button>
        </div>
        <div class="toast" id="resetToast"></div>
      </div>
    </div>

    <div class="card">
      <div class="card-title">
        <span>Журнал операций</span>
        <span style="font-size: 0.78rem; color: var(--text-muted); font-weight: 400;">автообновление · 5с</span>
      </div>
      <div class="search-box">
        <input type="search" id="searchInput" placeholder="Поиск по имени файла или архива…" oninput="renderHistory()">
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Дата</th>
              <th>Файл / Папка</th>
              <th>Архив</th>
              <th>Размер</th>
              <th>Статус</th>
            </tr>
          </thead>
          <tbody id="historyBody">
            <tr><td colspan="5" class="empty-state">Загрузка журнала…</td></tr>
          </tbody>
        </table>
      </div>
    </div>
  </section>
</div>

<div class="modal-backdrop" id="confirmModal">
  <div class="modal">
    <h3 id="modalTitle">Подтверждение</h3>
    <p id="modalText"></p>
    <div class="modal-actions">
      <button type="button" class="btn-ghost" onclick="closeModal()">Отмена</button>
      <button type="button" class="btn-danger" id="modalConfirmBtn">Сбросить</button>
    </div>
  </div>
</div>

<script>
  let historyItems = [];
  let pendingResetTarget = null;

  function formatBytes(bytes) {
    if (!bytes || bytes <= 0) return '0 Б';
    const units = ['Б', 'КБ', 'МБ', 'ГБ', 'ТБ'];
    const i = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
    return (bytes / Math.pow(1024, i)).toFixed(i === 0 ? 0 : 1) + ' ' + units[i];
  }

  function escapeHtml(s) {
    return String(s || '').replace(/[&<>"']/g, c => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
    }[c]));
  }

  function setMode(mode) {
    document.getElementById('APP_MODE').value = mode;
    const isUnpacker = mode === 'unpacker';
    document.getElementById('btnPacker').classList.toggle('active', !isUnpacker);
    document.getElementById('btnUnpacker').classList.toggle('active', isUnpacker);
    document.getElementById('packerFields').classList.toggle('hidden', isUnpacker);
    document.getElementById('unpackerFields').classList.toggle('hidden', !isUnpacker);

    const pill = document.getElementById('headerModePill');
    pill.textContent = isUnpacker ? 'Unpacker' : 'Packer';
    pill.classList.toggle('unpacker', isUnpacker);
    document.getElementById('headerSub').textContent = isUnpacker
      ? 'Проверка SHA-256 и авто-распаковка · CasaOS'
      : 'Упаковка 7z + SHA-256 · CasaOS';
    document.getElementById('okLabel').textContent = isUnpacker ? 'Распаковано архивов' : 'Упаковано архивов';
    document.getElementById('passLabel').textContent = isUnpacker ? 'Пароль распаковки' : 'Пароль архива';
    document.getElementById('passBadge').textContent = isUnpacker ? '7z x' : 'mhe=on';
    document.getElementById('folderHint').innerHTML = isUnpacker
      ? 'Вход: <code>/data/watch</code> (нужен <code>.sha256</code>) → Выход: <code>/data/unpacked</code>'
      : 'Вход: <code>/data/watch</code> → Архивы + <code>.sha256</code>: <code>/data/packed</code>';
  }

  function togglePass() {
    const el = document.getElementById('ARCHIVE_PASSWORD');
    el.type = el.type === 'password' ? 'text' : 'password';
  }

  function setSplit(val) {
    document.getElementById('SPLIT_SIZE').value = val;
  }

  function updateCompLabel(v) {
    const names = {0: '0 (без сжатия)', 1: '1 (быстро)', 5: '5 (норма)', 9: '9 (ультра)'};
    document.getElementById('compVal').textContent = names[v] || v;
  }

  function copyText(text, btn) {
    navigator.clipboard.writeText(text).then(() => {
      const old = btn.textContent;
      btn.textContent = '✓';
      setTimeout(() => btn.textContent = old, 1200);
    });
  }

  function confirmReset(target) {
    pendingResetTarget = target;
    document.getElementById('modalTitle').textContent =
      target === 'stats' ? 'Сбросить статистику?' : 'Сбросить журнал и статистику?';
    document.getElementById('modalText').textContent =
      target === 'stats'
        ? 'Счётчики обработанных файлов, объёма и ошибок будут обнулены. Таблица журнала сохранится.'
        : 'Все записи в таблице журнала и счётчики статистики будут очищены. Сами файлы в папках не затрагиваются.';
    document.getElementById('confirmModal').classList.add('show');
  }

  function closeModal() {
    pendingResetTarget = null;
    document.getElementById('confirmModal').classList.remove('show');
  }

  document.getElementById('modalConfirmBtn').addEventListener('click', async () => {
    if (!pendingResetTarget) return;
    const target = pendingResetTarget;
    closeModal();
    const res = await fetch('/api/reset', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ target })
    });
    if (res.ok) {
      const toast = document.getElementById('resetToast');
      toast.textContent = target === 'stats' ? 'Статистика обнулена.' : 'Журнал и статистика очищены.';
      toast.classList.add('show');
      setTimeout(() => toast.classList.remove('show'), 3500);
      refreshStatus();
    }
  });

  function renderHistory() {
    const q = document.getElementById('searchInput').value.trim().toLowerCase();
    const tbody = document.getElementById('historyBody');
    const filtered = historyItems.filter(it =>
      !q ||
      (it.source || '').toLowerCase().includes(q) ||
      (it.archive || '').toLowerCase().includes(q)
    );

    if (!filtered.length) {
      tbody.innerHTML = '<tr><td colspan="5" class="empty-state">' +
        (historyItems.length ? 'Ничего не найдено по запросу.' : 'Журнал пока пуст — поместите файлы в /data/watch.') +
        '</td></tr>';
      return;
    }

    tbody.innerHTML = filtered.map(it => {
      const isOk = it.status === 'OK';
      const isUnpack = it.mode === 'unpacker';
      const modeTag = `<span class="mode-tag ${isUnpack ? 'unpacker' : ''}">${isUnpack ? 'UNPACK' : 'PACK'}</span>`;
      const volText = it.volumes > 1 ? ` · ${it.volumes} ч.` : '';
      const errHtml = !isOk && it.error ? `<span class="err-hint">${escapeHtml(it.error)}</span>` : '';
      return `<tr>
        <td class="mono" style="color:var(--text-muted);white-space:nowrap;">${escapeHtml(it.timestamp)}</td>
        <td style="font-weight:500;word-break:break-word;">${modeTag}${escapeHtml(it.source)}</td>
        <td>
          <div class="archive-cell">
            <span class="mono">${escapeHtml(it.archive)}</span>
            <button type="button" class="copy-btn" onclick="copyText('${escapeHtml(it.archive)}', this)" title="Копировать имя">Коп.</button>
          </div>
        </td>
        <td style="white-space:nowrap;">${formatBytes(it.size_bytes)}${volText}</td>
        <td>
          <span class="badge ${isOk ? 'badge-ok' : 'badge-err'}">${escapeHtml(it.status)}</span>
          ${errHtml}
        </td>
      </tr>`;
    }).join('');
  }

  async function refreshStatus() {
    try {
      const res = await fetch('/api/status');
      const data = await res.json();

      const dot = document.getElementById('statusDot');
      const text = document.getElementById('statusText');
      dot.className = 'dot';
      const st = data.status.state;
      const item = data.status.item || '';
      if (st === 'packing') {
        dot.classList.add('active');
        text.textContent = 'Упаковка: ' + item;
      } else if (st === 'hashing') {
        dot.classList.add('active');
        text.textContent = 'Расчёт SHA-256: ' + item;
      } else if (st === 'verifying') {
        dot.classList.add('active');
        text.textContent = 'Проверка SHA-256: ' + item;
      } else if (st === 'unpacking') {
        dot.classList.add('active');
        text.textContent = 'Распаковка: ' + item;
      } else if (st === 'waiting') {
        dot.classList.add('waiting');
        text.textContent = 'Ожидание копирования: ' + item;
      } else if (st === 'waiting_parts') {
        dot.classList.add('waiting');
        text.textContent = 'Ожидание частей: ' + item;
      } else {
        text.textContent = 'Ожидание файлов';
      }

      if (data.disk && data.disk.total > 0) {
        const usedPct = Math.round(((data.disk.total - data.disk.free) / data.disk.total) * 100);
        document.getElementById('diskFree').textContent = formatBytes(data.disk.free);
        document.getElementById('diskSub').textContent = `Занято ${usedPct}% из ${formatBytes(data.disk.total)}`;
        const bar = document.getElementById('diskBar');
        bar.style.width = usedPct + '%';
        bar.className = 'progress-fill' + (usedPct > 90 ? ' danger' : usedPct > 75 ? ' warn' : '');
      }

      document.getElementById('okCount').textContent = data.stats.ok_count;
      document.getElementById('okSize').textContent = 'Всего обработано: ' + formatBytes(data.stats.total_bytes);
      const errEl = document.getElementById('errCount');
      errEl.textContent = data.stats.err_count;
      errEl.style.color = data.stats.err_count > 0 ? 'var(--err)' : 'var(--text)';

      historyItems = data.history || [];
      renderHistory();
    } catch (e) {}
  }

  document.getElementById('settingsForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    document.getElementById('DELETE_AFTER_UNPACK').value =
      document.getElementById('DELETE_AFTER_UNPACK_CB').checked ? 'true' : 'false';
    const formData = new FormData(e.target);
    const res = await fetch('/', { method: 'POST', body: formData, headers: { 'X-Requested-With': 'fetch' } });
    if (res.ok) {
      const toast = document.getElementById('saveToast');
      toast.classList.add('show');
      setTimeout(() => toast.classList.remove('show'), 3500);
    }
  });

  setMode(document.getElementById('APP_MODE').value || 'packer');
  updateCompLabel(document.getElementById('COMPRESS_LEVEL').value);
  refreshStatus();
  setInterval(refreshStatus, 5000);
</script>
</body>
</html>
"""


def read_config():
    config = {}
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                k, v = line.split('=', 1)
                try:
                    parts = shlex.split(v)
                    config[k] = parts[0] if parts else ''
                except ValueError:
                    config[k] = v
    return config


def read_status():
    if os.path.exists(STATUS_FILE):
        try:
            with open(STATUS_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (OSError, ValueError):
            pass
    return {'state': 'idle', 'item': '', 'updated_at': ''}


def read_history(limit=200):
    items = []
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        items.append(json.loads(line))
                    except ValueError:
                        continue
        except OSError:
            pass
    items.reverse()
    return items[:limit]


def read_stats():
    if os.path.exists(STATS_FILE):
        try:
            with open(STATS_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return {
                        'ok_count': int(data.get('ok_count', 0)),
                        'err_count': int(data.get('err_count', 0)),
                        'total_bytes': int(data.get('total_bytes', 0)),
                        'reset_at': data.get('reset_at', ''),
                    }
        except (OSError, ValueError):
            pass
    return {'ok_count': 0, 'err_count': 0, 'total_bytes': 0, 'reset_at': ''}


def write_zero_stats():
    tmp = STATS_FILE + '.tmp'
    data = {
        'ok_count': 0,
        'err_count': 0,
        'total_bytes': 0,
        'reset_at': time.strftime('%Y-%m-%d %H:%M:%S'),
    }
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, STATS_FILE)


def read_disk():
    target = DATA_DIR if os.path.exists(DATA_DIR) else '/'
    try:
        usage = shutil.disk_usage(target)
        return {'total': usage.total, 'used': usage.used, 'free': usage.free}
    except OSError:
        return {'total': 0, 'used': 0, 'free': 0}


@app.route('/api/status')
def api_status():
    return jsonify({
        'mode': read_config().get('APP_MODE', 'packer'),
        'status': read_status(),
        'disk': read_disk(),
        'history': read_history(),
        'stats': read_stats(),
    })


@app.route('/api/reset', methods=['POST'])
def api_reset():
    payload = request.get_json(silent=True) or {}
    target = payload.get('target', '')
    if target not in ('stats', 'history'):
        return jsonify({'ok': False, 'error': 'Invalid target'}), 400

    write_zero_stats()
    if target == 'history':
        with open(HISTORY_FILE, 'w', encoding='utf-8') as f:
            f.write('')

    return jsonify({'ok': True, 'target': target})


@app.route('/', methods=['GET', 'POST'])
def index():
    saved = False
    if request.method == 'POST':
        mode = request.form.get('APP_MODE', 'packer').strip()
        if mode not in ('packer', 'unpacker'):
            mode = 'packer'
        delete_after = 'true' if request.form.get('DELETE_AFTER_UNPACK') == 'true' else 'false'
        values = {
            'APP_MODE': mode,
            'ARCHIVE_PASSWORD': request.form.get('ARCHIVE_PASSWORD', '').strip(),
            'SPLIT_SIZE': request.form.get('SPLIT_SIZE', '').strip(),
            'CPU_THREADS': request.form.get('CPU_THREADS', '1').strip() or '1',
            'COMPRESS_LEVEL': request.form.get('COMPRESS_LEVEL', '5').strip() or '5',
            'DELETE_AFTER_UNPACK': delete_after,
        }
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            for k in ALLOWED_KEYS:
                f.write(f"{k}={shlex.quote(values[k])}\n")
        saved = True
        if request.headers.get('X-Requested-With') == 'fetch':
            return jsonify({'ok': True})
    return render_template_string(HTML, config=read_config(), saved=saved)


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080)
