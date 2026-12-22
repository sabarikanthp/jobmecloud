# JobMeCloud

JobMeCloud is an open-source job-search assistant that runs in **your own AWS account**. It searches for postings that fit what you are looking for, scores them, keeps track of every application, and writes a tailored resume and cover letter for your best matches. You bring your own AI provider key (Anthropic, or any OpenAI-compatible service). Nobody else can see your data: it lives in your AWS account, behind a sign-in with two-step verification.

It is built to cost almost nothing to run (see [docs/costs.md](docs/costs.md)): everything is serverless and sits inside AWS's free allowances for one person. The only real cost is the AI provider you choose, and how you use it matters: an AI-driven web search can cost $1 or more per run, while reading a report that another tool emailed you costs cents.

JobMeCloud is the cloud version of JobMe, which runs on one computer. The search and document-writing agents (JobScout and ApplyDocs) are the same.

## Start here (no technical experience needed)

An AI assistant can walk you through everything, one step at a time, from having no AWS account to a working site. It types the commands; you create the accounts, click the email links and choose your passwords.

1. Install the [Claude Code desktop app](https://code.claude.com/docs/en/desktop-quickstart) and sign in. It needs a paid Claude plan. On Windows it also needs [Git for Windows](https://git-scm.com/downloads).
2. Get this project onto your computer: on its GitHub page press **Code**, then **Download ZIP**, and unzip it somewhere you will keep it. (If you know Git, clone it instead: updating is easier.)
3. In the app open the **Code** tab, choose that folder, and type **`/jobme-setup`**.
4. When the site works, type **`/jobme-features`** to connect the AI, add your resume and start finding jobs.

You can stop at any time and run the same command later: it remembers where you were. Plan on an afternoon. You will need a payment card (for AWS and the AI), a phone, and an email address. To have ChatGPT do the daily searching you also need a ChatGPT account, a spare Gmail and your own domain name; the assistant explains when and why.

## What you get

- Automatic runs even when your computer is off, in either of two ways: scheduled web searches at the days and times you pick, or (usually far cheaper) a daily **emailed report** from another tool, for example a ChatGPT scheduled task that does the searching and emails its result, which JobMeCloud then researches, scores and acts on by itself ([docs/email-ingest.md](docs/email-ingest.md)).
- **Check a job** you found yourself: paste its text or link, get an AI fit score, then apply, skip or make documents ([docs/check-a-job.md](docs/check-a-job.md)).
- A score from 0 to 100 for every posting, against your resume, wishes, deal-breakers and the facts you give it about yourself (work authorization, clearance and so on). Required skills decide the score; nice-to-haves barely move it. Re-evaluate any job, with any of your AI models.
- A tailored resume and cover letter for the best matches, checked so they never claim anything that is not in your real resume. Keep several resumes and JobMe starts from the closest one, or the one you choose ([docs/resumes.md](docs/resumes.md)).
- A tracker for every job, contact and follow-up, with filters (including by match score), a chart of applications and rejections per day, and a layout for your phone ([docs/using-jobme.md](docs/using-jobme.md)).
- **Interview Prep:** pick a job (or paste notes) and get the questions you are likely to be asked, answers drawn from your own resume, the gaps to be ready for, and good questions to ask them. Each run is saved on the job so you can compare runs.
- **Use it from a chat:** connect Claude Desktop with a key ([docs/claude-desktop.md](docs/claude-desktop.md)), or ChatGPT and Claude on the web or phone by signing in ([docs/chatgpt.md](docs/chatgpt.md)), to review jobs, add and score new ones, judge a posting without saving it, change statuses and manage follow-ups. You choose read-only or read-and-change for each connection and can revoke it at any time.
- Sign-in with your email and password plus an authenticator app or an email code. There is no public sign-up: only the account you create can get in.

## Screenshots

The images below use made-up sample data: invented employers, an invented candidate, and no real accounts.

![Interview Prep: likely questions with answers from the resume, gaps, and questions to ask](docs/screenshots/interview-prep.png)

| | |
|---|---|
| ![Today: follow-ups due and the last search](docs/screenshots/today.png) | ![Jobs: every posting with its score and status](docs/screenshots/jobs.png) |
| ![Follow-ups: overdue, due today and upcoming](docs/screenshots/follow-ups.png) | ![Dashboard: funnel, applications per week and where matches come from](docs/screenshots/dashboard.png) |

## Set it up by hand

Comfortable with a terminal? Follow **[docs/deploy.md](docs/deploy.md)**, which starts from creating the AWS account and takes about an hour. Using an assistant other than Claude Code? Paste the prompt in [docs/prompts/deploy-with-an-agent.md](docs/prompts/deploy-with-an-agent.md).

You need these tools: AWS CLI v2, uv, Node.js 22 or 24 (LTS), the AWS CDK and Git (the guide has install links and checks). In short (the first-time steps, such as verifying your email with SES and `cdk bootstrap`, are in the guide):

```
uv run python scripts/build_lambdas.py
cdk deploy -c owner_email=you@example.com -c sender_email=you@example.com
uv run python scripts/migrate_db.py
uv run python scripts/create_owner.py --email you@example.com
(cd frontend && npm install && npm run build)
uv run python scripts/publish_site.py
```

Optional extras, each documented in the guide: your own web address (`-c site_domain=... -c certificate_arn=...`) and runs driven by an emailed report (`-c inbound_address=... -c inbound_sender=...`).

## Guides

| Guide | What it covers |
|---|---|
| [docs/deploy.md](docs/deploy.md) | From zero to a working site: AWS account, tools, deploy, first sign-in |
| [docs/costs.md](docs/costs.md) | What it costs, what is free, and how to set a spending alert |
| [docs/security.md](docs/security.md) | Where your data lives, who can reach it, and what to do if a key leaks |
| [docs/architecture-guide.md](docs/architecture-guide.md) | How it works: architecture, AWS resources, data flow, security, cost |
| [docs/using-jobme.md](docs/using-jobme.md) | Day to day: each page, filters, how the score works |
| [docs/check-a-job.md](docs/check-a-job.md) | Paste a job you found, get the fit, and decide |
| [docs/resumes.md](docs/resumes.md) | Several resumes, the default, and which one documents start from |
| [docs/claude-desktop.md](docs/claude-desktop.md) | Use JobMe from Claude Desktop chats: create a key, connect, and what Claude can do |
| [docs/chatgpt.md](docs/chatgpt.md) | Connect ChatGPT, or Claude on the web or phone, by signing in (needs your own web address) |
| [docs/email-ingest.md](docs/email-ingest.md) | Optional: start runs from a daily emailed report instead of paying for searches |
| [docs/migrating-from-local.md](docs/migrating-from-local.md) | Bringing your data over from the local JobMe app |
| [docs/operations.md](docs/operations.md) | Updating, backups and uninstalling |
| [docs/account-recovery.md](docs/account-recovery.md) | Forgot your password or lost your authenticator? Start here |
| [docs/troubleshooting.md](docs/troubleshooting.md) | The problems people hit most, and the fixes |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Working on the code |

## How it works

```
Browser -> CloudFront -> S3 (the website)
                      -> API Gateway (needs a signed-in token) -> api Lambda
Claude Desktop / ChatGPT / Claude web -> /api/mcp (key or OAuth sign-in, checked by the app) -> api Lambda
api Lambda -> run-worker Lambda (reads, scores, searches) and docs-worker Lambda (writes documents)
EventBridge Scheduler -> run-worker Lambda                       (optional web-search schedule)
Emailed report -> SES -> mail bucket -> ingest Lambda -> run-worker Lambda   (optional)
All Lambdas -> Aurora DSQL (database), S3 (files), SSM Parameter Store (your API keys)
Cognito -> sign-in with MFA
```

The diagram and a walk through every resource are in [docs/architecture-guide.md](docs/architecture-guide.md). The design documents are [the AWS migration design](docs/superpowers/specs/2026-11-14-aws-migration-design.md) and [the email ingest design](docs/superpowers/specs/2026-11-16-email-ingest-design.md).

## License

MIT. See [LICENSE](LICENSE).
