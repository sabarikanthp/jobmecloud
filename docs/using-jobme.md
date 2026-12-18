# Using JobMe day to day

What each page does, once JobMeCloud is [deployed](deploy.md) and the in-app setup guide is finished. To be walked through the setup with an AI assistant, open the project in Claude Code and type `/jobme-features`.

## Today

The latest run: new matches, documents **ready to apply**, matches without documents, postings that could not be read, anything that went wrong, and follow-ups due today. **Run now** starts a web search (it costs money, see [costs.md](costs.md)).

## Jobs

Every job you have seen.

- **Filter** by status, text, source, the date found, whether there is an open follow-up, and **Min match %** and **Max match %**. While either score limit is set, jobs without a score are hidden.
- **Activity** at the top charts how many jobs you applied to and how many rejections you recorded on each day, over 7 to 60 days (14 to start).
- **Change status** from the list, **Add a job** by hand, **Check a job** ([check-a-job.md](check-a-job.md)) or **Import** a spreadsheet.
- Jobs and pages are ordinary links, so you can open one in a new tab or bookmark it.

## A job's page

- **Status:** apply, skip with a reason, reject, mark as a duplicate, reopen.
- **Fit:** the score, why it fits and what is missing. **Re-evaluate** judges it again with the AI you choose; you can paste a new description or link, or use **Re-evaluate from job link** to read the posting again.
- **Documents:** make, regenerate or download the resume and cover letter ([resumes.md](resumes.md)).
- **Contacts, interviews, follow-ups, notes and history.**
- **Delete job** removes it with its follow-ups, interviews, prep and history, after you confirm. Its contacts stay. It cannot be undone. To only stop seeing a job, skip it instead: a deleted job can be found and suggested again.

## How the score works

The fit score is judged against your resume, what you are looking for, and the facts you list under **Settings, About you, What the fit score should know about you** (citizenship, clearance, work authorization and so on). What a posting **requires** decides the score. Items it calls nice to have, preferred or a plus change it only slightly. If scores look wrong, add the missing fact there and press **Re-evaluate**.

## Follow-ups

Overdue, due today and upcoming. The menu shows a number when something is due. Marking a job applied creates one (7 days later unless you change it under **Settings, Tracking**).

## Interview Prep

Pick a job, or paste notes, and get likely questions, answers drawn from your resume, gaps to be ready for, and questions to ask. It reads the job's description, then your notes on the job, then anything you paste. You can add a cover letter as extra context. Runs on a job are saved so you can compare them; pasted-text runs are not.

## Dashboard

Your funnel, applications per week and where matches come from.

## Settings

| Section | What you set |
|---|---|
| AI connection | Provider and API key, search service, and which model does each job (pick from the list or type one) |
| About you | Your details and what the fit score should know |
| Your resume | One or more resumes |
| What you're looking for | Titles, places, pay, deal-breakers, things never to claim |
| Employers to watch / Import past jobs | Careers pages to check; jobs you have already seen |
| Schedule and match cutoff | Automatic searches, and the score that earns documents |
| Search limits and prices | Cost controls per run |
| Documents / Tracking / Job fields | Cover letter tone, folder names, follow-up days, skip reasons, your own columns |
| Claude access | Keys and connections for chat apps ([claude-desktop.md](claude-desktop.md), [chatgpt.md](chatgpt.md)) |

## On a phone

The same site has a phone layout with a tab bar at the bottom. Open your site's address in the phone's browser and sign in.
