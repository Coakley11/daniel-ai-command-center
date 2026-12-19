"""Navigation-only Checker card. No upload, account, scan or activity access."""
import html
import ipaddress
import os
from urllib.parse import urlsplit


def data_quality_app_url():
    """An administrator may connect an approved public HTTPS deployment later."""
    if os.getenv('DATA_QUALITY_LOCAL_DEV') == '1':
        return 'http://127.0.0.1:8501'
    value = (os.environ.get('SUITE_APP_URL_DATA_QUALITY') or os.environ.get('DATA_QUALITY_APP_URL', '')).strip()
    if not value:
        try:
            import streamlit as st
            value = str(st.secrets.get('suite_apps', {}).get('data_quality_url', '')).strip()
        except (FileNotFoundError, KeyError):
            pass
    try:
        parts = urlsplit(value)
        host = (parts.hostname or '').lower().rstrip('.')
        if (parts.scheme != 'https' or not host or parts.username is not None or parts.password is not None
                or parts.fragment or parts.port not in (None,443) or any(c.isspace() for c in value)):
            return ''
        try:
            if not ipaddress.ip_address(host).is_global:
                return ''
        except ValueError:
            if '.' not in host or host.endswith(('.localhost','.local','.internal')):
                return ''
    except ValueError:
        return ''
    return value


def description_html(app):
    return (f'<div class="cc-app-highlight">{html.escape(app.category)}</div>'
            f'<p class="cc-activity-detail">{html.escape(app.description)}</p>')


def launch_notice(url):
    return ('Hosting pending: the Checker has no approved Dev deployment yet, so Open is disabled until an approved deployment is connected.'
            if not url else 'Dev version. Sign in at the Checker separately; this link does not grant access to company records.')
