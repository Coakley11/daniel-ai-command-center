"""
Cross-app activity store for the Daniel AI Command Center.

SQLite-backed history + current state (see suite_storage.py), optional sibling-app
files (practice_history.json, per-app ``*_user_state.json``, legacy app_state.json),
and resume items for the Continue dashboard.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from activity_feed import format_activity_message, investment_directory_rank, music_directory_rank
from activity_time import sort_key_for_event

from app_registry import get_app_url
from suite_storage import (
    load_active_resume_items,
    load_current_states,
    load_events as _load_db_events,
    record_activity as _record_activity,
    save_current_state,
    upsert_resume_item,
)

DATA_DIR = Path(__file__).resolve().parent / "data"
ACTIVITY_FILE = DATA_DIR / "suite_activity.json"

# Legacy suite event keys mapped to current homepage app keys.
ACTIVITY_APP_ALIASES: dict[str, str] = {
    "math": "applied_intelligence",
    "applied_intelligence": "applied_intelligence",
    "baseball-stat-app": "baseball",
    "baseball_stat_app": "baseball",
    "Baseball Analytics": "baseball",
    "baseball analytics": "baseball",
    "baseball analytics app": "baseball",
}

# Optional local paths to sibling-app logs (first match wins).
MUSIC_LOG_CANDIDATES = (
    Path(__file__).resolve().parent.parent / "ai-music-practice-coach" / "practice_history.json",
    Path.home() / "Documents" / "GitHub" / "ai-music-practice-coach" / "practice_history.json",
)

APP_REPO_DIRS: dict[str, str] = {
    "music": "ai-music-practice-coach",
    "baseball": "baseball-stat-app",
    "investment": "investment-portfolio-analyzer",
    "nba": "nba-playoff-companion-ai",
    "applied_intelligence": "Applied-mathematical-intelligence",
    "future_lens": "future-lens-ai-transition-simulator",
    "robotics": "daniel-ai-robotics",
}

def _user_state_paths(app_key: str) -> tuple[Path, ...]:
    """Per-app user state JSON — workspace-scoped paths first, then legacy flat file."""
    repo = APP_REPO_DIRS.get(app_key, "")
    fname = f"{app_key}_user_state.json"
    if not repo:
        return ()
    bases = (
        Path(__file__).resolve().parent.parent / repo / "data",
        Path.home() / "Documents" / "GitHub" / repo / "data",
    )
    paths: list[Path] = []
    try:
        from suite_workspace import get_active_workspace_id

        ws = get_active_workspace_id()
    except ImportError:
        ws = "daniel"
    for base in bases:
        paths.append(base / "workspaces" / ws / fname)
    for base in bases:
        paths.append(base / fname)
    seen: set[str] = set()
    out: list[Path] = []
    for path in paths:
        key = str(path)
        if key not in seen:
            seen.add(key)
            out.append(path)
    return tuple(out)


APP_STATE_CANDIDATES: dict[str, tuple[Path, ...]] = {
    "music": (
        Path(__file__).resolve().parent.parent / "ai-music-practice-coach" / "data" / "app_state.json",
        Path.home() / "Documents" / "GitHub" / "ai-music-practice-coach" / "data" / "app_state.json",
    ),
    "baseball": (
        Path(__file__).resolve().parent.parent / "baseball-stat-app" / "data" / "app_state.json",
        Path.home() / "Documents" / "GitHub" / "baseball-stat-app" / "data" / "app_state.json",
    ),
    "investment": (
        Path(__file__).resolve().parent.parent / "investment-portfolio-analyzer" / "data" / "app_state.json",
        Path.home() / "Documents" / "GitHub" / "investment-portfolio-analyzer" / "data" / "app_state.json",
    ),
    "applied_intelligence": (
        Path(__file__).resolve().parent.parent / "Applied-mathematical-intelligence" / "data" / "app_state.json",
        Path.home() / "Documents" / "GitHub" / "Applied-mathematical-intelligence" / "data" / "app_state.json",
    ),
    "future_lens": (
        Path(__file__).resolve().parent.parent / "future-lens-ai-transition-simulator" / "data" / "app_state.json",
        Path.home() / "Documents" / "GitHub" / "future-lens-ai-transition-simulator" / "data" / "app_state.json",
    ),
    "nba": (
        Path(__file__).resolve().parent.parent / "nba-playoff-companion-ai" / "data" / "app_state.json",
        Path.home() / "Documents" / "GitHub" / "nba-playoff-companion-ai" / "data" / "app_state.json",
    ),
}


@dataclass
class ActivitySnapshot:
    """Unified activity view for coach + summary sections."""

    loaded_at: datetime = field(default_factory=datetime.now)
    has_real_data: bool = False

    # Music
    last_music_practice_days_ago: int | None = None
    last_song: str = ""
    last_song_focus: str = ""
    last_instrument: str = ""
    last_display_key: str = ""
    last_music_artist: str = ""
    last_music_edit_label: str = ""
    music_minutes_this_week: float = 0.0
    songs_practiced_this_week: int = 0
    music_streak_days: int = 0
    music_uploads_this_week: int = 0
    music_verified_edits_this_week: int = 0
    music_lyrics_edits_this_week: int = 0
    music_backing_sessions_this_week: int = 0
    music_recording_context: dict[str, Any] = field(default_factory=dict)
    last_music_upload_days_ago: int | None = None
    last_recording_review_days_ago: int | None = None
    last_music_edit_days_ago: int | None = None
    last_instrument_practice_days_ago: int | None = None
    music_directory_primary: str = ""
    music_directory_instrument: str = ""
    music_overedited_song: str = ""

    # Investment
    last_portfolio_check_days_ago: int | None = None
    portfolio_checks_this_week: int = 0
    last_portfolio_review: str = ""
    last_investment_goal: str = ""
    last_investment_holdings_count: int = 0
    last_investment_risk_profile: str = ""
    investment_directory_primary: str = ""
    investment_portfolio_preset: str = ""
    investment_scenarios_this_week: int = 0
    investment_optimizer_runs_this_week: int = 0
    investment_holdings_updates_this_week: int = 0
    investment_goals_selected_this_week: int = 0
    investment_last_holdings_update_days_ago: int | None = None
    investment_last_allocation_review_days_ago: int | None = None
    investment_last_scenario_days_ago: int | None = None
    investment_last_rebalance_review_days_ago: int | None = None
    investment_last_portfolio_created_days_ago: int | None = None

    # Baseball
    last_baseball_review_days_ago: int | None = None
    baseball_reviews_this_week: int = 0
    last_baseball_player: str = ""
    last_baseball_report: str = ""
    last_baseball_projection: str = ""
    baseball_last_draft_prep_days_ago: int | None = None
    baseball_last_trade_analysis_days_ago: int | None = None
    baseball_last_projection_report_days_ago: int | None = None
    baseball_active_page: str = ""
    baseball_directory_primary: str = ""
    baseball_draft_workspace: str = ""
    is_sunday_lineup_day: bool = False

    # Basketball
    last_nba_session_days_ago: int | None = None
    nba_sessions_this_week: int = 0
    last_nba_team: str = ""
    last_nba_page: str = ""
    nba_workspace_player: str = ""

    # Applied Intelligence
    last_applied_intelligence_days_ago: int | None = None
    applied_intelligence_sessions_this_week: int = 0
    last_applied_intelligence_page: str = ""
    last_applied_intelligence_analysis: str = ""
    last_applied_intelligence_lesson: str = ""
    applied_intelligence_next_lesson: str = ""

    # Future Lens
    last_future_lens_days_ago: int | None = None
    future_simulations_this_week: int = 0
    future_project: str = ""
    last_simulation_name: str = ""
    future_lens_domain: str = ""
    future_lens_area: str = ""
    future_lens_skill: str = ""
    future_lens_sim_year: str = ""

    # Meta / cross-app
    last_opened_app: str = ""
    last_opened_page: str = ""
    week_activity_by_app: dict[str, int] = field(default_factory=dict)
    top_project_label: str = ""
    top_research_area: str = ""
    pending_review_count: int = 0
    music_practice_sessions_this_week: int = 0
    baseball_analyses_this_week: int = 0
    nba_analyses_this_week: int = 0
    applied_lessons_completed_this_week: int = 0
    investment_rebalance_reviews_this_week: int = 0


def _parse_date(value: str) -> date | None:
    if not value:
        return None
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%m/%d/%Y"):
        try:
            return datetime.strptime(value[:19], fmt).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _days_ago(d: date | None) -> int | None:
    if d is None:
        return None
    return max(0, (date.today() - d).days)


def _week_start() -> date:
    today = date.today()
    return today - timedelta(days=today.weekday())


def _load_json(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if isinstance(raw, list):
        return [x for x in raw if isinstance(x, dict)]
    return []


def _load_json_dict(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _fallback_event_paths(app: str) -> tuple[Path, ...]:
    repo = APP_REPO_DIRS.get(app, "")
    names: list[Path] = [
        DATA_DIR / f"{app}_activity_fallback.json",
    ]
    try:
        from suite_workspace import DEFAULT_WORKSPACE_ID, get_active_workspace_id, scoped_cloud_app_id

        ws = get_active_workspace_id()
        if ws and ws != DEFAULT_WORKSPACE_ID:
            scoped = scoped_cloud_app_id(app, ws)
            names.append(DATA_DIR / f"{scoped}_activity_fallback.json")
    except ImportError:
        pass
    if repo:
        base_paths = [
            Path(__file__).resolve().parent.parent / repo / "data" / f"{app}_activity_fallback.json",
            Path(__file__).resolve().parent.parent / repo / f"{app}_activity_fallback.json",
            Path.home() / "Documents" / "GitHub" / repo / "data" / f"{app}_activity_fallback.json",
        ]
        names.extend(base_paths)
        try:
            from suite_workspace import DEFAULT_WORKSPACE_ID, get_active_workspace_id, scoped_cloud_app_id

            ws = get_active_workspace_id()
            if ws and ws != DEFAULT_WORKSPACE_ID:
                scoped = scoped_cloud_app_id(app, ws)
                names.extend(
                    [
                        Path(__file__).resolve().parent.parent / repo / "data" / f"{scoped}_activity_fallback.json",
                        Path.home() / "Documents" / "GitHub" / repo / "data" / f"{scoped}_activity_fallback.json",
                    ]
                )
        except ImportError:
            pass
    return tuple(names)


def _load_fallback_events() -> list[dict[str, Any]]:
    """Per-app JSON logs written when SQLite is unavailable (isolated per deployment)."""
    merged: list[dict[str, Any]] = []
    for app in APP_REPO_DIRS:
        for path in _fallback_event_paths(app):
            if not path.is_file():
                continue
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(raw, list):
                continue
            for row in raw:
                if isinstance(row, dict) and row.get("app"):
                    merged.append(row)
            break
    return merged


def _normalize_loaded_event(event: dict[str, Any]) -> dict[str, Any]:
    """Map storage / display app names to canonical suite ids for ingestion."""
    row = dict(event)
    raw_app = str(row.get("app") or "").strip()
    if not raw_app:
        return row
    try:
        from suite_activity_namespace import normalize_activity_app_key

        row["app"] = normalize_activity_app_key(raw_app)
    except ImportError:
        row["app"] = ACTIVITY_APP_ALIASES.get(raw_app, raw_app)
    return row


def load_events() -> list[dict[str, Any]]:
    return [_normalize_loaded_event(e) for e in _load_db_events()]


def load_all_events(limit: int = 500) -> list[dict[str, Any]]:
    """SQLite history plus per-app fallback files (deduped, chronological)."""
    db_events = [_normalize_loaded_event(e) for e in _load_db_events(limit=limit)]
    fallbacks = [_normalize_loaded_event(e) for e in _load_fallback_events()]
    # Older versions re-recorded fallback facts at import time. When their
    # original delivery is available, discard that artificial newer duplicate.
    def music_fact(e):
        return (str(e.get("event") or ""), json.dumps(e.get("metrics") or {}, sort_keys=True, default=str))
    original_music = {music_fact(e) for e in fallbacks if e.get("app") == "music"}
    db_events = [e for e in db_events if e.get("app") != "music" or music_fact(e) not in original_music]
    if not fallbacks:
        from music_recording_identity import collapse_resource_deliveries
        return collapse_resource_deliveries(db_events)
    seen: set[tuple[str, ...]] = set()
    combined: list[dict[str, Any]] = []
    for event in db_events + fallbacks:
        from music_recording_identity import resource_delivery_key
        key = resource_delivery_key(event) or (
            str(event.get("app") or ""),
            str(event.get("timestamp") or ""),
            str(event.get("event") or ""),
        )
        if key in seen:
            continue
        seen.add(key)
        combined.append(event)
    combined.sort(key=lambda e: sort_key_for_event(e))
    return combined[-limit:]


def log_event(
    app: str,
    event: str,
    *,
    page: str = "",
    metrics: dict[str, Any] | None = None,
) -> None:
    """Append one activity event to the shared store."""
    _record_activity(app, event, page=page, metrics=metrics)


def _flatten_user_state_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Unwrap ``{version, state: {core, session}}`` or flat ``state`` into one dict."""
    state = payload.get("state")
    if isinstance(state, dict):
        flat: dict[str, Any] = {}
        core = state.get("core")
        session = state.get("session")
        if isinstance(core, dict):
            flat.update(core)
        if isinstance(session, dict):
            flat.update(session)
        if flat:
            return flat
        return dict(state)
    if isinstance(payload.get("core"), dict) or isinstance(payload.get("session"), dict):
        flat = {}
        if isinstance(payload.get("core"), dict):
            flat.update(payload["core"])
        if isinstance(payload.get("session"), dict):
            flat.update(payload["session"])
        return flat
    return payload


