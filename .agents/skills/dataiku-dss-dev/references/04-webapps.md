# Webapps

- Target DSS version: 14
- Last verified: 2026-03-24
- Official source URLs:
  - https://developer.dataiku.com/latest/api-reference/python/webapps.html
  - https://developer.dataiku.com/latest/api-reference/python/projects.html
  - https://developer.dataiku.com/latest/tutorials/webapps/common/api/index.html
  - https://developer.dataiku.com/latest/tutorials/webapps/common/api-llm/index.html
  - https://developer.dataiku.com/latest/tutorials/webapps/common/resources/index.html
  - https://developer.dataiku.com/latest/tutorials/webapps/common/impersonation/index.html
  - https://developer.dataiku.com/latest/tutorials/webapps/gen-ai.html

## Methods used here

- `project.list_webapps()`
- `project.list_webapps(as_type='listitems'|'objects')`
- `DSSWebAppListItem.to_webapp()`
- `project.get_webapp(webapp_id)`
- `webapp.get_state()`
- `webapp.stop_backend()`
- `webapp.get_settings()`
- `settings.get_raw()`
- `settings.save()`
- `webapp.start_or_restart_backend()`
- `webapp.get_backend_client()`
- `backend_client.base_url`
- `backend_client.url_for_path(path)`
- `backend_client.session.get/post/...` (for headless API smoke and validation routes)
- `backend session` direct request patterns for GET/POST smoke (`/web-apps-backends/<project>/<webappId>/<route>`)

## Workflow

- v1 edits existing webapps only.
- Read raw settings first, then deep-merge a patch.
- Preserve unrelated keys when saving.
- Restart the backend after code/settings changes.
- Webapps are a separate app runtime in DSS and can be delivered in Standard, Bokeh, Dash, Streamlit, or FastAPI styles; keep edits generic to runtime settings and avoid runtime-type assumptions in skill actions.
- Stop the backend explicitly when required (documented API).
- Prefer backend smoke checks before browser automation.
- For API-style validation, use the generic backend call path with explicit method + payload, then use browser checks only when needed.

## API Notes from Tutorials

- Headless webapp APIs are available under `/web-apps-backends/<projectKey>/<webappId>/...`.
- `webapp.get_backend_client()` + `url_for_path(path)` is the expected way to build backend route URLs.
- Tutorials rely on `url_for_path` for GET and POST checks before moving to browser-level validation.
- Webapps with custom authentication may require authentication context or impersonation flow inside the webapp runtime.
- `WEBAPP_ID` used in API paths is the first eight characters before the underscore in the webapp URL.
- In Dataiku tutorials, LLM webapp query endpoint patterns typically use `POST /query` with `{"message": "..."}` payload.
- For Dash routes, many tutorials also document direct route access via `/public-webapps/<PROJECT_KEY>/<WEBAPP_ID>/<route>`.
- `dataiku.WebappImpersonationContext()` is available for runtime code only; this wrapper should generally avoid managing impersonation outside webapp code.

## Additional APIs from tutorial review

- `query parameters` for headless APIs should be tested before UI path:
  - expose backend GET/POST routes inside webapp Python
  - verify via `webapp.call_backend(..., method="GET"/"POST"/...)` first
- Resource access from webapp code (`get_session_headers`, `get_auth_info_from_browser_headers`) belongs to app runtime, not CLI orchestration.
- For agent-backed webapps, prefer `webapp.get_state` + `webapp.restart` then backend smoke before any code changes are propagated.
- Headless API calls are API-key authenticated unless your DSS auth mode allows alternative mechanisms.

## API-safe usage guidance for this skill

- Use the API-first verification path before UI checks:
  - `webapp.get_backend_client()` + `url_for_path("/query")`
  - `webapp.smoke` on a non-mutating route.
- Treat any non-empty route/body combinations as potentially risky; keep a dry-run diff first.
- Keep route-specific assumptions (e.g., `/query`, `/public-webapps`) in a local config override, not in hardcoded test logic.
- Avoid using undocumented webapp creation endpoints from external REST calls.

## Local summary

- The repository edits existing webapps as a first-class safety rule and relies on `get -> patch -> save -> restart -> smoke`.
- Backend/API smoke checks are preferred for acceptance because they are deterministic and do not depend on browser runtime.
- Webapp creation in this skill is guarded and uses explicit capability checks before attempting REST fallback calls.

## Offline execution mode

- In offline mode, apply this page to decide:
  - whether an operation is read-only, mutating, or requires dry-run,
  - which command path to use for smoke vs run,
  - and what rollback guidance to include.
- You can author route/path checks and payload patches locally and only call DSS when execution is explicitly requested.
- Browser checks are listed as optional and should stay out of the default acceptance plan.

## Internet refresh policy

- When to fetch:
  - New webapp runtimes, route conventions, or backend helper behavior are added in newer Dataiku releases.
- Why fetch:
  - Tutorials and API examples may gain new helper methods (`get_backend_client`, route docs) before wrapper behavior is stabilized.
- How:
  - Re-check official webapp reference and tutorials.
  - Update this file and webapp service docs with versioned notes.
  - Bump `Last verified` and validate against a test webapp before enabling non-dry-run flows.

## Note

- The backend smoke helper in this repo relies on the documented backend client object and its request URL/session helpers. Validate this against your DSS instance before relying on it in CI.
- `create` remains best-effort only because webapp creation is not directly documented as part of the public Python webapp object API in the v14 API reference.
