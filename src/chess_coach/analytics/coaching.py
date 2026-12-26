"""Coaching recommendations, personal puzzle extraction, and safe Markdown/CSV export.

Strict architectural rule: NEVER import streamlit in this module.
"""

from __future__ import annotations

import csv
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

from chess_coach import config
from chess_coach.env_check import validate_export_path
from chess_coach.models import (
    CoachingRecommendation,
    ErrorEvolutionItem,
    GameRecord,
    MoveAnalysis,
    MoveQuality,
    OpeningRecurringMistakeItem,
    PersonalPuzzle,
)


def build_top5_recommendations(
    error_evolution: Sequence[ErrorEvolutionItem],
    recurring_openings: Sequence[OpeningRecurringMistakeItem],
    tilt_analytics: dict[str, object],
) -> list[CoachingRecommendation]:
    """Generate Top 5 prioritized training recommendations from recent player data."""
    candidates: list[CoachingRecommendation] = []

    # Include top recurring opening mistakes automatically
    for rm in recurring_openings[:3]:
        pv_str = " ".join(rm.recommended_pv_san) if rm.recommended_pv_san else rm.recommended_move_san
        candidates.append(
            CoachingRecommendation(
                rank=0,
                area="Apertura (EPD esatto)",
                title=f"Correggi {rm.played_move_san} in {rm.opening_name} ({rm.eco}, mossa {rm.typical_fullmove})",
                estimated_impact_score=round(rm.total_impact_cpl, 1),
                evidence_summary=(
                    f"Ripetuto {rm.occurrences} volte con perdita media -{rm.avg_cpl:.0f} cp "
                    f"(score {rm.winrate_when_played:.0f}%)."
                ),
                action_plan=(
                    f"Sostituisci {rm.played_move_san} con {rm.recommended_move_san} "
                    f"seguendo la linea: {pv_str}."
                ),
                drill_description=(
                    f"Ripassa la posizione EPD nei tuoi puzzle personali finché {rm.recommended_move_san} "
                    "non diventa automatica."
                ),
                related_epd=rm.epd,
            )
        )

    # Error categories from longitudinal evolution
    action_map: dict[str, tuple[str, str]] = {
        "opening_blunders": (
            "Riduci i blunder entro mossa 12 verificando sempre minacce dirette e sviluppo pezzi.",
            "Rivedi 10 aperture recenti fermandoti alla mossa 10 e facendo check tattico (scacchi, prese, attacchi).",
        ),
        "middlegame_blunders": (
            "Applica la routine di controllo sicurezza prima di ogni mossa critica nel mediogioco.",
            "Risolvi 15 esercizi tattici al giorno concentrati su forchette, inchiodature e pezzi scoperti.",
        ),
        "endgame_blunders": (
            "Studia attività del re e principi dei finali di torre e di pedoni.",
            "Esercitati su 5 posizioni di finali reali estratte dalle tue ultime partite.",
        ),
        "hanging_pieces": (
            "Elimina le sviste di pezzi indifesi con un controllo rapido prima di cliccare la mossa.",
            "Prima di confermare la mossa, nomina mentalmente tutti i pezzi tuoi lasciati senza difensore.",
        ),
        "missed_mates": (
            "Aumenta la profondità di calcolo sulle linee forzanti quando il re avversario è esposto.",
            "Allenati su 10 puzzle di matto in 2/3 al giorno tratti dalle tue partite.",
        ),
        "zeitnot_blunders": (
            "Gestisci il budget di tempo in apertura per arrivare al mediogioco con margine sufficiente.",
            "In Rapid 10+0 evita di spendere oltre 90 secondi nelle prime 10 mosse teoriche.",
        ),
        "failed_conversions": (
            "Semplifica con metodo quando raggiungi +3.0 evitando controgioco inutile.",
            "Rigioca i tuoi finali non convertiti contro Stockfish cercando cambi favorevoli.",
        ),
        "post_tilt_errors": (
            "Imposta la regola stop-loss: dopo 2 sconfitte consecutive fai una pausa di almeno 30 minuti.",
            "Annota il motivo emotivo prima di avviare una nuova partita dopo una serie negativa.",
        ),
    }

    for item in error_evolution:
        if item.recent_rate <= 0.0:
            continue
        impact = item.recent_rate * (100.0 if item.category_key != "failed_conversions" else 4.0)
        if item.delta_pct > 0:
            impact *= 1.0 + min(item.delta_pct, 100.0) / 100.0
        action, drill = action_map.get(
            item.category_key,
            ("Concentra lo studio su questa categoria di errore.", "Risolvi 10 puzzle mirati."),
        )
        candidates.append(
            CoachingRecommendation(
                rank=0,
                area=item.category_label,
                title=f"Riduci: {item.category_label} ({item.status.value})",
                estimated_impact_score=round(impact, 1),
                evidence_summary=(
                    f"Media recente: {item.recent_rate:.2f} {item.unit_label} "
                    f"(vs {item.baseline_rate:.2f} iniziale, {item.delta_pct:+.1f}%)."
                ),
                action_plan=action,
                drill_description=drill,
            )
        )

    # Explicit tilt warning if measurable drop exists
    fresh = tilt_analytics.get("fresh_stats")
    tilted = tilt_analytics.get("tilted_stats")
    if isinstance(fresh, dict) and isinstance(tilted, dict):
        tilted_n = int(tilted.get("games", 0) or 0)
        fresh_wr = float(fresh.get("win_pct", 0.0) or 0.0)
        tilted_wr = float(tilted.get("win_pct", 0.0) or 0.0)
        if tilted_n >= 3 and fresh_wr - tilted_wr >= 8.0:
            candidates.append(
                CoachingRecommendation(
                    rank=0,
                    area="Psicologia & Tilt",
                    title="Stop-loss obbligatorio dopo 2 sconfitte consecutive",
                    estimated_impact_score=round((fresh_wr - tilted_wr) * 10.0 + tilted_n * 5.0, 1),
                    evidence_summary=(
                        f"Winrate a mente fresca {fresh_wr:.1f}% vs {tilted_wr:.1f}% in tilt "
                        f"({tilted_n} partite)."
                    ),
                    action_plan="Interrompi la sessione per almeno 30 minuti dopo 2 sconfitte ravvicinate.",
                    drill_description="Passa all'analisi di 1 partita persa invece di avviare una rivincita immediata.",
                )
            )

    candidates.sort(key=lambda c: -c.estimated_impact_score)
    top5: list[CoachingRecommendation] = []
    for idx, rec in enumerate(candidates[:5], start=1):
        top5.append(
            CoachingRecommendation(
                rank=idx,
                area=rec.area,
                title=rec.title,
                estimated_impact_score=rec.estimated_impact_score,
                evidence_summary=rec.evidence_summary,
                action_plan=rec.action_plan,
                drill_description=rec.drill_description,
                related_epd=rec.related_epd,
            )
        )
    return top5


