"""Chess.com-style animated Game Review, Interactive Tap-to-Move Trainer, Opening Explorer,
Live Stockfish Browser Analysis, Eval-Graph Playhead Marker, Key Moments Mode, Board Themes,
and Shareable Post-Game PNG Card for the standalone HTML/PWA dashboard.
"""

from __future__ import annotations

GAME_REVIEW_CSS = """
    /* Board Theme Variables (4 themes, persisted in localStorage) */
    body {
      --sq-light: #ebecd0;
      --sq-dark: #779556;
      --sq-last-light: #f6f669;
      --sq-last-dark: #baca44;
      --sq-sel: rgba(245, 158, 11, 0.58);
    }
    body[data-board-theme="wood"] {
      --sq-light: #f0d9b5;
      --sq-dark: #b58863;
      --sq-last-light: #cdd26a;
      --sq-last-dark: #aaa23a;
    }
    body[data-board-theme="ice"] {
      --sq-light: #dee3e6;
      --sq-dark: #8ca2ad;
      --sq-last-light: #9bc5e8;
      --sq-last-dark: #6fa3cf;
    }
    body[data-board-theme="oled"] {
      --sq-light: #475569;
      --sq-dark: #1e293b;
      --sq-last-light: #059669;
      --sq-last-dark: #047857;
    }

    .gr-layout { display: grid; grid-template-columns: minmax(290px, 430px) 1fr; gap: 16px; align-items: start; }
    @media (max-width: 820px) { .gr-layout { grid-template-columns: 1fr; } }
    .gr-board-wrap { display: flex; gap: 8px; align-items: stretch; justify-content: center; }
    .eval-bar {
      position: relative; width: 26px; min-width: 26px; border-radius: 6px; overflow: hidden;
      background: #262421; border: 1px solid var(--border); box-shadow: inset 0 0 0 1px rgba(0,0,0,0.08);
    }
    .eval-bar-white {
      position: absolute; bottom: 0; left: 0; right: 0; background: #f8fafc;
      transition: height 320ms cubic-bezier(0.22, 1, 0.36, 1); height: 50%;
    }
    .eval-bar.flipped .eval-bar-white { bottom: auto; top: 0; }
    .eval-bar-label {
      position: absolute; left: 0; right: 0; text-align: center; font-size: 9px; font-weight: 800;
      font-family: "JetBrains Mono", monospace; padding: 3px 0; pointer-events: none; z-index: 3;
      line-height: 1;
    }
    .eval-bar-label.top { top: 2px; color: #f8fafc; }
    .eval-bar-label.bot { bottom: 2px; color: #1e293b; }
    .gr-board {
      position: relative; width: 100%; max-width: 390px; aspect-ratio: 1 / 1;
      border-radius: 8px; overflow: hidden; box-shadow: 0 6px 24px rgba(0,0,0,0.22);
      border: 2px solid #262421; user-select: none; background: var(--sq-dark);
      touch-action: manipulation;
    }
    .gr-sq {
      position: absolute; width: 12.5%; height: 12.5%;
      display: flex; align-items: flex-end; justify-content: flex-start;
      font-size: 9px; font-weight: 700; padding: 1px 2px;
      transition: background-color 140ms ease;
    }
    .gr-sq.light { background: var(--sq-light); color: var(--sq-dark); }
    .gr-sq.dark { background: var(--sq-dark); color: var(--sq-light); }
    .gr-sq.hl-last.light { background: var(--sq-last-light); }
    .gr-sq.hl-last.dark { background: var(--sq-last-dark); }
    .gr-sq.hl-sel { box-shadow: inset 0 0 0 99px var(--sq-sel); }
    .gr-sq.hl-check { box-shadow: inset 0 0 18px 6px rgba(220, 38, 38, 0.85); }
    .gr-sq.clickable { cursor: pointer; }
    .gr-legal-dot {
      position: absolute; top: 50%; left: 50%; width: 30%; height: 30%;
      transform: translate(-50%, -50%); border-radius: 50%;
      background: rgba(15, 23, 42, 0.28); pointer-events: none; z-index: 3;
    }
    .gr-legal-ring {
      position: absolute; inset: 7%; border-radius: 50%;
      border: 4px solid rgba(15, 23, 42, 0.32); pointer-events: none; z-index: 3;
    }
    .gr-piece {
      position: absolute; width: 12.5%; height: 12.5%; z-index: 2; pointer-events: none;
      transition: transform 240ms cubic-bezier(0.22, 1, 0.36, 1);
      display: flex; align-items: center; justify-content: center;
    }
    .gr-piece svg { width: 92%; height: 92%; filter: drop-shadow(0 2px 2px rgba(0,0,0,0.22)); }
    .gr-arrow-layer {
      position: absolute; inset: 0; width: 100%; height: 100%; z-index: 4; pointer-events: none;
    }
    .gr-badge {
      position: absolute; width: 22px; height: 22px; border-radius: 50%; z-index: 5;
      display: flex; align-items: center; justify-content: center;
      font-size: 11px; font-weight: 900; color: #fff; pointer-events: none;
      box-shadow: 0 2px 6px rgba(0,0,0,0.35);
      animation: badgePop 220ms cubic-bezier(0.34, 1.56, 0.64, 1);
    }
    @keyframes badgePop { from { transform: scale(0.2); opacity: 0; } to { transform: scale(1); opacity: 1; } }
    .qb-brilliant { background: #1baca6; }
    .qb-great { background: #5c8bb0; }
    .qb-best { background: #81b64c; }
    .qb-excellent { background: #96bc4b; }
    .qb-good { background: #95b776; }
    .qb-inaccuracy { background: #f7c631; color: #1e293b; }
    .qb-mistake { background: #ffa459; color: #1e293b; }
    .qb-blunder { background: #fa412d; }
    .gr-controls {
      display: grid; grid-template-columns: repeat(5, 1fr); gap: 5px; margin-top: 10px;
    }
    .gr-controls button { min-height: 44px; padding: 8px 4px; font-size: 0.82rem; border-radius: 10px; }
    .gr-controls-sub { display: grid; grid-template-columns: repeat(2, 1fr); gap: 6px; margin-top: 8px; }
    @media (min-width: 520px) { .gr-controls-sub { grid-template-columns: repeat(3, 1fr); } }
    .gr-controls-sub button, .gr-controls-sub a { min-height: 36px; font-size: 0.77rem; padding: 6px 8px; text-align: center; }
    .gr-coach-box {
      display: flex; gap: 10px; align-items: center; padding: 12px; border-radius: 12px;
      background: var(--surface-alt); border: 1px solid var(--border); margin-bottom: 12px;
    }
    .gr-coach-sym {
      width: 38px; height: 38px; min-width: 38px; border-radius: 50%;
      display: flex; align-items: center; justify-content: center;
      font-size: 16px; font-weight: 900; color: #fff;
    }
    .gr-player-row {
      display: flex; justify-content: space-between; align-items: center;
      padding: 6px 8px; font-size: 0.82rem; font-weight: 700;
    }
    .gr-acc-pair { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 12px; }
    .gr-acc-card {
      text-align: center; padding: 10px; border-radius: 12px;
      border: 1px solid var(--border); background: var(--surface-alt);
    }
    .gr-acc-val { font-size: 1.5rem; font-weight: 800; line-height: 1.1; }
    .gr-moves-grid {
      max-height: 240px; overflow-y: auto; border: 1px solid var(--border);
      border-radius: 10px; padding: 6px; background: var(--surface-alt);
      display: grid; grid-template-columns: 34px 1fr 1fr; gap: 3px; font-size: 0.82rem;
    }
    .gr-mv-num { color: var(--muted); font-weight: 700; padding: 4px 2px; text-align: center; }
    .gr-mv-btn {
      border: 0; background: transparent; color: var(--text); text-align: left;
      padding: 4px 7px; border-radius: 6px; cursor: pointer; font-family: "JetBrains Mono", monospace;
      font-size: 0.8rem; display: flex; justify-content: space-between; align-items: center;
    }
    .gr-mv-btn:hover { background: var(--border); }
    .gr-mv-btn.active { background: var(--accent); color: #fff; font-weight: 700; }
    .gr-dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; margin-left: 4px; }
    .gr-stat-btn {
      display: inline-flex; align-items: center; justify-content: center; gap: 4px;
      min-width: 34px; min-height: 28px; padding: 3px 10px;
      border-radius: 999px; border: 1px solid var(--border);
      background: var(--surface-alt); color: var(--text);
      font-weight: 800; font-size: 0.84rem; cursor: pointer;
      transition: background-color 140ms ease, border-color 140ms ease, transform 100ms ease;
      touch-action: manipulation;
    }
    .gr-stat-btn:hover { background: var(--accent-soft); border-color: var(--accent); }
    .gr-stat-btn:active { transform: scale(0.95); }
    .gr-stat-btn.active {
      background: var(--accent); color: #fff; border-color: var(--accent);
      box-shadow: 0 2px 8px rgba(5, 150, 105, 0.28);
    }
    .gr-stat-sub { font-size: 0.7rem; font-weight: 700; opacity: 0.9; }
    .gr-stat-zero { color: var(--muted); font-weight: 600; padding: 0 8px; }
    #grBoardCard { scroll-margin-top: 68px; }
    #grEvalChart { touch-action: pan-y; }
    .gr-km-row { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 10px; align-items: center; }
    .gr-km-row button { font-size: 0.76rem; padding: 6px 10px; min-height: 32px; border-radius: 999px; }
    .gr-filter-box {
      background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
      padding: 12px; margin-bottom: 12px; box-shadow: var(--shadow);
    }
    .gr-filter-row { display: grid; grid-template-columns: 1.5fr 1fr 0.9fr 0.8fr 1fr; gap: 8px; margin-bottom: 8px; }
    @media (max-width: 820px) { .gr-filter-row { grid-template-columns: 1fr 1fr; } }
    .gr-filter-row input, .gr-filter-row select { width: 100%; }
    .gr-game-picker { width: 100%; font-weight: 600; }
    .gr-pv-banner {
      display: none; background: var(--accent-soft); border: 1px solid var(--accent);
      border-radius: 10px; padding: 8px 10px; margin-top: 8px;
      align-items: center; justify-content: space-between; gap: 6px; flex-wrap: wrap;
      font-size: 0.82rem; font-weight: 700;
    }
    .gr-pv-banner.active { display: flex; }
    .gr-pv-banner button { min-height: 32px; padding: 5px 10px; font-size: 0.78rem; }
    .gr-explore-banner {
      display: none; background: rgba(37, 99, 235, 0.12); border: 1px solid #3b82f6;
      border-radius: 10px; padding: 9px 11px; margin-top: 8px; font-size: 0.82rem;
    }
    .gr-explore-banner.active { display: block; }
    .gr-coach-actions { margin-top: 6px; display: flex; gap: 6px; flex-wrap: wrap; }
    .gr-coach-actions button { min-height: 32px; padding: 5px 10px; font-size: 0.78rem; }
    .mini-board-wrap { max-width: 340px; margin: 0 auto; width: 100%; }
    .mini-board { max-width: 340px; }
    .chart-guide {
      font-size: 0.82rem; color: var(--muted); background: var(--surface-alt);
      border: 1px solid var(--border); border-left: 3px solid var(--accent);
      border-radius: 8px; padding: 8px 11px; margin: 0 0 10px 0; line-height: 1.45;
    }
    .chart-guide b { color: var(--text); }
    .strat-card {
      background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
      padding: 12px 14px; display: flex; flex-direction: column; gap: 6px; box-shadow: var(--shadow);
    }
    .strat-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
    .strat-compare {
      display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; gap: 8px;
      background: var(--surface-alt); padding: 8px 10px; border-radius: 8px; font-size: 0.82rem;
    }
    .coach-card-grid {
      display: grid; grid-template-columns: minmax(240px, 310px) 1fr; gap: 16px; align-items: start;
      margin-top: 10px;
    }
    @media (max-width: 720px) {
      .coach-card-grid { grid-template-columns: 1fr; }
    }

    /* Opening Explorer (Feature #4) */
    .exp-layout { display: grid; grid-template-columns: minmax(260px, 350px) 1fr; gap: 16px; align-items: start; }
    @media (max-width: 820px) { .exp-layout { grid-template-columns: 1fr; } }
    .exp-move-row {
      display: grid; grid-template-columns: 62px 58px 1fr 64px; gap: 8px; align-items: center;
      padding: 8px 10px; border-bottom: 1px solid var(--border); cursor: pointer;
      transition: background 120ms ease;
    }
    .exp-move-row:hover { background: var(--accent-soft); }
    .exp-move-row:last-child { border-bottom: 0; }
    .exp-wdl-bar {
      display: flex; height: 18px; border-radius: 6px; overflow: hidden;
      font-size: 0.68rem; font-weight: 800; line-height: 18px; text-align: center;
      border: 1px solid rgba(0,0,0,0.08);
    }
    .exp-wdl-w { background: #10b981; color: #fff; }
    .exp-wdl-d { background: #94a3b8; color: #fff; }
    .exp-wdl-l { background: #ef4444; color: #fff; }
    .exp-crumbs {
      display: flex; flex-wrap: wrap; gap: 4px; align-items: center;
      background: var(--surface-alt); border: 1px solid var(--border);
      border-radius: 10px; padding: 7px 10px; margin-bottom: 10px; font-size: 0.82rem;
    }
    .exp-crumb {
      border: 0; background: transparent; color: var(--text); cursor: pointer;
      padding: 2px 6px; border-radius: 6px; font-family: "JetBrains Mono", monospace; font-weight: 700;
    }
    .exp-crumb:hover, .exp-crumb.active { background: var(--accent); color: #fff; }

    /* Weekly Digest Card (Feature #7) */
    .digest-card {
      background: linear-gradient(135deg, rgba(5,150,105,0.12) 0%, rgba(37,99,235,0.08) 100%);
      border: 1px solid var(--accent); border-radius: 16px; padding: 15px; margin-bottom: 14px;
      box-shadow: var(--shadow);
    }
    .digest-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(135px, 1fr)); gap: 8px; margin: 10px 0; }
    .digest-kpi {
      background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 9px 11px;
    }

    /* Interactive Trainer Streak Bar (Feature #1) */
    .srs-bar {
      display: flex; gap: 10px; flex-wrap: wrap; align-items: center; justify-content: space-between;
      background: var(--surface-alt); border: 1px solid var(--border); border-radius: 12px;
      padding: 9px 12px; margin-bottom: 12px; font-size: 0.84rem;
    }
    .theme-swatches { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; margin-top: 8px; }
    .theme-swatch {
      display: flex; align-items: center; gap: 8px; padding: 9px 11px; border-radius: 10px;
      border: 2px solid var(--border); background: var(--surface-alt); cursor: pointer; font-weight: 700; font-size: 0.82rem;
    }
    .theme-swatch.active { border-color: var(--accent); background: var(--accent-soft); }
    .swatch-mini {
      width: 24px; height: 24px; border-radius: 4px; overflow: hidden; display: grid;
      grid-template-columns: 1fr 1fr; grid-template-rows: 1fr 1fr; flex-shrink: 0; border: 1px solid rgba(0,0,0,0.2);
    }
"""

