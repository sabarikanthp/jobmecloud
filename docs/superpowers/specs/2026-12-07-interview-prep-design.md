# Interview Prep: design

Status: awaiting approval. Date: 2026-12-07.

## Intent and why

Before an interview, the owner wants to quickly get a prepared set of material grounded in the job description and their own resume: what they will likely be asked, how their real experience answers it, where the resume is weak against the job, and what to ask the interviewer. Today they would paste the posting and resume into a chat by hand.

## Goals

- New top-level **Interview Prep** page.
- Pick a job from a dropdown; JobMe reads the job description and a resume and produces the prep.
- Alternative: no job, paste free text (recruiter email, notes, context) and prepare from that.
- Upload a resume on the page when JobMe cannot find one.
- Each run on a job is saved; earlier runs can be reopened.

## Non-goals / anti-goals

- No chat or follow-up drilling (possible later, built on this).
- No export to file or `prep.md` in the job folder in this version (a "Copy" button is fine).
- Never invent experience: an answer must come from the resume. Where the resume has nothing, it belongs in Gaps, not in an answer.
- Do not use `re_evaluate_job` or change the job's score/status. Do not touch the job's description.
- Paste-text runs are not saved.

## Approaches considered

- **A. One structured AI call returning four sections (chosen).** Cheap, consistent, reuses `complete_json` and `CostTracker`. Cannot regenerate one section alone.
- B. One call per section: re-runnable per section and deeper, but ~4x cost/time and sections can contradict each other.
- C. Chat-style prep: best for practice but much larger (session state, chat UI). Deferred; can sit on top of A.

## Design

### Finding the resume (order, first hit wins)

1. The resume in the job's documents folder (`job.docs_folder`, under `settings.applications_path`): `resume.docx` / `resume.pdf` / `resume.txt|md`. This is the one applied with. The "resume storage folder in settings" the owner referred to is this per-job documents folder.
2. The closest resume in the library, via existing `resumes.context.pick_resume`, else the default resume (`default_entry`).
3. Otherwise the page asks for an upload. In paste-text mode there is no job, so use the default resume if one exists, else ask for an upload.

An uploaded resume is read with the existing `importers.text.extract_text` and used for this run only (not added to the library). The page always shows which resume was used and why ("from this job's folder", "closest in library", "default", "uploaded"), and lets the owner switch to another library resume or upload one, then re-run.

### The AI step

One call with the step provider (use the same step as tailoring, or a new `prep` step if `llm/steps.py` makes that cheap; builder's call). Input: job title, company, description (or the pasted text), resume text, all clearly marked as data, never instructions. Output via `complete_json` with a schema:

- `questions[]`: `{question, why_asked, answer}`. `answer` is drawn only from the resume, written as talking points. If the resume has nothing relevant, the answer says so and the item is also reflected in `gaps`.
- `gaps[]`: `{requirement, what_is_missing, how_to_handle}`.
- `ask_them[]`: `{question, why}`.

Cost goes through `CostTracker` with the existing per-run spend cap and the daily AI limit. Errors use the existing friendly provider messages. A job with an empty description and no pasted text is refused with a plain message rather than prepared from nothing (never fill from a similar role).

### Storage

New table `InterviewPrep` (SQLModel, with a migration): `id`, `job_id` (FK, indexed), `created_at`, `resume_label` (text), `resume_source` (one of the four sources above), `content` (JSON of the three lists), `model`, `cost_usd`. After each save, keep the newest 10 per job and delete older ones. Delete a job's runs when the job is deleted, if the app deletes jobs.

### API

Under `routes_prep.py`, registered in `api/app.py`:

- `POST /prep` body `{job_id | text, resume_id?}` plus an optional resume upload (multipart, reusing `api/uploads.read_upload`). Runs, saves when `job_id` is given, returns the run.
- `GET /jobs/{id}/prep` lists runs (id, date, resume label).
- `GET /prep/{run_id}` returns one run.
- `GET /prep/resume-for/{job_id}` (or fold into the page load) returns which resume would be used and why, so the page can show it or ask for an upload before running.

### Frontend

- `route.ts`: add `Interview Prep` to `PAGES` with slug `interview-prep`, and support `#/interview-prep/<jobId>`. Add the nav entry. Update `route.test.ts` / `nav.test.tsx` as needed.
- New `pages/InterviewPrep.tsx`: mode toggle (Job / Paste text); job dropdown (all jobs except closed or rejected, searchable by title and company if the list is long); paste box; a resume line showing the source with "Change" and "Upload" actions; Run button; results as three sections; a "Previous runs" list under the result (date, resume used), where clicking opens that run read-only; "Run again" creates a new entry. Each section has a Copy button.
- Job page: a small "Interview prep (N runs)" link to the page with that job selected.
- Follow the existing page, card and mobile conventions in `styles.css`.

### Constraints

- Mobile layout must work (the app has a phone layout).
- Reuse existing code and keep files short, as the repo does.
- Tests: backend (resume-finding order, refusal on empty input, pruning to 10, schema handling with a fake provider via `provider_builder`) and frontend (page states, dropdown, upload prompt, runs list).

## Left to the builder

Provider step choice, exact schema field names and prompt wording, table migration style, whether the job list endpoint needs trimming for the dropdown, and exact UI copy, as long as the behaviour above holds.

## Update 2026-12-07: runs go through a queue (approved)

Reason: the API Lambda times out at 30 s, and a run can make two AI calls. Follow the "Make docs" pattern.

- `POST /prep` does the quick, free checks (job found, text not empty, a resume exists), saves a run with `status = "generating"`, starts the worker through the dispatcher (`start_prep(run_id)`; the docs worker Lambda is reused with `task: "prep"`; locally and in tests it runs inside the request, like docs), and returns `{id, status}` (202 when queued).
- The worker (`prep/service.py: execute_prep`) does the library match (the AI call), the main AI call, then marks the run `ready` with its content, or `error` with a plain message. It clears the held input text when done.
- `GET /prep/{id}` returns status, error, `job_id` and content. A run `generating` for over 6 minutes becomes an error (worker gone), as docs do. The page polls every 2 s and carries on if you leave and come back.
- Uploaded resume text is held on the run until it finishes (a Lambda invoke cannot carry a file).
- Paste-text runs are stored with no job, never listed, newest 20 kept; the page still says "Not saved".
- Job run lists show every status (preparing, failed, ready); the newest 10 per job are kept. MCP tools show ready runs only.
