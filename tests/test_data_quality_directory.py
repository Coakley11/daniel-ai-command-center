"""Navigation-only integration: no server, external calls, upload data or account writes."""
import ast
from dataclasses import asdict
import html
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch
import pytest
import app_registry
from app_branding import app_brand_html, app_icon, app_logo_data_uri, app_theme, build_app_themes, uses_official_logo
from data_quality_directory import data_quality_app_url, launch_notice

ROOT = Path(__file__).resolve().parents[1]

@pytest.fixture(autouse=True)
def clean_settings(monkeypatch):
    for key in ('DATA_QUALITY_LOCAL_DEV','SUITE_APP_URL_DATA_QUALITY','DATA_QUALITY_APP_URL','ROBOTICS_APP_URL','SUITE_APP_URL_ROBOTICS','ROBOTICS_LOCAL_DEV'):
        monkeypatch.delenv(key,raising=False)
    monkeypatch.setattr('streamlit.secrets',{})


def extracted(name,namespace):
    tree=ast.parse((ROOT/'ai_command_center.py').read_text(encoding='utf-8-sig'))
    node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
    node.decorator_list=[]
    exec(compile(ast.Module(body=[node],type_ignores=[]),'card-renderer','exec'),namespace)
    return namespace[name]


def test_existing_seven_apps_and_themes_are_unchanged():
    baseline=json.loads((ROOT/'tests/fixtures/data_quality_existing_apps.json').read_text())
    existing=[asdict(a) for a in app_registry.APP_DEFINITIONS if a.key!='data_quality']
    assert existing==baseline['apps']
    assert {a['key']:app_theme(a['key']) for a in existing}==baseline['themes']
    assert app_registry.APP_DEFINITIONS[-1].key=='data_quality'


def test_card_metadata_and_disabled_default():
    app=next(a for a in app_registry.APP_DEFINITIONS if a.key=='data_quality')
    assert app.description=='Review spreadsheets for data-quality problems, then clean, reconcile and analyse them. Company and project workspaces, statistical tests and modeling, AI evaluation, and a local-only radiology module.'
    assert app.name=='Daniel AI Data Quality Checker'
    assert app.status=='Needs Connection'
    assert app.github_url=='https://github.com/Coakley11/daniel-ai-data-quality-checker'
    assert app.streamlit_url==data_quality_app_url()==''
    assert app_registry.get_app_url('data_quality',workspace_id='ariel')==''
    assert app_icon('data_quality')=='\U0001f4cb'
    assert 'approved deployment' in launch_notice('')


@pytest.mark.parametrize('value', ['http://127.0.0.1:8501','https://localhost','https://127.0.0.2','https://[::1]','https://10.0.0.1','https://192.168.1.10','https://internal','https://files.local','https://user:password@checker.example.org','javascript:alert(1)','https://checker.example.org/#token','https://checker.example.org:bad','https://checker.example.org:8501'])
def test_public_url_rejects_local_private_and_malformed(monkeypatch,value):
    monkeypatch.setenv('SUITE_APP_URL_DATA_QUALITY',value)
    assert data_quality_app_url()==''
    assert app_registry.get_app_url('data_quality')==''


def test_approved_public_link_adds_no_workspace_or_auth_claim(monkeypatch):
    value='https://checker.example.org/'
    monkeypatch.setenv('SUITE_APP_URL_DATA_QUALITY',value)
    assert data_quality_app_url()==value
    assert app_registry.get_app_url('data_quality',workspace_id='ariel')==value
    assert 'separately' in launch_notice(value)


def test_card_builder_reuses_branding_and_requested_description():
    namespace={'APP_DEFINITIONS':app_registry.APP_DEFINITIONS,'APP_THEMES':build_app_themes(),'ActivitySnapshot':object,
        'get_app_directory_card':lambda *args:SimpleNamespace(when=None,highlights=()),
        '_app_highlights_html':lambda *args:'','_status_badge_html':lambda status:status,
        'app_logo_data_uri':app_logo_data_uri,'uses_official_logo':uses_official_logo,'app_brand_html':app_brand_html,'html':html}
    card=extracted('_build_app_card_html',namespace)('data_quality',object())
    assert 'cc-app-card' in card and 'cc-app-icon-wrap' in card
    assert 'Daniel AI Data Quality Checker' in card
    assert 'Review spreadsheets for data-quality problems' in card
    assert 'Business / Data Quality' in card
    assert 'Needs Connection' in card
    assert '#2563eb' in card
    assert app_logo_data_uri('data_quality') in card
    assert uses_official_logo('data_quality')


def test_missing_url_disables_real_open_control():
    st=SimpleNamespace(link_button=Mock(),button=Mock(),caption=Mock())
    extracted('_render_go_button',{'st':st})('Open','','app_data_quality')
    st.link_button.assert_not_called()
    assert st.button.call_args.kwargs['disabled'] is True


def test_directory_renders_all_eight_apps_in_original_order():
    class Column:
        def __enter__(self):return self
        def __exit__(self,*args):pass
    rendered=[]
    ns={'st':SimpleNamespace(markdown=Mock(),columns=lambda *args,**kwargs:[Column() for _ in range(3)]),
        'ActivitySnapshot':object,'SECTION_ICONS':{'apps':''},'app_logo_data_uri':app_logo_data_uri,
        'APP_DEFINITIONS':app_registry.APP_DEFINITIONS,'_render_app_card':lambda key,*args:rendered.append(key)}
    with patch.dict(sys.modules,{'music_command_center_dashboard':SimpleNamespace(render_music_workstreams_section=lambda *a:None)}):
        extracted('_render_app_directory',ns)(object())
    assert rendered==['music','investment','baseball','nba','applied_intelligence','future_lens','robotics','data_quality']


def test_actual_data_quality_action_stays_disabled_and_explains_why():
    st=SimpleNamespace(caption=Mock())
    go=Mock()
    ns={'APP_DEFINITIONS':app_registry.APP_DEFINITIONS,'ActivitySnapshot':object,'st':st,
        'get_app_url':app_registry.get_app_url,'get_active_workspace_id':lambda *args:'ariel',
        '_render_unsafe_html':Mock(),'_build_app_card_html':lambda *args:'card','_render_go_button':go}
    extracted('_render_app_card',ns)('data_quality',object())
    assert go.call_args.args==('Open','','app_data_quality')
    assert 'approved deployment' in st.caption.call_args.args[0]
    assert st.caption.call_args.args[0].startswith('Hosting pending')


def test_explicit_local_navigation(monkeypatch):
    monkeypatch.setenv("DATA_QUALITY_LOCAL_DEV","1")
    assert data_quality_app_url()=="http://127.0.0.1:8501"
    assert app_registry.get_app_url("data_quality")=="http://127.0.0.1:8501"