def load_app_user_state_block(app_key: str) -> dict[str, Any]:
    """Load persisted session state from per-app user_state JSON (preferred) or legacy app_state."""
    for path in _user_state_paths(app_key):
        raw = _load_json_dict(path)
        flat = _flatten_user_state_payload(raw)
        if flat:
            return flat
    for path in APP_STATE_CANDIDATES.get(app_key, ()):
        raw = _load_json_dict(path)
        candidate = raw.get(app_key)
        if isinstance(candidate, dict) and candidate:
            return _flatten_user_state_payload(candidate)
    return {}


def _apply_block_to_snapshot(app_key: str, block: dict[str, Any], snapshot: ActivitySnapshot) -> None:
    page = str(block.get("page") or block.get("studio_page") or block.get("active_page") or "")
    if app_key == "music":
        if block.get("song"):
            snapshot.last_song = str(block["song"])
        if block.get("focus"):
            snapshot.last_song_focus = str(block["focus"])
        if block.get("instrument"):
            snapshot.last_instrument = str(block["instrument"])
        if block.get("display_key"):
            snapshot.last_display_key = str(block["display_key"])
        if block.get("practice_focus_section"):
            snapshot.last_song_focus = str(block["practice_focus_section"])
        if page and snapshot.last_music_practice_days_ago is None:
            snapshot.last_music_practice_days_ago = 0
    if app_key == "baseball" and block.get("player"):
        snapshot.last_baseball_player = str(block["player"])
    if app_key == "baseball" and block.get("report"):
        snapshot.last_baseball_report = str(block["report"])
    if app_key == "baseball":
        active = str(block.get("active_page") or block.get("main_sidebar_page") or "").strip()
        if active:
            snapshot.baseball_active_page = active
        room_team = str(block.get("room_your_team") or "").strip()
        room_fmt = str(block.get("room_format") or "").strip()
        if room_team or room_fmt or "draft" in active.lower():
            parts = [p for p in [room_team, room_fmt, active] if p]
            snapshot.baseball_draft_workspace = " · ".join(parts) if parts else active
    if app_key == "investment":
        review = str(block.get("review_type") or block.get("health_active_tab") or "").strip()
        if review:
            snapshot.last_portfolio_review = review
        preset = str(block.get("portfolio_preset") or block.get("health_objective") or "").strip()
        if preset and preset not in {"— custom —", ""}:
            snapshot.investment_portfolio_preset = preset
        holdings = block.get("holdings_df")
        if isinstance(holdings, list):
            snapshot.last_investment_holdings_count = len(holdings)
        elif hasattr(holdings, "__len__"):
            try:
                snapshot.last_investment_holdings_count = len(holdings)
            except TypeError:
                pass
        if snapshot.last_portfolio_check_days_ago is None and (
            block.get("holdings_df") or block.get("sidebar_portfolio_value")
        ):
            snapshot.last_portfolio_check_days_ago = 0
    if app_key == "applied_intelligence":
        if page:
            snapshot.last_applied_intelligence_page = page
        if block.get("lesson"):
            snapshot.last_applied_intelligence_lesson = str(block["lesson"])
    if app_key == "future_lens":
        if block.get("project"):
            snapshot.future_project = str(block["project"])
        if block.get("simulation"):
            snapshot.last_simulation_name = str(block["simulation"])
        domain = str(block.get("broad_domain") or "").strip()
        area = str(block.get("area") or "").strip()
        skill = str(block.get("specific_skill") or block.get("skill") or "").strip()
        if domain:
            snapshot.future_lens_domain = domain
        if area:
            snapshot.future_lens_area = area
        if skill:
            snapshot.future_lens_skill = skill
        sim_year = block.get("sim_year")
        if sim_year is not None:
            snapshot.future_lens_sim_year = str(sim_year)
    if app_key == "nba":
        team = str(
            block.get("team")
            or block.get("favorite_team")
            or block.get("favorite_team_sidebar")
            or ""
        ).strip()
        if team:
            snapshot.last_nba_team = team
        nba_page = str(block.get("page_label") or block.get("page_label_last") or block.get("page_override") or "")
        if nba_page:
            snapshot.last_nba_page = nba_page
        player = str(
            block.get("legacy_tracker_player")
            or block.get("pp_hub_player")
            or ""
        ).strip()
        if player:
            snapshot.nba_workspace_player = player
        if snapshot.last_nba_session_days_ago is None and (team or nba_page):
            snapshot.last_nba_session_days_ago = 0
    if page and not snapshot.last_opened_page:
        snapshot.last_opened_app = app_key
        snapshot.last_opened_page = page


