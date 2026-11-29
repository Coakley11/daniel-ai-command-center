"""
Daniel Cohen AI Command Center — personal dashboard for the Daniel AI Suite.

Sections (each with a unique purpose):
  1. Coach Insights — what should I do next? (recommendations only)
  2. Activity Summary — what did I do recently? (facts only)
  3. App Directory — launch apps (navigation only)

Run: streamlit run ai_command_center.py
"""

from __future__ import annotations

# SECURITY (2026-11-23): first, before any app module. After an in-place Streamlit Cloud pull the process can
# still hold the previous release's auth modules; this loads the current ones (see suite_security_module_refresh).
try:
    import suite_security_module_refresh as _suite_security_module_refresh

    _suite_security_module_refresh.refresh_pre_fix_modules()
except Exception:  # never block start-up
    pass


from suite_brand_assets import brand_asset_path, brand_data_uri

import html
import json
from datetime import datetime
from typing import Any

import streamlit as st

from activity_models import ActivityFeedItem
from activity_feed import build_activity_dashboard
from activity_time import format_activity_display_time
from activity_store import (
    ActivitySnapshot,
    get_app_directory_card,
    get_weekly_summary,
    load_activity_snapshot,
    load_all_events,
)
from app_branding import app_brand_html, app_logo_data_uri, build_app_themes, uses_official_logo
from app_registry import APP_DEFINITIONS, AppStatus, get_app_url, verify_connections
from app_urls import BUILD_VERSION, HOMEPAGE_DEV_URL, HOMEPAGE_PRODUCTION_URL
from coach_engine import CoachInsight, generate_coach_insights
from continue_dashboard import ContinueCard, continue_cards_for_snapshot, recently_used_apps
from ami_recent_dashboard import RecentAmiQuestion, load_recent_ami_questions
from project_intelligence import generate_cross_app_insights, weekly_accomplishment_lines
from suite_deploy_marker import (
    DEPLOY_COMMITS_INCLUDED,
    GIT_BRANCH,
    GIT_COMMIT_SHORT,
    SUITE_BUILD_LABEL,
    WORKFLOW_DIAGNOSTICS_LIVE,
)

APP_THEMES: dict[str, dict[str, str]] = build_app_themes()

STATUS_STYLES: dict[AppStatus, dict[str, str]] = {
    "Active": {"bg": "#dcfce7", "text": "#166534", "border": "#86efac"},
    "Prototype": {"bg": "#dbeafe", "text": "#1e40af", "border": "#93c5fd"},
    "Needs Connection": {"bg": "#fef9c3", "text": "#854d0e", "border": "#fde047"},
    "Coming Soon": {"bg": "#f1f5f9", "text": "#475569", "border": "#cbd5e1"},
}

SECTION_ICONS = {
    "coach": "💡",
    "feed": "🕐",
    "weekly": "📅",
    "apps": "📱",
    "continue": "⏯",
    "ami": "🧠",
}

CC_DEV_MODE_KEY = "cc_developer_mode"

st.set_page_config(
    page_title="Daniel Cohen AI Command Center",
    page_icon=str(brand_asset_path("command_emblem_96")),
    layout="wide",
    initial_sidebar_state="expanded",
)

if hasattr(st, "logo"):
    st.logo(str(brand_asset_path("command_emblem_256")), size="large", icon_image=str(brand_asset_path("command_emblem_96")))

try:
    from suite_workspace import (
        can_show_developer_tools,
        bootstrap_suite_workspace,
        get_active_workspace_id,
        is_admin_session,
        workspace_badge_html,
        workspace_label,
    )

    bootstrap_suite_workspace(st)
except ImportError:
    def workspace_badge_html(_workspace_id: str | None = None) -> str:  # type: ignore[misc]
        return "Profile: Daniel"

    def workspace_label(_workspace_id: str | None = None) -> str:  # type: ignore[misc]
        return "Daniel"

    def get_active_workspace_id(_st: Any | None = None) -> str:  # type: ignore[misc]
        return "daniel"

    def is_admin_session(*, st: Any | None = None) -> bool:  # type: ignore[misc]
        return False

    def can_show_developer_tools(*, st: Any | None = None) -> bool:  # type: ignore[misc]
        return False

try:
    from suite_app_shell import apply_suite_auth_gate

    apply_suite_auth_gate(st)
except Exception:
    pass