def extract_personal_puzzles(
    moves: Sequence[MoveAnalysis],
    games_by_url: dict[str, GameRecord],
    recurring_openings: Sequence[OpeningRecurringMistakeItem],
    *,
    limit: int = 30,
) -> list[PersonalPuzzle]:
    """Extract personal puzzles from recurring opening mistakes, missed mates, and blunders."""
    puzzles: list[PersonalPuzzle] = []
    seen_keys: set[tuple[str, str]] = set()

    # 1. Recurring opening mistakes (highest pedagogical ROI)
    for rm in recurring_openings:
        if not rm.recommended_move_uci or not rm.recommended_move_san:
            continue
        key = (rm.epd, rm.recommended_move_uci)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        game_url = rm.sample_game_urls[0] if rm.sample_game_urls else ""
        g = games_by_url.get(game_url)
        fen = f"{rm.epd} 0 1" if len(rm.epd.split()) == 4 else rm.epd
        puzzles.append(
            PersonalPuzzle(
                puzzle_id=f"op-{len(puzzles) + 1}",
                source_type="OPENING_RECURRING",
                game_url=game_url,
                ply=rm.typical_fullmove * 2 - (1 if rm.player_color == "white" else 0),
                fullmove=rm.typical_fullmove,
                player_color=rm.player_color,
                fen_before=fen,
                epd_before=rm.epd,
                played_move_san=rm.played_move_san,
                played_move_uci=rm.played_move_uci,
                solution_move_san=rm.recommended_move_san,
                solution_move_uci=rm.recommended_move_uci,
                solution_pv_san=rm.recommended_pv_san,
                cpl_lost=int(round(rm.avg_cpl)),
                eco=rm.eco,
                opening_name=rm.opening_name,
                opponent_username=g.opponent_username if g else "Archivio",
                end_time=rm.last_seen_timestamp,
                hint_text=(
                    f"Hai ripetuto '{rm.played_move_san}' {rm.occurrences} volte in questa posizione. "
                    "Trova la continuazione precisa di Stockfish."
                ),
                explanation=rm.corrective_note,
            )
        )
        if len(puzzles) >= limit:
            return puzzles

    # 2. Missed mates and severe blunders
    prioritized_moves = sorted(
        (
            m
            for m in moves
            if m.is_player_move
            and (m.missed_mate or m.move_quality == MoveQuality.BLUNDER)
            and m.best_move_uci
            and m.best_move_san
            and m.played_move_uci != m.best_move_uci
        ),
        key=lambda m: (0 if m.missed_mate else 1, -m.cpl),
    )

    for m in prioritized_moves:
        key = (m.epd_before, m.best_move_uci)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        g = games_by_url.get(m.game_url)
        src_type = "MISSED_MATE" if m.missed_mate else "BLUNDER"
        hint = (
            "Esiste uno scacco matto forzato in questa posizione!"
            if m.missed_mate
            else f"Evita il grave errore '{m.played_move_san}' (-{m.cpl} cp). Trova la mossa migliore."
        )
        pv_str = " ".join(m.pv_san) if m.pv_san else m.best_move_san
        expl = (
            f"Hai giocato {m.played_move_san} perdendo {m.cpl} cp. "
            f"La continuazione corretta era {m.best_move_san} (linea: {pv_str})."
        )
        puzzles.append(
            PersonalPuzzle(
                puzzle_id=f"{src_type.lower()}-{len(puzzles) + 1}",
                source_type=src_type,
                game_url=m.game_url,
                ply=m.ply,
                fullmove=m.fullmove,
                player_color=m.mover_color,
                fen_before=m.fen_before,
                epd_before=m.epd_before,
                played_move_san=m.played_move_san,
                played_move_uci=m.played_move_uci,
                solution_move_san=m.best_move_san,
                solution_move_uci=m.best_move_uci,
                solution_pv_san=m.pv_san,
                cpl_lost=m.cpl,
                eco=g.eco if g else "",
                opening_name=g.opening_name if g else "",
                opponent_username=g.opponent_username if g else "",
                end_time=g.end_time if g else 0,
                hint_text=hint,
                explanation=expl,
            )
        )
        if len(puzzles) >= limit:
            break

    return puzzles


