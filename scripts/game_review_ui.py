"""Chess.com-style animated Game Review CSS + HTML + JS snippet for the standalone dashboard."""

from __future__ import annotations

GAME_REVIEW_CSS = """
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
      border: 2px solid #262421; user-select: none; background: #779556;
    }
    .gr-sq {
      position: absolute; width: 12.5%; height: 12.5%;
      display: flex; align-items: flex-end; justify-content: flex-start;
      font-size: 9px; font-weight: 700; padding: 1px 2px;
    }
    .gr-sq.light { background: #ebecd0; color: #779556; }
    .gr-sq.dark { background: #779556; color: #ebecd0; }
    .gr-sq.hl-last.light { background: #f6f669; }
    .gr-sq.hl-last.dark { background: #baca44; }
    .gr-sq.hl-check { box-shadow: inset 0 0 18px 6px rgba(220, 38, 38, 0.85); }
    .gr-piece {
      position: absolute; width: 12.5%; height: 12.5%; z-index: 2; pointer-events: none;
      transition: transform 250ms cubic-bezier(0.22, 1, 0.36, 1);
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
    .gr-controls-sub { display: flex; gap: 8px; margin-top: 8px; flex-wrap: wrap; }
    .gr-controls-sub button { flex: 1; min-height: 36px; font-size: 0.78rem; padding: 6px 10px; }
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
    .gr-km-row { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 10px; }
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
    let grSoundOn = true;
    function playChessSound(type) {
      if (!grSoundOn) return;
      try {
        grAudioCtx = grAudioCtx || new (window.AudioContext || window.webkitAudioContext)();
        const ctx = grAudioCtx;
        const now = ctx.currentTime;
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.connect(gain); gain.connect(ctx.destination);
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
      if (wmate !== null && wmate !== undefined) return wmate > 0 ? 96 : 4;
      const clamped = Math.max(-700, Math.min(700, wcp || 0));
      return Math.max(4, Math.min(96, 50 + 46 * Math.tanh(clamped / 320)));
    }

    function formatEvalLabel(wcp, wmate) {
      if (wmate !== null && wmate !== undefined) return `M${Math.abs(wmate)}`;
      return ((wcp || 0) / 100).toFixed(1);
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
            nodeObj.el.style.transition = "transform 250ms cubic-bezier(0.22, 1, 0.36, 1)";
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
          Cerca per avversario o apertura, scegli una partita e premi <b>▶ Play</b>.
          La <b>barra Bianco/Nero</b> mostra il vantaggio live (<code>+2.0</code> Bianco, <code>-2.0</code> Nero, <code>M3</code> matto in 3).
          Su ogni imprecisione/errore/blunder puoi cliccare <b>👁️ Vedi linea migliore</b> per vedere animata sulla scacchiera la continuazione di Stockfish!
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
          <div class="card">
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
                <button class="btn" id="grPvExit">↩️ Torna alla partita</button>
              </div>
            </div>
            <div class="gr-controls">
              <button class="btn" id="grFirst" title="Inizio">⏮</button>
              <button class="btn" id="grPrev" title="Indietro">◀</button>
              <button class="btn primary" id="grPlay" title="Play/Pausa">▶ Play</button>
              <button class="btn" id="grNext" title="Avanti">▶</button>
              <button class="btn" id="grLast" title="Fine">⏭</button>
            </div>
            <div class="gr-controls-sub">
              <button class="btn" id="grFlip">⇅ Ruota scacchiera</button>
              <button class="btn" id="grSound">🔊 Suono ON</button>
              <a class="btn" id="grLink" target="_blank" style="text-align:center;display:flex;align-items:center;justify-content:center">Chess.com ↗</a>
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
              <div id="grEvalChart" style="width:100%;height:145px"></div>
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
        </div>`;

      const shardCache = {};
      let currentGame = null;
      let grPly = 0, grFlip = false, grTimer = null;
      let pvMode = null; // { baseFen, steps: [{san, uci, fen}], idx: -1 }
      let pieceNodes = {};
      let filteredMeta = [];

      const boardEl = document.getElementById("grBoard");
      const pvBanner = document.getElementById("grPvBanner");
      const stopPlay = () => {
        if (grTimer) { clearInterval(grTimer); grTimer = null; }
        document.getElementById("grPlay").textContent = "▶ Play";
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
            if (vf === 0) sq.textContent = String(8 - r);
            if (vr === 7 && vf > 0) sq.textContent = String.fromCharCode(97 + f);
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
            nodeObj.el.style.transition = "transform 250ms cubic-bezier(0.22, 1, 0.36, 1)";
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

      const drawBestArrow = (uci) => {
        drawArrowsOnLayer(document.getElementById("grArrowLayer"), uci ? [{ uci, color: "#16a34a" }] : [], grFlip, "gr");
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

      const showPly = (nextPly, animate, playSnd) => {
        if (!currentGame) return;
        exitPvMode();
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

          const pct = evalBarPercent(mv.wcp, mv.wm);
          const lbl = formatEvalLabel(mv.wcp, mv.wm);
          document.getElementById("grEvalBar").classList.toggle("flipped", grFlip);
          document.getElementById("grEvalFill").style.height = `${pct}%`;
          const whiteWinning = (mv.wm !== null ? mv.wm > 0 : mv.wcp >= 0);
          document.getElementById("grEvalTop").textContent = !whiteWinning ? lbl : "";
          document.getElementById("grEvalBot").textContent = whiteWinning ? lbl : "";

          document.getElementById("grCoachSym").className = `gr-coach-sym qb-${mv.q}`;
          document.getElementById("grCoachSym").textContent = mv.sym;
          const aiTag = mv.src === "gemini" ? " · 🤖 Gemini 3.8" : " · 🧠 Coach AI";
          document.getElementById("grCoachTitle").textContent = `${mv.fm}${mv.c === "w" ? "." : "..."} ${mv.san} — ${mv.ql}${aiTag}`;
          document.getElementById("grCoachText").textContent = mv.cmt;

          if (mv.bpv && mv.bpv.length && mv.fen_b) {
            const btnLabel = ["inaccuracy", "mistake", "blunder"].includes(mv.q)
              ? `👁️ Vedi linea migliore (${mv.bsan})`
              : `👁️ Vedi continuazione Stockfish`;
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
        } else {
          drawBestArrow("");
          document.getElementById("grEvalBar").classList.toggle("flipped", grFlip);
          document.getElementById("grEvalFill").style.height = "50%";
          document.getElementById("grEvalTop").textContent = "";
          document.getElementById("grEvalBot").textContent = "0.0";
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
      };

      const renderGame = (g) => {
        stopPlay();
        exitPvMode();
        currentGame = g;
        grFlip = (g.pcolor === "b");
        document.getElementById("grLink").href = g.url;
        renderSquares();
        renderPlayers(g);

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
        document.getElementById("grStatsTable").innerHTML = `
          <thead><tr><th>Qualità</th><th>Bianco</th><th>Nero</th></tr></thead>
          <tbody>${rows.map(([k, lbl]) => `<tr><td><span class="gr-dot" style="background:${Q_COLORS[k]};margin:0 6px 0 0"></span>${lbl}</td><td><b>${g.wcounts[k] || 0}</b></td><td><b>${g.bcounts[k] || 0}</b></td></tr>`).join("")}</tbody>`;

        const phNames = { OPENING: "Apertura", MIDDLEGAME: "Mediogioco", ENDGAME: "Finale" };
        document.getElementById("grPhases").innerHTML = ["OPENING", "MIDDLEGAME", "ENDGAME"].map((k) => {
          const p = g.phases[k] || { label: "N/D", cls: "b-gray", acpl: null };
          return `<span class="badge ${p.cls}">${phNames[k]}: ${p.label}${p.acpl !== null ? ` (${fmt(p.acpl, 0)} cp)` : ""}</span>`;
        }).join("");

        const ys = [0, ...g.moves.map((m) => Math.max(-8, Math.min(8, (m.wcp || 0) / 100)))];
        const xs = ys.map((_, i) => i);
        Plotly.newPlot("grEvalChart", [{
          x: xs, y: ys, type: "scatter", mode: "lines", fill: "tozeroy",
          line: { color: "#059669", width: 2 }, fillcolor: "rgba(5,150,105,0.22)",
          hovertemplate: "Semimossa %{x}: %{y:+.2f}<extra></extra>",
        }], {
          paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)",
          margin: { l: 30, r: 8, t: 6, b: 22 },
          xaxis: { title: "", gridcolor: "rgba(148,163,184,0.2)" },
          yaxis: { range: [-8.2, 8.2], zeroline: true, gridcolor: "rgba(148,163,184,0.2)", tickfont: { size: 10 } },
        }, { responsive: true, displayModeBar: false }).then((gd) => {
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

      document.getElementById("grFirst").onclick = () => { stopPlay(); showPly(0, false, false); };
      document.getElementById("grPrev").onclick = () => { stopPlay(); showPly(grPly - 1, true, true); };
      document.getElementById("grNext").onclick = () => { stopPlay(); showPly(grPly + 1, true, true); };
      document.getElementById("grLast").onclick = () => { if (currentGame) { stopPlay(); showPly(currentGame.moves.length, true, true); } };
      document.getElementById("grPlay").onclick = () => {
        if (!currentGame) return;
        if (grTimer) { stopPlay(); return; }
        if (grPly >= currentGame.moves.length) showPly(0, false, false);
        document.getElementById("grPlay").textContent = "⏸ Pausa";
        grTimer = setInterval(() => {
          if (!currentGame || grPly >= currentGame.moves.length) { stopPlay(); return; }
          showPly(grPly + 1, true, true);
        }, 1050);
      };
      document.getElementById("grFlip").onclick = () => {
        if (!currentGame) return;
        grFlip = !grFlip;
        renderSquares();
        renderPlayers(currentGame);
        showPly(grPly, false, false);
      };
      document.getElementById("grSound").onclick = () => {
        grSoundOn = !grSoundOn;
        document.getElementById("grSound").textContent = grSoundOn ? "🔊 Suono ON" : "🔇 Suono OFF";
      };

      refreshList(true);
    }
"""
