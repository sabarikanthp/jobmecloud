---
name: jobme-features
description: Use when JobMeCloud is already running and the person wants to set up or use what is inside it - connecting an AI, adding a resume, telling the fit score about themselves, the daily ChatGPT report, scheduled searches, chatting with their jobs from Claude or ChatGPT - or asks "what now?" after installing.
---

# Set up the features in JobMeCloud

The site works and the person can sign in (if not, use `jobme-setup`). Guide them through the app until it finds and scores real jobs for them. They do the clicking in the browser; you explain, check, and help them write what goes in the boxes.

- One step at a time. Confirm what they see before going on.
- **Never ask them to paste a password, access key, API key or one-time code into this chat.** API keys go into the app's own fields.
- Read `.jobme-progress.md` if it exists (route, addresses, domain) and tick off stages there.
- Their resume and details are private. Help with them in the chat if they offer, but never save them into the repository.
- Guides with detail: `docs/using-jobme.md`, `docs/resumes.md`, `docs/check-a-job.md`, `docs/email-ingest.md`, `docs/claude-desktop.md`, `docs/chatgpt.md`.

The first time someone signs in, the app shows a setup guide with these steps in the same order. Its buttons say **Continue** or **Save and continue**. Afterwards each one is in **Settings**, where a section is closed until they press **Edit**, and the button is **Save**.

## 1. Connect an AI

**Add provider**, type **Claude (Anthropic)**, a name, paste the API key, **Save**, then **Test**. Then **Continue** (this picks sensible models). A failed test is usually a mistyped key or no credit on the AI account. Other OpenAI-compatible services work too, but need a Tavily or Brave search key for the app's own searches.

## 2. About you, including what the fit score should know

Name and email are required. Then the box **What the fit score should know about you**, one fact per line. This changes scores more than anything else, so interview them, one question at a time:

- Are you allowed to work in this country? Citizen, permanent resident, visa?
- Any security clearance, or able to get one?
- Licences or certifications employers ask for?
- Where can you work? Would you move? Travel?
- Degree, spoken languages, earliest start date, anything else postings often require?

Then give them the lines to paste, containing only what they told you.

## 3. Resume

**Upload a resume** (Word keeps their layout; PDF and text also work). They check what JobMe read, especially job titles and dates, and save. It needs at least one job. This master copy is the only source of facts for tailored documents, so a fix here matters. With more than one resume, press **Build context** (`docs/resumes.md`).

No resume yet? Help them write one from questions about their work, using only what they say.

## 4. What you're looking for

Only job titles are required, but results are as good as this page. Ask, then give them text for each box: job titles, **Your strengths**, locations and distance, work type, minimum pay, deal-breakers (the job is left out), warnings (shown but flagged), employers to exclude, and **Things not to claim** (skills they do not have). **Draft from your notes** can fill the form from a document.

## 5. The optional three

- **Employers to watch:** companies whose careers pages to check.
- **Import past jobs:** a spreadsheet of jobs already seen or applied to, so they are not suggested again.
- **Schedule and match cutoff:** jobs scoring at or above the cutoff (75) get a tailored resume and cover letter.

On the last screen, **Finish**. Press **Run my first search** only on the app-search route, after telling them it costs about $1 to $2.

## 6. See one real score

Ask for a job they are interested in. **Jobs**, **Check a job**, paste the text, **Check fit** (a cent or two). Read the score and reasons together. If something is wrong ("it says I lack clearance"), fix step 2 or 4 and press **Re-evaluate**. Repeat until the scores match their judgement. Do this before automating anything.

## 7. Make it run by itself

Set **Settings, Search limits and prices** first: spending limit per run $2, **Searches per run** about 6, **Applications per run** to taste.

### ChatGPT report route

Needs the report address from `jobme-setup`. Without one, go to `jobme-setup`'s `domain-and-email.md` first.

1. **Test the inbox.** From the spare Gmail they email the report address a few lines naming one real role, its employer and direct link. After a minute, `uv run python scripts/reprocess_email.py --list` (with the AWS profile and region set) shows `started` then `done`, and **Today** says the last report came from email. Otherwise see the email section of `docs/troubleshooting.md`.
2. **Write the task.** Fill this in from their answers in steps 2 and 4 and give it to them:

```text
Every day at <time>, search the web for new job postings for me and email the results to <report address>
from my connected Gmail, with the whole report written in the body of the email. Send it; do not leave a draft.

I want: <titles>. Locations: <places and work type>. Minimum pay: <amount>.
About me: <strengths and facts>. Never suggest: <deal-breakers and excluded employers>.
Also check these employers' careers pages: <watchlist>.

For each role give: employer, exact title, the direct link to the posting on the employer's careers site
or job board (not a search page or tracking link), requisition id and pay if shown, one sentence why,
and a verdict: strong, recommend, consider, or skipped.
Only include postings that are open now. Do not invent links. If there is nothing new, say so.
```

3. **This one is yours:** in ChatGPT, send that as a message so it creates a scheduled task, then run it once. Check the email **arrived in JobMe**, not only that ChatGPT says so. ChatGPT can send it on its own each day; if it only drafts or asks for approval, check that the task says to send and that the Gmail connection is allowed to send without asking.
4. Leave scheduled web search **off** so only the report drives runs.

### App-search route

**Settings, Schedule and match cutoff, Edit:** tick days, add a time, then press **Turn on** under Automatic search. **Save** alone does not turn it on. Work out the monthly cost with them (runs per month times $1 to $2) and confirm.

## 8. Chat with your jobs (optional)

Ask which they use. Start with **Read only**.

- **Claude Desktop:** **Settings, Claude access**, create a key, **Copy Claude Desktop settings**, paste into Claude Desktop's config file, restart it (`docs/claude-desktop.md`). The key stays in that file; you do not need to see it.
- **ChatGPT, or Claude on web or phone:** needs their own address (`jobs.<domain>`); add the connector with `https://<address>/api/mcp` and approve (`docs/chatgpt.md`).

## 9. Daily use

Show them, briefly: **Today** (new matches and documents ready to apply), **Jobs** (change status; **Mark applied** sets a follow-up), **Follow-ups**, **Interview Prep**, **Dashboard**. The site works on a phone. Remind them to read any tailored resume before sending it, and check "Gaps to check".
