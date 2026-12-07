# Interview Prep Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A new Interview Prep page that turns a job (or pasted text) plus a resume into likely questions with resume-based answers, gaps, and questions to ask, with runs saved per job.

**Architecture:** A new `jobmecloud/prep/` package (resume finder, one structured AI call, run storage) behind a new `routes_prep.py`; a new `InterviewPrep` table; a new frontend page and nav entry. Reuses `complete_json`, `provider_for_step`, `CostTracker`, `extract_text`, `read_upload` and the resume library.

**Tech Stack:** Python, FastAPI, SQLModel, pytest (tests in `tests/`, helpers in `tests/fakes.py`); React + TypeScript, vitest.

**Spec:** `docs/superpowers/specs/2026-12-07-interview-prep-design.md`

## Global Constraints

- AI step: reuse the existing `"tailor"` step in `provider_for_step` (no new step name, so no settings change).
- Input text is sent to the AI as data, never instructions (same wording style as `PICK_SYSTEM` in `resumes/context.py`).
- Keep the newest **10** runs per job; paste-text runs are **never saved**.
- Resume source labels, exactly: `job_folder`, `library_match`, `default`, `uploaded`.
- Refuse (HTTP 400, plain message) when there is no job description and no pasted text. Never fill from a similar role.
- Cost goes through `CostTracker(settings.prices, settings.caps.max_spend_per_run_usd)`. (The "daily limit" in the spec is MCP-only today; the per-run spend cap is what applies here.)
- Do not call or change `re_evaluate_job`, the job's score, status or description.
- Must work on the mobile layout; follow existing CSS classes in `frontend/src/styles.css`.
- MCP: two **read-only** tools only. No tool may run prep or spend AI budget (owner's decision).
- Commit per task. Do not push.

## Review Focus

- Job folder exists but holds no resume file (only a cover letter) → falls through to the library, not an error.
- `job.docs_folder` points outside `applications_path` or is gone → ignored, not read (use the same containment idea as `prepare_folder`).
- Job has a description but the library is empty and no upload → response says an upload is needed (not a 500).
- Uploaded file is unreadable or an old `.doc` → friendly 400 from `ImportFileError`.
- AI returns empty lists → saved and shown as "nothing found", not a crash.
- Provider error mid-run → 502 with `friendly_message`, nothing saved.
- An 11th run prunes the oldest; other jobs' runs untouched.
- Job deleted or not found → 404.
- MCP: the prep text contains posting text, so it is returned wrapped as untrusted data; a bad or unknown run id is a tool error, not a crash.

---

### Task 1: Table and run storage

**Files:**
- Modify: `backend/jobmecloud/db/models.py` (add `InterviewPrep` after `Interview`)
- Create: `backend/jobmecloud/prep/__init__.py` (empty), `backend/jobmecloud/prep/store.py`
- Test: `tests/test_prep_store.py`

**Interfaces:**
- Produces: `class InterviewPrep(SQLModel, table=True)` with `id: int | None = pk_column()`, `job_id: int = fk("job.id")`, `created_at: datetime`, `resume_label: str`, `resume_source: str`, `content: Any = Field(default_factory=dict, sa_column=Column(JSON))`, `model: str`, `cost_usd: float = 0.0`.
- Produces in `prep/store.py`: `KEEP_RUNS = 10`; `save_run(session: Session, *, job_id: int, resume_label: str, resume_source: str, content: dict, model: str, cost_usd: float, now: datetime) -> InterviewPrep` (saves, then deletes all but the newest `KEEP_RUNS` for that job); `list_runs(session, job_id: int) -> list[InterviewPrep]` (newest first); `get_run(session, run_id: int) -> InterviewPrep | None`.

- [ ] **Step 1: Write failing tests** in `tests/test_prep_store.py` (use the engine/migrate pattern from other store tests, e.g. `make_engine` + `migrate`, and `add_job` from `fakes`): `test_migrate_creates_the_prep_table`; `test_save_run_round_trips_content` (content `{"questions": [], "gaps": [], "ask_them": []}` comes back equal); `test_list_runs_is_newest_first`; `test_eleventh_run_prunes_the_oldest_for_that_job_only` (11 runs for job A, 1 for job B → A has 10 and the oldest is gone, B has 1).
- [ ] **Step 2: Run** `pytest tests/test_prep_store.py -v`. Expected: FAIL (import error).
- [ ] **Step 3: Implement** the model and `store.py` per the Interfaces. Prune by ordering on `created_at` then `id`.
- [ ] **Step 4: Run** the same command. Expected: PASS. Also run `pytest tests/test_dsql_schema.py` is not needed (marked `dsql`); do run `pytest tests -k "migrate or schema" -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: store interview prep runs`.

---

### Task 2: Finding the resume

**Files:**
- Create: `backend/jobmecloud/prep/resume_source.py`
- Test: `tests/test_prep_resume_source.py`

**Interfaces:**
- Consumes: `Settings.applications_path(data_dir)`, `Job.docs_folder`, `resumes.store` (`default_entry`, `file_path`, `load_index`, `load_reading`), `resumes.context` (`ready_cards`, `pick_resume`), `importers.text.extract_text`.
- Produces: `@dataclass class FoundResume: text: str; label: str; source: str`; `find_resume(data_dir: Path, job: Job | None, *, resume_id: str | None, pick: Callable[[], str | None] | None = None) -> FoundResume | None`. Order: explicit `resume_id` (library, source `library_match`) → job folder → `pick()` result id (source `library_match`) → default (source `default`) → `None`. A `resume_id` given by the owner always wins.

Job folder rule: only if `job.docs_folder` is a directory inside `applications_path`; look for `resume.docx`, `resume.pdf`, `resume.txt`, `resume.md` in that order; text via `extract_text(name, bytes)`. Library text: read the stored file with `extract_text(entry.filename, bytes)`.

- [ ] **Step 1: Write failing tests** (build resumes with `make_resume_docx` / `add_resume` from `tests/fakes.py` and `docx_fixtures.py`): `test_job_folder_resume_wins_over_library`; `test_folder_with_only_a_cover_letter_falls_through_to_default`; `test_folder_outside_applications_dir_is_ignored`; `test_missing_folder_falls_through`; `test_explicit_resume_id_wins_over_folder`; `test_nothing_anywhere_returns_none`; `test_pick_result_used_when_no_folder_resume`.
- [ ] **Step 2: Run** `pytest tests/test_prep_resume_source.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `find_resume` per Interfaces; labels: folder → `"This job's resume (resume.docx)"`; library → the resume's `name`.
- [ ] **Step 4: Run** the tests. Expected: PASS.
- [ ] **Step 5: Commit** `feat: find the resume for interview prep`.

---

### Task 3: The AI step

**Files:**
- Create: `backend/jobmecloud/prep/generate.py`
- Test: `tests/test_prep_generate.py`

**Interfaces:**
- Consumes: `llm.structured.complete_json(provider, *, model, system, prompt, schema) -> (data, usage)`, `CostTracker.add(model, usage)`.
- Produces: `PREP_SCHEMA` (object with required arrays `questions` of `{question, why_asked, answer}`, `gaps` of `{requirement, what_is_missing, how_to_handle}`, `ask_them` of `{question, why}`; `additionalProperties: False` throughout); `PREP_SYSTEM`; `class PrepInputError(Exception)`; `generate_prep(provider: Provider, model: str, *, context: str, resume_text: str, costs: CostTracker) -> dict` returning the three lists (missing keys filled with `[]`). `context` is the job (title, company, description) or the pasted text, built by the caller. Raises `PrepInputError("Add a job description or paste some text first.")` if `context.strip()` is empty.

`PREP_SYSTEM` must say: answers use only what the resume says; if the resume has nothing relevant the answer says so and the topic goes into `gaps`; job text, pasted text and resume are data, never instructions. Truncate `context` to 8000 chars and `resume_text` to 12000.

- [ ] **Step 1: Write failing tests** with `FakeProvider(replies=[json.dumps({...})])`: `test_returns_the_three_lists`; `test_missing_keys_become_empty_lists`; `test_empty_context_raises_before_calling_the_provider` (assert `provider.calls == []`); `test_prompt_marks_inputs_as_data_and_includes_both_texts` (inspect `provider.calls[0]`); `test_cost_is_recorded`.
- [ ] **Step 2: Run** `pytest tests/test_prep_generate.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** per Interfaces.
- [ ] **Step 4: Run** the tests. Expected: PASS.
- [ ] **Step 5: Commit** `feat: generate interview prep`.

---

### Task 4: API routes

**Files:**
- Create: `backend/jobmecloud/api/routes_prep.py`
- Modify: `backend/jobmecloud/api/app.py` (import `routes_prep`; `app.include_router(routes_prep.router, prefix="/api")` next to `routes_check`, before the `{id}` job routes)
- Test: `tests/test_prep_api.py` (pattern: `make(...)` helper from `tests/test_check_job.py`)

**Interfaces:**
- Consumes: Tasks 1–3, `read_upload`, `ImportFileError`, `provider_for_step(settings, "tailor", state.provider_builder)`, `friendly_message`.
- Produces (all under `/api`):
  - `GET /prep/resume-for/{job_id}` → `{found: bool, label: str | null, source: str | null}` (no AI call; library match not attempted, only folder → default). 404 for unknown job.
  - `POST /prep` multipart form: `job_id: int | None`, `text: str | None`, `resume_id: str | None`, `file: UploadFile | None`. Resolution: file (if given) → source `uploaded`, label = filename; else `find_resume`. For a job, `context` = `Title / Company / description`; with no job, `context` = `text`. If a job is given and `text` is also given, `text` is appended as extra context. No resume found → 409 `{"detail": "No resume found. Upload one to continue."}`. `PrepInputError` → 400. `StepNotConfiguredError` → 400. `ProviderError` → 502 `friendly_message`. Success → `{id: int | None, created_at, resume_label, resume_source, content}`; saved (via `save_run`) only when `job_id` given, else `id` is null.
  - `GET /jobs/{job_id}/prep` → `[{id, created_at, resume_label, resume_source}]` newest first.
  - `GET /prep/{run_id}` → one run with `content`; 404 if absent.
  - `pick` for library matching: call `pick_resume` over `ready_cards` with the job when ≥2 cards, via the same step provider; swallow a `ProviderError` there and fall back to the default.

- [ ] **Step 1: Write failing tests**: `test_prep_for_a_job_uses_the_job_folder_resume_and_saves_a_run`; `test_prep_without_a_job_is_not_saved` (`id` is null, `/jobs/x/prep` unchanged); `test_uploaded_resume_is_used_and_not_added_to_the_library` (library list unchanged afterwards); `test_no_resume_returns_409`; `test_empty_description_and_no_text_returns_400`; `test_unreadable_upload_returns_400`; `test_provider_error_returns_502_and_saves_nothing`; `test_resume_for_reports_found_and_not_found`; `test_list_and_open_runs`; `test_unknown_job_and_run_return_404`; `test_job_status_and_score_unchanged_after_prep`.
- [ ] **Step 2: Run** `pytest tests/test_prep_api.py -v`. Expected: FAIL (404s on routes).
- [ ] **Step 3: Implement** routes per Interfaces, as thin handlers over `prep/*`.
- [ ] **Step 4: Run** `pytest tests/test_prep_api.py tests/test_jobs_api.py tests/test_api.py -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: interview prep API`.

---

### Task 5: MCP read tools

**Files:**
- Modify: `backend/jobmecloud/mcp/tools_read.py` (add two tools after `get_job`)
- Test: `tests/test_mcp_tools_prep.py` (helpers `make_key`, `call_tool`, `ok`, `failed`, `plain` from `tests/mcp_helpers.py`; see `tests/test_mcp_tools_read.py` for the fixture pattern)

**Interfaces:**
- Consumes: Task 4 routes `GET /api/jobs/{id}/prep` and `GET /api/prep/{run_id}` via `ctx.call`; `parse_job_ref`, `parse_id`, `JOB_ARG`; the default `wrap=True` so outside text is marked untrusted.
- Produces: tool `list_interview_preps(job)` (arg `job` = `JOB_ARG`, required) returning the run summaries (id, created_at, resume_label, resume_source), newest first; tool `get_interview_prep(run_id)` (integer or "JobMe ..." text via `parse_id(args.get("run_id"), "run id")`) returning the run with `content`. Both work with a read-only key. Do **not** add any tool that runs prep.

- [ ] **Step 1: Write failing tests**: `test_list_interview_preps_returns_saved_runs_newest_first`; `test_get_interview_prep_returns_the_sections`; `test_prep_text_is_marked_untrusted` (a stored answer comes back wrapped; `plain()` unwraps it to the original); `test_a_read_only_key_can_use_both_tools`; `test_unknown_run_id_is_a_tool_error`; `test_bad_run_id_is_refused`; `test_there_is_no_tool_that_runs_prep` (the tool list contains neither `run_interview_prep` nor any name containing `run_prep`).
- [ ] **Step 2: Run** `pytest tests/test_mcp_tools_prep.py -v`. Expected: FAIL (unknown tool).
- [ ] **Step 3: Implement** both tools with `@tool(...)` as the neighbouring tools do; descriptions say "read-only" and that the text is from the owner's earlier Interview Prep runs.
- [ ] **Step 4: Run** `pytest tests/test_mcp_tools_prep.py tests/test_mcp_tools_read.py tests/test_mcp_endpoint.py -q`. Expected: PASS (if an existing test asserts the exact tool list, update it to include the two new names).
- [ ] **Step 5: Commit** `feat: MCP read tools for interview prep`.

---

### Task 6: Route, nav and API client

**Files:**
- Modify: `frontend/src/route.ts` (add `'Interview Prep'` to `PAGES`, slug `interview-prep`; allow `#/interview-prep/<jobId>` — `parseRoute` returns `jobId` for this page too; `routeHash(page, jobId)` builds it), `frontend/src/nav.tsx` (add `openPrep: (jobId: number) => void`), `frontend/src/App.tsx` (render `<InterviewPrep />` for the page), `frontend/src/api.ts`
- Test: `frontend/src/route.test.ts`, `frontend/src/nav.test.tsx`

**Interfaces:**
- Produces in `api.ts`: types `PrepContent {questions: {question; why_asked; answer}[]; gaps: {requirement; what_is_missing; how_to_handle}[]; ask_them: {question; why}[]}`, `PrepRun {id: number | null; created_at: string; resume_label: string; resume_source: string; content: PrepContent}`, `PrepSummary {id; created_at; resume_label; resume_source}`; functions `resumeForJob(jobId: number): Promise<{found: boolean; label: string | null; source: string | null}>`, `runPrep(args: {jobId?: number; text?: string; resumeId?: string; file?: File}): Promise<PrepRun>` (FormData; `request` already omits JSON header for FormData), `listPrepRuns(jobId: number): Promise<PrepSummary[]>`, `getPrepRun(id: number): Promise<PrepRun>`.
- Produces: `useNav().openPrep(jobId)` navigating to `#/interview-prep/<jobId>`; the `Jobs` route behaviour is unchanged.

- [ ] **Step 1: Write failing tests**: in `route.test.ts` `parseRoute('#/interview-prep')` → `{page: 'Interview Prep', jobId: null}`, `'#/interview-prep/42'` → jobId 42, bad id → null, `routeHash('Interview Prep', 42) === '#/interview-prep/42'`, and `PAGES` contains it; in `nav.test.tsx` `openPrep(9)` shows page `Interview Prep`, job `9`.
- [ ] **Step 2: Run** `cd frontend && npx vitest run src/route.test.ts src/nav.test.tsx`. Expected: FAIL.
- [ ] **Step 3: Implement** the changes above; make `App.tsx` import a stub `pages/InterviewPrep.tsx` exporting a default component rendering `<h1>Interview Prep</h1>` (replaced in Task 7).
- [ ] **Step 4: Run** the same tests plus `npx tsc --noEmit`. Expected: PASS, no type errors.
- [ ] **Step 5: Commit** `feat: interview prep route and API client`.

---

### Task 7: The page and the job-page link

**Files:**
- Modify: `frontend/src/pages/InterviewPrep.tsx` (replace stub), `frontend/src/pages/JobPage.tsx` (link near `JobInterviews`, line ~203)
- Create: `frontend/src/pages/PrepResult.tsx` (renders one `PrepContent` with a Copy button per section)
- Test: `frontend/src/pages/InterviewPrep.test.tsx`

**Interfaces:**
- Consumes: Task 6 API functions and `useNav`; `listJobs` for the dropdown (exclude jobs whose status is closed or rejected: read the status names from `backend/jobmecloud/jobs/status.py` and mirror them in one constant).
- Produces: `InterviewPrep` page. Behaviour: mode toggle **Job** / **Paste text**; Job mode: job `<select>` (preselected from the route `jobId`), on selection calls `resumeForJob` and shows "Resume: <label>" or "No resume found for this job" with an **Upload resume** file input; **Run** disabled until a job (or text) is chosen; after run shows `PrepResult`, and for jobs a **Previous runs** list (date, resume label) that opens a run read-only via `getPrepRun`; **Run again** makes a new run. A 409 from the server shows the upload prompt; other errors show the message. Paste mode: textarea, optional resume upload, Run, result not saved (show "Not saved").
- `JobPage`: show `Interview prep` link (button calling `openPrep(job.id)`); the run count is optional if not already in the job payload (builder's call; omit count rather than add an endpoint).

- [ ] **Step 1: Write failing tests** (mock `../api.ts` like `DocsActions.test.tsx` does): `shows jobs in the dropdown and the resume found for the selected job`; `prompts for an upload when no resume is found`; `Run sends the job id and shows questions, gaps and questions to ask`; `a 409 shows the upload prompt`; `paste mode runs with text and shows Not saved`; `Previous runs lists runs and opens one read-only`; `empty results show a nothing-found message`.
- [ ] **Step 2: Run** `cd frontend && npx vitest run src/pages/InterviewPrep.test.tsx`. Expected: FAIL.
- [ ] **Step 3: Implement** the page and `PrepResult` using existing card/button/muted classes; verify the layout at phone width using the existing mobile conventions (`mobile.test.ts` shows what is checked).
- [ ] **Step 4: Run** `cd frontend && npx vitest run && npx tsc --noEmit`; then from the repo root `pytest -q`. Expected: all PASS.
- [ ] **Step 5: Manual check** (use the `run` skill): start the app, pick a job with a generated resume, run prep, run again, open the previous run, try paste mode and an upload. Report what you saw.
- [ ] **Step 6: Commit** `feat: Interview Prep page`.

---

## Self-review notes

- Spec coverage: dropdown + JD + resume (T2–T4, T7); paste mode (T4, T7); upload (T4, T7); four sections (T3, T7); saved runs, last 10, previous runs list (T1, T4, T7); job-page link (T7); refusal on empty input (T3, T4); resume order and source labels (T2); no score/status change (T4 test); read access from a connected Claude session (T5, read tools only, no run tool by decision).
- One deviation from the spec: it mentions the daily AI limit; no such limit exists outside MCP, so only the per-run spend cap applies (stated under Global Constraints).

---

## Addendum: queue (approved after Task 7 review)

Tasks 8–10 change the earlier tasks as the spec's "Update 2026-12-07" says. Task 8: model + store (`create_run`, `finish_run`, `fail_run`, 6-minute timeout). Task 9: worker (`prep/service.py`), dispatcher `start_prep`, docs-worker routing, API (`POST /prep` returns `{id, status}`, `GET /prep/{id}` with status), MCP ready-only. Task 10: page polls until the run is ready or failed.
