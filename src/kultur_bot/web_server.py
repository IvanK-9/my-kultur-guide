"""Lightweight local web mini-panel and static GitHub Pages exporter."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from .calendar_sync import (
    CommandRunner,
    default_runner,
    delete_calendar_event,
    list_existing_events,
    set_event_mark,
    sync_events,
)
from .markers import parse_marked_summary
from .models import DEFAULT_CALENDAR_ID, STOCKHOLM_TZ, ConcertEvent
from .scrapers import fetch_all_venues

HTML_PAGE = """<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light dark">
  <title>kultur — Афиша и отметки</title>
  <style>
    :root {
      --bg-light: #f6f7f9;
      --bg-dark: #111318;
      --surface-light: #ffffff;
      --surface-dark: #1a1e26;
      --border-light: #d9dee7;
      --border-dark: #2c3340;
      --text-light: #161a22;
      --text-dark: #eef2f7;
      --muted-light: #556070;
      --muted-dark: #9aa5b5;
      --accent-light: #1d4ed8;
      --accent-dark: #60a5fa;
      --going-bg-light: #dcfce7;
      --going-bg-dark: #143524;
      --going-fg-light: #14532d;
      --going-fg-dark: #86efac;
      --interest-bg-light: #fef9c3;
      --interest-bg-dark: #3b3012;
      --interest-fg-light: #713f12;
      --interest-fg-dark: #fde047;
      --skip-bg-light: #eceff3;
      --skip-bg-dark: #262b35;
      --skip-fg-light: #475569;
      --skip-fg-dark: #94a3b8;
      --danger-light: #b91c1c;
      --danger-dark: #f87171;
      --dirty-bg-light: #b45309;
      --dirty-bg-dark: #f59e0b;
      --dirty-fg-light: #ffffff;
      --dirty-fg-dark: #111318;
      --dirty-banner-bg-light: #fef3c7;
      --dirty-banner-bg-dark: #3b2607;
      --dirty-banner-fg-light: #78350f;
      --dirty-banner-fg-dark: #fde68a;
      --dirty-banner-border-light: #d97706;
      --dirty-banner-border-dark: #f59e0b;

      --bg: var(--bg-light);
      --surface: var(--surface-light);
      --border: var(--border-light);
      --text: var(--text-light);
      --muted: var(--muted-light);
      --accent: var(--accent-light);
      --going-bg: var(--going-bg-light);
      --going-fg: var(--going-fg-light);
      --interest-bg: var(--interest-bg-light);
      --interest-fg: var(--interest-fg-light);
      --skip-bg: var(--skip-bg-light);
      --skip-fg: var(--skip-fg-light);
      --danger: var(--danger-light);
      --dirty-bg: var(--dirty-bg-light);
      --dirty-fg: var(--dirty-fg-light);
      --dirty-banner-bg: var(--dirty-banner-bg-light);
      --dirty-banner-fg: var(--dirty-banner-fg-light);
      --dirty-banner-border: var(--dirty-banner-border-light);

      color-scheme: light dark;
      accent-color: var(--accent);
    }

    @media (prefers-color-scheme: dark) {
      :root {
        --bg: var(--bg-dark);
        --surface: var(--surface-dark);
        --border: var(--border-dark);
        --text: var(--text-dark);
        --muted: var(--muted-dark);
        --accent: var(--accent-dark);
        --going-bg: var(--going-bg-dark);
        --going-fg: var(--going-fg-dark);
        --interest-bg: var(--interest-bg-dark);
        --interest-fg: var(--interest-fg-dark);
        --skip-bg: var(--skip-bg-dark);
        --skip-fg: var(--skip-fg-dark);
        --danger: var(--danger-dark);
        --dirty-bg: var(--dirty-bg-dark);
        --dirty-fg: var(--dirty-fg-dark);
        --dirty-banner-bg: var(--dirty-banner-bg-dark);
        --dirty-banner-fg: var(--dirty-banner-fg-dark);
        --dirty-banner-border: var(--dirty-banner-border-dark);
      }
    }

    @supports (color: light-dark(white, black)) {
      :root {
        --bg: light-dark(var(--bg-light), var(--bg-dark));
        --surface: light-dark(var(--surface-light), var(--surface-dark));
        --border: light-dark(var(--border-light), var(--border-dark));
        --text: light-dark(var(--text-light), var(--text-dark));
        --muted: light-dark(var(--muted-light), var(--muted-dark));
        --accent: light-dark(var(--accent-light), var(--accent-dark));
        --going-bg: light-dark(var(--going-bg-light), var(--going-bg-dark));
        --going-fg: light-dark(var(--going-fg-light), var(--going-fg-dark));
        --interest-bg: light-dark(var(--interest-bg-light), var(--interest-bg-dark));
        --interest-fg: light-dark(var(--interest-fg-light), var(--interest-fg-dark));
        --skip-bg: light-dark(var(--skip-bg-light), var(--skip-bg-dark));
        --skip-fg: light-dark(var(--skip-fg-light), var(--skip-fg-dark));
        --danger: light-dark(var(--danger-light), var(--danger-dark));
        --dirty-bg: light-dark(var(--dirty-bg-light), var(--dirty-bg-dark));
        --dirty-fg: light-dark(var(--dirty-fg-light), var(--dirty-fg-dark));
        --dirty-banner-bg: light-dark(var(--dirty-banner-bg-light), var(--dirty-banner-bg-dark));
        --dirty-banner-fg: light-dark(var(--dirty-banner-fg-light), var(--dirty-banner-fg-dark));
        --dirty-banner-border: light-dark(var(--dirty-banner-border-light), var(--dirty-banner-border-dark));
      }
    }

    * { box-sizing: border-box; }

    body {
      margin: 0;
      font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }

    :where(a, button, select, input):focus-visible {
      outline: 3px solid var(--accent);
      outline-offset: 2px;
    }

    .visually-hidden {
      position: absolute !important;
      clip-path: inset(50%) !important;
      overflow: hidden !important;
      width: 1px !important;
      height: 1px !important;
      margin: -1px !important;
      padding: 0 !important;
      border: 0 !important;
      white-space: nowrap !important;
    }

    .container {
      max-width: 1080px;
      margin: 0 auto;
      padding: 20px 16px 48px;
    }

    header.topbar {
      border-bottom: 1px solid var(--border);
      background: var(--surface);
      position: sticky;
      top: 0;
      z-index: 10;
    }

    .topbar-inner {
      max-width: 1080px;
      margin: 0 auto;
      padding: 14px 16px;
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      align-items: center;
      justify-content: space-between;
    }

    h1 {
      font-size: 1.25rem;
      margin: 0;
      display: flex;
      align-items: center;
      gap: 8px;
    }

    .mode-pill {
      font-size: 0.78rem;
      font-weight: 500;
      padding: 2px 8px;
      border-radius: 999px;
      border: 1px solid var(--border);
      color: var(--muted);
    }

    .controls {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      align-items: center;
    }

    .seg-group {
      display: inline-flex;
      border: 1px solid var(--border);
      border-radius: 10px;
      overflow: hidden;
      background: var(--bg);
    }

    button {
      font: inherit;
      cursor: pointer;
      min-block-size: 36px;
      min-inline-size: 36px;
      padding: 6px 12px;
      border: 1px solid var(--border);
      border-radius: 8px;
      background: var(--surface);
      color: var(--text);
    }

    .seg-group button {
      border: 0;
      border-radius: 0;
      background: transparent;
      padding: 6px 12px;
    }

    .seg-group button[aria-pressed="true"] {
      background: var(--accent);
      color: #ffffff;
      font-weight: 600;
    }

    .copy {
      position: relative;
      display: inline-flex;
      align-items: center;
      gap: 8px;
    }

    .tip {
      font-size: 0.84rem;
      color: var(--muted);
      opacity: 0;
      transition: opacity 0.15s ease;
    }

    @media (prefers-reduced-motion: reduce) {
      .tip { transition: none; }
    }

    .copy-button[data-copied] + .tip,
    .copy-button[data-failed] + .tip {
      opacity: 1;
    }

    .copy-button.is-dirty {
      background: var(--dirty-bg);
      color: var(--dirty-fg);
      border-color: var(--dirty-banner-border);
      font-weight: 700;
      box-shadow: 0 0 0 3px color-mix(in srgb, var(--dirty-bg) 28%, transparent);
    }

    .dirty-banner {
      margin: 0 0 16px;
      padding: 12px 14px;
      border-radius: 10px;
      border: 2px solid var(--dirty-banner-border);
      background: var(--dirty-banner-bg);
      color: var(--dirty-banner-fg);
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      font-weight: 600;
    }

    .dirty-banner[hidden] {
      display: none;
    }

    .filter-bar {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      align-items: end;
      margin-bottom: 18px;
    }

    .field {
      display: flex;
      flex-direction: column;
      gap: 4px;
      font-size: 0.85rem;
      color: var(--muted);
    }

    input, select {
      font: inherit;
      min-block-size: 36px;
      padding: 6px 10px;
      border: 1px solid var(--border);
      border-radius: 8px;
      background: var(--surface);
      color: var(--text);
    }

    .status-banner {
      margin: 0 0 16px;
      padding: 10px 14px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: var(--surface);
      font-size: 0.92rem;
    }

    .grid {
      list-style: none;
      margin: 0;
      padding: 0;
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(310px, 1fr));
      gap: 14px;
    }

    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 14px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }

    .card.state-going {
      border-color: var(--going-fg);
      background: linear-gradient(180deg, var(--going-bg) 0%, var(--surface) 44%);
    }

    .card.state-interested {
      border-color: var(--interest-fg);
      background: linear-gradient(180deg, var(--interest-bg) 0%, var(--surface) 44%);
    }

    .card.state-skip {
      opacity: 0.72;
    }

    .card-meta {
      display: flex;
      justify-content: space-between;
      gap: 8px;
      font-size: 0.84rem;
      color: var(--muted);
    }

    .card-title {
      margin: 0;
      font-size: 1.05rem;
      line-height: 1.3;
    }

    .card-loc {
      font-size: 0.86rem;
      color: var(--muted);
      margin: 0;
    }

    .card-desc {
      margin: 0;
      font-size: 0.9rem;
    }

    .badges {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }

    .badge {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      font-size: 0.8rem;
      padding: 3px 8px;
      border-radius: 999px;
      border: 1px solid var(--border);
      background: var(--bg);
    }

    .badge.going { background: var(--going-bg); color: var(--going-fg); border-color: transparent; }
    .badge.interested { background: var(--interest-bg); color: var(--interest-fg); border-color: transparent; }
    .badge.skip { background: var(--skip-bg); color: var(--skip-fg); border-color: transparent; }

    .actions {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 6px;
      margin-top: auto;
    }

    .actions button {
      font-size: 0.86rem;
      padding: 6px 8px;
    }

    .actions button[aria-pressed="true"].btn-going {
      background: var(--going-bg);
      color: var(--going-fg);
      border-color: var(--going-fg);
      font-weight: 600;
    }

    .actions button[aria-pressed="true"].btn-interested {
      background: var(--interest-bg);
      color: var(--interest-fg);
      border-color: var(--interest-fg);
      font-weight: 600;
    }

    .actions button[aria-pressed="true"].btn-skip {
      background: var(--skip-bg);
      color: var(--skip-fg);
      border-color: var(--skip-fg);
      font-weight: 600;
    }

    .card-footer {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      padding-top: 6px;
      border-top: 1px solid var(--border);
      font-size: 0.82rem;
    }

    .card-footer a {
      color: var(--accent);
      text-decoration: none;
    }

    .card-footer a:hover { text-decoration: underline; }

    .btn-link-danger {
      border: 0;
      background: transparent;
      color: var(--danger);
      min-block-size: 28px;
      padding: 2px 6px;
      font-size: 0.8rem;
    }

    dialog {
      border: 1px solid var(--border);
      border-radius: 14px;
      background: var(--surface);
      color: var(--text);
      max-width: 420px;
      padding: 20px;
    }

    dialog::backdrop {
      background: rgba(0, 0, 0, 0.5);
    }

    .dialog-actions {
      display: flex;
      justify-content: flex-end;
      gap: 8px;
      margin-top: 16px;
    }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <h1><span id="heading-title">kultur — Лента афиши</span> <span id="mode-pill" class="mode-pill">…</span></h1>
      <div class="controls">
        <div class="seg-group" role="group" id="who-group" aria-label="Кто отмечает">
          <button type="button" id="who-ivan" aria-pressed="true">Иван</button>
          <button type="button" id="who-arina" aria-pressed="false">Арина</button>
          <button type="button" id="who-jan" aria-pressed="false">Jan</button>
        </div>
        <div class="seg-group" role="group" aria-label="Language">
          <button type="button" id="lang-ru" aria-pressed="true">RU</button>
          <button type="button" id="lang-en" aria-pressed="false">EN</button>
        </div>
        <button type="button" id="btn-refresh">Обновить</button>
        <button type="button" id="btn-sync" hidden>Подтянуть афиши</button>
        <span class="copy">
          <button type="button" id="btn-copy-top" class="copy-button" command="--copy" commandfor="export-summary">Скопировать отметки</button>
          <span class="tip" role="status"></span>
        </span>
      </div>
    </div>
  </header>

  <main class="container">
    <section class="filter-bar" id="filter-bar" aria-label="Фильтры">
      <div class="field">
        <label for="filter-search" id="lbl-search">Поиск</label>
        <input id="filter-search" type="search" placeholder="Группа, жанр, площадка...">
      </div>
      <div class="field">
        <label for="filter-status" id="lbl-status">Статус</label>
        <select id="filter-status">
          <option value="all">Все предстоящие</option>
          <option value="unmarked">Ещё не смотрели</option>
          <option value="interested">Интересно 👀</option>
          <option value="going">Приду ✅</option>
          <option value="both">Совпало у друзей 🔥</option>
          <option value="skip">Скрыть «Не приду»</option>
        </select>
      </div>
      <div class="field">
        <label for="filter-days" id="lbl-days">Горизонт</label>
        <select id="filter-days">
          <option value="14">14</option>
          <option value="30" selected>30</option>
          <option value="90">90</option>
          <option value="180">180</option>
        </select>
      </div>
    </section>

    <div id="dirty-banner" class="dirty-banner" role="status" hidden>
      <span id="dirty-text">⚠️ Возникли изменения, сохраните и отправьте другу свой выбор.</span>
      <span class="copy">
        <button type="button" id="btn-copy-banner" class="copy-button is-dirty" command="--copy" commandfor="export-summary">Скопировать отметки</button>
        <span class="tip" role="status"></span>
      </span>
    </div>

    <p id="status-banner" class="status-banner" aria-live="polite">Загружаю события из календаря kultur...</p>
    <textarea id="export-summary" class="visually-hidden" readonly aria-label="Сводка отмеченных событий"></textarea>

    <ul id="events-grid" class="grid"></ul>
  </main>

  <dialog id="confirm-dialog" aria-labelledby="dialog-title">
    <h2 id="dialog-title" style="margin:0 0 8px;font-size:1.1rem;">Удалить событие?</h2>
    <p id="dialog-body" style="margin:0;color:var(--muted);"></p>
    <div class="dialog-actions">
      <button type="button" id="dialog-cancel">Отмена</button>
      <button type="button" id="dialog-confirm" style="color:var(--danger);font-weight:600;">Удалить</button>
    </div>
  </dialog>

  <script>
    const STORAGE_KEY = 'kultur_local_marks_v1';
    const DIRTY_KEY = 'kultur_dirty_v1';
    const LANG_KEY = 'kultur_lang_v1';

    const I18N = {
      ru: {
        pageTitle: 'kultur — Афиша и отметки',
        heading: 'kultur — Лента афиши',
        whoLabel: 'Кто отмечает',
        names: { ivan: 'Иван', arina: 'Арина', jan: 'Jan' },
        refresh: 'Обновить',
        sync: 'Подтянуть афиши',
        copy: 'Скопировать отметки',
        copyDirty: 'Скопировать отметки (есть изменения!)',
        dirtyText: '⚠️ Возникли изменения, сохраните и отправьте другу свой выбор.',
        copied: 'Скопировано',
        copyFailed: 'Не удалось скопировать',
        searchLabel: 'Поиск',
        searchPh: 'Группа, жанр, площадка...',
        statusLabel: 'Статус',
        daysLabel: 'Горизонт (дней)',
        statusOpts: {
          all: 'Все предстоящие',
          unmarked: 'Ещё не смотрели',
          interested: 'Интересно 👀',
          going: 'Приду ✅',
          both: 'Совпало у 2+ друзей 🔥',
          skip: 'Скрыть «Не приду»',
        },
        loading: 'Загружаю события...',
        saving: 'Сохраняю отметку в Google Календарь...',
        deleting: 'Удаляю событие...',
        syncing: 'Собираю новые анонсы с площадок...',
        livePill: 'онлайн · Google Календарь',
        staticPill: 'GitHub Pages',
        recurring: '↻ Еженедельно',
        noLoc: 'Локация не указана',
        noDesc: 'Без описания',
        badges: { going: '✅ Приду', interested: '👀 Интересно', skip: '✖ Не приду', none: '—' },
        btns: { interested: '👀 Интересно', going: '✅ Приду', skip: '✖ Не приду', none: '↺ Снять отметку' },
        gcalLink: 'Google Календарь',
        srcLink: 'Афиша',
        delBtn: 'Удалить',
        delTitle: 'Удалить событие?',
        delBody: (t) => `«${t}» будет удалено из календаря kultur.`,
        cancel: 'Отмена',
        bannerStatic: (v, dt) => `Показано ${v} событий (снимок: ${dt || 'актуален'}). Отметки сохраняются в браузере.`,
        bannerLive: (v, total) => `Показано ${v} из ${total} событий в kultur.`,
        bannerSync: (c, s) => `Афиши обновлены: добавлено ${c}, пропущено ${s}.`,
        noMarksExport: 'Пока нет отмеченных мероприятий.',
        locale: 'ru-RU',
      },
      en: {
        pageTitle: 'kultur — Stockholm Events & Picks',
        heading: 'kultur — Events Feed',
        whoLabel: 'Who is marking',
        names: { ivan: 'Ivan', arina: 'Arina', jan: 'Jan' },
        refresh: 'Refresh',
        sync: 'Sync venues',
        copy: 'Copy marks',
        copyDirty: 'Copy marks (unsaved changes!)',
        dirtyText: '⚠️ Unsaved changes — copy your marks and send them to your friend.',
        copied: 'Copied',
        copyFailed: 'Copy failed',
        searchLabel: 'Search',
        searchPh: 'Band, genre, venue...',
        statusLabel: 'Status',
        daysLabel: 'Horizon (days)',
        statusOpts: {
          all: 'All upcoming',
          unmarked: 'Unmarked',
          interested: 'Interested 👀',
          going: 'Going ✅',
          both: '2+ friends interested/going 🔥',
          skip: 'Hide "Skip"',
        },
        loading: 'Loading events...',
        saving: 'Saving mark to Google Calendar...',
        deleting: 'Deleting event...',
        syncing: 'Scraping venues...',
        livePill: 'live · Google Calendar',
        staticPill: 'GitHub Pages',
        recurring: '↻ Weekly',
        noLoc: 'Location TBA',
        noDesc: 'No description',
        badges: { going: '✅ Going', interested: '👀 Interested', skip: '✖ Skip', none: '—' },
        btns: { interested: '👀 Interested', going: '✅ Going', skip: '✖ Skip', none: '↺ Clear' },
        gcalLink: 'Google Calendar',
        srcLink: 'Event page',
        delBtn: 'Delete',
        delTitle: 'Delete event?',
        delBody: (t) => `"${t}" will be removed from kultur calendar.`,
        cancel: 'Cancel',
        bannerStatic: (v, dt) => `Showing ${v} events (snapshot: ${dt || 'latest'}). Marks are stored locally in your browser.`,
        bannerLive: (v, total) => `Showing ${v} of ${total} events in kultur.`,
        bannerSync: (c, s) => `Venues synced: added ${c}, skipped ${s}.`,
        noMarksExport: 'No marked events yet.',
        locale: 'en-GB',
      },
    };

    function detectInitialLang() {
      const param = new URLSearchParams(window.location.search).get('lang');
      if (param === 'en' || param === 'ru') return param;
      try {
        const saved = localStorage.getItem(LANG_KEY);
        if (saved === 'en' || saved === 'ru') return saved;
      } catch {}
      return 'ru';
    }

    const state = {
      lang: detectInitialLang(),
      mode: 'live',
      person: detectInitialLang() === 'en' ? 'jan' : 'ivan',
      events: [],
      pendingDeleteId: null,
      generatedAtIso: null,
      dirty: false,
    };

    const gridEl = document.getElementById('events-grid');
    const bannerEl = document.getElementById('status-banner');
    const dirtyBannerEl = document.getElementById('dirty-banner');
    const copyTopBtnEl = document.getElementById('btn-copy-top');
    const copyBannerBtnEl = document.getElementById('btn-copy-banner');
    const pillEl = document.getElementById('mode-pill');
    const syncBtnEl = document.getElementById('btn-sync');
    const exportEl = document.getElementById('export-summary');
    const searchEl = document.getElementById('filter-search');
    const statusEl = document.getElementById('filter-status');
    const daysEl = document.getElementById('filter-days');
    const dialogEl = document.getElementById('confirm-dialog');

    function t(key) {
      return I18N[state.lang][key];
    }

    function setBanner(msg) {
      bannerEl.textContent = msg;
    }

    function applyTranslations() {
      const tr = I18N[state.lang];
      document.documentElement.lang = state.lang;
      document.title = tr.pageTitle;
      document.getElementById('heading-title').textContent = tr.heading;
      document.getElementById('who-group').setAttribute('aria-label', tr.whoLabel);
      document.getElementById('who-ivan').textContent = tr.names.ivan;
      document.getElementById('who-arina').textContent = tr.names.arina;
      document.getElementById('who-jan').textContent = tr.names.jan;
      document.getElementById('lang-ru').setAttribute('aria-pressed', String(state.lang === 'ru'));
      document.getElementById('lang-en').setAttribute('aria-pressed', String(state.lang === 'en'));
      document.getElementById('who-ivan').setAttribute('aria-pressed', String(state.person === 'ivan'));
      document.getElementById('who-arina').setAttribute('aria-pressed', String(state.person === 'arina'));
      document.getElementById('who-jan').setAttribute('aria-pressed', String(state.person === 'jan'));
      document.getElementById('btn-refresh').textContent = tr.refresh;
      syncBtnEl.textContent = tr.sync;
      copyBannerBtnEl.textContent = tr.copy;
      document.getElementById('dirty-text').textContent = tr.dirtyText;
      document.getElementById('lbl-search').textContent = tr.searchLabel;
      searchEl.placeholder = tr.searchPh;
      document.getElementById('lbl-status').textContent = tr.statusLabel;
      document.getElementById('lbl-days').textContent = tr.daysLabel;
      for (const opt of statusEl.options) {
        if (tr.statusOpts[opt.value]) opt.textContent = tr.statusOpts[opt.value];
      }
      document.getElementById('dialog-title').textContent = tr.delTitle;
      document.getElementById('dialog-cancel').textContent = tr.cancel;
      document.getElementById('dialog-confirm').textContent = tr.delBtn;
      pillEl.textContent = state.mode === 'static' ? tr.staticPill : tr.livePill;
      setDirty(state.dirty, false);
    }

    function setDirty(isDirty, persist = true) {
      state.dirty = Boolean(isDirty);
      dirtyBannerEl.hidden = !state.dirty;
      copyTopBtnEl.classList.toggle('is-dirty', state.dirty);
      copyTopBtnEl.textContent = state.dirty ? t('copyDirty') : t('copy');
      if (persist && state.mode === 'static') {
        try {
          if (state.dirty) localStorage.setItem(DIRTY_KEY, '1');
          else localStorage.removeItem(DIRTY_KEY);
        } catch {}
      }
    }

    function readLocalMarks() {
      try {
        return JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}');
      } catch {
        return {};
      }
    }

    function writeLocalMarks(map) {
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(map));
      } catch {}
    }

    function safeExternalUrl(raw) {
      if (!raw) return null;
      try {
        const parsed = new URL(raw);
        if (parsed.protocol === 'https:' || parsed.protocol === 'http:') {
          return parsed.toString();
        }
      } catch {}
      return null;
    }

    function formatDateRange(startIso, endIso) {
      if (!startIso) return '';
      const loc = t('locale');
      const start = new Date(startIso);
      const dayFmt = new Intl.DateTimeFormat(loc, {
        weekday: 'short', day: 'numeric', month: 'short', timeZone: 'Europe/Stockholm'
      });
      const timeFmt = new Intl.DateTimeFormat(loc, {
        hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Stockholm'
      });
      const endPart = endIso ? ' – ' + timeFmt.format(new Date(endIso)) : '';
      return `${dayFmt.format(start)}, ${timeFmt.format(start)}${endPart}`;
    }

    function combinedCardClass(marks) {
      const vals = [marks.ivan, marks.arina, marks.jan];
      if (vals.includes('going')) return 'state-going';
      if (vals.includes('interested')) return 'state-interested';
      if (vals.every((v) => v === 'skip')) return 'state-skip';
      return '';
    }

    function statusBadge(label, status) {
      const map = t('badges');
      const text = map[status] || map.none;
      const cls = status && status !== 'none' ? status : '';
      const span = document.createElement('span');
      span.className = cls ? `badge ${cls}` : 'badge';
      span.textContent = `${label}: ${text}`;
      return span;
    }

    function localizeDescription(rawDesc) {
      if (!rawDesc) return '';
      if (state.lang !== 'en') return rawDesc;
      const enSplit = rawDesc.match(/\bEN:\s*(.+)$/i);
      if (enSplit) return enSplit[1].trim();
      return rawDesc
        .replace(/Площадка:/g, 'Venue:')
        .replace(/Жанр\/формат:/g, 'Genre:')
        .replace(/Цена:/g, 'Price:')
        .replace(/Билеты:/g, 'Tickets:')
        .replace(/Спектакль/g, 'Theatre');
    }

    function matchesFilters(ev) {
      const now = Date.now();
      const maxMs = now + Number(daysEl.value || '30') * 86400 * 1000;
      if (state.mode === 'static' && ev.start) {
        const startMs = new Date(ev.start).getTime();
        const endMs = ev.end ? new Date(ev.end).getTime() : startMs;
        if (endMs < now - 3600 * 1000 || startMs > maxMs) return false;
      }
      const q = searchEl.value.trim().toLowerCase();
      if (q) {
        const hay = `${ev.title} ${ev.location} ${ev.description}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      const mode = statusEl.value;
      const m = ev.marks;
      const vals = [m.ivan, m.arina, m.jan];
      if (mode === 'unmarked') return vals.every((v) => v === 'none');
      if (mode === 'interested') return vals.includes('interested');
      if (mode === 'going') return vals.includes('going');
      if (mode === 'both') {
        return vals.filter((v) => v === 'going' || v === 'interested').length >= 2;
      }
      if (mode === 'skip') return m[state.person] !== 'skip';
      return true;
    }

    function refreshExportSummary() {
      const lines = [];
      for (const ev of state.events) {
        const { ivan, arina, jan } = ev.marks;
        if (ivan === 'none' && arina === 'none' && jan === 'none') continue;
        lines.push(`${ev.start.slice(0, 16)} | ${ev.title} | И:${ivan} А:${arina} J:${jan} | id:${ev.id}`);
      }
      exportEl.value = lines.length ? lines.join('\\n') : t('noMarksExport');
    }

    function render() {
      const tr = I18N[state.lang];
      const visible = state.events.filter(matchesFilters);
      gridEl.replaceChildren();
      for (const ev of visible) {
        const li = document.createElement('li');
        li.className = `card ${combinedCardClass(ev.marks)}`;

        const meta = document.createElement('div');
        meta.className = 'card-meta';
        const timeSpan = document.createElement('span');
        timeSpan.textContent = formatDateRange(ev.start, ev.end);
        meta.append(timeSpan);
        if (ev.recurring) {
          const recSpan = document.createElement('span');
          recSpan.textContent = tr.recurring;
          meta.append(recSpan);
        }

        const title = document.createElement('h2');
        title.className = 'card-title';
        title.textContent = ev.title;

        const loc = document.createElement('p');
        loc.className = 'card-loc';
        loc.textContent = ev.location || tr.noLoc;

        const desc = document.createElement('p');
        desc.className = 'card-desc';
        desc.textContent = localizeDescription(ev.short_description) || tr.noDesc;

        const badges = document.createElement('div');
        badges.className = 'badges';
        badges.append(
          statusBadge(tr.names.ivan, ev.marks.ivan || 'none'),
          statusBadge(tr.names.arina, ev.marks.arina || 'none'),
          statusBadge(tr.names.jan, ev.marks.jan || 'none'),
        );

        const actions = document.createElement('div');
        actions.className = 'actions';
        const currentMine = ev.marks[state.person] || 'none';

        const defs = [
          ['interested', tr.btns.interested, 'btn-interested'],
          ['going', tr.btns.going, 'btn-going'],
          ['skip', tr.btns.skip, 'btn-skip'],
          ['none', tr.btns.none, ''],
        ];
        for (const [st, lbl, cls] of defs) {
          const btn = document.createElement('button');
          btn.type = 'button';
          if (cls) btn.className = cls;
          btn.textContent = lbl;
          btn.setAttribute('aria-pressed', String(currentMine === st && st !== 'none'));
          btn.addEventListener('click', () => markEvent(ev.id, st));
          actions.append(btn);
        }

        const footer = document.createElement('div');
        footer.className = 'card-footer';
        const links = document.createElement('div');
        links.style.display = 'flex';
        links.style.gap = '10px';
        const gcalHref = safeExternalUrl(ev.html_link);
        if (gcalHref) {
          const a = document.createElement('a');
          a.href = gcalHref;
          a.target = '_blank';
          a.rel = 'noopener noreferrer';
          a.textContent = tr.gcalLink;
          links.append(a);
        }
        const srcHref = safeExternalUrl(ev.source_url);
        if (srcHref) {
          const a2 = document.createElement('a');
          a2.href = srcHref;
          a2.target = '_blank';
          a2.rel = 'noopener noreferrer';
          a2.textContent = tr.srcLink;
          links.append(a2);
        }
        footer.append(links);

        if (state.mode === 'live') {
          const delBtn = document.createElement('button');
          delBtn.type = 'button';
          delBtn.className = 'btn-link-danger';
          delBtn.textContent = tr.delBtn;
          delBtn.addEventListener('click', () => askDelete(ev));
          footer.append(delBtn);
        }

        li.append(meta, title, loc, desc, badges, actions, footer);
        gridEl.append(li);
      }
      refreshExportSummary();
      if (state.mode === 'static') {
        const dt = state.generatedAtIso
          ? new Date(state.generatedAtIso).toLocaleString(tr.locale)
          : '';
        setBanner(tr.bannerStatic(visible.length, dt));
      } else {
        setBanner(tr.bannerLive(visible.length, state.events.length));
      }
    }

    async function loadEvents() {
      setBanner(t('loading'));
      try {
        const resp = await fetch(`/api/events?days=${encodeURIComponent(daysEl.value)}`);
        if (resp.ok) {
          const data = await resp.json();
          state.mode = 'live';
          syncBtnEl.hidden = false;
          state.events = data.events || [];
          applyTranslations();
          render();
          return;
        }
      } catch {}

      try {
        const resp = await fetch('./data/events.json');
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const data = await resp.json();
        state.mode = 'static';
        syncBtnEl.hidden = true;
        state.generatedAtIso = data.generated_at || null;
        const localMarks = readLocalMarks();
        state.events = (data.events || []).map((ev) => ({
          ...ev,
          marks: { ivan: 'none', arina: 'none', jan: 'none', ...ev.marks, ...(localMarks[ev.id] || {}) },
        }));
        try {
          setDirty(localStorage.getItem(DIRTY_KEY) === '1', false);
        } catch {}
        applyTranslations();
        render();
      } catch (err) {
        setBanner(`Error: ${err.message || err}`);
      }
    }

    async function markEvent(eventId, status) {
      if (state.mode === 'static') {
        const idx = state.events.findIndex((e) => e.id === eventId);
        if (idx < 0) return;
        state.events[idx].marks[state.person] = status;
        const localMarks = readLocalMarks();
        localMarks[eventId] = { ...(localMarks[eventId] || {}), [state.person]: status };
        writeLocalMarks(localMarks);
        setDirty(true);
        render();
        return;
      }

      setBanner(t('saving'));
      const resp = await fetch('/api/mark', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ event_id: eventId, person: state.person, status }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        setBanner(`Error: ${data.error || resp.status}`);
        return;
      }
      const idx = state.events.findIndex((e) => e.id === eventId);
      if (idx >= 0) state.events[idx] = data.event;
      setDirty(true, false);
      render();
    }

    function askDelete(ev) {
      state.pendingDeleteId = ev.id;
      document.getElementById('dialog-body').textContent = I18N[state.lang].delBody(ev.title);
      dialogEl.showModal();
    }

    document.getElementById('dialog-cancel').addEventListener('click', () => {
      state.pendingDeleteId = null;
      dialogEl.close();
    });

    document.getElementById('dialog-confirm').addEventListener('click', async () => {
      const id = state.pendingDeleteId;
      dialogEl.close();
      if (!id) return;
      setBanner(t('deleting'));
      const resp = await fetch('/api/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ event_id: id }),
      });
      if (!resp.ok) {
        const data = await resp.json();
        setBanner(`Error: ${data.error || resp.status}`);
        return;
      }
      state.events = state.events.filter((e) => e.id !== id);
      render();
    });

    for (const person of ['ivan', 'arina', 'jan']) {
      document.getElementById(`who-${person}`).addEventListener('click', () => {
        state.person = person;
        applyTranslations();
        render();
      });
    }

    for (const lang of ['ru', 'en']) {
      document.getElementById(`lang-${lang}`).addEventListener('click', () => {
        state.lang = lang;
        try { localStorage.setItem(LANG_KEY, lang); } catch {}
        applyTranslations();
        render();
      });
    }

    document.getElementById('btn-refresh').addEventListener('click', loadEvents);
    syncBtnEl.addEventListener('click', async () => {
      setBanner(t('syncing'));
      const resp = await fetch('/api/sync', { method: 'POST' });
      const data = await resp.json();
      if (!resp.ok) {
        setBanner(`Error: ${data.error || resp.status}`);
        return;
      }
      await loadEvents();
      setBanner(I18N[state.lang].bannerSync(data.created, data.skipped));
    });

    const copyTimers = new WeakMap();
    let lastCopyMsg = '';
    function reportCopy(button, ok) {
      const tip = button.nextElementSibling;
      clearTimeout(copyTimers.get(button));
      button.removeAttribute('data-copied');
      button.removeAttribute('data-failed');
      let message = ok ? t('copied') : t('copyFailed');
      if (message === lastCopyMsg) message += '\\u00A0';
      lastCopyMsg = message;
      tip.textContent = '';
      void button.offsetWidth;
      button.setAttribute(ok ? 'data-copied' : 'data-failed', '');
      requestAnimationFrame(() => (tip.textContent = message));
      copyTimers.set(button, setTimeout(() => {
        button.removeAttribute('data-copied');
        button.removeAttribute('data-failed');
        tip.textContent = '';
      }, 2200));
    }

    async function handleCopy(button, target) {
      refreshExportSummary();
      const text = target.matches('input, textarea') ? target.value : target.innerText.trim();
      if (!text) return;
      try {
        await navigator.clipboard.writeText(text);
        reportCopy(button, true);
        setDirty(false);
      } catch {
        reportCopy(button, false);
      }
    }

    document.addEventListener('command', (event) => {
      if (event.command.startsWith('--copy')) handleCopy(event.source, event.target);
    }, true);

    if (!('CommandEvent' in window)) {
      document.addEventListener('click', (event) => {
        if (event.defaultPrevented) return;
        const button = event.target.closest('button[command^="--copy"]');
        if (!button) return;
        const target = document.getElementById(button.getAttribute('commandfor'));
        if (target) handleCopy(button, target);
      });
    }

    searchEl.addEventListener('input', render);
    statusEl.addEventListener('change', render);
    daysEl.addEventListener('change', () => {
      if (state.mode === 'live') loadEvents();
      else render();
    });

    applyTranslations();
    loadEvents();
  </script>
</body>
</html>
"""


def _extract_source_link(description: str) -> str | None:
    match = re.search(r"(?i)\bSource:\s*(\S+)", description or "")
    return match.group(1).strip() if match else None


def _short_description(description: str) -> str:
    cleaned = re.sub(r"(?i)\s*\|\s*Source:\s*\S+", "", description or "")
    cleaned = re.sub(r"(?i)^Source:\s*\S+", "", cleaned).strip()
    return cleaned


def sanitize_public_text(text: str) -> str:
    """Scrub personal emails, phone numbers, and Zoom passcodes before public export."""
    cleaned = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[email in calendar]", text)
    cleaned = re.sub(r"\b07\d{8}\b", "[phone in calendar]", cleaned)
    cleaned = re.sub(r"(?i)((?:Пароль|Passcode):\s*)\S+", r"\1[in calendar]", cleaned)
    cleaned = re.sub(r"(\?pwd=)[^&\s|]+", r"\1[in calendar]", cleaned)
    return cleaned


def serialize_calendar_event(item: dict[str, Any], public_safe: bool = False) -> dict[str, Any]:
    """Convert raw Google Calendar JSON into a UI-ready card dictionary."""
    raw_summary = str(item.get("summary") or "")
    marks, base_title = parse_marked_summary(raw_summary)
    raw_desc = str(item.get("description") or "")
    if public_safe:
        raw_desc = sanitize_public_text(raw_desc)
    start_obj = item.get("start") or {}
    end_obj = item.get("end") or {}
    return {
        "id": str(item.get("id") or ""),
        "summary": raw_summary,
        "title": base_title,
        "marks": marks,
        "color_id": str(item.get("colorId") or ""),
        "start": str(start_obj.get("dateTime") or start_obj.get("date") or ""),
        "end": str(end_obj.get("dateTime") or end_obj.get("date") or ""),
        "location": str(item.get("location") or ""),
        "description": raw_desc,
        "short_description": _short_description(raw_desc),
        "source_url": _extract_source_link(raw_desc),
        "html_link": str(item.get("htmlLink") or ""),
        "recurring": bool(item.get("recurringEventId") or item.get("recurrence")),
    }


def _scraped_to_serialized(ev: ConcertEvent) -> dict[str, Any]:
    """Convert a scraped ConcertEvent into the static JSON card schema."""
    desc = sanitize_public_text(ev.format_description())
    return {
        "id": f"scraped:{ev.url}",
        "summary": ev.title,
        "title": ev.title,
        "marks": {"ivan": "none", "arina": "none", "jan": "none"},
        "color_id": "",
        "start": ev.start.astimezone(STOCKHOLM_TZ).isoformat(),
        "end": ev.end.astimezone(STOCKHOLM_TZ).isoformat(),
        "location": ev.location,
        "description": desc,
        "short_description": _short_description(desc),
        "source_url": ev.url,
        "html_link": "",
        "recurring": False,
    }


def export_static_site(
    out_dir: Path,
    days: int = 180,
    calendar_id: str = DEFAULT_CALENDAR_ID,
    source: str = "auto",
    runner: CommandRunner = default_runner,
) -> Path:
    """Export static GitHub Pages bundle (index.html + data/events.json) to out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    data_dir = out_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    data_file = data_dir / "events.json"

    serialized: list[dict[str, Any]] = []
    if source in ("auto", "calendar"):
        try:
            today = datetime.now(STOCKHOLM_TZ).date()
            items = list_existing_events(
                calendar_id,
                today,
                today + timedelta(days=days),
                runner=runner,
            )
            serialized = [serialize_calendar_event(item, public_safe=True) for item in items]
        except Exception:
            if source == "calendar":
                raise

    if not serialized:
        scraped, _ = fetch_all_venues(horizon_days=days)
        serialized = [_scraped_to_serialized(ev) for ev in scraped]
        # Preserve recurring/manual entries already present in an existing events.json
        if data_file.is_file():
            try:
                prev = json.loads(data_file.read_text(encoding="utf-8")).get("events", [])
                seen_src = {ev.get("source_url") for ev in serialized if ev.get("source_url")}
                for old in prev:
                    if old.get("recurring") or (
                        not old.get("source_url") and old.get("source_url") not in seen_src
                    ):
                        serialized.append(old)
            except Exception:
                pass
        serialized.sort(key=lambda e: str(e.get("start") or ""))

    (out_dir / ".nojekyll").write_text("", encoding="utf-8")
    (out_dir / "index.html").write_text(HTML_PAGE, encoding="utf-8")
    payload = {
        "generated_at": datetime.now(STOCKHOLM_TZ).isoformat(),
        "events": serialized,
    }
    data_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_dir


def make_handler(
    calendar_id: str = DEFAULT_CALENDAR_ID,
    runner: CommandRunner = default_runner,
) -> type[BaseHTTPRequestHandler]:
    """Build HTTP request handler bound to a calendar ID and command runner."""

    class KulturHandler(BaseHTTPRequestHandler):
        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or "0")
            body = self.rfile.read(length) if length > 0 else b"{}"
            data = json.loads(body.decode("utf-8"))
            return data if isinstance(data, dict) else {}

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path == "/":
                raw = HTML_PAGE.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

            if parsed.path == "/api/events":
                qs = parse_qs(parsed.query)
                days = max(1, min(365, int((qs.get("days") or ["30"])[0])))
                today = datetime.now(STOCKHOLM_TZ).date()
                try:
                    items = list_existing_events(
                        calendar_id,
                        today,
                        today + timedelta(days=days),
                        runner=runner,
                    )
                    serialized = [serialize_calendar_event(item) for item in items]
                    self._send_json(HTTPStatus.OK, {"events": serialized})
                except Exception as exc:  # noqa: BLE001
                    self._send_json(HTTPStatus.BAD_GATEWAY, {"error": str(exc)})
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            try:
                body = self._read_json()
                if parsed.path == "/api/mark":
                    event_id = str(body.get("event_id") or "").strip()
                    person = str(body.get("person") or "")
                    status = str(body.get("status") or "")
                    if not event_id or person not in ("ivan", "arina", "jan") or status not in (
                        "none",
                        "interested",
                        "going",
                        "skip",
                    ):
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid mark payload"})
                        return
                    updated = set_event_mark(
                        event_id,
                        person=person,  # type: ignore[arg-type]
                        status=status,  # type: ignore[arg-type]
                        calendar_id=calendar_id,
                        runner=runner,
                    )
                    self._send_json(
                        HTTPStatus.OK,
                        {"event": serialize_calendar_event(updated)},
                    )
                    return

                if parsed.path == "/api/delete":
                    event_id = str(body.get("event_id") or "").strip()
                    if not event_id:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Missing event_id"})
                        return
                    delete_calendar_event(event_id, calendar_id=calendar_id, runner=runner)
                    self._send_json(HTTPStatus.OK, {"deleted": event_id})
                    return

                if parsed.path == "/api/sync":
                    events, errors = fetch_all_venues()
                    res = sync_events(events, calendar_id=calendar_id, runner=runner)
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "scanned": res.scanned,
                            "created": len(res.created),
                            "skipped": len(res.skipped),
                            "failed": len(res.failed),
                            "scrape_errors": errors,
                        },
                    )
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            except Exception as exc:  # noqa: BLE001
                self._send_json(HTTPStatus.BAD_GATEWAY, {"error": str(exc)})

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

    return KulturHandler


def serve_web(
    host: str = "127.0.0.1",
    port: int = 8765,
    calendar_id: str = DEFAULT_CALENDAR_ID,
) -> None:
    """Start the local web mini-panel until interrupted."""
    server = ThreadingHTTPServer((host, port), make_handler(calendar_id=calendar_id))
    print(f"kultur mini-panel listening on http://{host}:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
