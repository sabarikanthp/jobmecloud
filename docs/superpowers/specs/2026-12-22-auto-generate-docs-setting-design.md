# Setting to turn off automatic resume and cover letter generation

**Intent:** Let the user stop JobMe writing resumes and cover letters on its own after a search run (likely to save AI spend, or to write documents themselves).

**Goals:** One boolean setting, on by default, that skips the automatic document step. Exposed in the Settings UI.

**Non-goals:** Changing manual generation (job page, docs worker, Claude/MCP). No new caps or per-job overrides.

**Approaches:** (1) Set `max_applications_per_run` to 0: works today but is hidden and conflates two ideas. (2) New boolean setting checked in `_prepare_docs`: chosen. (3) Remove the step from the pipeline: loses the feature for everyone.

**Design:**
- `Settings.auto_generate_docs: bool = True` in `backend/jobmecloud/config/settings.py`.
- `_prepare_docs` in `agents/jobscout/pipeline.py` returns immediately when it is false: no AI calls, no errors, no jobs marked "prepared".
- `LimitsSection.tsx` (and the `Settings` type in `api.ts`): checkbox "Write resume and cover letter automatically after a search"; the application-cap field is disabled when off.
- Tests for on/off in the backend; `npm run build` for the frontend; update docs that describe automatic documents.