GAME_REVIEW_JS = r"""
    // Clean cburnett-inspired SVG chess pieces (crisp at any zoom/DPI)
    const PIECE_SVG = {
      K: '<svg viewBox="0 0 45 45"><g fill="none" stroke="#000" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M22.5 11.63V6M20 8h5" stroke-linejoin="miter"/><path d="M22.5 25s4.5-7.5 3-10.5c0 0-1-2.5-3-2.5s-3 2.5-3 2.5c-1.5 3 3 10.5 3 10.5" fill="#fff" stroke-linecap="butt" stroke-linejoin="miter"/><path d="M11.5 37c5.5 3.5 15.5 3.5 21 0v-7s9-4.5 6-10.5c-4-6.5-13.5-3.5-16 4V27v-3.5c-3.5-7.5-13-10.5-16-4-3 6 5 10 5 10V37z" fill="#fff"/><path d="M11.5 30c5.5-3 15.5-3 21 0M11.5 33.5c5.5-3 15.5-3 21 0M11.5 37c5.5-3 15.5-3 21 0"/></g></svg>',
      Q: '<svg viewBox="0 0 45 45"><g fill="#fff" stroke="#000" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M8 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0zm16.5-4.5a2 2 0 1 1-4 0 2 2 0 1 1 4 0zM41 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0zM16 8.5a2 2 0 1 1-4 0 2 2 0 1 1 4 0zM33 9a2 2 0 1 1-4 0 2 2 0 1 1 4 0z"/><path d="M9 26c8.5-1.5 21-1.5 27 0l2-12-7 11V11l-5.5 13.5-3-15-3 15-5.5-14V25L7 14l2 12z" stroke-linecap="butt"/><path d="M9 26c0 2 1.5 2 2.5 4 1 1.5 1 1 .5 3.5-1.5 1-1.5 2.5-1.5 2.5-1.5 1.5.5 2.5.5 2.5 6.5 1 16.5 1 23 0 0 0 1.5-1 0-2.5 0 0 .5-1.5-1-2.5-.5-2.5-.5-2 .5-3.5 1-2 2.5-2 2.5-4-8.5-1.5-18.5-1.5-27 0z" stroke-linecap="butt"/><path d="M11.5 30c3.5-1 18.5-1 22 0M12 33.5c6-1 15-1 21 0" fill="none"/></g></svg>',
      R: '<svg viewBox="0 0 45 45"><g fill="#fff" stroke="#000" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M9 39h27v-3H9v3zm3-3v-4h21v4H12zm-1-22V9h4v2h5V9h5v2h5V9h4v5" stroke-linecap="butt"/><path d="M34 14l-3 3H14l-3-3"/><path d="M31 17v12.5H14V17" stroke-linecap="butt" stroke-linejoin="miter"/><path d="M31 29.5l1.5 2.5h-20l1.5-2.5"/><path d="M11 14h23" fill="none" stroke-linejoin="miter"/></g></svg>',
      B: '<svg viewBox="0 0 45 45"><g fill="none" stroke="#000" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><g fill="#fff" stroke-linecap="butt"><path d="M9 36c3.39-.97 10.11.43 13.5-2 3.39 2.43 10.11 1.03 13.5 2 0 0 1.65.54 3 2-.68.97-1.65.99-3 .5-3.39-.97-10.11.46-13.5-1-3.39 1.46-10.11.03-13.5 1-1.354.49-2.323.47-3-.5 1.354-1.94 3-2 3-2z"/><path d="M15 32c2.5 2.5 12.5 2.5 15 0 .5-1.5 0-2 0-2 0-2.5-2.5-4-2.5-4 5.5-1.5 6-11.5-5-15.5-11 4-10.5 14-5 15.5 0 0-2.5 1.5-2.5 4 0 0-.5.5 0 2z"/><path d="M25 8a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0z"/></g><path d="M17.5 26h10M15 30h15m-7.5-14.5v5M20 18h5" stroke-linejoin="miter"/></g></svg>',
      N: '<svg viewBox="0 0 45 45"><g fill="none" stroke="#000" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M22 10c10.5 1 16.5 8 16 29H15c0-9 10-6.5 8-21" fill="#fff"/><path d="M24 18c.38 2.91-5.55 7.37-8 9-3 2-2.82 4.34-5 4-1.042-.94 1.41-3.04 0-3-1 0 .19 1.23-1 2-1 0-4.003 1-4-4 0-2 6-12 6-12s1.89-1.9 2-3.5c-.73-.994-.5-2-.5-3 1-1 3 2.5 3 2.5h2s.78-1.992 2.5-3c1 0 1 3 1 3" fill="#fff"/><path d="M9.5 25.5a.5.5 0 1 1-1 0 .5.5 0 1 1 1 0zm5.433-9.75a.5 1.5 30 1 1-.866-.5.5 1.5 30 1 1 .866.5z" fill="#000"/></g></svg>',
      P: '<svg viewBox="0 0 45 45"><path d="M22.5 9c-2.21 0-4 1.79-4 4 0 .89.29 1.71.78 2.38C17.33 16.5 16 18.59 16 21c0 2.03.94 3.84 2.41 5.03-3 1.06-7.41 5.55-7.41 13.47h23c0-7.92-4.41-12.41-7.41-13.47 1.47-1.19 2.41-3 2.41-5.03 0-2.41-1.33-4.5-3.28-5.62.49-.67.78-1.49.78-2.38 0-2.21-1.79-4-4-4z" fill="#fff" stroke="#000" stroke-width="1.5" stroke-linecap="round"/></svg>',
      k: '<svg viewBox="0 0 45 45"><g fill="none" stroke="#000" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M22.5 11.63V6M20 8h5" stroke-linejoin="miter"/><path d="M22.5 25s4.5-7.5 3-10.5c0 0-1-2.5-3-2.5s-3 2.5-3 2.5c-1.5 3 3 10.5 3 10.5" fill="#1e293b" stroke-linecap="butt" stroke-linejoin="miter"/><path d="M11.5 37c5.5 3.5 15.5 3.5 21 0v-7s9-4.5 6-10.5c-4-6.5-13.5-3.5-16 4V27v-3.5c-3.5-7.5-13-10.5-16-4-3 6 5 10 5 10V37z" fill="#1e293b"/><path d="M11.5 30c5.5-3 15.5-3 21 0M11.5 33.5c5.5-3 15.5-3 21 0M11.5 37c5.5-3 15.5-3 21 0" stroke="#fff"/></g></svg>',
      q: '<svg viewBox="0 0 45 45"><g fill="#1e293b" stroke="#000" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M8 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0zm16.5-4.5a2 2 0 1 1-4 0 2 2 0 1 1 4 0zM41 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0zM16 8.5a2 2 0 1 1-4 0 2 2 0 1 1 4 0zM33 9a2 2 0 1 1-4 0 2 2 0 1 1 4 0z"/><path d="M9 26c8.5-1.5 21-1.5 27 0l2-12-7 11V11l-5.5 13.5-3-15-3 15-5.5-14V25L7 14l2 12z" stroke-linecap="butt"/><path d="M9 26c0 2 1.5 2 2.5 4 1 1.5 1 1 .5 3.5-1.5 1-1.5 2.5-1.5 2.5-1.5 1.5.5 2.5.5 2.5 6.5 1 16.5 1 23 0 0 0 1.5-1 0-2.5 0 0 .5-1.5-1-2.5-.5-2.5-.5-2 .5-3.5 1-2 2.5-2 2.5-4-8.5-1.5-18.5-1.5-27 0z" stroke-linecap="butt"/><path d="M11.5 30c3.5-1 18.5-1 22 0M12 33.5c6-1 15-1 21 0" fill="none" stroke="#fff"/></g></svg>',
      r: '<svg viewBox="0 0 45 45"><g fill="#1e293b" stroke="#000" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M9 39h27v-3H9v3zm3.5-7l1.5-2.5h17l1.5 2.5h-20zm-.5 4v-4h21v4H12z" stroke-linecap="butt"/><path d="M14 29.5v-13h17v13H14z" stroke-linecap="butt" stroke-linejoin="miter"/><path d="M14 16.5L11 14h23l-3 2.5H14zM11 14V9h4v2h5V9h5v2h5V9h4v5H11z" stroke-linecap="butt"/><path d="M12 35.5h21M13 31.5h19M14 29.5h17M14 16.5h17M11 14h23" fill="none" stroke="#fff" stroke-width="1"/></g></svg>',
      b: '<svg viewBox="0 0 45 45"><g fill="none" stroke="#000" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><g fill="#1e293b" stroke-linecap="butt"><path d="M9 36c3.39-.97 10.11.43 13.5-2 3.39 2.43 10.11 1.03 13.5 2 0 0 1.65.54 3 2-.68.97-1.65.99-3 .5-3.39-.97-10.11.46-13.5-1-3.39 1.46-10.11.03-13.5 1-1.354.49-2.323.47-3-.5 1.354-1.94 3-2 3-2z"/><path d="M15 32c2.5 2.5 12.5 2.5 15 0 .5-1.5 0-2 0-2 0-2.5-2.5-4-2.5-4 5.5-1.5 6-11.5-5-15.5-11 4-10.5 14-5 15.5 0 0-2.5 1.5-2.5 4 0 0-.5.5 0 2z"/><path d="M25 8a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0z"/></g><path d="M17.5 26h10M15 30h15m-7.5-14.5v5M20 18h5" stroke="#fff" stroke-linejoin="miter"/></g></svg>',
      n: '<svg viewBox="0 0 45 45"><g fill="none" stroke="#000" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M22 10c10.5 1 16.5 8 16 29H15c0-9 10-6.5 8-21" fill="#1e293b"/><path d="M24 18c.38 2.91-5.55 7.37-8 9-3 2-2.82 4.34-5 4-1.042-.94 1.41-3.04 0-3-1 0 .19 1.23-1 2-1 0-4.003 1-4-4 0-2 6-12 6-12s1.89-1.9 2-3.5c-.73-.994-.5-2-.5-3 1-1 3 2.5 3 2.5h2s.78-1.992 2.5-3c1 0 1 3 1 3" fill="#1e293b"/><path d="M9.5 25.5a.5.5 0 1 1-1 0 .5.5 0 1 1 1 0zm5.433-9.75a.5 1.5 30 1 1-.866-.5.5 1.5 30 1 1 .866.5z" fill="#fff" stroke="#fff"/></g></svg>',
      p: '<svg viewBox="0 0 45 45"><path d="M22.5 9c-2.21 0-4 1.79-4 4 0 .89.29 1.71.78 2.38C17.33 16.5 16 18.59 16 21c0 2.03.94 3.84 2.41 5.03-3 1.06-7.41 5.55-7.41 13.47h23c0-7.92-4.41-12.41-7.41-13.47 1.47-1.19 2.41-3 2.41-5.03 0-2.41-1.33-4.5-3.28-5.62.49-.67.78-1.49.78-2.38 0-2.21-1.79-4-4-4z" fill="#1e293b" stroke="#000" stroke-width="1.5" stroke-linecap="round"/></svg>',
    };

    const Q_COLORS = {
      brilliant: "#1baca6", great: "#5c8bb0", best: "#81b64c", excellent: "#96bc4b",
      good: "#95b776", inaccuracy: "#f7c631", mistake: "#ffa459", blunder: "#fa412d",
    };

    let grAudioCtx = null;
    let grSoundOn = (localStorage.getItem("cc_sound") !== "off");
    function playChessSound(type) {
      if (!grSoundOn) return;
      try {
        grAudioCtx = grAudioCtx || new (window.AudioContext || window.webkitAudioContext)();
        const ctx = grAudioCtx;
        const now = ctx.currentTime;
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.connect(gain); gain.connect(ctx.destination);
        if (type === "success") {
          osc.type = "sine";
          osc.frequency.setValueAtTime(523.25, now);
          osc.frequency.setValueAtTime(659.25, now + 0.08);
          osc.frequency.setValueAtTime(783.99, now + 0.16);
          gain.gain.setValueAtTime(0.14, now);
          gain.gain.exponentialRampToValueAtTime(0.001, now + 0.30);
          osc.start(now); osc.stop(now + 0.31);
          return;
        }
        if (type === "wrong") {
          osc.type = "sawtooth";
          osc.frequency.setValueAtTime(190, now);
          osc.frequency.linearRampToValueAtTime(125, now + 0.16);
          gain.gain.setValueAtTime(0.11, now);
          gain.gain.exponentialRampToValueAtTime(0.001, now + 0.18);
          osc.start(now); osc.stop(now + 0.19);
          return;
        }
        if (type === "capture") {
          osc.type = "triangle"; osc.frequency.setValueAtTime(220, now); osc.frequency.exponentialRampToValueAtTime(85, now + 0.09);
          gain.gain.setValueAtTime(0.18, now); gain.gain.exponentialRampToValueAtTime(0.001, now + 0.1);
        } else if (type === "check") {
          osc.type = "sine"; osc.frequency.setValueAtTime(660, now); osc.frequency.exponentialRampToValueAtTime(440, now + 0.14);
          gain.gain.setValueAtTime(0.12, now); gain.gain.exponentialRampToValueAtTime(0.001, now + 0.16);
        } else {
          osc.type = "sine"; osc.frequency.setValueAtTime(340, now); osc.frequency.exponentialRampToValueAtTime(160, now + 0.06);
          gain.gain.setValueAtTime(0.14, now); gain.gain.exponentialRampToValueAtTime(0.001, now + 0.07);
        }
        osc.start(now); osc.stop(now + 0.17);
      } catch (e) {}
    }

    function normalizeFullFen(fenOrEpd) {
      const parts = String(fenOrEpd || "").trim().split(/\s+/);
      if (parts.length >= 6) return parts.slice(0, 6).join(" ");
      if (parts.length === 4) return `${parts.join(" ")} 0 1`;
      return "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
    }

    function shortEpd(fen) {
      const p = String(fen || "").trim().split(/\s+/);
      return p.length >= 4 ? p.slice(0, 4).join(" ") : fen;
    }

    function parseFenBoard(fen) {
      const placement = fen.split(" ")[0];
      const rows = placement.split("/");
      const map = {};
      for (let r = 0; r < 8; r++) {
        let f = 0;
        for (const ch of rows[r]) {
          if (ch >= "1" && ch <= "8") f += Number(ch);
          else { map[`${r},${f}`] = ch; f++; }
        }
      }
      return map;
    }

    function rcToSquare(r, f) {
      return String.fromCharCode(97 + f) + String(8 - r);
    }

    function squareToRC(sq) {
      if (!sq || sq.length < 2) return null;
      return { r: 8 - Number(sq[1]), f: sq.charCodeAt(0) - 97 };
    }

    function uciToRC(uci) {
      if (!uci || uci.length < 4) return null;
      const f1 = uci.charCodeAt(0) - 97, r1 = 8 - Number(uci[1]);
      const f2 = uci.charCodeAt(2) - 97, r2 = 8 - Number(uci[3]);
      return { r1, f1, r2, f2 };
    }

    function rcToXY(r, f, flipped) {
      return { x: (flipped ? 7 - f : f) * 100, y: (flipped ? 7 - r : r) * 100 };
    }

    function evalBarPercent(wcp, wmate) {
      if (wmate !== null && wmate !== undefined) {
        if (wmate === 0) return (wcp || 0) >= 0 ? 100 : 0;
        return wmate > 0 ? 96 : 4;
      }
      const clamped = Math.max(-700, Math.min(700, wcp || 0));
      return Math.max(4, Math.min(96, 50 + 46 * Math.tanh(clamped / 320)));
    }

    function formatEvalLabel(wcp, wmate) {
      if (wmate !== null && wmate !== undefined) return `M${Math.abs(wmate)}`;
      const v = (wcp || 0) / 100;
      return (v > 0 ? "+" : "") + v.toFixed(1);
    }

    function drawArrowsOnLayer(layer, arrowsList, flipped, markerPrefix) {
      if (!layer) return;
      if (!arrowsList || !arrowsList.length) { layer.innerHTML = ""; return; }
      let defs = "<defs>";
      let lines = "";
      arrowsList.forEach((a, idx) => {
        const c = uciToRC(a.uci);
        if (!c) return;
        const x1 = (flipped ? 7 - c.f1 : c.f1) * 100 + 50;
        const y1 = (flipped ? 7 - c.r1 : c.r1) * 100 + 50;
        const x2 = (flipped ? 7 - c.f2 : c.f2) * 100 + 50;
        const y2 = (flipped ? 7 - c.r2 : c.r2) * 100 + 50;
        const col = a.color || "#16a34a";
        const mid = `${markerPrefix}_ah_${idx}`;
        defs += `<marker id="${mid}" markerWidth="5.5" markerHeight="5.5" refX="4.2" refY="2.75" orient="auto"><path d="M0,0 L5.5,2.75 L0,5.5 Z" fill="${col}"/></marker>`;
        lines += `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${col}" stroke-width="18" stroke-opacity="0.86" stroke-linecap="round" marker-end="url(#${mid})"/>`;
      });
      defs += "</defs>";
      layer.innerHTML = defs + lines;
    }

    // --- SPACED REPETITION & STREAK STORE (Feature #1) ---
    const SRS = (() => {
      const KEY = "cc_srs_v1";
      const load = () => {
        try { return JSON.parse(localStorage.getItem(KEY) || "{}"); }
        catch (e) { return {}; }
      };
      const save = (st) => {
        try { localStorage.setItem(KEY, JSON.stringify(st)); } catch (e) {}
      };
      const getState = () => {
        const s = load();
        return { streak: s.streak || 0, bestStreak: s.bestStreak || 0, solvedTotal: s.solvedTotal || 0, items: s.items || {} };
      };
      const recordAttempt = (id, ok) => {
        const s = getState();
        const item = s.items[id] || { level: 0, due: 0, attempts: 0, solved: 0 };
        item.attempts += 1;
        const now = Date.now();
        const intervalsDays = [1, 3, 7, 14, 30];
        if (ok) {
          item.solved += 1;
          item.level = Math.min(intervalsDays.length - 1, item.level + 1);
          item.due = now + intervalsDays[item.level] * 86400000;
          s.streak += 1;
          s.solvedTotal += 1;
          if (s.streak > s.bestStreak) s.bestStreak = s.streak;
        } else {
          item.level = 0;
          item.due = now;
          s.streak = 0;
        }
        s.items[id] = item;
        save(s);
        return s;
      };
      const isDue = (id) => {
        const s = getState();
        const it = s.items[id];
        return !it || !it.due || Date.now() >= it.due;
      };
      return { getState, recordAttempt, isDue };
    })();

    // --- IN-BROWSER STOCKFISH ENGINE SINGLETON (Feature #3) ---
    const BrowserStockfish = (() => {
      let worker = null;
      let ready = false;
      let failed = false;
      let currentHandler = null;
      let reqCounter = 0;

      const ensure = () => new Promise((resolve, reject) => {
        if (ready && worker) { resolve(worker); return; }
        if (failed) { reject(new Error("Stockfish browser non disponibile")); return; }
        try {
          const blob = new Blob(
            ['importScripts("https://cdnjs.cloudflare.com/ajax/libs/stockfish.js/10.0.2/stockfish.js");'],
            { type: "application/javascript" }
          );
          const url = URL.createObjectURL(blob);
          worker = new Worker(url);
          const timer = setTimeout(() => {
            if (!ready) { failed = true; reject(new Error("Timeout inizializzazione Stockfish")); }
          }, 12000);
          worker.onmessage = (e) => {
            const line = String(e.data || "");
            if (!ready && line.includes("uciok")) {
              ready = true;
              clearTimeout(timer);
              resolve(worker);
              return;
            }
            if (currentHandler) currentHandler(line);
          };
          worker.onerror = (err) => {
            failed = true;
            clearTimeout(timer);
            reject(err);
          };
          worker.postMessage("uci");
        } catch (err) {
          failed = true;
          reject(err);
        }
      });

      const analyzeFen = async (fen, depth, onUpdate) => {
        const myReq = ++reqCounter;
        const w = await ensure();
        if (myReq !== reqCounter) return;
        const sideMult = (fen.split(" ")[1] === "b") ? -1 : 1;
        w.postMessage("stop");
        currentHandler = (line) => {
          if (myReq !== reqCounter) return;
          if (line.startsWith("info ") && line.includes(" score ") && line.includes(" pv ")) {
            const dMatch = line.match(/\bdepth (\d+)/);
            const cpMatch = line.match(/\bscore cp (-?\d+)/);
            const mMatch = line.match(/\bscore mate (-?\d+)/);
            const pvMatch = line.match(/\bpv (.+)$/);
            if (!pvMatch) return;
            const d = dMatch ? Number(dMatch[1]) : 0;
            const wcp = cpMatch ? Number(cpMatch[1]) * sideMult : null;
            const wmate = mMatch ? Number(mMatch[1]) * sideMult : null;
            const pvUcis = pvMatch[1].trim().split(/\s+/).slice(0, 6);
            onUpdate({ depth: d, wcp, wmate, pvUcis, done: false });
          } else if (line.startsWith("bestmove ")) {
            const bm = line.split(/\s+/)[1] || "";
            onUpdate({ bestUci: bm, done: true });
          }
        };
        w.postMessage(`position fen ${fen}`);
        w.postMessage(`go depth ${depth || 13}`);
      };

      const stop = () => {
        reqCounter++;
        currentHandler = null;
        if (worker && ready) {
          try { worker.postMessage("stop"); } catch (e) {}
        }
      };

      return { analyzeFen, stop };
    })();

    function mountMiniBoard(mountEl, frames, colorStr, opts = {}) {
      if (!mountEl || !frames || !frames.length) return { stop: () => {} };
      const flipped = (colorStr === "black" || colorStr === "b");
      const showControls = opts.showControls !== false;
      const uid = "mb_" + Math.random().toString(36).slice(2, 9);

      mountEl.innerHTML = `
        <div class="mini-board-wrap">
          <div class="gr-board mini-board" id="${uid}_board"></div>
          <div class="step-label" id="${uid}_lbl"></div>
          ${showControls && frames.length > 1 ? `
            <div class="stepper">
              <button class="btn" id="${uid}_first" title="Inizio">⏮</button>
              <button class="btn" id="${uid}_prev" title="Indietro">◀</button>
              <button class="btn primary" id="${uid}_play" title="Play/Pausa">▶ Play</button>
              <button class="btn" id="${uid}_next" title="Avanti">▶</button>
              <button class="btn" id="${uid}_last" title="Fine">⏭</button>
            </div>` : ""}
        </div>`;

      const boardEl = document.getElementById(`${uid}_board`);
      const lblEl = document.getElementById(`${uid}_lbl`);
      let pieceNodes = {};
      let idx = 0;
      let timer = null;

      for (let vr = 0; vr < 8; vr++) {
        for (let vf = 0; vf < 8; vf++) {
          const r = flipped ? 7 - vr : vr;
          const f = flipped ? 7 - vf : vf;
          const sq = document.createElement("div");
          sq.className = `gr-sq ${(r + f) % 2 === 0 ? "light" : "dark"}`;
          sq.style.left = `${vf * 12.5}%`;
          sq.style.top = `${vr * 12.5}%`;
          sq.dataset.rc = `${r},${f}`;
          if (vf === 0) sq.textContent = String(8 - r);
          if (vr === 7 && vf > 0) sq.textContent = String.fromCharCode(97 + f);
          boardEl.appendChild(sq);
        }
      }
      const arrowLayer = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      arrowLayer.setAttribute("viewBox", "0 0 800 800");
      arrowLayer.classList.add("gr-arrow-layer");
      boardEl.appendChild(arrowLayer);

      const sync = (fen, animate) => {
        const target = parseFenBoard(fen);
        const existingKeys = new Set(Object.keys(pieceNodes));
        const usedKeys = new Set();
        const unmatched = [];
        for (const [rc, ch] of Object.entries(target)) {
          if (pieceNodes[rc] && pieceNodes[rc].ch === ch) usedKeys.add(rc);
          else unmatched.push([rc, ch]);
        }
        const freeNodes = [];
        for (const k of existingKeys) if (!usedKeys.has(k)) freeNodes.push(pieceNodes[k]);
        const nextMap = {};
        for (const k of usedKeys) nextMap[k] = pieceNodes[k];

        for (const [rc, ch] of unmatched) {
          const [r, f] = rc.split(",").map(Number);
          const pos = rcToXY(r, f, flipped);
          const mIdx = freeNodes.findIndex((n) => n.ch === ch);
          let nodeObj;
          if (animate && mIdx >= 0) {
            nodeObj = freeNodes.splice(mIdx, 1)[0];
            nodeObj.el.style.transition = "transform 240ms cubic-bezier(0.22, 1, 0.36, 1)";
          } else {
            const el = document.createElement("div");
            el.className = "gr-piece";
            el.innerHTML = PIECE_SVG[ch] || "";
            el.style.transition = "none";
            boardEl.appendChild(el);
            nodeObj = { el, ch };
          }
          nodeObj.el.style.transform = `translate(${pos.x}%, ${pos.y}%)`;
          nextMap[rc] = nodeObj;
        }
        for (const unused of freeNodes) unused.el.remove();
        pieceNodes = nextMap;
      };

      const stop = () => {
        if (timer) { clearInterval(timer); timer = null; }
        const btnP = document.getElementById(`${uid}_play`);
        if (btnP) btnP.textContent = "▶ Play";
      };

      const show = (nextIdx, animate) => {
        idx = Math.max(0, Math.min(frames.length - 1, nextIdx));
        const fr = frames[idx];
        boardEl.querySelectorAll(".gr-sq").forEach((s) => s.classList.remove("hl-last"));
        sync(fr.fen, animate);
        if (fr.lastUci) {
          const c = uciToRC(fr.lastUci);
          if (c) {
            const s1 = boardEl.querySelector(`[data-rc="${c.r1},${c.f1}"]`);
            const s2 = boardEl.querySelector(`[data-rc="${c.r2},${c.f2}"]`);
            if (s1) s1.classList.add("hl-last");
            if (s2) s2.classList.add("hl-last");
          }
        }
        drawArrowsOnLayer(arrowLayer, fr.arrows || [], flipped, uid);
        if (lblEl) lblEl.textContent = fr.label || "";
      };

      if (showControls && frames.length > 1) {
        document.getElementById(`${uid}_first`).onclick = () => { stop(); show(0, false); };
        document.getElementById(`${uid}_prev`).onclick = () => { stop(); show(idx - 1, true); };
        document.getElementById(`${uid}_next`).onclick = () => { stop(); show(idx + 1, true); };
        document.getElementById(`${uid}_last`).onclick = () => { stop(); show(frames.length - 1, true); };
        document.getElementById(`${uid}_play`).onclick = () => {
          if (timer) { stop(); return; }
          if (idx >= frames.length - 1) show(0, false);
          document.getElementById(`${uid}_play`).textContent = "⏸ Pausa";
          timer = setInterval(() => {
            if (idx >= frames.length - 1) { stop(); return; }
            show(idx + 1, true);
          }, 1150);
        };
      }
      show(0, false);
      return { stop };
    }

    // --- INTERACTIVE TAP-TO-MOVE TRAINER BOARD (Feature #1: Puzzles + Opening Trainer) ---
    function mountInteractiveTrainer(mountEl, cfg) {
      if (!mountEl) return { stop: () => {} };
      if (typeof window.Chess !== "function") {
        return mountMiniBoard(mountEl, [{ fen: cfg.fen, label: "Tocca 'Mostra soluzione' per vedere la mossa", lastUci: "", arrows: [] }], cfg.color, { showControls: false });
      }
      const flipped = (cfg.color === "black" || cfg.color === "b");
      const uid = "tr_" + Math.random().toString(36).slice(2, 9);
      const startFen = normalizeFullFen(cfg.fen);
      const game = new window.Chess(startFen);

      mountEl.innerHTML = `
        <div class="mini-board-wrap">
          <div class="gr-board mini-board" id="${uid}_board"></div>
          <div class="step-label" id="${uid}_lbl">🎯 Tocca un tuo pezzo e muovilo sulla casa giusta!</div>
        </div>`;

      const boardEl = document.getElementById(`${uid}_board`);
      const lblEl = document.getElementById(`${uid}_lbl`);
      let pieceNodes = {};
      let selectedSq = null;
      let locked = false;

      for (let vr = 0; vr < 8; vr++) {
        for (let vf = 0; vf < 8; vf++) {
          const r = flipped ? 7 - vr : vr;
          const f = flipped ? 7 - vf : vf;
          const sq = document.createElement("div");
          sq.className = `gr-sq clickable ${(r + f) % 2 === 0 ? "light" : "dark"}`;
          sq.style.left = `${vf * 12.5}%`;
          sq.style.top = `${vr * 12.5}%`;
          sq.dataset.rc = `${r},${f}`;
          sq.dataset.sq = rcToSquare(r, f);
          if (vf === 0) sq.textContent = String(8 - r);
          if (vr === 7 && vf > 0) sq.textContent = String.fromCharCode(97 + f);
          sq.onclick = () => onSquareTap(sq.dataset.sq);
          boardEl.appendChild(sq);
        }
      }
      const arrowLayer = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      arrowLayer.setAttribute("viewBox", "0 0 800 800");
      arrowLayer.classList.add("gr-arrow-layer");
      boardEl.appendChild(arrowLayer);

      const clearHints = () => {
        boardEl.querySelectorAll(".gr-sq").forEach((s) => s.classList.remove("hl-sel"));
        boardEl.querySelectorAll(".gr-legal-dot, .gr-legal-ring").forEach((d) => d.remove());
      };

      const sync = (fen, animate) => {
        const target = parseFenBoard(fen);
        const existingKeys = new Set(Object.keys(pieceNodes));
        const usedKeys = new Set();
        const unmatched = [];
        for (const [rc, ch] of Object.entries(target)) {
          if (pieceNodes[rc] && pieceNodes[rc].ch === ch) usedKeys.add(rc);
          else unmatched.push([rc, ch]);
        }
        const freeNodes = [];
        for (const k of existingKeys) if (!usedKeys.has(k)) freeNodes.push(pieceNodes[k]);
        const nextMap = {};
        for (const k of usedKeys) nextMap[k] = pieceNodes[k];

        for (const [rc, ch] of unmatched) {
          const [r, f] = rc.split(",").map(Number);
          const pos = rcToXY(r, f, flipped);
          const mIdx = freeNodes.findIndex((n) => n.ch === ch);
          let nodeObj;
          if (animate && mIdx >= 0) {
            nodeObj = freeNodes.splice(mIdx, 1)[0];
            nodeObj.el.style.transition = "transform 220ms cubic-bezier(0.22, 1, 0.36, 1)";
          } else {
            const el = document.createElement("div");
            el.className = "gr-piece";
            el.innerHTML = PIECE_SVG[ch] || "";
            el.style.transition = "none";
            boardEl.appendChild(el);
            nodeObj = { el, ch };
          }
          nodeObj.el.style.transform = `translate(${pos.x}%, ${pos.y}%)`;
          nextMap[rc] = nodeObj;
        }
        for (const unused of freeNodes) unused.el.remove();
        pieceNodes = nextMap;
      };

      const showLegalTargets = (fromSq) => {
        clearHints();
        const sqEl = boardEl.querySelector(`[data-sq="${fromSq}"]`);
        if (sqEl) sqEl.classList.add("hl-sel");
        const legal = game.moves({ square: fromSq, verbose: true });
        legal.forEach((mv) => {
          const targetEl = boardEl.querySelector(`[data-sq="${mv.to}"]`);
          if (!targetEl) return;
          const marker = document.createElement("div");
          marker.className = mv.captured ? "gr-legal-ring" : "gr-legal-dot";
          targetEl.appendChild(marker);
        });
      };

      const onSquareTap = (sqName) => {
        if (locked) return;
        const turn = game.turn();
        const piece = game.get(sqName);

        if (selectedSq) {
          if (sqName === selectedSq) {
            selectedSq = null;
            clearHints();
            return;
          }
          const legal = game.moves({ square: selectedSq, verbose: true });
          const chosen = legal.find((m) => m.to === sqName);
          if (chosen) {
            const mv = game.move({ from: selectedSq, to: sqName, promotion: "q" });
            selectedSq = null;
            clearHints();
            const playedUci = mv.from + mv.to + (mv.promotion || "");
            const targetUci = (cfg.solUci || "").toLowerCase();
            const targetSan = (cfg.solSan || "").toLowerCase();
            const isCorrect = (
              playedUci.toLowerCase() === targetUci ||
              playedUci.slice(0, 4).toLowerCase() === targetUci.slice(0, 4) ||
              mv.san.toLowerCase() === targetSan
            );

            sync(game.fen(), true);
            if (isCorrect) {
              locked = true;
              playChessSound("success");
              drawArrowsOnLayer(arrowLayer, [{ uci: playedUci, color: "#16a34a" }], flipped, uid);
              lblEl.innerHTML = `<span style="color:var(--green)">🏆 Perfetto! <code>${esc(mv.san)}</code> è la mossa migliore di Stockfish!</span>`;
              if (cfg.onResult) cfg.onResult(true, mv);
            } else {
              locked = true;
              playChessSound("wrong");
              drawArrowsOnLayer(arrowLayer, [{ uci: playedUci, color: "#dc2626" }], flipped, uid);
              const wasGameMistake = cfg.wrongSan && mv.san.toLowerCase() === cfg.wrongSan.toLowerCase();
              lblEl.innerHTML = wasGameMistake
                ? `<span style="color:var(--red)">❌ <code>${esc(mv.san)}</code> è proprio l'errore che hai giocato in partita! Riprova...</span>`
                : `<span style="color:var(--red)">❌ Non è <code>${esc(mv.san)}</code>. Riprova!</span>`;
              if (cfg.onResult) cfg.onResult(false, mv);
              setTimeout(() => {
                game.undo();
                sync(game.fen(), true);
                drawArrowsOnLayer(arrowLayer, [], flipped, uid);
                locked = false;
              }, 700);
            }
            return;
          }
        }

        if (piece && piece.color === turn) {
          selectedSq = sqName;
          showLegalTargets(sqName);
        } else {
          selectedSq = null;
          clearHints();
        }
      };

      sync(startFen, false);
      return { stop: () => {} };
    }

    // --- PERSONAL OPENING EXPLORER TREE (Feature #4) ---
    function buildOpeningExplorer(mountEl) {
      if (!mountEl) return;
      mountEl.innerHTML = `
        <div class="card" style="margin-bottom:14px">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px">
            <div class="section-title" style="margin:0">🌳 Esploratore Interattivo del Tuo Repertorio Aperture</div>
            <div style="display:flex;gap:6px">
              <button class="btn active" id="expWhiteBtn">⚪ Con il Bianco</button>
              <button class="btn" id="expBlackBtn">⚫ Con il Nero</button>
            </div>
          </div>
          <div class="chart-guide">
            💡 <b>Costruito solo sulle tue 2.613 partite Rapid:</b> clicca una mossa nella lista (oppure <b>muovi direttamente i pezzi</b> sulla scacchiera!) per navigare ramo per ramo. La barra colorata mostra le tue % reali di <b>🟢 Vittoria / ⚪ Patta / 🔴 Sconfitta</b> e l'ACPL medio in ogni variante.
          </div>
          <div id="expStatus" class="callout c-info" style="display:none"></div>
          <div class="exp-crumbs" id="expCrumbs"></div>
          <div class="exp-layout">
            <div>
              <div class="mini-board-wrap">
                <div class="gr-board mini-board" id="expBoard"></div>
              </div>
              <div style="display:flex;gap:6px;margin-top:8px">
                <button class="btn" id="expReset" style="flex:1">⏮ Inizio</button>
                <button class="btn" id="expBack" style="flex:1">◀ Indietro</button>
              </div>
              <div id="expSfHint" style="margin-top:8px;font-size:0.82rem"></div>
            </div>
            <div>
              <div style="font-size:0.8rem;color:var(--muted);margin-bottom:6px;display:flex;justify-content:space-between" id="expHeader"></div>
              <div style="border:1px solid var(--border);border-radius:10px;overflow:hidden;background:var(--surface-alt)" id="expList"></div>
            </div>
          </div>
        </div>`;

      let treeData = null;
      let side = "white";
      let history = []; // [{ epd, san, uci, op, eco }]
      let pieceNodes = {};
      let selectedSq = null;

      const boardEl = document.getElementById("expBoard");
      const crumbsEl = document.getElementById("expCrumbs");
      const listEl = document.getElementById("expList");
      const headerEl = document.getElementById("expHeader");
      const sfHintEl = document.getElementById("expSfHint");
      const statusEl = document.getElementById("expStatus");

      const currentEpd = () => (history.length ? history[history.length - 1].epd : (treeData ? treeData.start_epd : "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -"));

      const renderSquares = () => {
        const flipped = (side === "black");
        boardEl.innerHTML = "";
        pieceNodes = {};
        for (let vr = 0; vr < 8; vr++) {
          for (let vf = 0; vf < 8; vf++) {
            const r = flipped ? 7 - vr : vr;
            const f = flipped ? 7 - vf : vf;
            const sq = document.createElement("div");
            sq.className = `gr-sq clickable ${(r + f) % 2 === 0 ? "light" : "dark"}`;
            sq.style.left = `${vf * 12.5}%`;
            sq.style.top = `${vr * 12.5}%`;
            sq.dataset.rc = `${r},${f}`;
            sq.dataset.sq = rcToSquare(r, f);
            if (vf === 0) sq.textContent = String(8 - r);
            if (vr === 7 && vf > 0) sq.textContent = String.fromCharCode(97 + f);
            sq.onclick = () => onBoardTap(sq.dataset.sq);
            boardEl.appendChild(sq);
          }
        }
        const arrowLayer = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        arrowLayer.setAttribute("viewBox", "0 0 800 800");
        arrowLayer.classList.add("gr-arrow-layer");
        arrowLayer.id = "expArrowLayer";
        boardEl.appendChild(arrowLayer);
      };

      const syncBoard = (epd, animate) => {
        const flipped = (side === "black");
        const target = parseFenBoard(epd);
        const existingKeys = new Set(Object.keys(pieceNodes));
        const usedKeys = new Set();
        const unmatched = [];
        for (const [rc, ch] of Object.entries(target)) {
          if (pieceNodes[rc] && pieceNodes[rc].ch === ch) usedKeys.add(rc);
          else unmatched.push([rc, ch]);
        }
        const freeNodes = [];
        for (const k of existingKeys) if (!usedKeys.has(k)) freeNodes.push(pieceNodes[k]);
        const nextMap = {};
        for (const k of usedKeys) nextMap[k] = pieceNodes[k];
        for (const [rc, ch] of unmatched) {
          const [r, f] = rc.split(",").map(Number);
          const pos = rcToXY(r, f, flipped);
          const mIdx = freeNodes.findIndex((n) => n.ch === ch);
          let nodeObj;
          if (animate && mIdx >= 0) {
            nodeObj = freeNodes.splice(mIdx, 1)[0];
            nodeObj.el.style.transition = "transform 220ms cubic-bezier(0.22, 1, 0.36, 1)";
          } else {
            const el = document.createElement("div");
            el.className = "gr-piece";
            el.innerHTML = PIECE_SVG[ch] || "";
            el.style.transition = "none";
            boardEl.appendChild(el);
            nodeObj = { el, ch };
          }
          nodeObj.el.style.transform = `translate(${pos.x}%, ${pos.y}%)`;
          nextMap[rc] = nodeObj;
        }
        for (const unused of freeNodes) unused.el.remove();
        pieceNodes = nextMap;
      };

      const clearBoardHints = () => {
        boardEl.querySelectorAll(".gr-sq").forEach((s) => s.classList.remove("hl-sel"));
        boardEl.querySelectorAll(".gr-legal-dot, .gr-legal-ring").forEach((d) => d.remove());
      };

      const onBoardTap = (sqName) => {
        if (!treeData || typeof window.Chess !== "function") return;
        const g = new window.Chess(normalizeFullFen(currentEpd()));
        if (selectedSq) {
          if (sqName === selectedSq) { selectedSq = null; clearBoardHints(); return; }
          const mv = g.move({ from: selectedSq, to: sqName, promotion: "q" });
          if (mv) {
            selectedSq = null;
            clearBoardHints();
            const nextEpd = shortEpd(g.fen());
            const uci = mv.from + mv.to + (mv.promotion || "");
            const node = (treeData[side] || {})[currentEpd()];
            const match = node ? (node.m || []).find((m) => m.uci === uci || m.san === mv.san) : null;
            history.push({ epd: nextEpd, san: mv.san, uci, op: match ? match.op : "", eco: match ? match.eco : "" });
            playChessSound(mv.captured ? "capture" : "move");
            renderNode(true);
            return;
          }
        }
        const piece = g.get(sqName);
        if (piece && piece.color === g.turn()) {
          selectedSq = sqName;
          clearBoardHints();
          const sEl = boardEl.querySelector(`[data-sq="${sqName}"]`);
          if (sEl) sEl.classList.add("hl-sel");
          g.moves({ square: sqName, verbose: true }).forEach((m) => {
            const tEl = boardEl.querySelector(`[data-sq="${m.to}"]`);
            if (!tEl) return;
            const dot = document.createElement("div");
            dot.className = m.captured ? "gr-legal-ring" : "gr-legal-dot";
            tEl.appendChild(dot);
          });
        } else {
          selectedSq = null;
          clearBoardHints();
        }
      };

      const renderNode = (animate) => {
        if (!treeData) return;
        selectedSq = null;
        clearBoardHints();
        const epd = currentEpd();
        const node = (treeData[side] || {})[epd];
        const flipped = (side === "black");
        syncBoard(epd, animate);

        boardEl.querySelectorAll(".gr-sq").forEach((s) => s.classList.remove("hl-last"));
        if (history.length) {
          const last = history[history.length - 1];
          const c = uciToRC(last.uci);
          if (c) {
            const s1 = boardEl.querySelector(`[data-rc="${c.r1},${c.f1}"]`);
            const s2 = boardEl.querySelector(`[data-rc="${c.r2},${c.f2}"]`);
            if (s1) s1.classList.add("hl-last");
            if (s2) s2.classList.add("hl-last");
          }
        }

        const arrows = (node && node.sf && node.sf.uci) ? [{ uci: node.sf.uci, color: "#16a34a" }] : [];
        drawArrowsOnLayer(document.getElementById("expArrowLayer"), arrows, flipped, "exp");

        // Breadcrumbs
        let cHtml = `<button class="exp-crumb ${history.length === 0 ? "active" : ""}" data-ci="-1">Inizio</button>`;
        history.forEach((h, i) => {
          const num = Math.floor(i / 2) + 1;
          const pref = i % 2 === 0 ? `${num}.` : `${num}...`;
          cHtml += `<span style="color:var(--muted)">›</span><button class="exp-crumb ${i === history.length - 1 ? "active" : ""}" data-ci="${i}">${pref}${esc(h.san)}</button>`;
        });
        crumbsEl.innerHTML = cHtml;
        crumbsEl.querySelectorAll(".exp-crumb").forEach((b) => {
          b.onclick = () => {
            const idx = Number(b.dataset.ci);
            history = idx < 0 ? [] : history.slice(0, idx + 1);
            renderNode(true);
          };
        });

        const lastOp = [...history].reverse().find((h) => h.op);
        const turnIsWhite = epd.split(" ")[1] === "w";
        const isPlayerTurn = (side === "white" && turnIsWhite) || (side === "black" && !turnIsWhite);
        sfHintEl.innerHTML = (node && node.sf && isPlayerTurn)
          ? `<div class="callout c-ok" style="margin:0">💡 <b>Stockfish in questa posizione consiglia spesso:</b> <code>${esc(node.sf.san)}</code> (freccia verde)</div>`
          : `<div class="meta">${isPlayerTurn ? "Tocca a te in questa posizione." : "Qui tocca al tuo avversario: vedi le risposte che incontri più spesso."}</div>`;

        if (!node || !node.m || !node.m.length) {
          headerEl.innerHTML = `<span>${lastOp ? `${esc(lastOp.op)} (${esc(lastOp.eco)})` : "Posizione fuori albero frequente"}</span><span>&lt;3 partite</span>`;
          listEl.innerHTML = `<div style="padding:14px;font-size:0.84rem;color:var(--muted)">Non hai raggiunto questa posizione almeno 3 volte entro la mossa 6. Premi <b>◀ Indietro</b> per esplorare un altro ramo!</div>`;
          return;
        }

        headerEl.innerHTML = `<span><b>${lastOp ? esc(lastOp.op) : "Posizione iniziale"}</b> · ${isPlayerTurn ? "Le tue mosse" : "Risposte avversari"}</span><span><b>${node.g}</b> partite</span>`;
        listEl.innerHTML = node.m.map((m, i) => {
          const wPct = Math.round(100 * m.w / m.g);
          const dPct = Math.round(100 * m.d / m.g);
          const lPct = Math.max(0, 100 - wPct - dPct);
          const acplBadge = m.acpl !== null && m.acpl !== undefined
            ? `<span class="badge ${m.acpl <= 35 ? "b-green" : (m.acpl <= 65 ? "b-amber" : "b-red")}">${fmt(m.acpl, 0)} cp</span>`
            : `<span class="meta">—</span>`;
          return `<div class="exp-move-row" data-mi="${i}">
            <div><b style="font-family:'JetBrains Mono',monospace;font-size:0.9rem">${esc(m.san)}</b></div>
            <div class="meta"><b>${m.g}</b> part.</div>
            <div>
              <div class="exp-wdl-bar" title="Vittorie ${wPct}% · Patte ${dPct}% · Sconfitte ${lPct}%">
                ${wPct > 0 ? `<div class="exp-wdl-w" style="width:${wPct}%">${wPct >= 14 ? wPct + "%" : ""}</div>` : ""}
                ${dPct > 0 ? `<div class="exp-wdl-d" style="width:${dPct}%">${dPct >= 14 ? dPct + "%" : ""}</div>` : ""}
                ${lPct > 0 ? `<div class="exp-wdl-l" style="width:${lPct}%">${lPct >= 14 ? lPct + "%" : ""}</div>` : ""}
              </div>
              <div style="font-size:0.7rem;color:var(--muted);margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(m.op || m.eco || "")}</div>
            </div>
            <div style="text-align:right">${acplBadge}</div>
          </div>`;
        }).join("");

        listEl.querySelectorAll(".exp-move-row").forEach((row) => {
          row.onclick = () => {
            const m = node.m[Number(row.dataset.mi)];
            history.push({ epd: m.next, san: m.san, uci: m.uci, op: m.op, eco: m.eco });
            playChessSound("move");
            renderNode(true);
          };
        });
      };

      const loadTree = async () => {
        if (DATA.opening_tree) {
          treeData = DATA.opening_tree;
          renderSquares();
          renderNode(false);
          return;
        }
        statusEl.style.display = "block";
        statusEl.textContent = "⏳ Caricamento albero del tuo repertorio...";
        try {
          const r = await fetch("reviews/opening_tree.json");
          if (!r.ok) throw new Error(`HTTP ${r.status}`);
          treeData = await r.json();
          statusEl.style.display = "none";
          renderSquares();
          renderNode(false);
        } catch (err) {
          statusEl.className = "callout c-err";
          statusEl.textContent = `⚠️ Impossibile caricare reviews/opening_tree.json (${err.message}). Apri la dashboard da GitHub Pages HTTPS.`;
        }
      };

      document.getElementById("expWhiteBtn").onclick = () => {
        side = "white"; history = [];
        document.getElementById("expWhiteBtn").classList.add("active");
        document.getElementById("expBlackBtn").classList.remove("active");
        renderSquares(); renderNode(false);
      };
      document.getElementById("expBlackBtn").onclick = () => {
        side = "black"; history = [];
        document.getElementById("expBlackBtn").classList.add("active");
        document.getElementById("expWhiteBtn").classList.remove("active");
        renderSquares(); renderNode(false);
      };
      document.getElementById("expReset").onclick = () => { history = []; renderNode(true); };
      document.getElementById("expBack").onclick = () => { if (history.length) { history.pop(); renderNode(true); } };

      loadTree();
    }

    // --- SHAREABLE POST-GAME SUMMARY CARD (Feature #6) ---
    function generateGameShareCard(g) {
      const canvas = document.createElement("canvas");
      const W = 1080, H = 1350;
      canvas.width = W; canvas.height = H;
      const ctx = canvas.getContext("2d");

      // Background gradient
      const bg = ctx.createLinearGradient(0, 0, W, H);
      bg.addColorStop(0, "#0b1120");
      bg.addColorStop(0.55, "#131c31");
      bg.addColorStop(1, "#0f172a");
      ctx.fillStyle = bg;
      ctx.fillRect(0, 0, W, H);

      // Subtle emerald glow orb
      const glow = ctx.createRadialGradient(W * 0.85, 160, 20, W * 0.85, 160, 420);
      glow.addColorStop(0, "rgba(16, 185, 129, 0.25)");
      glow.addColorStop(1, "rgba(16, 185, 129, 0)");
      ctx.fillStyle = glow;
      ctx.fillRect(0, 0, W, H);

      const roundRect = (x, y, w, h, r, fill, stroke) => {
        ctx.beginPath();
        ctx.roundRect(x, y, w, h, r);
        if (fill) { ctx.fillStyle = fill; ctx.fill(); }
        if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = 2; ctx.stroke(); }
      };

      // Header
      ctx.fillStyle = "#10b981";
      ctx.font = "800 32px Inter, -apple-system, sans-serif";
      ctx.fillText("♟️ CHESS COACH · REVISIONE PARTITA", 64, 96);

      ctx.fillStyle = "#94a3b8";
      ctx.font = "600 26px Inter, -apple-system, sans-serif";
      ctx.fillText(`${g.date || ""}  ·  ${g.opening || "Partita Rapid"}`, 64, 140);

      // Result badge
      const resLabel = g.res || "PARTITA";
      const resCol = resLabel === "Vittoria" ? "#10b981" : (resLabel === "Patta" ? "#f59e0b" : "#ef4444");
      roundRect(64, 174, 240, 56, 28, resCol, null);
      ctx.fillStyle = "#ffffff";
      ctx.font = "800 28px Inter, -apple-system, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(resLabel.toUpperCase(), 184, 212);
      ctx.textAlign = "left";

      // Players + Accuracy cards
      const drawPlayerBox = (x, title, rating, acc, eloEst, isMe) => {
        roundRect(x, 260, 460, 250, 24, "rgba(30,41,59,0.88)", isMe ? "#10b981" : "#334155");
        ctx.fillStyle = "#cbd5e1";
        ctx.font = "700 26px Inter, -apple-system, sans-serif";
        ctx.fillText(title.slice(0, 22), x + 28, 312);
        ctx.fillStyle = "#94a3b8";
        ctx.font = "600 22px Inter, -apple-system, sans-serif";
        ctx.fillText(`Elo: ${rating}`, x + 28, 348);

        ctx.fillStyle = isMe ? "#34d399" : "#f8fafc";
        ctx.font = "900 76px Inter, -apple-system, sans-serif";
        ctx.fillText(`${Number(acc || 0).toFixed(1)}%`, x + 28, 438);
        ctx.fillStyle = "#94a3b8";
        ctx.font = "600 22px Inter, -apple-system, sans-serif";
        ctx.fillText(`Elo partita stimato: ${eloEst}`, x + 28, 482);
      };
      drawPlayerBox(64, `⚪ ${g.wname}`, g.wr, g.wacc, g.w_elo_est, g.pcolor === "w");
      drawPlayerBox(556, `⚫ ${g.bname}`, g.br, g.bacc, g.b_elo_est, g.pcolor === "b");

      // Mini Eval Graph Card
      roundRect(64, 540, 952, 260, 24, "rgba(15,23,42,0.92)", "#334155");
      ctx.fillStyle = "#cbd5e1";
      ctx.font = "700 24px Inter, -apple-system, sans-serif";
      ctx.fillText("ANDAMENTO VALUTAZIONE STOCKFISH", 96, 586);

      const gx = 96, gy = 610, gw = 888, gh = 160;
      const midY = gy + gh / 2;
      ctx.strokeStyle = "rgba(148,163,184,0.35)";
      ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(gx, midY); ctx.lineTo(gx + gw, midY); ctx.stroke();

      const ys = [0, ...(g.moves || []).map((m) => Math.max(-8, Math.min(8, (m.wcp || 0) / 100)))];
      if (ys.length > 1) {
        ctx.beginPath();
        ys.forEach((v, i) => {
          const px = gx + (i / (ys.length - 1)) * gw;
          const py = midY - (v / 8.5) * (gh / 2);
          if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
        });
        ctx.lineTo(gx + gw, midY);
        ctx.lineTo(gx, midY);
        ctx.closePath();
        ctx.fillStyle = "rgba(16,185,129,0.28)";
        ctx.fill();

        ctx.beginPath();
        ys.forEach((v, i) => {
          const px = gx + (i / (ys.length - 1)) * gw;
          const py = midY - (v / 8.5) * (gh / 2);
          if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
        });
        ctx.strokeStyle = "#10b981";
        ctx.lineWidth = 4;
        ctx.stroke();
      }

      // Move quality breakdown for the player
      const myCounts = g.pcolor === "w" ? (g.wcounts || {}) : (g.bcounts || {});
      const pills = [
        ["!! Brillanti", myCounts.brilliant || 0, "#1baca6"],
        ["! Grandi", myCounts.great || 0, "#5c8bb0"],
        ["★ Migliori", myCounts.best || 0, "#81b64c"],
        ["✓ Eccellenti", (myCounts.excellent || 0) + (myCounts.good || 0), "#96bc4b"],
        ["?! Imprecisioni", myCounts.inaccuracy || 0, "#f7c631"],
        ["? Errori", myCounts.mistake || 0, "#ffa459"],
        ["?? Blunder", myCounts.blunder || 0, "#fa412d"],
      ];
      roundRect(64, 830, 952, 290, 24, "rgba(30,41,59,0.75)", "#334155");
      ctx.fillStyle = "#cbd5e1";
      ctx.font = "700 24px Inter, -apple-system, sans-serif";
      ctx.fillText(`LE TUE MOSSE (${g.pcolor === "w" ? "BIANCO" : "NERO"})`, 96, 878);

      pills.forEach(([lbl, val, col], idx) => {
        const colIdx = idx % 4;
        const rowIdx = Math.floor(idx / 4);
        const bx = 96 + colIdx * 226;
        const by = 906 + rowIdx * 96;
        roundRect(bx, by, 208, 78, 16, "rgba(15,23,42,0.92)", col);
        ctx.fillStyle = col;
        ctx.font = "900 32px Inter, -apple-system, sans-serif";
        ctx.fillText(String(val), bx + 18, by + 44);
        ctx.fillStyle = "#e2e8f0";
        ctx.font = "600 18px Inter, -apple-system, sans-serif";
        ctx.fillText(lbl, bx + 18, by + 68);
      });

      // Footer / Best Moment highlight
      const km = g.key_moments || {};
      let footText = `Partita da ${(g.moves || []).length} semimosse · Analizzata con Stockfish 19`;
      if (km.tactic && g.moves[km.tactic - 1]) {
        const tm = g.moves[km.tactic - 1];
        footText = `⭐ Miglior colpo: ${tm.fm}${tm.c === "w" ? "." : "..."} ${tm.san} (${tm.ql})`;
      }
      roundRect(64, 1150, 952, 110, 20, "rgba(16,185,129,0.16)", "#10b981");
      ctx.fillStyle = "#f8fafc";
      ctx.font = "700 26px Inter, -apple-system, sans-serif";
      ctx.fillText(footText.slice(0, 62), 96, 1214);

      ctx.fillStyle = "#64748b";
      ctx.font = "600 20px Inter, -apple-system, sans-serif";
      ctx.fillText("depgiuseppe.github.io/chess-coach-dashboard", 64, 1310);

      return canvas;
    }

    function buildTab8() {
      const idxList = DATA.review_index || [];
      const embedded = DATA.reviews_embedded || {};
      if (!idxList.length) {
        document.getElementById("t8").innerHTML = `<div class="card">Nessuna partita analizzata disponibile per la revisione.</div>`;
        return;
      }

      const months = [...new Set(idxList.map((x) => x.m))].sort().reverse();
      document.getElementById("t8").innerHTML = `
        <div class="chart-guide">
          💡 <b>Revisione Partita completa su TUTTE le ${idxList.length} partite Rapid!</b>
          Usa il <b>marker dorato sul grafico</b> per vedere in tempo reale dove ti trovi, attiva <b>⚡ Solo Momenti Chiave</b> per ripassare una partita in 30 secondi, oppure premi <b>🔬 Esplora varianti</b> per muovere liberamente i pezzi con <b>Stockfish live nel browser</b>!
        </div>
        <div class="gr-filter-box">
          <div class="gr-filter-row">
            <input type="text" id="grSearch" placeholder="🔍 Cerca avversario, apertura o ECO..." />
            <select id="grMonth"><option value="">Tutti i mesi (${months.length})</option>${months.map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join("")}</select>
            <select id="grRes"><option value="">Tutti gli esiti</option><option value="Vittoria">🏆 Vittorie</option><option value="Patta">🤝 Patte</option><option value="Sconfitta">❌ Sconfitte</option></select>
            <select id="grCol"><option value="">Bianco + Nero</option><option value="w">⚪ Bianco</option><option value="b">⚫ Nero</option></select>
            <select id="grSort">
              <option value="recent">📅 Più recenti</option>
              <option value="oldest">📅 Più vecchie</option>
              <option value="acc_desc">🎯 Accuracy più alta</option>
              <option value="acc_asc">📉 Accuracy più bassa</option>
              <option value="bl_desc">?? Più blunder</option>
              <option value="tac_desc">⭐ Più tattiche/sacrifici</option>
              <option value="opp_desc">💪 Avversario più forte</option>
            </select>
          </div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            <select id="grSel" class="gr-game-picker" style="flex:1;min-width:240px"></select>
            <span class="meta" id="grMatchCount" style="white-space:nowrap"></span>
          </div>
        </div>
        <div id="grLoading" class="callout c-info" style="display:none">⏳ Caricamento partita in corso...</div>
        <div class="gr-layout">
          <div class="card" id="grBoardCard">
            <div class="gr-player-row" id="grTopPlayer"></div>
            <div class="gr-board-wrap">
              <div class="eval-bar" id="grEvalBar">
                <div class="eval-bar-white" id="grEvalFill"></div>
                <div class="eval-bar-label top" id="grEvalTop"></div>
                <div class="eval-bar-label bot" id="grEvalBot">0.0</div>
              </div>
              <div class="gr-board" id="grBoard"></div>
            </div>
            <div class="gr-player-row" id="grBotPlayer"></div>

            <div class="gr-pv-banner" id="grPvBanner">
              <span id="grPvText">Linea Stockfish</span>
              <div style="display:flex;gap:4px">
                <button class="btn" id="grPvPrev">◀</button>
                <button class="btn primary" id="grPvNext">▶</button>
                <button class="btn" id="grPvExit">↩️ Torna</button>
              </div>
            </div>

            <div class="gr-explore-banner" id="grExploreBanner">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap">
                <b>🔬 Esplora varianti (Stockfish Live)</b>
                <div style="display:flex;gap:4px">
                  <button class="btn" id="grExpUndo" style="min-height:30px;padding:3px 9px;font-size:0.76rem">◀ Annulla</button>
                  <button class="btn primary" id="grExpExit" style="min-height:30px;padding:3px 9px;font-size:0.76rem">↩️ Torna alla partita</button>
                </div>
              </div>
              <div id="grExpInfo" style="margin-top:5px;font-size:0.79rem;color:var(--muted)">Tocca un pezzo sulla scacchiera per provare una mossa alternativa...</div>
            </div>

            <div class="gr-controls">
              <button class="btn" id="grFirst" title="Inizio">⏮</button>
              <button class="btn" id="grPrev" title="Indietro">◀</button>
              <button class="btn primary" id="grPlay" title="Play/Pausa">▶ Play</button>
              <button class="btn" id="grNext" title="Avanti">▶</button>
              <button class="btn" id="grLast" title="Fine">⏭</button>
            </div>
            <div class="gr-controls-sub">
              <button class="btn" id="grExploreBtn">🔬 Esplora varianti</button>
              <button class="btn" id="grKeyOnlyBtn">⚡ Momenti Chiave</button>
              <button class="btn" id="grShareBtn">📸 Scheda PNG</button>
              <button class="btn" id="grFlip">⇅ Ruota</button>
              <button class="btn" id="grSound">${grSoundOn ? "🔊 Suono ON" : "🔇 Suono OFF"}</button>
              <a class="btn" id="grLink" target="_blank" style="display:flex;align-items:center;justify-content:center">Chess.com ↗</a>
            </div>
          </div>

          <div>
            <div class="card" style="margin-bottom:12px">
              <div class="gr-coach-box">
                <div class="gr-coach-sym qb-best" id="grCoachSym">★</div>
                <div style="flex:1">
                  <div style="font-weight:800;font-size:0.95rem" id="grCoachTitle">Revisione Partita</div>
                  <div style="font-size:0.84rem;color:var(--muted)" id="grCoachText">Premi Play o Avanti per scorrere le mosse con la barra del vantaggio.</div>
                  <div class="gr-coach-actions" id="grCoachActions"></div>
                </div>
              </div>
              <div class="gr-km-row" id="grKeyMoments"></div>
              <div id="grEvalChart" style="width:100%;height:155px"></div>
              <div class="gr-moves-grid" id="grMovesGrid"></div>
            </div>

            <div class="card">
              <div class="section-title" style="margin-top:0">Statistiche Revisione (stile Chess.com)</div>
              <div class="gr-acc-pair" id="grAccPair"></div>
              <div class="table-wrap"><table id="grStatsTable"></table></div>
              <div class="section-title" style="font-size:0.86rem;margin-top:12px">Giudizio Fasi (Tue mosse)</div>
              <div id="grPhases" style="display:flex;gap:8px;flex-wrap:wrap"></div>
            </div>
          </div>
        </div>

        <div class="modal-backdrop" id="grShareModal">
          <div class="modal-card" style="max-width:460px;text-align:center">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
              <h3 style="margin:0;font-size:1rem">📸 Scheda Partita Pronta</h3>
              <button class="btn" id="grShareClose" style="min-height:32px;padding:4px 10px">✕</button>
            </div>
            <img id="grShareImg" alt="Scheda partita" style="width:100%;border-radius:12px;border:1px solid var(--border);margin-bottom:10px" />
            <div style="display:flex;gap:8px">
              <button class="btn primary" id="grShareNative" style="flex:1">📤 Condividi</button>
              <a class="btn" id="grShareDl" download="scheda_partita.png" style="flex:1;display:flex;align-items:center;justify-content:center">⬇️ Scarica PNG</a>
            </div>
          </div>
        </div>`;

      const shardCache = {};
      let currentGame = null;
      let currentEvalYs = [0];
      let grPly = 0, grFlip = false, grTimer = null;
      let pvMode = null;
      let exploreGame = null;
      let exploreSelectedSq = null;
      let keyOnlyMode = false;
      let keyPliesList = [];
      let statPliesByKey = {};
      let statCycleIdx = {};
      let activeStatJump = null;
      let pieceNodes = {};
      let filteredMeta = [];
      let shareCanvasRef = null;

      const boardEl = document.getElementById("grBoard");
      const pvBanner = document.getElementById("grPvBanner");
      const exploreBanner = document.getElementById("grExploreBanner");
      const exploreInfo = document.getElementById("grExpInfo");

      const stopPlay = () => {
        if (grTimer) { clearInterval(grTimer); grTimer = null; }
        document.getElementById("grPlay").textContent = "▶ Play";
      };

      const clearExploreSelection = () => {
        exploreSelectedSq = null;
        boardEl.querySelectorAll(".gr-sq").forEach((s) => s.classList.remove("hl-sel"));
        boardEl.querySelectorAll(".gr-legal-dot, .gr-legal-ring").forEach((d) => d.remove());
      };

      const updateEvalBarVisual = (wcp, wmate) => {
        const pct = evalBarPercent(wcp, wmate);
        const lbl = formatEvalLabel(wcp, wmate);
        document.getElementById("grEvalBar").classList.toggle("flipped", grFlip);
        document.getElementById("grEvalFill").style.height = `${pct}%`;
        const whiteWinning = (wmate !== null && wmate !== undefined && wmate !== 0) ? (wmate > 0) : ((wcp || 0) >= 0);
        document.getElementById("grEvalTop").textContent = !whiteWinning ? lbl : "";
        document.getElementById("grEvalBot").textContent = whiteWinning ? lbl : "";
      };

      const updateEvalGraphMarker = (plyIdx, dotColor) => {
        const chartEl = document.getElementById("grEvalChart");
        if (!chartEl || !chartEl.data || !currentEvalYs.length) return;
        const safeIdx = Math.max(0, Math.min(currentEvalYs.length - 1, plyIdx));
        const yVal = currentEvalYs[safeIdx] ?? 0;
        const col = dotColor || "#f59e0b";
        try {
          Plotly.restyle(chartEl, { x: [[safeIdx]], y: [[yVal]], "marker.color": [[col]] }, [1]);
          Plotly.relayout(chartEl, {
            shapes: [{
              type: "line", x0: safeIdx, x1: safeIdx, y0: -8.2, y1: 8.2,
              line: { color: "#f59e0b", width: 2, dash: "dot" },
            }],
          });
        } catch (e) {}
      };

      const renderSquares = () => {
        boardEl.innerHTML = "";
        pieceNodes = {};
        for (let vr = 0; vr < 8; vr++) {
          for (let vf = 0; vf < 8; vf++) {
            const r = grFlip ? 7 - vr : vr;
            const f = grFlip ? 7 - vf : vf;
            const sq = document.createElement("div");
            sq.className = `gr-sq ${(r + f) % 2 === 0 ? "light" : "dark"}`;
            sq.style.left = `${vf * 12.5}%`;
            sq.style.top = `${vr * 12.5}%`;
            sq.dataset.rc = `${r},${f}`;
            sq.dataset.sq = rcToSquare(r, f);
            if (vf === 0) sq.textContent = String(8 - r);
            if (vr === 7 && vf > 0) sq.textContent = String.fromCharCode(97 + f);
            sq.onclick = () => onExploreSquareTap(sq.dataset.sq);
            boardEl.appendChild(sq);
          }
        }
        const arrowLayer = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        arrowLayer.setAttribute("viewBox", "0 0 800 800");
        arrowLayer.classList.add("gr-arrow-layer");
        arrowLayer.id = "grArrowLayer";
        boardEl.appendChild(arrowLayer);
      };

      const syncPieces = (fen, animate) => {
        const target = parseFenBoard(fen);
        const existingKeys = new Set(Object.keys(pieceNodes));
        const usedKeys = new Set();
        const unmatchedTargets = [];
        for (const [rc, ch] of Object.entries(target)) {
          if (pieceNodes[rc] && pieceNodes[rc].ch === ch) usedKeys.add(rc);
          else unmatchedTargets.push([rc, ch]);
        }
        const freeNodes = [];
        for (const k of existingKeys) if (!usedKeys.has(k)) freeNodes.push(pieceNodes[k]);
        const newMap = {};
        for (const k of usedKeys) newMap[k] = pieceNodes[k];

        for (const [rc, ch] of unmatchedTargets) {
          const [r, f] = rc.split(",").map(Number);
          const pos = rcToXY(r, f, grFlip);
          const matchIdx = freeNodes.findIndex((n) => n.ch === ch);
          let nodeObj;
          if (animate && matchIdx >= 0) {
            nodeObj = freeNodes.splice(matchIdx, 1)[0];
            nodeObj.el.style.transition = "transform 240ms cubic-bezier(0.22, 1, 0.36, 1)";
          } else {
            const el = document.createElement("div");
            el.className = "gr-piece";
            el.innerHTML = PIECE_SVG[ch] || "";
            el.style.transition = "none";
            boardEl.appendChild(el);
            nodeObj = { el, ch };
          }
          nodeObj.el.style.transform = `translate(${pos.x}%, ${pos.y}%)`;
          newMap[rc] = nodeObj;
        }
        for (const unused of freeNodes) unused.el.remove();
        pieceNodes = newMap;
      };

      const drawBestArrow = (uci, color = "#16a34a") => {
        drawArrowsOnLayer(document.getElementById("grArrowLayer"), uci ? [{ uci, color }] : [], grFlip, "gr");
      };

      const renderPlayers = (g) => {
        const top = grFlip
          ? `<span>⚪ ${esc(g.wname)} (${g.wr})</span><span class="badge b-gray">Acc ${fmt(g.wacc)}%</span>`
          : `<span>⚫ ${esc(g.bname)} (${g.br})</span><span class="badge b-gray">Acc ${fmt(g.bacc)}%</span>`;
        const bot = grFlip
          ? `<span>⚫ ${esc(g.bname)} (${g.br})</span><span class="badge b-gray">Acc ${fmt(g.bacc)}%</span>`
          : `<span>⚪ ${esc(g.wname)} (${g.wr})</span><span class="badge b-gray">Acc ${fmt(g.wacc)}%</span>`;
        document.getElementById("grTopPlayer").innerHTML = top;
        document.getElementById("grBotPlayer").innerHTML = bot;
      };

      const exitPvMode = () => {
        pvMode = null;
        pvBanner.classList.remove("active");
      };

      const runExploreStockfish = () => {
        if (!exploreGame) return;
        const fen = exploreGame.fen();
        exploreInfo.textContent = "⏳ Stockfish sta analizzando la variante nel browser...";
        BrowserStockfish.analyzeFen(fen, 13, (upd) => {
          if (!exploreGame || exploreGame.fen() !== fen) return;
          if (upd.wcp !== null && upd.wcp !== undefined || upd.wmate !== null && upd.wmate !== undefined) {
            updateEvalBarVisual(upd.wcp, upd.wmate);
            const best = (upd.pvUcis && upd.pvUcis[0]) || "";
            if (best) drawBestArrow(best, "#2563eb");
            const scoreStr = formatEvalLabel(upd.wcp, upd.wmate);
            // Convert PV UCIs to SAN cleanly using a temp Chess instance
            let pvSanStr = (upd.pvUcis || []).join(" ");
            if (typeof window.Chess === "function" && upd.pvUcis && upd.pvUcis.length) {
              try {
                const tmp = new window.Chess(fen);
                const sans = [];
                for (const u of upd.pvUcis) {
                  const m = tmp.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] || "q" });
                  if (!m) break;
                  sans.push(m.san);
                }
                if (sans.length) pvSanStr = sans.join(" ");
              } catch (e) {}
            }
            const histSans = exploreGame.history().slice(-6).join(" ");
            exploreInfo.innerHTML = `<b>Valutazione:</b> <code>${esc(scoreStr)}</code> (prof. ${upd.depth}) · <b>Linea migliore:</b> <code>${esc(pvSanStr)}</code>${histSans ? `<br/><span class="meta">Variante provata: ${esc(histSans)}</span>` : ""}`;
          }
        }).catch((err) => {
          exploreInfo.innerHTML = `⚠️ Motore browser offline (${esc(err.message)}): puoi comunque muovere liberamente i pezzi.`;
        });
      };

      const exitExploreMode = () => {
        BrowserStockfish.stop();
        exploreGame = null;
        clearExploreSelection();
        exploreBanner.classList.remove("active");
        document.getElementById("grExploreBtn").classList.remove("active");
        boardEl.querySelectorAll(".gr-sq").forEach((s) => s.classList.remove("clickable"));
      };

      const enterExploreMode = () => {
        if (!currentGame || typeof window.Chess !== "function") return;
        stopPlay();
        exitPvMode();
        const mv = grPly > 0 ? currentGame.moves[grPly - 1] : null;
        const baseFen = normalizeFullFen(mv ? mv.fen : currentGame.start_fen);
        exploreGame = new window.Chess(baseFen);
        exploreBanner.classList.add("active");
        document.getElementById("grExploreBtn").classList.add("active");
        boardEl.querySelectorAll(".gr-badge").forEach((b) => b.remove());
        boardEl.querySelectorAll(".gr-sq").forEach((s) => s.classList.add("clickable"));
        syncPieces(baseFen, false);
        drawBestArrow("");
        runExploreStockfish();
      };

      const onExploreSquareTap = (sqName) => {
        if (!exploreGame) return;
        if (exploreSelectedSq) {
          if (sqName === exploreSelectedSq) { clearExploreSelection(); return; }
          const mv = exploreGame.move({ from: exploreSelectedSq, to: sqName, promotion: "q" });
          if (mv) {
            clearExploreSelection();
            boardEl.querySelectorAll(".gr-sq").forEach((s) => s.classList.remove("hl-last", "hl-check"));
            syncPieces(exploreGame.fen(), true);
            const s1 = boardEl.querySelector(`[data-sq="${mv.from}"]`);
            const s2 = boardEl.querySelector(`[data-sq="${mv.to}"]`);
            if (s1) s1.classList.add("hl-last");
            if (s2) s2.classList.add("hl-last");
            playChessSound(exploreGame.in_check() ? "check" : (mv.captured ? "capture" : "move"));
            runExploreStockfish();
            return;
          }
        }
        const piece = exploreGame.get(sqName);
        if (piece && piece.color === exploreGame.turn()) {
          clearExploreSelection();
          exploreSelectedSq = sqName;
          const sEl = boardEl.querySelector(`[data-sq="${sqName}"]`);
          if (sEl) sEl.classList.add("hl-sel");
          exploreGame.moves({ square: sqName, verbose: true }).forEach((m) => {
            const tEl = boardEl.querySelector(`[data-sq="${m.to}"]`);
            if (!tEl) return;
            const dot = document.createElement("div");
            dot.className = m.captured ? "gr-legal-ring" : "gr-legal-dot";
            tEl.appendChild(dot);
          });
        } else {
          clearExploreSelection();
        }
      };

      const showPvStep = (stepIdx) => {
        if (!pvMode) return;
        pvMode.idx = Math.max(-1, Math.min(pvMode.steps.length - 1, stepIdx));
        boardEl.querySelectorAll(".gr-sq").forEach((s) => s.classList.remove("hl-last", "hl-check"));
        boardEl.querySelectorAll(".gr-badge").forEach((b) => b.remove());
        drawBestArrow("");
        if (pvMode.idx < 0) {
          syncPieces(pvMode.baseFen, true);
          document.getElementById("grPvText").textContent = "Posizione prima dell'errore (premi ▶ per vedere la linea Stockfish)";
        } else {
          const st = pvMode.steps[pvMode.idx];
          syncPieces(st.fen, true);
          const c = uciToRC(st.uci);
          if (c) {
            const s1 = boardEl.querySelector(`[data-rc="${c.r1},${c.f1}"]`);
            const s2 = boardEl.querySelector(`[data-rc="${c.r2},${c.f2}"]`);
            if (s1) s1.classList.add("hl-last");
            if (s2) s2.classList.add("hl-last");
          }
          playChessSound("move");
          document.getElementById("grPvText").textContent = `Linea Stockfish (${pvMode.idx + 1}/${pvMode.steps.length}): ${st.san}`;
        }
      };

      const stepRelative = (dir) => {
        if (!currentGame) return;
        if (keyOnlyMode && keyPliesList.length) {
          if (dir > 0) {
            const nextK = keyPliesList.find((p) => p > grPly);
            showPly(nextK !== undefined ? nextK : keyPliesList[keyPliesList.length - 1], true, true);
          } else {
            const prevK = [...keyPliesList].reverse().find((p) => p < grPly);
            showPly(prevK !== undefined ? prevK : 0, true, true);
          }
          return;
        }
        showPly(grPly + dir, true, true);
      };

      const updateStatButtonsUI = () => {
        document.querySelectorAll("#grStatsTable .gr-stat-btn").forEach((btn) => {
          const key = `${btn.dataset.statC}:${btn.dataset.statQ}`;
          const plies = statPliesByKey[key] || [];
          const cnt = plies.length;
          const isActive = Boolean(
            activeStatJump &&
            activeStatJump.key === key &&
            activeStatJump.plies[activeStatJump.idx] === grPly
          );
          btn.classList.toggle("active", isActive);
          if (isActive && cnt > 1) {
            btn.innerHTML = `${cnt} <span class="gr-stat-sub">(${activeStatJump.idx + 1}/${cnt})</span>`;
          } else {
            btn.textContent = String(cnt);
          }
        });
      };

      const showPly = (nextPly, animate, playSnd) => {
        if (!currentGame) return;
        exitPvMode();
        if (exploreGame) exitExploreMode();
        const g = currentGame;
        grPly = Math.max(0, Math.min(g.moves.length, nextPly));

        boardEl.querySelectorAll(".gr-sq").forEach((s) => s.classList.remove("hl-last", "hl-check"));
        boardEl.querySelectorAll(".gr-badge").forEach((b) => b.remove());

        const mv = grPly > 0 ? g.moves[grPly - 1] : null;
        const fen = mv ? mv.fen : g.start_fen;
        syncPieces(fen, animate);

        const actionsEl = document.getElementById("grCoachActions");
        actionsEl.innerHTML = "";

        if (mv) {
          const c = uciToRC(mv.uci);
          if (c) {
            const s1 = boardEl.querySelector(`[data-rc="${c.r1},${c.f1}"]`);
            const s2 = boardEl.querySelector(`[data-rc="${c.r2},${c.f2}"]`);
            if (s1) s1.classList.add("hl-last");
            if (s2) s2.classList.add("hl-last");
            const badge = document.createElement("div");
            badge.className = `gr-badge qb-${mv.q}`;
            badge.textContent = mv.sym;
            const bPos = rcToXY(c.r2, c.f2, grFlip);
            badge.style.left = `calc(${bPos.x / 8}% + 10%)`;
            badge.style.top = `calc(${bPos.y / 8}% - 1%)`;
            boardEl.appendChild(badge);
          }
          if (mv.chk) {
            const bm = parseFenBoard(fen);
            const targetKing = mv.c === "w" ? "k" : "K";
            const krc = Object.entries(bm).find(([, ch]) => ch === targetKing);
            if (krc) {
              const ksq = boardEl.querySelector(`[data-rc="${krc[0]}"]`);
              if (ksq) ksq.classList.add("hl-check");
            }
          }
          drawBestArrow(["inaccuracy", "mistake", "blunder"].includes(mv.q) && mv.buci !== mv.uci ? mv.buci : "");
          if (playSnd) playChessSound(mv.chk ? "check" : (mv.cap ? "capture" : "move"));

          updateEvalBarVisual(mv.wcp, mv.wm);
          updateEvalGraphMarker(grPly, Q_COLORS[mv.q] || "#f59e0b");

          document.getElementById("grCoachSym").className = `gr-coach-sym qb-${mv.q}`;
          document.getElementById("grCoachSym").textContent = mv.sym;
          const aiTag = mv.src === "gemini" ? " · 🤖 Gemini" : " · 🧠 Coach AI";
          const kmPos = keyOnlyMode ? keyPliesList.indexOf(grPly) : -1;
          const kmTag = kmPos >= 0 ? ` · ⚡ ${kmPos + 1}/${keyPliesList.length}` : "";
          document.getElementById("grCoachTitle").textContent = `${mv.fm}${mv.c === "w" ? "." : "..."} ${mv.san} — ${mv.ql}${aiTag}${kmTag}`;
          document.getElementById("grCoachText").textContent = mv.cmt;

          if (mv.bpv && mv.bpv.length && mv.fen_b) {
            const btnLabel = ["inaccuracy", "mistake", "blunder"].includes(mv.q)
              ? `👁️ Vedi linea migliore (${mv.bsan})`
              : `👁️ Continuazione Stockfish`;
            const pvBtn = document.createElement("button");
            pvBtn.className = "btn primary";
            pvBtn.textContent = btnLabel;
            pvBtn.onclick = () => {
              stopPlay();
              pvMode = { baseFen: mv.fen_b, steps: mv.bpv, idx: -1 };
              pvBanner.classList.add("active");
              showPvStep(0);
            };
            actionsEl.appendChild(pvBtn);
          }
          const expHereBtn = document.createElement("button");
          expHereBtn.className = "btn";
          expHereBtn.textContent = "🔬 Prova variante qui";
          expHereBtn.onclick = () => enterExploreMode();
          actionsEl.appendChild(expHereBtn);

          if (
            activeStatJump &&
            activeStatJump.plies[activeStatJump.idx] === grPly &&
            activeStatJump.plies.length > 1
          ) {
            const nextStatBtn = document.createElement("button");
            nextStatBtn.className = "btn";
            nextStatBtn.textContent = `🔁 ${activeStatJump.lbl} ${activeStatJump.colorName} (${activeStatJump.idx + 1}/${activeStatJump.plies.length}) ›`;
            nextStatBtn.onclick = () => cycleStatQuality(activeStatJump.c, activeStatJump.q, activeStatJump.lbl, false);
            actionsEl.appendChild(nextStatBtn);
          }
        } else {
          drawBestArrow("");
          updateEvalBarVisual(0, null);
          updateEvalGraphMarker(0, "#10b981");
          document.getElementById("grCoachSym").className = "gr-coach-sym qb-best";
          document.getElementById("grCoachSym").textContent = "★";
          document.getElementById("grCoachTitle").textContent = `Posizione iniziale — ${g.opening}`;
          document.getElementById("grCoachText").textContent = `Premi ▶ Play o ▶ per avviare la revisione animata di ${g.wname} vs ${g.bname}.`;
        }

        document.querySelectorAll("#grMovesGrid .gr-mv-btn").forEach((b) => {
          const active = Number(b.dataset.ply) === grPly;
          b.classList.toggle("active", active);
          if (active) b.scrollIntoView({ block: "nearest", behavior: "smooth" });
        });
        updateStatButtonsUI();
      };

      const cycleStatQuality = (c, q, lbl, shouldScroll) => {
        const key = `${c}:${q}`;
        const plies = statPliesByKey[key] || [];
        if (!plies.length) return;
        const prevIdx = statCycleIdx[key];
        const nextIdx = (prevIdx === undefined) ? 0 : (prevIdx + 1) % plies.length;
        statCycleIdx[key] = nextIdx;
        activeStatJump = {
          key,
          c,
          q,
          lbl,
          colorName: c === "w" ? "Bianco" : "Nero",
          plies,
          idx: nextIdx,
        };
        stopPlay();
        showPly(plies[nextIdx], true, true);
        if (shouldScroll) {
          const card = document.getElementById("grBoardCard");
          if (card) {
            const rect = card.getBoundingClientRect();
            if (window.innerWidth <= 820 || rect.top < 0 || rect.bottom > window.innerHeight) {
              card.scrollIntoView({ behavior: "smooth", block: "start" });
            }
          }
        }
      };

      const renderGame = (g) => {
        stopPlay();
        exitPvMode();
        exitExploreMode();
        currentGame = g;
        statPliesByKey = {};
        statCycleIdx = {};
        activeStatJump = null;
        g.moves.forEach((m, i) => {
          const k = `${m.c}:${m.q}`;
          if (!statPliesByKey[k]) statPliesByKey[k] = [];
          statPliesByKey[k].push(i + 1);
        });
        grFlip = (g.pcolor === "b");
        document.getElementById("grLink").href = g.url;
        renderSquares();
        renderPlayers(g);

        // Compute Key Moments list for "Solo Momenti Chiave" mode
        keyPliesList = [];
        g.moves.forEach((m, i) => {
          const prevCp = i > 0 ? (g.moves[i - 1].wcp || 0) : 0;
          const swing = Math.abs((m.wcp || 0) - prevCp);
          if (["brilliant", "great", "blunder", "mistake"].includes(m.q) || swing >= 200) {
            keyPliesList.push(i + 1);
          }
        });
        const kmBtn = document.getElementById("grKeyOnlyBtn");
        kmBtn.textContent = keyOnlyMode ? `⚡ Momenti Chiave ON (${keyPliesList.length})` : `⚡ Momenti Chiave (${keyPliesList.length})`;

        let gridHtml = "";
        for (let i = 0; i < g.moves.length; i += 2) {
          const mw = g.moves[i];
          const mb = g.moves[i + 1];
          gridHtml += `<div class="gr-mv-num">${mw.fm}.</div>`;
          gridHtml += `<button class="gr-mv-btn" data-ply="${i + 1}">${esc(mw.san)}<span class="gr-dot" style="background:${Q_COLORS[mw.q]}"></span></button>`;
          if (mb) gridHtml += `<button class="gr-mv-btn" data-ply="${i + 2}">${esc(mb.san)}<span class="gr-dot" style="background:${Q_COLORS[mb.q]}"></span></button>`;
          else gridHtml += `<div></div>`;
        }
        const gridEl = document.getElementById("grMovesGrid");
        gridEl.innerHTML = gridHtml;
        gridEl.querySelectorAll(".gr-mv-btn").forEach((btn) => {
          btn.onclick = () => { stopPlay(); showPly(Number(btn.dataset.ply), true, true); };
        });

        const km = g.key_moments || {};
        let kmHtml = "";
        if (km.tactic) kmHtml += `<button class="btn" data-jump="${km.tactic}">⭐ Miglior tattica (#${km.tactic})</button>`;
        if (km.blunder) kmHtml += `<button class="btn" data-jump="${km.blunder}">?? Blunder più grave (#${km.blunder})</button>`;
        if (km.missed_mate) kmHtml += `<button class="btn" data-jump="${km.missed_mate}">⚡ Matto mancato (#${km.missed_mate})</button>`;
        const kmEl = document.getElementById("grKeyMoments");
        kmEl.innerHTML = kmHtml;
        kmEl.querySelectorAll("[data-jump]").forEach((btn) => {
          btn.onclick = () => { stopPlay(); showPly(Number(btn.dataset.jump), true, true); };
        });

        document.getElementById("grAccPair").innerHTML = `
          <div class="gr-acc-card"><div class="kpi-label">⚪ ${esc(g.wname)}</div><div class="gr-acc-val">${fmt(g.wacc)}%</div><div class="kpi-sub">Elo stimato: <b>${g.w_elo_est}</b></div></div>
          <div class="gr-acc-card"><div class="kpi-label">⚫ ${esc(g.bname)}</div><div class="gr-acc-val">${fmt(g.bacc)}%</div><div class="kpi-sub">Elo stimato: <b>${g.b_elo_est}</b></div></div>`;

        const rows = [
          ["brilliant", "!! Brillante"], ["great", "! Grande mossa"], ["best", "★ Migliore"],
          ["excellent", "✓ Eccellente"], ["good", "✓ Buona"], ["inaccuracy", "?! Imprecisione"],
          ["mistake", "? Errore"], ["blunder", "?? Errore grave"],
        ];
        const renderStatCell = (c, k, lbl) => {
          const cnt = (statPliesByKey[`${c}:${k}`] || []).length;
          if (!cnt) return `<span class="gr-stat-zero">0</span>`;
          const tip = cnt > 1
            ? `Clicca per scorrere le ${cnt} mosse (${esc(lbl)})`
            : `Clicca per vedere la mossa (${esc(lbl)})`;
          return `<button type="button" class="gr-stat-btn" data-stat-c="${c}" data-stat-q="${k}" data-stat-lbl="${esc(lbl)}" title="${tip}">${cnt}</button>`;
        };
        const statsTableEl = document.getElementById("grStatsTable");
        statsTableEl.innerHTML = `
          <thead><tr><th>Qualità</th><th>Bianco</th><th>Nero</th></tr></thead>
          <tbody>${rows.map(([k, lbl]) => `<tr><td><span class="gr-dot" style="background:${Q_COLORS[k]};margin:0 6px 0 0"></span>${lbl}</td><td>${renderStatCell("w", k, lbl)}</td><td>${renderStatCell("b", k, lbl)}</td></tr>`).join("")}</tbody>`;
        statsTableEl.querySelectorAll(".gr-stat-btn").forEach((btn) => {
          btn.onclick = () => cycleStatQuality(btn.dataset.statC, btn.dataset.statQ, btn.dataset.statLbl, true);
        });

        const phNames = { OPENING: "Apertura", MIDDLEGAME: "Mediogioco", ENDGAME: "Finale" };
        document.getElementById("grPhases").innerHTML = ["OPENING", "MIDDLEGAME", "ENDGAME"].map((k) => {
          const p = g.phases[k] || { label: "N/D", cls: "b-gray", acpl: null };
          return `<span class="badge ${p.cls}">${phNames[k]}: ${p.label}${p.acpl !== null ? ` (${fmt(p.acpl, 0)} cp)` : ""}</span>`;
        }).join("");

        currentEvalYs = [0, ...g.moves.map((m) => Math.max(-8, Math.min(8, (m.wcp || 0) / 100)))];
        const xs = currentEvalYs.map((_, i) => i);
        Plotly.newPlot("grEvalChart", [
          {
            x: xs, y: currentEvalYs, type: "scatter", mode: "lines", fill: "tozeroy",
            line: { color: "#059669", width: 2 }, fillcolor: "rgba(5,150,105,0.22)",
            hovertemplate: "Semimossa %{x}: %{y:+.2f}<extra></extra>",
            showlegend: false,
          },
          {
            x: [0], y: [0], type: "scatter", mode: "markers",
            marker: { size: 11, color: ["#10b981"], line: { color: "#ffffff", width: 2.5 } },
            hoverinfo: "skip",
            showlegend: false,
          },
        ], {
          paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)",
          margin: { l: 30, r: 10, t: 8, b: 22 },
          dragmode: false,
          xaxis: { title: "", fixedrange: true, gridcolor: "rgba(148,163,184,0.2)" },
          yaxis: { range: [-8.2, 8.2], fixedrange: true, zeroline: true, gridcolor: "rgba(148,163,184,0.2)", tickfont: { size: 10 } },
          shapes: [{
            type: "line", x0: 0, x1: 0, y0: -8.2, y1: 8.2,
            line: { color: "#f59e0b", width: 2, dash: "dot" },
          }],
        }, { responsive: true, displayModeBar: false, scrollZoom: false }).then((gd) => {
          gd.on("plotly_click", (ev) => {
            if (ev.points && ev.points.length) { stopPlay(); showPly(ev.points[0].x, true, true); }
          });
        });

        showPly(0, false, false);
      };

      const loadGameByMeta = async (meta) => {
        if (!meta) return;
        if (embedded[meta.id]) { renderGame(embedded[meta.id]); return; }
        const loadingEl = document.getElementById("grLoading");
        if (shardCache[meta.m] && shardCache[meta.m][meta.id]) {
          renderGame(shardCache[meta.m][meta.id]);
          return;
        }
        loadingEl.style.display = "block";
        loadingEl.textContent = `⏳ Caricamento archivio ${meta.m} (vs ${meta.opp})...`;
        try {
          const resp = await fetch(`reviews/${encodeURIComponent(meta.m)}.json`);
          if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
          const data = await resp.json();
          shardCache[meta.m] = data;
          if (data[meta.id]) renderGame(data[meta.id]);
        } catch (err) {
          loadingEl.textContent = `⚠️ Impossibile caricare reviews/${meta.m}.json (${err.message}). Apri la pagina dal link GitHub Pages HTTPS.`;
          return;
        }
        loadingEl.style.display = "none";
      };

      const refreshList = (autoLoadFirst) => {
        const q = document.getElementById("grSearch").value.trim().toLowerCase();
        const m = document.getElementById("grMonth").value;
        const r = document.getElementById("grRes").value;
        const c = document.getElementById("grCol").value;
        const srt = document.getElementById("grSort").value;

        filteredMeta = idxList.filter((g) => {
          if (m && g.m !== m) return false;
          if (r && g.res !== r) return false;
          if (c && g.pc !== c) return false;
          if (q && !(g.opp.toLowerCase().includes(q) || g.op.toLowerCase().includes(q) || g.eco.toLowerCase().includes(q))) return false;
          return true;
        });

        const sorters = {
          recent: (a, b) => b.ts - a.ts,
          oldest: (a, b) => a.ts - b.ts,
          acc_desc: (a, b) => (b.acc || 0) - (a.acc || 0),
          acc_asc: (a, b) => (a.acc || 0) - (b.acc || 0),
          bl_desc: (a, b) => (b.bl || 0) - (a.bl || 0),
          tac_desc: (a, b) => (b.tac || 0) - (a.tac || 0),
          opp_desc: (a, b) => (b.or || 0) - (a.or || 0),
        };
        filteredMeta.sort(sorters[srt] || sorters.recent);

        const sel = document.getElementById("grSel");
        const maxOpts = 250;
        const shown = filteredMeta.slice(0, maxOpts);
        sel.innerHTML = shown.map((g, i) => {
          const ico = g.sc === 1 ? "🏆" : (g.sc === 0.5 ? "🤝" : "❌");
          const colIco = g.pc === "w" ? "⚪" : "⚫";
          return `<option value="${i}">${ico} ${esc(g.dt)} · ${colIco} vs ${esc(g.opp)} (${g.or}) · Acc ${fmt(g.acc)}% · ??${g.bl} · ${esc(g.op)}</option>`;
        }).join("");
        document.getElementById("grMatchCount").textContent =
          filteredMeta.length > maxOpts
            ? `${filteredMeta.length} partite trovate (prime ${maxOpts} in lista — affina i filtri)`
            : `${filteredMeta.length} partite trovate`;

        if (autoLoadFirst && shown.length) loadGameByMeta(shown[0]);
      };

      document.getElementById("grSearch").oninput = () => refreshList(false);
      document.getElementById("grMonth").onchange = () => refreshList(true);
      document.getElementById("grRes").onchange = () => refreshList(true);
      document.getElementById("grCol").onchange = () => refreshList(true);
      document.getElementById("grSort").onchange = () => refreshList(true);
      document.getElementById("grSel").onchange = (e) => loadGameByMeta(filteredMeta[Number(e.target.value)]);

      document.getElementById("grPvPrev").onclick = () => showPvStep((pvMode ? pvMode.idx : 0) - 1);
      document.getElementById("grPvNext").onclick = () => showPvStep((pvMode ? pvMode.idx : -1) + 1);
      document.getElementById("grPvExit").onclick = () => showPly(grPly, true, false);

      document.getElementById("grExploreBtn").onclick = () => {
        if (exploreGame) showPly(grPly, true, false);
        else enterExploreMode();
      };
      document.getElementById("grExpUndo").onclick = () => {
        if (!exploreGame) return;
        exploreGame.undo();
        clearExploreSelection();
        syncPieces(exploreGame.fen(), true);
        runExploreStockfish();
      };
      document.getElementById("grExpExit").onclick = () => showPly(grPly, true, false);

      document.getElementById("grKeyOnlyBtn").onclick = () => {
        keyOnlyMode = !keyOnlyMode;
        const btn = document.getElementById("grKeyOnlyBtn");
        btn.classList.toggle("active", keyOnlyMode);
        btn.textContent = keyOnlyMode
          ? `⚡ Momenti Chiave ON (${keyPliesList.length})`
          : `⚡ Momenti Chiave (${keyPliesList.length})`;
        if (keyOnlyMode && keyPliesList.length) {
          stopPlay();
          const nextK = keyPliesList.find((p) => p >= grPly) || keyPliesList[0];
          showPly(nextK, true, true);
        }
      };

      document.getElementById("grShareBtn").onclick = () => {
        if (!currentGame) return;
        shareCanvasRef = generateGameShareCard(currentGame);
        const url = shareCanvasRef.toDataURL("image/png");
        document.getElementById("grShareImg").src = url;
        document.getElementById("grShareDl").href = url;
        document.getElementById("grShareDl").download = `chess_coach_${(currentGame.wname || "partita")}_vs_${(currentGame.bname || "opp")}.png`;
        document.getElementById("grShareModal").classList.add("open");
      };
      document.getElementById("grShareClose").onclick = () => document.getElementById("grShareModal").classList.remove("open");
      document.getElementById("grShareModal").onclick = (e) => {
        if (e.target.id === "grShareModal") document.getElementById("grShareModal").classList.remove("open");
      };
      document.getElementById("grShareNative").onclick = async () => {
        if (!shareCanvasRef) return;
        try {
          const blob = await new Promise((res) => shareCanvasRef.toBlob(res, "image/png"));
          const file = new File([blob], "scheda_partita_chess_coach.png", { type: "image/png" });
          if (navigator.canShare && navigator.canShare({ files: [file] })) {
            await navigator.share({
              title: "Revisione Partita Chess Coach",
              text: `${currentGame.wname} vs ${currentGame.bname} — Accuracy ${fmt(currentGame.pcolor === "w" ? currentGame.wacc : currentGame.bacc)}%`,
              files: [file],
            });
            return;
          }
        } catch (e) {}
        document.getElementById("grShareDl").click();
      };

      document.getElementById("grFirst").onclick = () => { stopPlay(); showPly(0, false, false); };
      document.getElementById("grPrev").onclick = () => { stopPlay(); stepRelative(-1); };
      document.getElementById("grNext").onclick = () => { stopPlay(); stepRelative(1); };
      document.getElementById("grLast").onclick = () => { if (currentGame) { stopPlay(); showPly(currentGame.moves.length, true, true); } };
      document.getElementById("grPlay").onclick = () => {
        if (!currentGame) return;
        if (grTimer) { stopPlay(); return; }
        const maxEnd = keyOnlyMode && keyPliesList.length ? keyPliesList[keyPliesList.length - 1] : currentGame.moves.length;
        if (grPly >= maxEnd) showPly(0, false, false);
        document.getElementById("grPlay").textContent = "⏸ Pausa";
        grTimer = setInterval(() => {
          if (!currentGame) { stopPlay(); return; }
          if (keyOnlyMode && keyPliesList.length) {
            const nextK = keyPliesList.find((p) => p > grPly);
            if (nextK === undefined) { stopPlay(); return; }
            showPly(nextK, true, true);
          } else {
            if (grPly >= currentGame.moves.length) { stopPlay(); return; }
            showPly(grPly + 1, true, true);
          }
        }, keyOnlyMode ? 1850 : 1050);
      };
      document.getElementById("grFlip").onclick = () => {
        if (!currentGame) return;
        grFlip = !grFlip;
        renderSquares();
        renderPlayers(currentGame);
        if (exploreGame) {
          boardEl.querySelectorAll(".gr-sq").forEach((s) => s.classList.add("clickable"));
          syncPieces(exploreGame.fen(), false);
        } else {
          showPly(grPly, false, false);
        }
      };
      document.getElementById("grSound").onclick = () => {
        grSoundOn = !grSoundOn;
        localStorage.setItem("cc_sound", grSoundOn ? "on" : "off");
        document.getElementById("grSound").textContent = grSoundOn ? "🔊 Suono ON" : "🔇 Suono OFF";
      };

      // Expose deep-link helper so Tab 1 Weekly Digest & Tab 4 can open a specific game in Tab 8
      window.openGameReviewByUrl = (gameUrl, targetPly) => {
        const gid = String(gameUrl || "").replace(/\/+$/, "").split("/").pop();
        const idx = idxList.findIndex((x) => x.id === gid);
        if (idx < 0) return;
        document.querySelector('[data-tab="t8"]').click();
        loadGameByMeta(idxList[idx]).then(() => {
          if (targetPly && currentGame) showPly(targetPly, false, false);
        });
      };

      refreshList(true);
    }
"""