st.markdown(
    """
    <style>
    :root { --cc-text: #1e293b; --cc-muted: #64748b; }
    .stApp {
        background: linear-gradient(180deg, #fff7ed 0%, #f8fafc 18%, #f0f9ff 100%);
    }
    .block-container { padding-top: 1rem; padding-bottom: 2.5rem; max-width: min(96vw, 1400px); }
    #MainMenu, footer { visibility: hidden; }
    header[data-testid="stHeader"] { background: transparent; }

    .cc-hero {
        background: linear-gradient(180deg, #101e50 0%, #163777 50%, #204da5 100%);
        border-radius: 24px; padding: 2rem 2.2rem; margin-bottom: 1.5rem; color: white;
        box-shadow: 0 16px 40px rgba(16, 30, 80, 0.25);
    }
    .cc-hero-tag {
        display: inline-block; background: rgba(255,255,255,0.2);
        border: 1px solid rgba(255,255,255,0.35); border-radius: 999px;
        padding: 0.25rem 0.75rem; font-size: 0.78rem; font-weight: 600; margin-bottom: 0.75rem;
    }
    .cc-brand-wordmark { display:block; width:min(100%, 320px); height:auto; background:white; border-radius:12px; margin:0 0 1rem; }
    .cc-directory-brand { width:40px; height:40px; object-fit:contain; background:white; border-radius:8px; vertical-align:middle; margin-right:0.6rem; }
    .cc-logo-unavailable { font-size:0.75rem; color:inherit; }
    img[data-app-logo="music"] { background:#130b3a; }
    .cc-insight-logo { width:40px; height:40px; display:block; object-fit:contain; border-radius:8px; }
    .cc-section-logo { width:32px; height:32px; object-fit:contain; vertical-align:middle; border-radius:7px; margin-right:0.35rem; }
    .cc-continue-logo { width:28px; height:28px; object-fit:contain; vertical-align:middle; background:white; border-radius:6px; margin-right:0.4rem; }
    .cc-hero h1 { margin: 0 0 0.35rem 0; font-size: 2.1rem; font-weight: 800; letter-spacing: -0.02em; }
    .cc-hero p { margin: 0; font-size: 1rem; line-height: 1.55; opacity: 0.95; max-width: 720px; }

    .cc-section-title {
        font-size: 1.35rem; font-weight: 800; color: #1e293b;
        margin: 1.75rem 0 0.35rem 0;
    }
    .cc-section-sub { color: #64748b; font-size: 0.92rem; margin-bottom: 1rem; line-height: 1.5; }

    .cc-insight-card {
        background: white; border-radius: 16px; padding: 1rem 1.1rem;
        margin-bottom: 0.65rem; border-left: 5px solid;
        box-shadow: 0 4px 14px rgba(15, 23, 42, 0.06);
    }
    .cc-insight-icon { font-size: 1.5rem; margin-bottom: 0.25rem; }
    .cc-insight-text { color: #1e293b; font-size: 0.95rem; line-height: 1.5; margin: 0; }

    .cc-activity-card {
        border-radius: 16px; padding: 1rem 1.1rem; height: 100%;
        border: 1px solid; box-shadow: 0 4px 14px rgba(15, 23, 42, 0.05);
    }
    .cc-activity-icon { font-size: 1.75rem; margin-bottom: 0.35rem; }
    .cc-activity-name { font-size: 0.95rem; font-weight: 800; color: #1e293b; margin-bottom: 0.25rem; }
    .cc-activity-when { font-size: 0.82rem; font-weight: 600; margin-bottom: 0.35rem; }
    .cc-activity-detail { font-size: 0.84rem; color: #64748b; line-height: 1.45; margin: 0; }

    .cc-app-card {
        background: white; border-radius: 20px; padding: 1.25rem 1.3rem 0.35rem;
        height: 100%; min-height: 0; box-shadow: 0 8px 28px rgba(15, 23, 42, 0.08);
        border: 1px solid #e2e8f0; border-top-width: 4px;
        transition: box-shadow 0.15s ease, transform 0.15s ease;
    }
    .cc-app-card:hover {
        box-shadow: 0 12px 32px rgba(15, 23, 42, 0.12);
        transform: translateY(-2px);
    }
    .cc-app-top {
        display: flex; justify-content: space-between; align-items: flex-start;
        gap: 0.75rem; margin-bottom: 0.85rem;
    }
    .cc-app-icon-wrap {
        width: 4.25rem; height: 4.25rem; border-radius: 18px;
        display: flex; align-items: center; justify-content: center;
        font-size: 2.35rem; line-height: 1; flex-shrink: 0;
    }
    /* Product logo tile: the mark is its own dark tile, so no tinted frame around it. */
    .cc-app-icon-wrap.cc-app-logo-wrap {
        overflow: hidden; background: transparent !important;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.18);
    }
    .cc-app-logo { width: 100%; height: 100%; display: block; object-fit: contain; }
    .cc-app-when {
        font-size: 0.72rem; font-weight: 600; color: #94a3b8;
        text-align: right; padding-top: 0.15rem; white-space: nowrap;
    }
    .cc-status-badge {
        font-size: 0.65rem; font-weight: 700; text-transform: uppercase;
        letter-spacing: 0.04em; border-radius: 999px; padding: 0.2rem 0.55rem;
        border: 1px solid; white-space: nowrap;
    }
    .cc-app-name {
        font-size: 1.12rem; font-weight: 800; color: #0f172a;
        margin-bottom: 0.65rem; letter-spacing: -0.02em; line-height: 1.25;
    }
    .cc-app-highlights { display: flex; flex-direction: column; gap: 0.35rem; min-height: 3.2rem; }
    .cc-app-highlight {
        font-size: 0.88rem; font-weight: 600; color: #334155; line-height: 1.35;
        padding-left: 0.65rem; border-left: 3px solid;
    }
    .cc-app-highlight-label {
        font-weight: 600; color: #64748b;
    }
    .cc-app-ready {
        font-size: 0.88rem; font-weight: 500; color: #94a3b8; font-style: italic;
        padding-left: 0; border: none;
    }
    .cc-empty-box {
        background: white; border: 1px dashed #cbd5e1; border-radius: 16px;
        padding: 1.25rem 1.5rem; color: #64748b; font-size: 0.92rem; line-height: 1.5;
    }
    .cc-continue-card {
        background: white; border-radius: 16px; padding: 1rem 1.1rem; height: 100%;
        border: 1px solid #e2e8f0; box-shadow: 0 4px 14px rgba(15, 23, 42, 0.06);
    }
    .cc-continue-app { font-size: 0.72rem; font-weight: 700; text-transform: uppercase;
        letter-spacing: 0.05em; color: #64748b; margin-bottom: 0.25rem; }
    .cc-continue-title { font-size: 0.98rem; font-weight: 800; color: #1e293b; margin-bottom: 0.2rem; }
    .cc-continue-sub { font-size: 0.84rem; color: #64748b; line-height: 1.45; margin: 0 0 0.65rem 0; }
    .cc-feed-list { list-style: none; padding: 0; margin: 0; }
    .cc-feed-item {
        background: white; border-radius: 12px; padding: 0.75rem 1rem; margin-bottom: 0.5rem;
        border: 1px solid #e2e8f0; box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
        font-size: 0.9rem; color: #334155; line-height: 1.4;
    }
    .cc-feed-meta { font-size: 0.72rem; font-weight: 700; color: #94a3b8; text-transform: uppercase;
        letter-spacing: 0.04em; margin-bottom: 0.2rem; }
    .cc-feed-item-highlight {
        border-left: 4px solid #6366f1;
        background: linear-gradient(90deg, #eef2ff 0%, #ffffff 40%);
    }
    .cc-feed-item-rollup { font-style: normal; color: #475569; }
    .cc-feed-action {
        display: inline-block; margin-left: 0.55rem; font-size: 0.78rem; font-weight: 750;
        color: #4f46e5; text-decoration: none; white-space: nowrap;
    }
    .cc-feed-action:hover { text-decoration: underline; }
    .cc-today-work {
        background: linear-gradient(135deg, #f0fdf4 0%, #ecfdf5 50%, #ffffff 100%);
        border: 1px solid #bbf7d0; border-radius: 14px; padding: 0.85rem 1.1rem;
        margin-bottom: 1rem;
    }
    .cc-today-work-title {
        font-size: 0.72rem; font-weight: 800; text-transform: uppercase;
        letter-spacing: 0.06em; color: #15803d; margin-bottom: 0.45rem;
    }
    .cc-today-work-item {
        font-size: 0.92rem; color: #166534; font-weight: 600; line-height: 1.45;
        margin: 0.15rem 0;
    }
    .cc-feed-section-label {
        font-size: 0.78rem; font-weight: 800; text-transform: uppercase;
        letter-spacing: 0.05em; color: #64748b; margin: 1rem 0 0.45rem 0;
    }
    .cc-weekly-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 0.65rem; }
    .cc-weekly-stat {
        background: white; border-radius: 14px; padding: 0.85rem 1rem; border: 1px solid #e2e8f0;
        box-shadow: 0 2px 10px rgba(15, 23, 42, 0.05);
    }
    .cc-weekly-value { font-size: 1.35rem; font-weight: 800; color: #0f172a; line-height: 1.1; }
    .cc-weekly-label { font-size: 0.78rem; color: #64748b; margin-top: 0.15rem; }
    </style>
    """,
    unsafe_allow_html=True,
)