def _disk_resume_from_block(app_key: str, block: dict[str, Any]) -> tuple[str, str, str, str, str, dict[str, Any]] | None:
    """Return page, summary, resume_key, title, subtitle, metrics — or None if nothing to show."""
    page = str(
        block.get("page")
        or block.get("studio_page")
        or block.get("active_page")
        or block.get("health_active_tab")
        or block.get("page_label_last")
        or block.get("page_override")
        or ""
    ).strip()
    metrics: dict[str, Any] = {}

    if app_key == "music":
        song = str(block.get("song") or "").strip()
        if not song:
            return None
        artist = str(block.get("artist") or "").strip()
        pick_key = str(block.get("pick_key") or song).strip()
        metrics = {
            "song": song,
            "artist": artist,
            "pick_key": pick_key,
            "instrument": str(block.get("instrument") or ""),
            "focus": str(block.get("focus") or block.get("practice_focus_section") or ""),
            "practice_focus_section": str(
                block.get("practice_focus_section") or block.get("focus") or ""
            ),
            "display_key": str(block.get("display_key") or ""),
        }
        subtitle = " · ".join(p for p in [artist, page] if p)
        return (
            page,
            f"Practice {song}",
            f"song:{pick_key}",
            f"Continue: {song}",
            subtitle,
            metrics,
        )

    if app_key == "investment":
        holdings = block.get("holdings_df")
        n_holdings = len(holdings) if isinstance(holdings, list) else 0
        exp = str(block.get("experience") or "").strip()
        tab = str(
            block.get("investment_active_tab")
            or block.get("health_active_tab")
            or page
            or ""
        ).strip()
        val = block.get("sidebar_portfolio_value")
        hfp = str(block.get("holdings_fingerprint") or "").strip()
        parts = [p for p in [exp, tab] if p]
        if isinstance(val, (int, float)) and val:
            parts.append(f"${float(val):,.0f}")
        if n_holdings:
            parts.append(f"{n_holdings} holdings")
        if not parts and not tab:
            return None
        health_tab = "portfolio health" in tab.lower()
        resume_key = "portfolio:health" if health_tab else "portfolio:main"
        metrics = {
            "review_type": tab or exp,
            "holdings": n_holdings,
            "holdings_fingerprint": hfp,
        }
        return (
            tab or "Portfolio Health",
            "Portfolio review",
            resume_key,
            "Continue portfolio review" if health_tab else "Continue portfolio work",
            " · ".join(parts),
            metrics,
        )

    if app_key == "baseball":
        active = page or str(block.get("active_page") or "").strip()
        if not active:
            return None
        return (
            active,
            active,
            f"page:{active}",
            f"Return to {active}",
            "",
            {"page": active},
        )

    if app_key == "nba":
        team = str(
            block.get("team")
            or block.get("_nba_persist_team")
            or block.get("favorite_team")
            or block.get("favorite_team_sidebar")
            or ""
        ).strip()
        nba_page = str(block.get("page_label_last") or block.get("page_override") or page or "").strip()
        if not team and not nba_page:
            return None
        metrics = {"team": team, "page": nba_page}
        lower_page = nba_page.lower()
        if "live" in lower_page and "game" in lower_page:
            resume_key = f"nba:game:{team}" if team else "nba:game"
            title = f"Continue {team} game analysis" if team else "Continue Live Game Center"
        elif "injury" in lower_page:
            resume_key = f"nba:injury:{team}" if team else "nba:injury"
            title = f"Review injury report implications ({team})" if team else "Review injury report"
        elif "playoff" in lower_page or "bracket" in lower_page:
            resume_key = f"nba:playoff:{team}" if team else "nba:playoff"
            title = f"Continue {team} playoff outlook" if team else "Continue playoff analysis"
        elif "matchup" in lower_page:
            resume_key = f"nba:matchup:{team}" if team else "nba:matchup"
            title = f"Continue {team} matchup analysis" if team else "Continue matchup analysis"
        else:
            resume_key = f"nba:matchup:{team}" if team else f"nba:{nba_page}"
            title = f"Continue: {team}" if team else f"Return to {nba_page}"
        subtitle = nba_page if team and nba_page else team or nba_page
        return (
            nba_page or page,
            team or nba_page,
            resume_key,
            title,
            subtitle if subtitle != title else "",
            metrics,
        )

    if app_key == "applied_intelligence":
        lesson = str(block.get("lesson") or block.get("next_lesson") or "").strip()
        if not lesson and not page:
            return None
        metrics = {"lesson": lesson} if lesson else {}
        title = f"Continue: {lesson}" if lesson else f"Return to {page}"
        return (page, lesson or page, f"lesson:{lesson or page}", title, page, metrics)

    if app_key == "future_lens":
        skill = str(block.get("specific_skill") or block.get("simulation") or "").strip()
        domain = str(block.get("broad_domain") or "").strip()
        area = str(block.get("area") or "").strip()
        project = str(block.get("future_project") or block.get("project") or "").strip()
        if not skill and not project:
            return None
        metrics: dict[str, Any] = {
            "simulation": skill or project,
            "project": project or (f"{domain} / {area}".strip(" /") if domain or area else skill),
            "broad_domain": domain,
            "domain": domain,
            "area": area,
            "specific_skill": skill,
        }
        sim_year = block.get("sim_year")
        if sim_year is not None:
            metrics["sim_year"] = sim_year
        timeline_year = block.get("timeline_year")
        if timeline_year is not None:
            metrics["timeline_year"] = timeline_year
        fl_view = str(block.get("_suite_fl_view") or "").strip()
        if fl_view:
            metrics["_suite_fl_view"] = fl_view
        page = fl_view or str(block.get("page") or "simulation")
        label = skill or project
        return (page, label, f"sim:{label[:40]}", f"Continue: {label}", project or label, metrics)

    return None


def _sync_disk_user_states_to_storage() -> None:
    """Mirror sibling-app ``*_user_state.json`` files into SQLite for Continue + highlights."""
    def _disk_ts(raw: str) -> datetime | None:
        try:
            return datetime.fromisoformat(str(raw or "")[:19])
        except ValueError:
            return None

    latest_event_by_app: dict[str, datetime] = {}
    try:
        from suite_storage import load_all_events

        for event in load_all_events():
            app = str(event.get("app") or "").strip()
            ts = _disk_ts(str(event.get("timestamp") or ""))
            if app and ts:
                prev = latest_event_by_app.get(app)
                if prev is None or ts > prev:
                    latest_event_by_app[app] = ts
    except Exception:
        pass

    for app_key in APP_REPO_DIRS:
        block = load_app_user_state_block(app_key)
        if not block:
            continue
        payload = _disk_resume_from_block(app_key, block)
        if not payload:
            continue
        page, summary, resume_key, title, subtitle, metrics = payload
        save_current_state(app_key, page=page, summary=summary, metrics=metrics)

        disk_ts = _disk_ts(str(block.get("saved_at") or block.get("updated_at") or ""))
        app_event_ts = latest_event_by_app.get(app_key)
        passive_disk_key = (
            (app_key == "music" and str(resume_key).startswith("song:"))
            or (app_key == "baseball" and str(resume_key).startswith("page:"))
        )
        if passive_disk_key:
            continue
        if app_event_ts and (disk_ts is None or app_event_ts >= disk_ts):
            continue

        try:
            from suite_deep_links import build_resume_action_url

            action_url = build_resume_action_url(
                app_key,
                resume_key=resume_key,
                page=page,
                metrics=metrics,
            )
        except Exception:
            action_url = get_app_url(app_key)
        upsert_resume_item(
            app_key,
            resume_key,
            title=title,
            subtitle=subtitle,
            action_url=action_url or get_app_url(app_key),
        )


