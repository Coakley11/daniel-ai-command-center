# Data Quality Checker — local App Directory draft

Status: local only, not deployed, not pushed. Based on remote Dev commit `c364955bf2bb72237388d46a351c1c01dbe39d94` fetched November 22, 2026. Branch: `integration/data-quality-checker` with no tracking upstream. The canonical Command Center checkout and its existing uncommitted changes were not modified.

## Prepared change

Adds an eighth App Directory entry after the existing seven. Uses the existing Home directory renderer, card CSS and parent Daniel AI Suite branding, with the approved Checker PNG and blue card theme. Existing approved app logos, navigation targets, activity/resume behavior and account/workspace logic remain unchanged.

Name: **Daniel AI Data Quality Checker**

Description: **Review spreadsheets for data-quality problems, then clean, reconcile and analyse them. Company and project workspaces, statistical tests and modeling, AI evaluation, and a local-only radiology module.**

Category: Business / Data Quality. Default status: Needs Connection. Open is disabled until an approved HTTPS deployment is explicitly configured. GitHub URL now points to the user-created private Coakley11/daniel-ai-data-quality-checker repository. No invented public URL or localhost production target is present.

Future connection setting: `SUITE_APP_URL_DATA_QUALITY` (or `DATA_QUALITY_APP_URL`), or `[suite_apps] data_quality_url` in Streamlit secrets. The value must be a public HTTPS URL with no embedded credentials/fragment or non-443 port. Local, private IP and internal hostnames are rejected. This is configuration validation, not a security or availability certification of a website. Leave unset for now.

The new link intentionally does not pass workspace/account identifiers, tokens, filenames, records or findings. Suite sign-in does not grant access to a separately hosted Checker. Shared SSO, company authorization, activity integration and retention policies are separate work. Workspace query parameters must never be treated as authentication.

The existing Connected Apps verifier only certifies Streamlit viewer URLs. Before connecting a different hosting domain, extend its health/status adapter for that approved host; do not label an unverified custom host Active. This draft does not change the other apps' verification logic.

## Validation

60 focused tests passed: all new card/URL tests, Robotics, Applied Intelligence branding, official logos, Music entry navigation, Baseball logo, workspace links, suite URL overrides, current brand rendering, parent suite logo and brand assets. A saved registry/theme snapshot from the base commit verifies that all seven prior entries retain their original fields, colors and order.

Command from this checkout:

```powershell
python -m pytest tests/test_data_quality_directory.py tests/test_robotics_directory.py tests/test_app_branding.py tests/test_app_directory_logos.py tests/test_music_directory_entry.py tests/test_baseball_app_directory_logo.py tests/test_app_directory_workspace_links.py tests/test_suite_app_url_overrides.py tests/test_current_brand_rendering.py tests/test_suite_parent_brand.py tests/test_suite_brand_assets.py -q -p no:cacheprovider --basetemp=.pytest-integration
```

Use a pytest base-temp folder inside this checkout in the restricted workspace. The first attempt used the system temporary directory and failed during fixture setup due to filesystem permissions; using the explicit project-local base-temp folder resolved all 60 setup errors. No application assertion failed in the successful run. These are focused integration tests, not the entire Command Center suite, and do not start a browser/server or use real spreadsheet records.

## Review and activation

Review this local branch/diff, the static preview in the parent integration folder and the parent `COMMAND_CENTER_INTEGRATION.md`. Before publication: approve Checker repository owner/name/visibility, hosting/data region, company privacy/security requirements and the final icon. Connect only a verified deployment after authentication/tenant protections and upload-handling review. Rebase against the then-current target branch before any approved merge. Nothing here publishes a repository, pushes a branch, deploys an app or creates paid services.

## Approved logo and local navigation update

The exact approved PNG is bundled in branding/logos/data_quality_official.png. DATA_QUALITY_LOCAL_DEV=1 explicitly enables a local-only link to http://127.0.0.1:8501. It is not a production URL. The isolated local Command Center preview is at port 8502, with no copied credentials. The original seven app definitions and navigation remain unchanged. Real Checker Suite sign-in and shared company membership require configuration and additional integration; links do not grant data access.

## Rebased onto current Dev (2026-11-28)

Branch `integration/data-quality-checker-dev` replays the original two commits (`ed036a4`, `c66d1ac`) on top of remote Dev `52c6e02` (the suite_sid / module-refresh security fixes). They applied without conflicts; the security module refresh still runs first in `ai_command_center.py`. With no approved Dev URL the card shows Open disabled with "Not connected" and the notice "Hosting pending: ...". Focused tests: the 11 integration modules above plus `test_security_module_refresh.py`, `test_security_suite_sid_disabled.py`, `test_suite_auth_browser.py` (74 passed). Not pushed or deployed.