def _status_badge_html(status: AppStatus) -> str:
    style = STATUS_STYLES[status]
    return (
        f'<span class="cc-status-badge" style="background:{style["bg"]};'
        f'color:{style["text"]};border-color:{style["border"]};">{status}</span>'
    )


def _render_go_button(label: str, url: str, key: str) -> None:
    if label == "Continue":
        label = "→ Continue"
    cleaned = url.strip()
    if cleaned:
        try:
            st.link_button(label, cleaned, use_container_width=True, key=key)
        except TypeError:
            # Older Streamlit: link_button has no key= parameter
            st.link_button(label, cleaned, use_container_width=True)
    else:
        st.button(label, disabled=True, use_container_width=True, key=key)
        st.caption("Not connected")


def _render_unsafe_html(block: str) -> None:
    """Render HTML as one block (no newlines inside tags — Streamlit markdown-safe)."""
    st.markdown(block.strip(), unsafe_allow_html=True)


def _diagnostics_import_probe() -> tuple[bool, str]:
    try:
        from project_intelligence import (  # noqa: WPS433
            diagnose_baseball_continue,
            diagnose_continue_workflow_candidates,
        )

        _ = diagnose_baseball_continue, diagnose_continue_workflow_candidates
        return True, ""
    except Exception as exc:
        return False, str(exc)


def _render_deploy_banner() -> None:
    probe_ok, probe_err = _diagnostics_import_probe()
    includes = ", ".join(DEPLOY_COMMITS_INCLUDED)
    deploy_line = (
        f"**Deploy marker:** build `{SUITE_BUILD_LABEL}` · branch `{GIT_BRANCH}` · "
        f"commit `{GIT_COMMIT_SHORT}` · includes `{includes}`. "
        f"Use **[Dev homepage]({HOMEPAGE_DEV_URL})** (not Production/main) for event trace."
    )
    if WORKFLOW_DIAGNOSTICS_LIVE and probe_ok:
        st.success(f"**Event trace + workflow diagnostics live** — {deploy_line}")
    elif WORKFLOW_DIAGNOSTICS_LIVE:
        st.error(
            "**STALE DEPLOY detected** — the UI loaded but diagnostic modules are missing on the server mount. "
            f"{deploy_line} Streamlit error: `{probe_err}`"
        )
    else:
        st.info(deploy_line)