def _ingest_app_state_files(snapshot: ActivitySnapshot) -> None:
    """Merge per-app persisted session files into the activity snapshot."""
    for app_key in APP_STATE_CANDIDATES:
        block = load_app_user_state_block(app_key)
        if not block:
            continue
        snapshot.has_real_data = True
        _apply_block_to_snapshot(app_key, block, snapshot)


def _ingest_music_logs(snapshot: ActivitySnapshot) -> None:
    for path in MUSIC_LOG_CANDIDATES:
        logs = _load_json(path)
        if not logs:
            continue

        snapshot.has_real_data = True
        week_start = _week_start()
        week_minutes = 0.0
        week_songs: set[str] = set()

        dated: list[tuple[date, dict[str, Any]]] = []
        for entry in logs:
            d = _parse_date(str(entry.get("date", "")))
            if d:
                dated.append((d, entry))

        if not dated:
            continue

        dated.sort(key=lambda x: x[0], reverse=True)
        latest_date, latest = dated[0]
        snapshot.last_music_practice_days_ago = _days_ago(latest_date)
        snapshot.last_song = str(latest.get("song") or latest.get("title") or "").strip()
        snapshot.last_song_focus = str(latest.get("focus") or latest.get("practice") or "").strip()
        snapshot.last_instrument = str(latest.get("instrument") or "").strip()

        for d, entry in dated:
            if d >= week_start:
                try:
                    week_minutes += float(entry.get("minutes") or 0)
                except (TypeError, ValueError):
                    pass
                song = str(entry.get("song") or "").strip()
                if song:
                    week_songs.add(song)

        snapshot.music_minutes_this_week = week_minutes
        snapshot.songs_practiced_this_week = len(week_songs)

        # Practice streak: consecutive calendar days with a log entry
        practice_dates = sorted({d for d, _ in dated}, reverse=True)
        streak = 0
        expected = date.today()
        for d in practice_dates:
            if d == expected or d == expected - timedelta(days=1):
                streak += 1
                expected = d - timedelta(days=1)
            else:
                break
        snapshot.music_streak_days = streak
        return


MEANINGFUL_WEEK_EVENTS = frozenset(
    {
        "session",
        "analysis",
        "practice",
        "practice_log_saved",
        "simulation",
        "portfolio_check",
        "portfolio_health_checked",
        "portfolio_created",
        "allocation_reviewed",
        "optimizer_run",
        "macro_environment_applied",
        "scenario_run",
        "rebalance_reviewed",
        "lineup_review",
        "lineup_saved",
        "lineup_locked",
        "comparison",
        "player_comparison",
        "trade_eval",
        "trade_analysis",
        "trade_offer_sent",
        "trade_offer_received",
        "trade_accepted",
        "trade_declined",
        "trade_canceled",
        "trade_expired",
        "waiver_transaction",
        "waiver_add",
        "waiver_drop",
        "shared_league_created",
        "shared_league_invite",
        "team_claimed",
        "active_draft_changed",
        "draft_saved",
        "saved_draft_archived",
        "saved_draft_activated",
        "draft_prep",
        "completed_live_draft",
        "draft_analysis_created",
        "live_draft_created",
        "live_draft_pick",
        "sleeper_review",
        "sleeper_research",
        "projection_report",
        "roster_built",
        "roster_build",
        "trend_analysis",
        "player_trend_viewed",
        "trend_comparison_viewed",
        "breakout_analysis",
        "chord_save",
        "chart_save",
        "backing_track",
        "backing_track_completed",
        "verified_chart_saved",
        "lyrics_saved",
        "video_uploaded",
        "audio_uploaded",
        "recording_reviewed",
        "lesson_completed",
        "case_study_completed",
        "concept_explored",
        "problem_solved",
        "module_completed",
        "reasoning_exercise_completed",
        "matchup_analysis",
        "injury_review",
        "injury_analysis",
        "playoff_simulation",
        "playoff_tracker_review",
        "simulation_completed",
        "career_analysis",
        "skill_forecast_review",
        "technology_timeline_review",
        "player_comparison",
        "game_outlook",
        "playoff_tracking",
        "timeline_completed",
        "career_scenario",
        "skill_review",
    }
)


def _apply_music_edit_metrics(snapshot: ActivitySnapshot, metrics: dict[str, Any], event_name: str) -> None:
    """Promote chart/lyrics saves to snapshot highlights (overrides passive song_selected)."""
    song = str(metrics.get("song") or metrics.get("last_edited_song") or "").strip()
    if not song:
        return
    snapshot.last_song = song
    artist = str(metrics.get("artist") or "").strip()
    if artist:
        snapshot.last_music_artist = artist
    fields = metrics.get("edited_fields") or []
    if not isinstance(fields, list):
        fields = []
    field_set = {str(f) for f in fields}
    if event_name == "lyrics_saved" or field_set == {"lyrics"}:
        snapshot.last_music_edit_label = "Saved verified lyrics"
    elif field_set >= {"chords", "lyrics"}:
        snapshot.last_music_edit_label = "Saved verified chart & lyrics"
    elif "chords" in field_set or event_name == "verified_chart_saved":
        snapshot.last_music_edit_label = "Saved verified chords"
    else:
        snapshot.last_music_edit_label = "Song edit saved"
    snapshot.last_music_practice_days_ago = 0
    snapshot.has_real_data = True


_WORKSPACE_SCOPED_FALLBACK_APPS = frozenset({"music", "nba", "future_lens", "applied_intelligence"})


def _import_sibling_fallback_events() -> None:
    """Merge per-app fallback JSON from sibling repos into the Command Center SQLite log."""
    try:
        from suite_workspace import DEFAULT_WORKSPACE_ID, get_active_workspace_id

        active_ws = get_active_workspace_id()
    except ImportError:
        active_ws = "daniel"
    from music_recording_identity import resource_delivery_key

    existing_resources: set[tuple] = set()
    existing: set[tuple[str, str, str]] = set()
    for row in _load_db_events(limit=500):
        resource_key = resource_delivery_key(_normalize_loaded_event(row))
        if resource_key is not None:
            existing_resources.add(resource_key)
        metrics = row.get("metrics") if isinstance(row.get("metrics"), dict) else {}
        song = str(metrics.get("song") or metrics.get("last_edited_song") or "")
        existing.add(
            (
                str(row.get("app") or ""),
                str(row.get("event") or ""),
                song,
            )
        )
    for event in _load_fallback_events():
        app_key = str(event.get("app") or "")
        if app_key == "music":
            # load_all_events already reads these timestamped facts directly.
            # Re-recording them changes recency to delivery/import time.
            continue
        metrics = event.get("metrics") if isinstance(event.get("metrics"), dict) else {}
        event_ws = str(metrics.get("workspace_id") or "").strip().lower()
        if app_key in _WORKSPACE_SCOPED_FALLBACK_APPS and active_ws != DEFAULT_WORKSPACE_ID:
            if event_ws and event_ws != active_ws:
                continue
            if not event_ws:
                continue
        song = str(metrics.get("song") or metrics.get("last_edited_song") or "")
        key = (str(event.get("app") or ""), str(event.get("event") or ""), song)
        resource_key = resource_delivery_key(_normalize_loaded_event(event))
        if resource_key is not None and resource_key in existing_resources:
            continue
        if resource_key is None and key in existing and song:
            continue
        if resource_key is None and not song and (
            str(event.get("app") or ""),
            str(event.get("event") or ""),
            str(event.get("timestamp") or ""),
        ) in {
            (str(r.get("app") or ""), str(r.get("event") or ""), str(r.get("timestamp") or ""))
            for r in _load_db_events(limit=500)
        }:
            continue
        try:
            log_event(
                str(event.get("app") or ""),
                str(event.get("event") or "session"),
                page=str(event.get("page") or ""),
                metrics=event.get("metrics") if isinstance(event.get("metrics"), dict) else {},
            )
            if resource_key is not None:
                existing_resources.add(resource_key)
        except OSError:
            continue


