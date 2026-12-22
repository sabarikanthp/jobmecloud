# Auto-generate documents setting Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A setting that stops JobMe writing resumes and cover letters automatically after a search run.

**Architecture:** New boolean `auto_generate_docs` on `Settings` (default True); `_prepare_docs` returns early when false; checkbox in the Documents section of the settings UI. Manual generation is untouched.

**Tech Stack:** Python/pydantic/pytest (backend), React/TypeScript (frontend).

**Spec:** `docs/superpowers/specs/2026-12-22-auto-generate-docs-setting-design.md`

## Global Constraints

- Default is `True`, so existing installs and existing tests behave as before.
- When off: no AI calls, no run errors, no RunJob marked "prepared".
- Manual generation (`generate_with_lock`, job page, docs worker, MCP) must not read the setting.
- Deviation from spec: the checkbox goes in `DocumentsSection.tsx` (where cover letter tone lives), not `LimitsSection.tsx`; the cap field stays untouched.
- Frontend check is `npm run build` (CI runs `tsc -b`); stage files by name.

## Review Focus

- Old `settings.yaml` without the key loads as on (test in Task 1).
- Setting off with no default resume: no error either (covered by the early return before the resume check).
- Saving other settings sections must not reset the flag (they spread `...current`, so it is preserved; verify in the UI).

---

### Task 1: Backend setting and pipeline skip

**Files:**
- Modify: `backend/jobmecloud/config/settings.py` (add field after `cover_letter_tone`)
- Modify: `backend/jobmecloud/agents/jobscout/pipeline.py` (`_prepare_docs`, first line)
- Test: `tests/test_pipeline.py` (next to `test_run_no_docs_when_cap_is_zero`), `tests/test_settings.py` if it exists, otherwise the same file

**Interfaces:**
- Produces: `Settings.auto_generate_docs: bool = True`

- [ ] **Step 1: Write failing tests**
  - `test_run_no_docs_when_auto_generate_is_off`: `ready_profile`, set `s.auto_generate_docs = False`, save, run with `FakeProvider(replies=_two_matches())`; assert `(run.matched, run.prepared, run.errors) == (2, 0, [])`, `p.replies == []`, `len(p.calls) == 6`.
  - `test_old_settings_file_without_the_flag_loads_as_on`: write a `settings.yaml` lacking the key, `load_settings(data_dir).auto_generate_docs is True`.
- [ ] **Step 2: Run** `pytest tests/test_pipeline.py -k "auto_generate or old_settings" -v`. Expected: FAIL (attribute missing).
- [ ] **Step 3: Add** `auto_generate_docs: bool = True` to `Settings`, and `if not ctx.settings.auto_generate_docs: return` at the top of `_prepare_docs`.
- [ ] **Step 4: Run** `pytest tests -q`. Expected: all PASS.

### Task 2: Settings UI checkbox

**Files:**
- Modify: `frontend/src/sections/DocumentsSection.tsx`
- Modify: `frontend/src/api.ts` only if `Settings` is a closed type lacking an index signature (check; `cover_letter_tone` is read through it)
- Test: the DocumentsSection test file if one exists (find with Glob `frontend/src/**/Documents*.test.tsx`); otherwise `npm run build` only

**Interfaces:**
- Consumes: `Settings.auto_generate_docs` (boolean)

- [ ] **Step 1:** Add `auto: boolean` to `Snapshot`, state defaulting to true, loaded from `s.auto_generate_docs ?? true`, saved as `auto_generate_docs: auto` in `next`.
- [ ] **Step 2:** Render a checkbox with label "Write resume and cover letter automatically after a search" and help "Turn off to write them yourself from a job's page." Include it in the section summary, e.g. `Automatic documents: on/off`.
- [ ] **Step 3:** If a test file exists, add a test that toggling and saving sends `auto_generate_docs: false`.
- [ ] **Step 4: Run** `npm run build` in `frontend`. Expected: succeeds with no type errors (and tests pass if present).

### Task 3: Docs

**Files:**
- Modify: `docs/using-jobme.md`, `docs/resumes.md`, `README.md` (only where they describe documents being written automatically; find with Grep `automatic`)

- [ ] **Step 1:** Add one sentence at each such place: Settings, Documents, "Write resume and cover letter automatically" turns it off; documents can still be made from a job's page.
- [ ] **Step 2:** Commit only when the user asks.