def generate_longitudinal_markdown_report(
    username: str,
    overview_kpis: dict[str, object],
    error_evolution: Sequence[ErrorEvolutionItem],
    recurring_openings: Sequence[OpeningRecurringMistakeItem],
    recommendations: Sequence[CoachingRecommendation],
) -> str:
    """Build a complete longitudinal coaching report in Markdown."""
    generated_at = datetime.now(tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines: list[str] = [
        f"# Report Longitudinale Scacchi — `{username}`",
        "",
        f"*Generato il {generated_at}*",
        "",
        "## 1. Panoramica",
        f"- Partite filtrate: **{overview_kpis.get('total_games', 0)}** (analizzate: **{overview_kpis.get('analyzed_games', 0)}**)",
        f"- Bilancio: **{overview_kpis.get('wins', 0)}W / {overview_kpis.get('draws', 0)}D / {overview_kpis.get('losses', 0)}L** (winrate {overview_kpis.get('win_pct', 0.0)}%)",
        f"- Rating picco: **{overview_kpis.get('peak_rating') or 'N/D'}** | Performance Rating: **{overview_kpis.get('performance_rating') or 'N/D'}**",
        f"- Accuratezza media: **{overview_kpis.get('avg_accuracy') or 'N/D'}%** | ACPL medio: **{overview_kpis.get('avg_acpl') or 'N/D'}**",
        "",
        "## 2. Errori Risolti vs Persistenti",
        "| Categoria | Baseline | Recente | Delta % | Stato | Unità |",
        "|---|---:|---:|---:|---|---|",
    ]
    for e in error_evolution:
        lines.append(
            f"| {e.category_label} | {e.baseline_rate:.2f} | {e.recent_rate:.2f} | "
            f"{e.delta_pct:+.1f}% | `{e.status.value}` | {e.unit_label} |"
        )

    lines.extend(["", "## 3. Errori Ricorrenti in Apertura (Prime 12 Mosse)"])
    if not recurring_openings:
        lines.append("Nessun errore ricorrente sopra soglia con i filtri attuali.")
    else:
        for rm in recurring_openings[:10]:
            pv_str = " ".join(rm.recommended_pv_san)
            lines.append(
                f"- **{rm.opening_name} (`{rm.eco}`, {rm.player_color}, mossa {rm.typical_fullmove})** — "
                f"`{rm.played_move_san}` ripetuta **{rm.occurrences}x** (media -{rm.avg_cpl:.0f} cp) → "
                f"adotta **`{rm.recommended_move_san}`** (`{pv_str}`)"
            )

    lines.extend(["", "## 4. Top 5 Priorità di Allenamento"])
    for rec in recommendations:
        lines.extend(
            [
                f"### #{rec.rank} — {rec.title}",
                f"- **Area:** {rec.area} | **Impatto stimato:** {rec.estimated_impact_score:.1f}",
                f"- **Evidenza:** {rec.evidence_summary}",
                f"- **Azione:** {rec.action_plan}",
                f"- **Esercizio:** {rec.drill_description}",
                "",
            ]
        )

    return "\n".join(lines).strip() + "\n"


def export_longitudinal_report(
    username: str,
    overview_kpis: dict[str, object],
    error_evolution: Sequence[ErrorEvolutionItem],
    recurring_openings: Sequence[OpeningRecurringMistakeItem],
    recommendations: Sequence[CoachingRecommendation],
    *,
    exports_dir: Path = config.EXPORTS_DIR,
) -> tuple[Path, Path]:
    """Write Markdown report and CSV evolution table strictly inside exports_dir."""
    safe_user = "".join(ch for ch in username.lower() if ch.isalnum() or ch in ("_", "-")) or "player"
    ts = datetime.now(tz=timezone.utc).strftime("%Y%m%d_%H%M%S")

    md_path = validate_export_path(Path(f"report_{safe_user}_{ts}.md"), exports_dir=exports_dir)
    csv_path = validate_export_path(
        Path(f"error_evolution_{safe_user}_{ts}.csv"), exports_dir=exports_dir
    )

    md_content = generate_longitudinal_markdown_report(
        username=username,
        overview_kpis=overview_kpis,
        error_evolution=error_evolution,
        recurring_openings=recurring_openings,
        recommendations=recommendations,
    )
    md_path.write_text(md_content, encoding="utf-8")

    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "category_key",
                "category_label",
                "baseline_games",
                "recent_games",
                "baseline_rate",
                "recent_rate",
                "delta_pct",
                "status",
                "unit_label",
            ]
        )
        for item in error_evolution:
            writer.writerow(
                [
                    item.category_key,
                    item.category_label,
                    item.baseline_games,
                    item.recent_games,
                    item.baseline_rate,
                    item.recent_rate,
                    item.delta_pct,
                    item.status.value,
                    item.unit_label,
                ]
            )

    return md_path, csv_path