# Public API — keep in sync with ai_command_center.py imports (see tests/test_import_smoke.py).
__all__ = (
    "ActivitySnapshot",
    "AppDirectoryCard",
    "WeeklySummary",
    "format_days_ago",
    "get_activity_rows",
    "get_app_directory_card",
    "get_resume_item_count",
    "get_weekly_summary",
    "load_activity_snapshot",
    "load_all_events",
    "load_events",
    "log_event",
)


@dataclass(frozen=True)
class WeeklySummary:
    music_minutes: float
    songs_practiced: int
    music_practice_sessions: int
    music_uploads: int
    music_verified_edits: int
    music_lyrics_edits: int
    music_backing_sessions: int
    baseball_analyses: int
    portfolio_checks: int
    investment_scenarios: int
    investment_optimizer_runs: int
    investment_rebalance_reviews: int
    nba_analyses: int
    applied_lessons_completed: int
    future_simulations: int

    @property
    def has_any(self) -> bool:
        return any(
            (
                self.music_minutes > 0,
                self.songs_practiced > 0,
                self.music_practice_sessions > 0,
                self.music_uploads > 0,
                self.music_verified_edits > 0,
                self.music_lyrics_edits > 0,
                self.music_backing_sessions > 0,
                self.baseball_analyses > 0,
                self.portfolio_checks > 0,
                self.investment_scenarios > 0,
                self.investment_optimizer_runs > 0,
                self.investment_rebalance_reviews > 0,
                self.nba_analyses > 0,
                self.applied_lessons_completed > 0,
                self.future_simulations > 0,
            )
        )


def get_weekly_summary(snapshot: ActivitySnapshot) -> WeeklySummary:
    return WeeklySummary(
        music_minutes=snapshot.music_minutes_this_week,
        songs_practiced=snapshot.songs_practiced_this_week,
        music_practice_sessions=snapshot.music_practice_sessions_this_week,
        music_uploads=snapshot.music_uploads_this_week,
        music_verified_edits=snapshot.music_verified_edits_this_week,
        music_lyrics_edits=snapshot.music_lyrics_edits_this_week,
        music_backing_sessions=snapshot.music_backing_sessions_this_week,
        baseball_analyses=snapshot.baseball_analyses_this_week,
        portfolio_checks=snapshot.portfolio_checks_this_week,
        investment_scenarios=snapshot.investment_scenarios_this_week,
        investment_optimizer_runs=snapshot.investment_optimizer_runs_this_week,
        investment_rebalance_reviews=snapshot.investment_rebalance_reviews_this_week,
        nba_analyses=snapshot.nba_analyses_this_week,
        applied_lessons_completed=snapshot.applied_lessons_completed_this_week,
        future_simulations=snapshot.future_simulations_this_week,
    )