def _render_raw_baseball_events_table() -> None:
    from activity_event_trace import raw_baseball_events

    st.markdown("#### Developer: Latest 20 Baseball Events (raw store)")
    st.caption(
        "Straight from `load_all_events()` — no Continue filtering, ranking, or suppression. "
        "`resume_key` is inferred from metrics when not stored on the row."
    )
    rows = raw_baseball_events(limit=20)
    if rows:
        st.dataframe(rows, use_container_width=True, hide_index=True)
    else:
        st.caption("No baseball events in the loaded store yet.")


def _render_draft_activity_read_debug(st: Any) -> None:
    try:
        from activity_diagnostics import build_draft_activity_read_diagnostics

        diag = build_draft_activity_read_diagnostics(st)
    except Exception as exc:
        st.warning(f"Draft activity read diagnostics unavailable: {exc}")
        return
    with st.expander("Dev: Draft activity read (Command Center)", expanded=False):
        st.caption(
            f"Build `{SUITE_BUILD_LABEL}` · commit `{GIT_COMMIT_SHORT}` (need f72abdd+). "
            "Compare namespace fields to Baseball write panel."
        )
        st.json(diag)


def _render_workflow_diagnostics_table(snapshot: ActivitySnapshot) -> None:
    try:
        from project_intelligence import diagnose_continue_workflow_candidates

        wf_rows = diagnose_continue_workflow_candidates(snapshot, display_limit=10, continue_limit=6)
        if wf_rows:
            st.dataframe(wf_rows, use_container_width=True, hide_index=True)
        else:
            st.caption("No meaningful workflow events in the activity store yet.")
    except Exception as exc:
        st.error(f"Workflow candidate trace unavailable: {exc}")