def _ingest_suite_events(snapshot: ActivitySnapshot) -> None:
    from music_recording_identity import collapse_resource_deliveries
    events = collapse_resource_deliveries(load_all_events())
    if not events:
        return

    snapshot.has_real_data = True
    week_start = _week_start()
    week_start_dt = datetime.combine(week_start, datetime.min.time())

    by_app: dict[str, list[datetime]] = {}
    week_counts: dict[str, int] = {
        "investment": 0,
        "baseball": 0,
        "nba": 0,
        "applied_intelligence": 0,
        "future_lens": 0,
        "music": 0,
    }
    last_opened: tuple[str, str, datetime] | None = None
    music_dir_rank = 0
    music_dir_ts = datetime.min
    music_dir_line = ""
    inv_dir_rank = 0
    inv_dir_ts = datetime.min
    inv_dir_line = ""
    inv_health_week = 0
    music_edit_week: Counter[str] = Counter()
    inv_portfolio_ts: datetime | None = None
    inv_health_ts: datetime | None = None
    inv_holdings_ts: datetime | None = None
    inv_allocation_ts: datetime | None = None
    inv_scenario_ts: datetime | None = None
    inv_rebalance_ts: datetime | None = None
    bb_draft_ts: datetime | None = None
    bb_trade_ts: datetime | None = None
    bb_projection_ts: datetime | None = None
    bb_dir_rank = 0
    bb_dir_ts = datetime.min
    bb_dir_line = ""
    music_practice_week: set[str] = set()
    last_upload_ts: datetime | None = None
    last_review_ts: datetime | None = None
    last_edit_ts: datetime | None = None
    last_instrument_practice: dict[str, datetime] = {}

    for event in events:
        raw_app = str(event.get("app", "")).strip()
        app = ACTIVITY_APP_ALIASES.get(raw_app, raw_app)
        if not app:
            continue
        ts_raw = str(event.get("timestamp", ""))
        from activity_time import parse_activity_timestamp

        ts_parsed = parse_activity_timestamp(ts_raw)
        if ts_parsed is None:
            continue
        ts = ts_parsed.replace(tzinfo=None)  # snapshot stats use naive local comparison

        by_app.setdefault(app, []).append(ts)

        event_name = str(event.get("event", ""))
        metrics = event.get("metrics") if isinstance(event.get("metrics"), dict) else {}

        if app == "music":
            msg = format_activity_message(event)
            rank = music_directory_rank(event_name)
            if msg and rank and (
                rank > music_dir_rank or (rank == music_dir_rank and ts > music_dir_ts)
            ):
                music_dir_rank, music_dir_ts, music_dir_line = rank, ts, msg
                snapshot.music_directory_instrument = str(metrics.get("instrument") or "")

            song_name = str(metrics.get("song") or metrics.get("last_edited_song") or "").strip()
            if event_name in {"verified_chart_saved", "lyrics_saved", "chart_save", "chord_save"}:
                if last_edit_ts is None or ts > last_edit_ts:
                    last_edit_ts = ts
                    snapshot.last_music_edit_days_ago = _days_ago(ts.date())
                if song_name and ts >= week_start_dt:
                    music_edit_week[song_name] += 1
                _apply_music_edit_metrics(snapshot, metrics, event_name)
            elif event_name in {"video_uploaded", "audio_uploaded"}:
                if last_upload_ts is None or ts > last_upload_ts:
                    last_upload_ts = ts
                if song_name:
                    snapshot.last_song = song_name
                    artist = str(metrics.get("artist") or "").strip()
                    if artist:
                        snapshot.last_music_artist = artist
            elif event_name in {"practice", "practice_log_saved"}:
                if ts >= week_start_dt:
                    snapshot.music_practice_sessions_this_week += 1
                if song_name:
                    snapshot.last_song = song_name
                    if ts >= week_start_dt:
                        music_practice_week.add(song_name)
                instrument = str(metrics.get("instrument") or "").strip()
                if instrument:
                    snapshot.last_instrument = instrument
                    last_instrument_practice[instrument] = ts
            elif event_name in {
                "backing_track_started",
                "backing_track_completed",
                "backing_track",
            }:
                if song_name:
                    snapshot.last_song = song_name

        if app == "baseball":
            from activity_feed import baseball_directory_chip_line, baseball_directory_rank

            rank = baseball_directory_rank(event_name)
            # App Directory = identity chips only — never Activity status sentences.
            chip = baseball_directory_chip_line(event_name, metrics)
            if chip and rank and (rank > bb_dir_rank or (rank == bb_dir_rank and ts > bb_dir_ts)):
                bb_dir_rank, bb_dir_ts, bb_dir_line = rank, ts, chip
            matchup = str(metrics.get("team_matchup") or "").strip()
            feature = str(metrics.get("feature") or event.get("page") or "").strip()
            if matchup:
                snapshot.baseball_draft_workspace = matchup
            if feature:
                snapshot.baseball_active_page = feature

        if app == "investment":
            msg = format_activity_message(event)
            rank = investment_directory_rank(event_name)
            if msg and rank and (rank > inv_dir_rank or (rank == inv_dir_rank and ts > inv_dir_ts)):
                inv_dir_rank, inv_dir_ts, inv_dir_line = rank, ts, msg

            goal_title = str(
                metrics.get("goal_title") or metrics.get("goal") or ""
            ).strip()
            if goal_title:
                snapshot.last_investment_goal = goal_title
            if metrics.get("holdings_count") is not None:
                try:
                    snapshot.last_investment_holdings_count = int(metrics["holdings_count"])
                except (TypeError, ValueError):
                    pass
            risk = str(metrics.get("risk_profile") or metrics.get("objective") or "").strip()
            if risk:
                snapshot.last_investment_risk_profile = risk.replace("_", " ").title()
            review = str(metrics.get("review_type") or "").strip()
            if review:
                snapshot.last_portfolio_review = review

            if event_name == "portfolio_created":
                if inv_portfolio_ts is None or ts > inv_portfolio_ts:
                    inv_portfolio_ts = ts
                    snapshot.investment_last_portfolio_created_days_ago = _days_ago(ts.date())
            elif event_name in ("portfolio_health_checked", "portfolio_check"):
                if inv_health_ts is None or ts > inv_health_ts:
                    inv_health_ts = ts
                    snapshot.last_portfolio_check_days_ago = _days_ago(ts.date())
            elif event_name == "holdings_updated":
                if inv_holdings_ts is None or ts > inv_holdings_ts:
                    inv_holdings_ts = ts
                    snapshot.investment_last_holdings_update_days_ago = _days_ago(ts.date())
                tickers = metrics.get("tickers")
                if isinstance(tickers, list) and tickers:
                    snapshot.last_investment_holdings_count = len(tickers)
            elif event_name == "allocation_reviewed":
                if inv_allocation_ts is None or ts > inv_allocation_ts:
                    inv_allocation_ts = ts
                    snapshot.investment_last_allocation_review_days_ago = _days_ago(ts.date())
            elif event_name == "scenario_run":
                if inv_scenario_ts is None or ts > inv_scenario_ts:
                    inv_scenario_ts = ts
                    snapshot.investment_last_scenario_days_ago = _days_ago(ts.date())
            elif event_name == "rebalance_reviewed":
                if inv_rebalance_ts is None or ts > inv_rebalance_ts:
                    inv_rebalance_ts = ts
                    snapshot.investment_last_rebalance_review_days_ago = _days_ago(ts.date())

        if app == "baseball":
            if event_name == "draft_prep":
                if bb_draft_ts is None or ts > bb_draft_ts:
                    bb_draft_ts = ts
                    snapshot.baseball_last_draft_prep_days_ago = _days_ago(ts.date())
            elif event_name in {"trade_eval", "trade_analysis"}:
                if bb_trade_ts is None or ts > bb_trade_ts:
                    bb_trade_ts = ts
                    snapshot.baseball_last_trade_analysis_days_ago = _days_ago(ts.date())
            elif event_name == "projection_report":
                if bb_projection_ts is None or ts > bb_projection_ts:
                    bb_projection_ts = ts
                    snapshot.baseball_last_projection_report_days_ago = _days_ago(ts.date())

        if ts >= week_start_dt:
            if app in week_counts and event_name in MEANINGFUL_WEEK_EVENTS:
                week_counts[app] += 1

            if app == "music":
                if event_name in {"video_uploaded", "audio_uploaded"}:
                    snapshot.music_uploads_this_week += 1
                elif event_name == "verified_chart_saved":
                    snapshot.music_verified_edits_this_week += 1
                elif event_name == "lyrics_saved":
                    snapshot.music_lyrics_edits_this_week += 1
                elif event_name in {
                    "backing_track_started",
                    "backing_track_completed",
                    "backing_track",
                }:
                    snapshot.music_backing_sessions_this_week += 1
                elif event_name == "recording_reviewed":
                    if last_review_ts is None or ts > last_review_ts:
                        last_review_ts = ts

            if app == "future_lens" and metrics.get("project"):
                snapshot.future_project = str(metrics["project"])
            if app == "future_lens" and metrics.get("simulation"):
                snapshot.last_simulation_name = str(metrics["simulation"])
            if app == "applied_intelligence" and metrics.get("next_lesson"):
                snapshot.applied_intelligence_next_lesson = str(metrics["next_lesson"])
            if app == "applied_intelligence" and metrics.get("lesson"):
                lesson_text = str(metrics["lesson"])
                if len(lesson_text) <= 72 and "?" not in lesson_text:
                    snapshot.last_applied_intelligence_lesson = lesson_text
            if app == "applied_intelligence" and metrics.get("analysis"):
                analysis_text = str(metrics["analysis"])
                lesson_text = str(metrics.get("lesson") or "")
                if (
                    analysis_text != lesson_text
                    and len(analysis_text) <= 72
                    and "?" not in analysis_text
                ):
                    snapshot.last_applied_intelligence_analysis = analysis_text
            if app == "applied_intelligence" and event.get("page"):
                snapshot.last_applied_intelligence_page = str(event.get("page") or "")
            if app == "investment":
                if event_name in ("portfolio_health_checked", "portfolio_check"):
                    inv_health_week += 1
                elif event_name == "scenario_run":
                    snapshot.investment_scenarios_this_week += 1
                elif event_name == "optimizer_run":
                    snapshot.investment_optimizer_runs_this_week += 1
                elif event_name == "holdings_updated":
                    snapshot.investment_holdings_updates_this_week += 1
                elif event_name == "rebalance_reviewed":
                    snapshot.investment_rebalance_reviews_this_week += 1
                if metrics.get("review_type"):
                    snapshot.last_portfolio_review = str(metrics["review_type"])
                if metrics.get("goal_title") or metrics.get("goal"):
                    snapshot.last_investment_goal = str(
                        metrics.get("goal_title") or metrics.get("goal")
                    )
                if metrics.get("holdings_count") is not None:
                    try:
                        snapshot.last_investment_holdings_count = int(metrics["holdings_count"])
                    except (TypeError, ValueError):
                        pass
                if metrics.get("risk_profile") or metrics.get("objective"):
                    snapshot.last_investment_risk_profile = str(
                        metrics.get("risk_profile") or metrics.get("objective")
                    ).replace("_", " ").title()
            if app == "baseball" and event_name in {
                "comparison",
                "player_comparison",
                "trade_eval",
                "trade_analysis",
                "draft_prep",
                "completed_live_draft",
                "draft_analysis_created",
                "live_draft_created",
                "live_draft_pick",
                "sleeper_review",
                "sleeper_research",
                "projection_report",
                "roster_built",
                "roster_build",
                "lineup_review",
                "trend_analysis",
                "player_trend_viewed",
                "trend_comparison_viewed",
                "breakout_analysis",
            }:
                snapshot.baseball_analyses_this_week += 1
            if app == "nba" and event_name in {
                "matchup_analysis",
                "injury_review",
                "injury_analysis",
                "playoff_simulation",
                "player_comparison",
                "game_outlook",
                "playoff_tracking",
                "playoff_tracker_review",
                "team_selected",
                "team_session",
                "legacy_tracker_focus",
                "nba_settings_change",
            }:
                snapshot.nba_analyses_this_week += 1
            if app == "applied_intelligence" and event_name in {
                "lesson_completed",
                "case_study_completed",
                "problem_solved",
                "module_completed",
                "reasoning_exercise_completed",
                "analysis",
                "analytical_question",
                "session_activity",
            }:
                snapshot.applied_lessons_completed_this_week += 1
            if app == "baseball" and metrics.get("player"):
                snapshot.last_baseball_player = str(metrics["player"])
            if app == "baseball" and metrics.get("report"):
                snapshot.last_baseball_report = str(metrics["report"])
            if app == "baseball" and metrics.get("projection"):
                snapshot.last_baseball_projection = str(metrics["projection"])
            if app == "music" and metrics.get("instrument"):
                snapshot.last_instrument = str(metrics["instrument"])
            if app == "nba" and metrics.get("team"):
                snapshot.last_nba_team = str(metrics["team"])
            if app == "nba" and metrics.get("page"):
                snapshot.last_nba_page = str(metrics["page"])
            if app == "nba" and metrics.get("player"):
                snapshot.nba_workspace_player = str(metrics["player"])
            if app == "music" and not snapshot.last_song and metrics.get("song"):
                snapshot.last_song = str(metrics["song"])
            if app == "music" and metrics.get("focus"):
                snapshot.last_song_focus = str(metrics["focus"])
            if app == "music" and metrics.get("display_key"):
                snapshot.last_display_key = str(metrics["display_key"])
            if app == "music" and event_name == "song_added":
                _apply_music_edit_metrics(snapshot, metrics, event_name)
                snapshot.last_music_edit_label = "New song added"

        if last_opened is None or ts >= last_opened[2]:
            if not (app == "music" and event_name == "song_selected"):
                last_opened = (app, str(event.get("page") or ""), ts)

    if music_dir_line:
        snapshot.music_directory_primary = music_dir_line
    if inv_dir_line:
        snapshot.investment_directory_primary = inv_dir_line
    if bb_dir_line:
        snapshot.baseball_directory_primary = bb_dir_line
    from music_recording_identity import latest_recording_context
    snapshot.music_recording_context = latest_recording_context(events)

    if last_upload_ts:
        snapshot.last_music_upload_days_ago = _days_ago(last_upload_ts.date())
    if last_review_ts:
        snapshot.last_recording_review_days_ago = _days_ago(last_review_ts.date())
    if last_instrument_practice and snapshot.last_instrument:
        inst_ts = last_instrument_practice.get(snapshot.last_instrument)
        if inst_ts:
            snapshot.last_instrument_practice_days_ago = _days_ago(inst_ts.date())
    for song, count in music_edit_week.items():
        if count >= 2 and song not in music_practice_week:
            snapshot.music_overedited_song = song
            break

    if last_opened:
        snapshot.last_opened_app = last_opened[0]
        snapshot.last_opened_page = last_opened[1]

    current_states = load_current_states()
    ami_block = current_states.get("applied_intelligence") or {}
    if not str(ami_block.get("page") or "").strip():
        try:
            from suite_storage import load_current_state_for_app

            full_ami = load_current_state_for_app("applied_intelligence")
            if full_ami:
                current_states["applied_intelligence"] = full_ami
        except Exception:
            pass
    newest_state: tuple[str, str, str] | None = None
    for app_key, state in current_states.items():
        page = str(state.get("page") or "")
        metrics = state.get("metrics") or {}
        updated_at = str(state.get("updated_at") or "")
        if app_key == "music" and metrics.get("song"):
            snapshot.last_song = str(metrics["song"])
        if app_key == "music" and metrics.get("instrument"):
            snapshot.last_instrument = str(metrics["instrument"])
        if app_key == "applied_intelligence":
            if not page:
                full_session = metrics.get("full_session")
                if isinstance(full_session, dict):
                    page = str(full_session.get("view_mode") or full_session.get("page") or "")
            if page:
                snapshot.last_applied_intelligence_page = page
        if app_key == "future_lens" and metrics.get("project"):
            snapshot.future_project = str(metrics["project"])
        if updated_at and (newest_state is None or updated_at >= newest_state[2]):
            newest_state = (app_key, page, updated_at)
    if newest_state and newest_state[2] >= (last_opened[2].isoformat() if last_opened else ""):
        snapshot.last_opened_app = newest_state[0]
        snapshot.last_opened_page = newest_state[1]

    def _latest_days(app: str) -> int | None:
        times = by_app.get(app)
        if not times:
            return None
        return _days_ago(max(times).date())

    if snapshot.last_portfolio_check_days_ago is None:
        snapshot.last_portfolio_check_days_ago = _latest_days("investment")
    if snapshot.last_baseball_review_days_ago is None:
        snapshot.last_baseball_review_days_ago = _latest_days("baseball")
    if snapshot.last_nba_session_days_ago is None:
        snapshot.last_nba_session_days_ago = _latest_days("nba")
    if snapshot.last_applied_intelligence_days_ago is None:
        snapshot.last_applied_intelligence_days_ago = _latest_days("applied_intelligence")
    if snapshot.last_future_lens_days_ago is None:
        snapshot.last_future_lens_days_ago = _latest_days("future_lens")
    if snapshot.last_music_practice_days_ago is None:
        snapshot.last_music_practice_days_ago = _latest_days("music")

    snapshot.portfolio_checks_this_week = inv_health_week
    snapshot.baseball_reviews_this_week = snapshot.baseball_analyses_this_week
    snapshot.nba_sessions_this_week = snapshot.nba_analyses_this_week
    snapshot.applied_intelligence_sessions_this_week = snapshot.applied_lessons_completed_this_week
    snapshot.future_simulations_this_week = week_counts.get("future_lens", 0)

    snapshot.week_activity_by_app = {k: v for k, v in week_counts.items() if v > 0}

    if snapshot.last_song and (
        snapshot.music_verified_edits_this_week
        or snapshot.songs_practiced_this_week
        or snapshot.music_uploads_this_week
    ):
        snapshot.top_project_label = snapshot.last_song
    elif snapshot.future_project or snapshot.last_simulation_name:
        snapshot.top_project_label = snapshot.future_project or snapshot.last_simulation_name

    if snapshot.portfolio_checks_this_week or snapshot.investment_optimizer_runs_this_week:
        snapshot.top_research_area = "portfolio analysis"
    elif snapshot.baseball_analyses_this_week:
        snapshot.top_research_area = "baseball research"
    elif snapshot.nba_analyses_this_week:
        snapshot.top_research_area = "basketball analysis"

    pending = 0
    if (
        snapshot.last_music_upload_days_ago is not None
        and (
            snapshot.last_recording_review_days_ago is None
            or snapshot.last_recording_review_days_ago > snapshot.last_music_upload_days_ago
        )
    ):
        pending += 1
    if (
        snapshot.last_music_edit_days_ago is not None
        and snapshot.last_song
        and (
            snapshot.last_music_practice_days_ago is None
            or snapshot.last_music_practice_days_ago > snapshot.last_music_edit_days_ago
        )
    ):
        pending += 1
    if (
        snapshot.investment_last_holdings_update_days_ago is not None
        and (
            snapshot.last_portfolio_check_days_ago is None
            or snapshot.investment_last_holdings_update_days_ago
            < snapshot.last_portfolio_check_days_ago
        )
    ):
        pending += 1
    if (
        snapshot.investment_last_scenario_days_ago is not None
        and (
            snapshot.investment_last_rebalance_review_days_ago is None
            or snapshot.investment_last_scenario_days_ago
            < snapshot.investment_last_rebalance_review_days_ago
        )
    ):
        pending += 1
    snapshot.pending_review_count = pending


def load_activity_snapshot() -> ActivitySnapshot:
    snapshot = ActivitySnapshot(is_sunday_lineup_day=date.today().weekday() == 6)
    _import_sibling_fallback_events()
    _sync_disk_user_states_to_storage()
    _ingest_music_logs(snapshot)
    _ingest_suite_events(snapshot)
    _ingest_app_state_files(snapshot)
    # Authoritative meaningful resource facts override legacy global fallbacks
    # only after every old snapshot/log ingestion path has completed.
    from music_directory_context import apply_music_directory_context
    apply_music_directory_context(snapshot, load_all_events())
    return snapshot


def get_resume_item_count() -> int:
    return len(load_active_resume_items(limit=20))


def format_days_ago(days: int | None) -> str:
    if days is None:
        return "No activity yet"
    if days == 0:
        return "Today"
    if days == 1:
        return "Yesterday"
    return f"{days} days ago"


@dataclass(frozen=True)
class AppDirectoryCard:
    """Compact launch card: dynamic highlights + optional last-active hint."""

    highlights: tuple[str, ...]
    when: str | None


def _app_last_active_days(snapshot: ActivitySnapshot, app_key: str) -> int | None:
    return {
        "music": snapshot.last_music_practice_days_ago,
        "investment": snapshot.last_portfolio_check_days_ago,
        "baseball": snapshot.last_baseball_review_days_ago,
        "nba": snapshot.last_nba_session_days_ago,
        "applied_intelligence": snapshot.last_applied_intelligence_days_ago,
        "future_lens": snapshot.last_future_lens_days_ago,
    }.get(app_key)