def _render_hero(snapshot: ActivitySnapshot) -> None:
    from suite_parent_brand import render_suite_logo

    render_suite_logo(st, placement="hub")
    activity_tag = "Live activity" if snapshot.has_real_data else "Waiting for activity data"
    build_note = ""
    if can_show_developer_tools(st=st):
        build_note = f" Build {SUITE_BUILD_LABEL} ({GIT_COMMIT_SHORT}) ·"
    profile_tag = html.escape(workspace_badge_html(get_active_workspace_id(st)))
    st.markdown(
        f"""
        <div class="cc-hero">
            <img class="cc-brand-wordmark" src="{brand_data_uri('command_full')}" alt="Command Center logo">
            <div class="cc-hero-tag">👋 Welcome back · {profile_tag}</div>
            <h1>Daniel Cohen AI Command Center</h1>
            <p>Your cross-app activity dashboard — continue work, coach insights, and app launchers.{build_note} {activity_tag}.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_continue_section(snapshot: ActivitySnapshot, cards: list[ContinueCard]) -> None:
    st.markdown(
        f'<div class="cc-section-title">{SECTION_ICONS["continue"]} Continue where you left off</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="cc-section-sub">Active projects inferred from your work — edits, reviews, and analyses waiting for the next step.</div>',
        unsafe_allow_html=True,
    )

    if snapshot.last_opened_app:
        app_name = next(
            (a.name for a in APP_DEFINITIONS if a.key == snapshot.last_opened_app),
            snapshot.last_opened_app,
        )
        page_bit = f" · {snapshot.last_opened_page}" if snapshot.last_opened_page else ""
        st.caption(f"Last opened: **{app_name}**{page_bit}")

    recent = recently_used_apps(limit=4)
    if recent:
        chips = " · ".join(name for _, name, _ in recent)
        st.caption(f"Recently used: {chips}")

    if not cards:
        st.markdown(
            '<div class="cc-empty-box">No saved continue items yet. As you use the suite apps, '
            "your current songs, analyses, and simulations will appear here.</div>",
            unsafe_allow_html=True,
        )
        return

    for group_start in (0, 3):
        chunk = cards[group_start : group_start + 3]
        if not chunk:
            break
        cols = st.columns(3, gap="medium")
        for idx, card in enumerate(chunk):
            theme = APP_THEMES.get(card.app_key, {"accent": "#6366f1", "emoji": card.emoji})
            with cols[idx]:
                brand = app_brand_html(card.app_key, "cc-continue-logo", fallback_icon=card.emoji)
                sub = (
                    f'<p class="cc-continue-sub" style="white-space:pre-line">{html.escape(card.subtitle)}</p>'
                    if card.subtitle
                    else ""
                )
                _render_unsafe_html(
                    f'<div class="cc-continue-card" style="border-left:4px solid {theme["accent"]};">'
                    f'<div class="cc-continue-app">{brand}{html.escape(card.app_name)}</div>'
                    f'<div class="cc-continue-title">'
                    f"{html.escape(card.title)}</div>{sub}</div>"
                )
                btn_label = getattr(card, "button_label", None) or "Continue"
                _render_go_button(btn_label, card.action_url, f"continue_{card.app_key}_{idx}_{group_start}")


def _render_practice_log_continue_debug(cards: list[ContinueCard]) -> None:
    from suite_deep_links import merge_handoff_metrics_from_action_url
    from suite_storage import load_active_resume_items

    practice_cards = [c for c in cards if c.title == "Music Practice Log Analysis"]
    resume_items = [
        item
        for item in load_active_resume_items(limit=40)
        if str(getattr(item, "item_key", "") or "").startswith("ai:practice_log_analysis:")
    ]
    with st.expander("Dev: Practice Log Analysis Continue card", expanded=False):
        if not practice_cards and not resume_items:
            st.caption("No Music Practice Log Analysis card in the current Continue set.")
            return
        card = practice_cards[0] if practice_cards else None
        item = resume_items[0] if resume_items else None
        metrics: dict[str, Any] = {}
        if item is not None:
            try:
                from suite_deep_links import resume_metrics_from_item_key

                _, metrics = resume_metrics_from_item_key(item.app, item.item_key, subtitle=item.subtitle)
                metrics = merge_handoff_metrics_from_action_url(metrics, str(item.action_url or ""))
            except Exception:
                metrics = {}
        st.text(f"displayed title: {(card.title if card else item.title if item else '')}")
        st.text(f"displayed subtitle: {(card.subtitle if card else item.subtitle if item else '')}")
        st.text(f"displayed analysis_run_id: {metrics.get('analysis_run_id') or ''}")
        st.text(f"displayed generated_at: {metrics.get('report_generated_at') or metrics.get('activity_sort_at') or ''}")
        st.text(f"source table/record id: {getattr(item, 'item_key', '') if item else 'continue_card_merge'}")
        st.text(f"action_url: {(card.action_url if card else item.action_url if item else '')}")
        ami_insight = metrics.get("ami_insight") or ""
        if not ami_insight and (card or item):
            url = (card.action_url if card else item.action_url if item else "")
            try:
                from urllib.parse import parse_qs, urlparse

                qs = parse_qs(urlparse(str(url)).query)
                ami_insight = str((qs.get("suite_ami_insight") or [""])[0] or "")
            except Exception:
                ami_insight = ""
        st.text(f"context/insight id: {ami_insight or metrics.get('analysis_run_id') or ''}")
        st.text(f"updated_at: {getattr(item, 'updated_at', '') if item else ''}")
        st.text(f"created_at: n/a (resume items track updated_at only)")
        st.text(
            f"sort key: max(updated_at, report_generated_at, activity_sort_at) "
            f"→ {metrics.get('activity_sort_at') or metrics.get('report_generated_at') or getattr(item, 'updated_at', '')}"
        )


def _render_recent_ami_questions(questions: list[RecentAmiQuestion]) -> None:
    st.markdown(
        f'<div class="cc-section-title">{app_brand_html("applied_intelligence", "cc-section-logo", fallback_icon=SECTION_ICONS["ami"])} '
        "Recent AMI Questions</div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="cc-section-sub">Your last analytical questions across Baseball, Music, Investment, and more — reopen the full analysis without changing today\'s workspace.</div>',
        unsafe_allow_html=True,
    )
    if not questions:
        st.markdown(
            '<div class="cc-empty-box">No AMI questions yet. Ask a coach question in any suite app and it will appear here.</div>',
            unsafe_allow_html=True,
        )
        return

    for idx, item in enumerate(questions, start=1):
        meta_bits = [html.escape(item.source_label)]
        if item.display_time:
            meta_bits.append(html.escape(item.display_time))
        meta_line = " · ".join(meta_bits)
        _render_unsafe_html(
            f'<div class="cc-continue-card" style="border-left:4px solid #6366f1;margin-bottom:0.75rem;">'
            f'<div class="cc-continue-app">{idx}. {meta_line}</div>'
            f'<div class="cc-continue-title">{html.escape(item.question)}</div></div>'
        )
        _render_go_button("Open full analysis", item.action_url, f"recent_ami_{idx}_{item.item_key[-8:]}")


def _render_coach_insights(insights: list[CoachInsight]) -> None:
    st.markdown(
        f'<div class="cc-section-title">{SECTION_ICONS["coach"]} Coach Insights</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="cc-section-sub">Personalized next steps based on your real activity — recommendations only.</div>',
        unsafe_allow_html=True,
    )
    if not insights:
        st.markdown(
            '<div class="cc-empty-box">No coach insights right now. '
            "As you use your apps, recommendations will appear here based on what you actually do.</div>",
            unsafe_allow_html=True,
        )
        return

    cols = st.columns(min(len(insights), 2), gap="medium")
    for col, insight in zip(cols, insights[:2]):
        with col:
            theme = APP_THEMES.get(insight.key, {"accent": "#6366f1", "emoji": insight.icon})
            st.markdown(
                f"""
                <div class="cc-insight-card" style="border-left-color:{theme['accent']};">
                    <div class="cc-insight-icon">{app_brand_html(insight.key, "cc-insight-logo", fallback_icon=insight.icon)}</div>
                    <p class="cc-insight-text">{html.escape(insight.message)}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

    for insight in insights[2:]:
        theme = APP_THEMES.get(insight.key, {"accent": "#6366f1", "emoji": insight.icon})
        st.markdown(
            f"""
            <div class="cc-insight-card" style="border-left-color:{theme['accent']};">
                <div class="cc-insight-icon">{app_brand_html(insight.key, "cc-insight-logo", fallback_icon=insight.icon)}</div>
                <p class="cc-insight-text">{html.escape(insight.message)}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )


def _render_feed_items(items: tuple[ActivityFeedItem, ...] | list[ActivityFeedItem], *, highlight: bool = False) -> str:
    if not items:
        return ""
    items_html = []
    for item in items:
        when = format_activity_display_time(item.timestamp)
        css_class = "cc-feed-item"
        if highlight or item.is_highlight:
            css_class += " cc-feed-item-highlight"
        if item.is_rollup:
            css_class += " cc-feed-item-rollup"
        action = ""
        if item.action_url:
            action = (
                f'<a class="cc-feed-action" href="{html.escape(item.action_url, quote=True)}" '
                'target="_self">Resume</a>'
            )
        items_html.append(
            f'<li class="{css_class}"><div class="cc-feed-meta">{html.escape(item.app_label)}'
            f'{f" · {html.escape(when)}" if when else ""}</div>{html.escape(item.message)}{action}</li>'
        )
    return f'<ul class="cc-feed-list">{"".join(items_html)}</ul>'


EMPTY_ACTIVITY_TEXT = (
    "No meaningful activity recorded yet. Your completed work across Daniel AI Suite will appear here."
)
EMPTY_WEEK_TEXT = (
    "No accomplishments recorded this week yet. Completed work across Daniel AI Suite will be summarized here."
)
LOAD_FAILED_TEXT = "We couldn't load your recent activity right now. Please refresh in a moment."


def _activity_load_status() -> dict[str, Any]:
    try:
        from suite_storage import LAST_EVENT_LOAD

        return dict(LAST_EVENT_LOAD)
    except Exception:
        return {"ok": True}


def _render_app_sections(sections: list, *, title: str) -> None:
    """Accomplishments grouped by app (Activity and Weekly Summary share this layout)."""
    blocks = []
    for sec in sections:
        items = "".join(f'<div class="cc-today-work-item">· {html.escape(line)}</div>' for line in sec.lines)
        blocks.append(
            f'<div class="cc-today-work-app" style="margin-top:0.45rem;font-weight:700;color:#334155;">'
            f"{html.escape(sec.title)}</div>{items}"
        )
    _render_unsafe_html(
        f'<div class="cc-today-work"><div class="cc-today-work-title">{html.escape(title)}</div>{"".join(blocks)}</div>'
    )


def _render_activity_diagnostics(status: dict[str, Any], *, label: str) -> None:
    """Admin-only: why Activity is empty (load failure vs no recorded events)."""
    if not can_show_developer_tools(st=st):
        return
    with st.expander(f"{label} diagnostics (admin)", expanded=False):
        st.json(status)


def _render_recent_activity_feed() -> None:
    st.markdown(
        f'<div class="cc-section-title">{SECTION_ICONS["feed"]} Activity</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="cc-section-sub">What meaningful work did you do today — grouped by app, '
        "not every button click.</div>",
        unsafe_allow_html=True,
    )

    from meaningful_activity import today_sections

    events = load_all_events()
    status = _activity_load_status()
    today = today_sections(events)
    if not today:
        text = EMPTY_ACTIVITY_TEXT if status.get("ok", True) else LOAD_FAILED_TEXT
        st.markdown(f'<div class="cc-empty-box">{html.escape(text)}</div>', unsafe_allow_html=True)
        _render_activity_diagnostics({**status, "events_loaded": len(events)}, label="Activity")
        return

    _render_app_sections(today, title="Today's Work")
    if not status.get("ok", True):
        st.caption("Some recent activity may be missing — please refresh in a moment.")

    dashboard = build_activity_dashboard(events)
    if dashboard.recent:
        st.markdown(
            '<div class="cc-section-sub" style="margin-top:0.8rem;">Recent meaningful activity</div>',
            unsafe_allow_html=True,
        )
        _render_unsafe_html(_render_feed_items(dashboard.recent))

    _render_activity_diagnostics({**status, "events_loaded": len(events)}, label="Activity")
    if can_show_developer_tools(st=st) and dashboard.feed_trace:
        with st.expander("Activity feed trace (dev)", expanded=False):
            st.json(dashboard.feed_trace)


def _render_cross_app_section(snapshot: ActivitySnapshot) -> None:
    """Suite-wide focus — cross-app patterns, not per-app navigation."""
    insights = generate_cross_app_insights(snapshot)
    if not insights:
        return
    st.markdown(
        '<div class="cc-section-title">🧭 Suite focus</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="cc-section-sub">How your week connects across apps — not a click count.</div>',
        unsafe_allow_html=True,
    )
    for item in insights:
        st.markdown(
            f'<div class="cc-insight-card" style="border-left-color:#0ea5e9;margin-bottom:0.5rem;">'
            f'<p class="cc-insight-text">{html.escape(item.message)}</p></div>',
            unsafe_allow_html=True,
        )


def _render_weekly_summary(snapshot: ActivitySnapshot) -> None:
    st.markdown(
        f'<div class="cc-section-title">{SECTION_ICONS["weekly"]} Weekly Summary</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="cc-section-sub">What you accomplished this week (since Monday) — meaningful work only.</div>',
        unsafe_allow_html=True,
    )

    from meaningful_activity import week_sections

    events = load_all_events()
    status = _activity_load_status()
    week = week_sections(events)
    if not week:
        text = EMPTY_WEEK_TEXT if status.get("ok", True) else LOAD_FAILED_TEXT
        st.markdown(f'<div class="cc-empty-box">{html.escape(text)}</div>', unsafe_allow_html=True)
        _render_activity_diagnostics({**status, "events_loaded": len(events)}, label="Weekly Summary")
        return
    _render_app_sections(week, title="This week")
    if not status.get("ok", True):
        st.caption("Some recent activity may be missing — please refresh in a moment.")


def _app_highlight_line_html(line: str, accent: str) -> str:
    if line == "Ready to start.":
        return f'<div class="cc-app-ready">{html.escape(line)}</div>'
    if ": " in line:
        label, value = line.split(": ", 1)
        return (
            f'<div class="cc-app-highlight" style="border-color:{accent};">'
            f'<span class="cc-app-highlight-label">{html.escape(label)}:</span> '
            f"{html.escape(value)}</div>"
        )
    return (
        f'<div class="cc-app-highlight" style="border-color:{accent};">{html.escape(line)}</div>'
    )


def _app_highlights_html(card_highlights: tuple[str, ...], accent: str) -> str:
    parts = [_app_highlight_line_html(line, accent) for line in card_highlights]
    return f'<div class="cc-app-highlights">{"".join(parts)}</div>'


def _build_app_card_html(app_key: str, snapshot: ActivitySnapshot) -> str:
    """Single-line HTML tree — avoids st.markdown newline/div parsing bugs."""
    app = next(a for a in APP_DEFINITIONS if a.key == app_key)
    theme = APP_THEMES[app.key]
    accent = theme["accent"]
    card = get_app_directory_card(snapshot, app.key)
    details = _app_highlights_html(card.highlights, accent)
    if app_key == "robotics":
        from robotics_directory import description_html
        details = description_html(app)
    elif app_key == "data_quality":
        from data_quality_directory import description_html
        details = description_html(app)

    if card.when:
        top_right = f'<div class="cc-app-when" style="color:{accent};">{html.escape(card.when)}</div>'
    elif app.status != "Active":
        top_right = _status_badge_html(app.status)
    else:
        top_right = ""

    logo = app_logo_data_uri(app.key)
    if logo:
        icon_html = (
            '<div class="cc-app-icon-wrap cc-app-logo-wrap">'
            f'<img class="cc-app-logo" src="{logo}" alt="{html.escape(app.name)} logo" data-app-logo="{app.key}"></div>'
        )
    elif uses_official_logo(app.key):
        icon_html = app_brand_html(app.key, "cc-app-logo")
    else:
        icon_html = (
            f'<div class="cc-app-icon-wrap" style="background:{theme["bg"]};border:1px solid {theme["border"]};">'
            f"{theme['emoji']}</div>"
        )

    return (
        f'<div class="cc-app-card" style="border-top-color:{accent};">'
        f'<div class="cc-app-top">'
        f"{icon_html}"
        f"{top_right}</div>"
        f'<div class="cc-app-name">{html.escape(app.name)}</div>'
        f"{details}"
        f"</div>"
    )


def _render_app_card(app_key: str, snapshot: ActivitySnapshot) -> None:
    app = next(a for a in APP_DEFINITIONS if a.key == app_key)
    if app_key == "music":
        try:
            from music_command_center_dashboard import active_workspace_id
            from suite_deep_links import build_music_workstream_url

            url = build_music_workstream_url("picker", workspace_id=active_workspace_id())
        except ImportError:
            url = get_app_url(app.key, workspace_id=get_active_workspace_id(st))
    else:
        url = get_app_url(app.key, workspace_id=get_active_workspace_id(st))
    _render_unsafe_html(_build_app_card_html(app_key, snapshot))
    _render_go_button("Open workspace" if app_key == "music" else "Open", url, f"app_{app.key}")
    if app_key == "robotics":
        from robotics_directory import launch_notice
        if notice := launch_notice(url):
            st.caption(notice)
    elif app_key == "data_quality":
        from data_quality_directory import launch_notice
        st.caption(launch_notice(url))


def _render_app_directory(snapshot: ActivitySnapshot) -> None:
    st.markdown(
        f'<div class="cc-section-title">{SECTION_ICONS["apps"]} App Directory</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        f'<div class="cc-section-sub"><img class="cc-directory-brand" src="{app_logo_data_uri("command_center")}" alt="Command Center logo">Your apps at a glance — pick up where you left off or start fresh.</div>',
        unsafe_allow_html=True,
    )

    app_keys = [app.key for app in APP_DEFINITIONS]
    for offset in range(0, len(app_keys), 3):
        row_keys = app_keys[offset:offset + 3]
        cols = st.columns(3, gap="medium")
        for col, key in zip(cols, row_keys):
            with col:
                _render_app_card(key, snapshot)

    try:
        from music_command_center_dashboard import render_music_workstreams_section

        render_music_workstreams_section(st, snapshot)
    except ImportError:
        pass


@st.cache_data(ttl=300, show_spinner=False)
def _cached_connections():
    return verify_connections()


def _render_deployment_admin_panel(snapshot: ActivitySnapshot, connections) -> None:
    from activity_diagnostics import run_live_activity_diagnostics
    from activity_feed import APP_LABELS

    diag = run_live_activity_diagnostics()
    probe = diag.secrets_probe
    try:
        from suite_account import account_summary

        acct = account_summary()
        st.markdown("#### Unified account memory")
        st.markdown(
            f"| Field | Value |\n|---|---|\n"
            f"| **Account id** | `{acct['external_id']}` |\n"
            f"| **Storage user** | `{acct['user_id'][:36]}…` |\n"
            f"| **Sync mode** | **{acct['mode']}** |\n"
            f"| Display name | {html.escape(acct['display_name'])} |"
        )
    except Exception:
        pass
    st.markdown("#### Live activity diagnostics (Supabase ↔ Command Center)")
    if probe is not None:
        st.markdown(
            f"| Check | Result |\n|---|---|\n"
            f"| **`[suite_activity]` section found** | **{probe.suite_activity_section_found}** |\n"
            f"| **`supabase_url` found** | **{probe.supabase_url_found}** |\n"
            f"| **`supabase_key` found** | **{probe.supabase_key_found}** |\n"
            f"| Resolved source | `{probe.resolved_source}` |"
        )
        if probe.secrets_error:
            st.warning(probe.secrets_error)
    st.markdown(
        f"| Check | Result |\n|---|---|\n"
        f"| Deployment mode | `{diag.deployment_mode}` |\n"
        f"| **Supabase configured** | **{diag.cloud_storage_configured}** |\n"
        f"| **Supabase reachable** | **{diag.cloud_storage_reachable}** |\n"
        f"| Pipeline status | **{diag.failure_step}** |"
    )
    if diag.supabase_error:
        st.error(f"Supabase read error: {diag.supabase_error}")
    st.info(diag.recommendation)
    ws_ns = diag.workspace_namespace or {}
    if ws_ns:
        st.markdown("##### Workspace activity namespace (AMI / Ariel isolation)")
        st.code(json.dumps(ws_ns, indent=2), language="json")
        hint = str(ws_ns.get("namespace_mismatch_hint") or "").strip()
        if hint:
            st.warning(hint)
    try:
        from project_intelligence import diagnose_baseball_continue

        bb_diag = diagnose_baseball_continue(snapshot)
        st.markdown("##### Baseball Continue workflow trace")
        st.markdown(
            f"| Check | Value |\n|---|---|\n"
            f"| Trend events in store | {bb_diag.trend_events_in_store} |\n"
            f"| In top 6 Continue | {bb_diag.in_top_six} |\n"
            f"| Blocked reason | {bb_diag.blocked_reason or '—'} |"
        )
    except Exception as exc:
        st.warning(f"Baseball Continue trace unavailable: {exc}")
    st.divider()
    st.markdown("| App | Branch | Button URL | Live |")
    st.markdown("|---|---|---|---|")
    for conn in connections:
        live = "Yes" if conn.streamlit_live else "No"
        st.markdown(f"| {conn.name} | {conn.branch} | `{conn.open_url}` | {live} |")


with st.sidebar:
    try:
        from suite_app_shell import render_suite_sidebar_account_shell
        from suite_workspace import render_workspace_selector_sidebar

        render_suite_sidebar_account_shell(
            st,
            show_command_center_link=False,
            show_account_panel=False,
            command_center_divider=False,
        )
        render_workspace_selector_sidebar(st)
        try:
            from suite_workspace import can_show_developer_tools, render_workspace_ownership_diagnostics

            if can_show_developer_tools(st=st):
                render_workspace_ownership_diagnostics(st, sidebar=True)
        except ImportError:
            pass
        try:
            from suite_workspace import can_show_developer_tools

            if can_show_developer_tools(st=st):
                st.caption("Account & workspace details are on the homepage below the welcome banner.")
        except ImportError:
            pass
    except ImportError:
        try:
            from suite_account_settings import render_global_workspace_badge
            from suite_workspace import render_workspace_selector_sidebar

            render_global_workspace_badge(st)
            render_workspace_selector_sidebar(st)
            st.caption("Account & workspace details are on the homepage below the welcome banner.")
        except ImportError:
            try:
                from suite_workspace import render_workspace_selector_sidebar

                render_workspace_selector_sidebar(st)
            except ImportError:
                st.caption("Workspace profiles unavailable on this deploy.")
    st.divider()
    if is_admin_session(st=st):
        with st.expander("Advanced", expanded=False):
            st.toggle(
                "Developer Mode",
                key=CC_DEV_MODE_KEY,
                help="Shows raw baseball events and Continue workflow diagnostics.",
            )

snapshot = load_activity_snapshot()
insights = generate_coach_insights(snapshot)
continue_cards = continue_cards_for_snapshot(snapshot, limit=6)
try:
    from music_command_center_dashboard import merge_music_continue_cards

    continue_cards = merge_music_continue_cards(continue_cards, limit=6)
except ImportError:
    pass
recent_ami_questions = load_recent_ami_questions(limit=8)
connections = _cached_connections()

_render_hero(snapshot)
try:
    from suite_account_settings import render_account_workspace_access
    from suite_workspace import can_show_developer_tools

    render_account_workspace_access(st, for_homepage=True, sidebar=False)
except ImportError:
    pass
if can_show_developer_tools(st=st):
    _render_deploy_banner()
_render_continue_section(snapshot, continue_cards)
if can_show_developer_tools(st=st):
    _render_practice_log_continue_debug(continue_cards)
_render_recent_ami_questions(recent_ami_questions)
if can_show_developer_tools(st=st):
    _render_raw_baseball_events_table()
    _render_draft_activity_read_debug(st)
    with st.expander("Continue workflow candidates (top 10)", expanded=False):
        _render_workflow_diagnostics_table(snapshot)
_render_cross_app_section(snapshot)
_render_coach_insights(insights)
_render_recent_activity_feed()
_render_weekly_summary(snapshot)
_render_app_directory(snapshot)

if can_show_developer_tools(st=st):
    with st.expander("Deployment & link audit (admin)"):
        _render_deployment_admin_panel(snapshot, connections)

if can_show_developer_tools(st=st):
    st.caption(
        f"Daniel Cohen AI Command Center · {datetime.now().strftime('%B %d, %Y')} · "
        f"build {SUITE_BUILD_LABEL} · commit {GIT_COMMIT_SHORT} · branch {GIT_BRANCH}"
    )
else:
    st.caption(f"Daniel Cohen AI Command Center · {datetime.now().strftime('%B %d, %Y')}")