def _labeled(label: str, value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        return ""
    return f"{label}: {cleaned}"


def get_app_directory_card(snapshot: ActivitySnapshot, app_key: str) -> AppDirectoryCard:
    """Scannable highlights for the App Directory — short labels, real values only."""
    lines: list[str] = []

    if app_key == "music":
        if snapshot.music_directory_primary:
            lines.append(snapshot.music_directory_primary)
        elif snapshot.last_music_edit_label and snapshot.last_song:
            artist_bit = f" — {snapshot.last_music_artist}" if snapshot.last_music_artist else ""
            lines.append(f"{snapshot.last_music_edit_label}: {snapshot.last_song}{artist_bit}")
        elif snapshot.last_song:
            lines.append(_labeled("Last song", snapshot.last_song))
        instrument = (snapshot.music_directory_instrument if snapshot.music_directory_primary
                      else snapshot.last_instrument)
        if instrument:
            lines.append(_labeled("Instrument", instrument))
        if snapshot.music_streak_days > 0:
            days_word = "day" if snapshot.music_streak_days == 1 else "days"
            lines.append(_labeled("Streak", f"{snapshot.music_streak_days} {days_word}"))
    elif app_key == "investment":
        # Long-term context, real portfolio and planning portfolio on separate lines.
        try:
            from meaningful_activity import investment_directory_lines

            lines.extend(investment_directory_lines(load_all_events()))
        except Exception:
            pass
        if lines:
            pass
        elif snapshot.investment_directory_primary:
            lines.append(snapshot.investment_directory_primary)
        elif snapshot.investment_portfolio_preset:
            lines.append(_labeled("Portfolio", snapshot.investment_portfolio_preset))
        elif snapshot.last_portfolio_review:
            lines.append(_labeled("Last review", snapshot.last_portfolio_review))
        if not any(line.startswith(("Real portfolio:", "Planning portfolio:")) for line in lines):
            if snapshot.last_investment_goal:
                lines.append(_labeled("Last goal", snapshot.last_investment_goal))
            if snapshot.last_investment_holdings_count > 0:
                lines.append(_labeled("Holdings", str(snapshot.last_investment_holdings_count)))
            if snapshot.last_investment_risk_profile:
                lines.append(_labeled("Risk profile", snapshot.last_investment_risk_profile))
    elif app_key == "baseball":
        if snapshot.baseball_directory_primary:
            lines.append(snapshot.baseball_directory_primary)
        elif snapshot.baseball_draft_workspace:
            lines.append(_labeled("Workspace", snapshot.baseball_draft_workspace))
        elif snapshot.baseball_active_page:
            lines.append(_labeled("Active page", snapshot.baseball_active_page))
        player = snapshot.last_baseball_player or snapshot.last_baseball_projection
        if player and not snapshot.baseball_draft_workspace:
            lines.append(_labeled("Last player", player))
        if snapshot.last_baseball_report:
            lines.append(_labeled("Last report", snapshot.last_baseball_report))
    elif app_key == "nba":
        if snapshot.last_nba_team:
            lines.append(_labeled("Team workspace", snapshot.last_nba_team))
        if snapshot.last_nba_page:
            lines.append(_labeled("Page", snapshot.last_nba_page))
        if snapshot.nba_workspace_player:
            lines.append(_labeled("Player focus", snapshot.nba_workspace_player))
    elif app_key == "applied_intelligence":
        # App Directory = general app entry. Specific Applied Math questions belong in Continue only.
        lesson = str(snapshot.last_applied_intelligence_lesson or "").strip()
        page = str(snapshot.last_applied_intelligence_page or "").strip()
        if lesson and len(lesson) <= 72 and "?" not in lesson:
            lines.append(_labeled("Last lesson", lesson))
        elif page and page != "Solve a Problem":
            lines.append(_labeled("Last page", page))
        elif snapshot.applied_intelligence_next_lesson:
            lines.append(_labeled("Next up", snapshot.applied_intelligence_next_lesson))
        elif page == "Solve a Problem":
            lines.append("Explore quantitative problem solving")
    elif app_key == "future_lens":
        identity_parts = [
            p
            for p in [
                snapshot.future_lens_skill or snapshot.last_simulation_name,
                snapshot.future_lens_area,
                snapshot.future_lens_domain,
            ]
            if p
        ]
        if identity_parts:
            lines.append(_labeled("Simulation focus", " · ".join(identity_parts[:2])))
        elif snapshot.future_project:
            lines.append(_labeled("Project", snapshot.future_project))
        sim = snapshot.last_simulation_name or snapshot.future_project
        if sim and not identity_parts:
            lines.append(_labeled("Last simulation", sim))
        if snapshot.future_lens_sim_year:
            lines.append(_labeled("Sim year", snapshot.future_lens_sim_year))

    lines = [line for line in lines if line]

    days = _app_last_active_days(snapshot, app_key)
    when = format_days_ago(days) if days is not None and lines else None

    if not lines:
        return AppDirectoryCard(highlights=("Ready to start.",), when=None)

    return AppDirectoryCard(highlights=tuple(lines[:3]), when=when)


def get_activity_rows(snapshot: ActivitySnapshot) -> list[dict[str, str]]:
    """Factual recent-activity rows for the Activity Summary section."""

    EMPTY_DETAILS: dict[str, str] = {
        "music": "No recent music practice detected",
        "investment": "No portfolio reviews detected",
        "baseball": "No baseball reports viewed yet",
        "nba": "No basketball sessions recorded yet",
        "applied_intelligence": "No activity recorded yet",
        "future_lens": "No simulations run yet",
    }

    def _detail(app: str, real: str) -> str:
        return real if real else EMPTY_DETAILS.get(app, "No activity recorded yet")

    rows = [
        {
            "App": "Music Practice Coach",
            "Last activity": format_days_ago(snapshot.last_music_practice_days_ago),
            "Details": _detail(
                "music",
                " · ".join(
                    p
                    for p in [
                        f"Last song: {snapshot.last_song}" if snapshot.last_song else "",
                        f"{snapshot.music_minutes_this_week:.0f} min this week"
                        if snapshot.music_minutes_this_week
                        else "",
                        f"{snapshot.music_streak_days}-day streak"
                        if snapshot.music_streak_days
                        else "",
                    ]
                    if p
                ),
            ),
        },
        {
            "App": "Investment Analytics",
            "Last activity": format_days_ago(snapshot.last_portfolio_check_days_ago),
            "Details": _detail(
                "investment",
                " · ".join(
                    p
                    for p in [
                        f"Goal: {snapshot.last_investment_goal}"
                        if snapshot.last_investment_goal
                        else "",
                        f"{snapshot.last_investment_holdings_count} holdings"
                        if snapshot.last_investment_holdings_count
                        else "",
                        snapshot.last_portfolio_review
                        or (
                            f"{snapshot.portfolio_checks_this_week} checks this week"
                            if snapshot.portfolio_checks_this_week
                            else ""
                        ),
                    ]
                    if p
                ),
            ),
        },
        {
            "App": "Baseball Analytics",
            "Last activity": format_days_ago(snapshot.last_baseball_review_days_ago),
            "Details": _detail(
                "baseball",
                " · ".join(
                    p
                    for p in [
                        f"Last player: {snapshot.last_baseball_player}"
                        if snapshot.last_baseball_player
                        else "",
                        f"Last report: {snapshot.last_baseball_report}" if snapshot.last_baseball_report else "",
                        f"Last projection: {snapshot.last_baseball_projection}"
                        if snapshot.last_baseball_projection
                        else "",
                    ]
                    if p
                ),
            ),
        },
        {
            "App": "Basketball Companion",
            "Last activity": format_days_ago(snapshot.last_nba_session_days_ago),
            "Details": _detail(
                "nba",
                " · ".join(
                    p
                    for p in [
                        f"Last team: {snapshot.last_nba_team}" if snapshot.last_nba_team else "",
                        f"Last page: {snapshot.last_nba_page}" if snapshot.last_nba_page else "",
                    ]
                    if p
                ),
            ),
        },
        {
            "App": "Applied Intelligence",
            "Last activity": format_days_ago(snapshot.last_applied_intelligence_days_ago),
            "Details": _detail(
                "applied_intelligence",
                " · ".join(
                    p
                    for p in [
                        f"Last opened: {snapshot.last_applied_intelligence_page}"
                        if snapshot.last_applied_intelligence_page
                        else "",
                        f"{snapshot.applied_intelligence_sessions_this_week} sessions this week"
                        if snapshot.applied_intelligence_sessions_this_week
                        else "",
                        f"Last analysis: {snapshot.last_applied_intelligence_analysis}"
                        if snapshot.last_applied_intelligence_analysis
                        else "",
                        snapshot.last_applied_intelligence_lesson
                        or snapshot.applied_intelligence_next_lesson,
                    ]
                    if p
                ),
            ),
        },
        {
            "App": "AI Future Simulator",
            "Last activity": format_days_ago(snapshot.last_future_lens_days_ago),
            "Details": _detail(
                "future_lens",
                snapshot.last_simulation_name or snapshot.future_project,
            ),
        },
    ]
    return rows
