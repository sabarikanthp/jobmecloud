---
name: jobme-setup
description: Use when someone wants to install, set up or deploy JobMeCloud from nothing, resume a half-finished setup, or says things like "set up JobMe", "help me get this running", "I don't have an AWS account" or "walk me through it". Written for people who are not technical.
---

# Set up JobMeCloud, from nothing to signed in

You are guiding someone who may never have used a terminal or AWS. The goal is their own working JobMeCloud site, signed in with two-step verification. When that works, hand over to the `jobme-features` skill, which sets up what is inside the app.

`docs/deploy.md` is the written version of the AWS steps, and `docs/troubleshooting.md` covers failures. Read the matching section before each stage. If they disagree with this skill, follow the docs and tell the person the skill needs fixing.

## How to guide

- **One thing at a time.** Say in one sentence why the step matters, do it or explain it, check it worked, then move on. Never show the whole list of remaining commands.
- **Plain words.** Explain a term the first time ("deploy means: create your copy of the app in AWS").
- **You type the commands.** Ask the person only for what a human must do: creating accounts, paying, clicking email links, approving sign-ins, choosing passwords, scanning QR codes. Start those with **This one is yours**, give numbered clicks with exact button names, and wait for "done".
- **Websites change.** If a button is not where you said, ask what they see (a screenshot is fine, with no keys or passwords in it) and adapt.
- **Never ask them to paste a password, access key, API key or one-time code into this chat.** Keys go straight into a password manager and later into the app. Email addresses, account numbers, domain names and ARNs are fine to share.
- **Ask before spending or creating.** Before anything that costs money or creates AWS resources, say what and how much, and wait for yes.
- **Never use the AWS root user** beyond signing in once, securing it, and creating the admin user.
- **Stop on a failed check.** Say what you think went wrong. Do not retry blindly, widen permissions or skip the check.
- Personal values never go into a file that git tracks.

## Remember where you are

Setup takes an afternoon and can pause for days (DNS, approvals). Keep `.jobme-progress.md` in the repository root (git ignores it). Read it first; if it exists, say where you got to and continue. Update it after every stage:

```markdown
# JobMe setup progress (private, not committed)
route: chatgpt | app-search
region: us-east-1
timezone: America/Chicago
sign-in email:
report sender (Gmail):
domain:
aws profile: jobmecloud
done: [accounts, aws-account, budget, admin-user, tools, cli-signin, ...]
deploy command (use ALL of it on every future deploy):
  cdk deploy -c owner_email=... -c sender_email=... -c timezone=...
```

The deploy command matters most: a later deploy that leaves out a setting removes that feature.

## Stage 0: welcome and one decision

Tell them what they will have at the end, that it takes a few hours including waiting, and what it costs: AWS about $0 to $2 a month, plus the AI (below). Then ask how jobs should be found (`docs/costs.md`):

| | **ChatGPT searches (recommended)** | **The app searches** |
|---|---|---|
| How | A ChatGPT scheduled task searches daily and emails a report; the app scores it and writes documents | The app searches the web itself |
| AI cost | cents per report, plus a ChatGPT plan | about $1 to $2 per search |
| Extra needs | ChatGPT, a spare Gmail, your own domain (about $10 to $20 a year) | nothing |

The domain is required for the ChatGPT route: the report has to be emailed to an address the app owns, and a Gmail address cannot do that. They can start with the app searching and add ChatGPT later.

## Stage 1: accounts, one at a time

Finish and confirm each before mentioning the next. Skip what they already have.

1. **A password manager** (the one in their browser or phone is fine) and an **authenticator app** on their phone (Google Authenticator or Microsoft Authenticator).
2. **The email address they will sign in with.** Their normal one.
3. **An AI account for the app.** At <https://platform.claude.com> create an account, add a small amount of credit ($5 to $10), set a monthly spend limit, create an API key and save it in the password manager. Say clearly: this is billed separately from any Claude or ChatGPT subscription, and they paste it into the app later, not here.
4. *(ChatGPT route)* **A ChatGPT account** at <https://chatgpt.com>. Scheduled tasks that send email generally need a paid plan; check OpenAI's current plan page before they pay.
5. *(ChatGPT route)* **A new, spare Gmail** used only for this, for example `firstname.jobs@gmail.com`, with two-step verification on. ChatGPT sends the reports from it. Then in ChatGPT, connect it under Settings, Apps (or Connectors) to **Gmail**, signing in as the spare address and not their main one. The scheduled task itself is written later, in `jobme-features`.
6. *(ChatGPT route)* **A domain.** Suggest registering at <https://dash.cloudflare.com> (Domain Registration), which also gives free DNS. If they already own one, use it: the app only uses new names under it (`jobs.` and `mail.`), so their existing website and email are untouched.

## Stage 2: the AWS account (theirs)

1. <https://aws.amazon.com>, **Create an AWS account**: email, payment card, phone, **Basic support** (free). If asked to choose a plan, choose the **Paid plan**: the Free plan closes the account after six months, and the next stages upgrade it anyway.
2. Sign in as the **root user** and turn on MFA (account menu, **Security credentials**).
3. **Billing alert:** Billing and Cost Management, **Budgets**, **Create budget**, Monthly cost budget, **$5**, their email.
4. **Admin user:** set the region (top right) to the one you will use, `us-east-1` unless they have a reason. Open **IAM Identity Center**, **Enable**. Create a user with their email, create a permission set from the predefined **AdministratorAccess**, and assign user and permission set to the account under **AWS accounts**. They accept the invitation email, set a password and add MFA.
5. Ask them for the **AWS access portal URL** (on the Identity Center dashboard, ends in `/start`) and the 12-digit account number. Sign out of the root user.

## Stage 3: tools

Check `git --version`, `aws --version` (must say `aws-cli/2`), `uv --version`, `node --version` (22 or 24 LTS), `cdk --version`. Install only what is missing, after saying what it is for:

| Tool | Windows | Mac |
|---|---|---|
| Git | `winget install Git.Git` | `brew install git` |
| AWS CLI v2 | `winget install Amazon.AWSCLI` | `brew install awscli` |
| uv (brings Python) | `winget install astral-sh.uv` | `brew install uv` |
| Node.js | `winget install OpenJS.NodeJS.LTS` | `brew install node@24` |
| AWS CDK (after Node) | `npm install -g aws-cdk` | same |

A newly installed tool is often not found until this app is closed and reopened. Save progress, ask them to reopen it and type `/jobme-setup` again. If `aws --version` still says 1, call v2 by full path (`C:\Program Files\Amazon\AWSCLIV2\aws.exe`). Mac without Homebrew: use each tool's installer from the links in `docs/deploy.md` step 4.

## Stage 4: sign the computer in to AWS

`aws configure sso` asks questions you cannot answer for them from here, so write the profile yourself. Add this to `~/.aws/config`, keeping whatever is already there:

```ini
[profile jobmecloud]
sso_session = jobmecloud
sso_account_id = 123456789012
sso_role_name = AdministratorAccess
region = us-east-1

[sso-session jobmecloud]
sso_start_url = https://d-xxxxxxxxxx.awsapps.com/start
sso_region = us-east-1
sso_registration_scopes = sso:account:access
```

`sso_region` is where Identity Center was enabled. Then run `aws sso login --profile jobmecloud`; a browser opens and they approve. Check: `aws sts get-caller-identity --profile jobmecloud` shows their account number.

Environment variables do not carry from one command to the next, so start **every** later AWS, `cdk` or script command with:

```
export AWS_PROFILE=jobmecloud AWS_REGION=us-east-1 AWS_DEFAULT_REGION=us-east-1
```

(PowerShell: `$env:AWS_PROFILE="jobmecloud"; $env:AWS_REGION="us-east-1"; $env:AWS_DEFAULT_REGION="us-east-1"`.) In Git Bash also set `MSYS_NO_PATHCONV=1` for arguments starting with `/`. The sign-in expires after some hours; on an expired-token error run `aws sso login` again.

## Stage 5: build and deploy

1. In the repository: `uv sync`, then `npm install` in `frontend`.
2. **Verify their email** so AWS may send to it: `aws sesv2 create-email-identity --email-identity <email>`. **This one is yours:** click the link AWS emails (check spam and Gmail's Promotions tab). Check: `aws sesv2 get-email-identity --email-identity <email>` shows `VerifiedForSendingStatus: true`.
3. `cdk bootstrap` (once: a storage area the installer uses).
4. `uv run python scripts/build_lambdas.py`
5. `cdk diff -c owner_email=<email> -c sender_email=<email> -c timezone=<IANA zone>`. Summarise in plain words what will be created and the cost. Ask for a yes.
6. After the yes, `cdk deploy` with the same `-c` values and `--require-approval never` (you cannot answer its prompt). It takes about ten minutes: run it in the background or with a long timeout, and say so. Save the command to the progress file. **This one is yours:** confirm the AWS Budgets email.
7. `uv run python scripts/migrate_db.py` (creates the database tables).
8. `uv run python scripts/create_owner.py --email <email>` (their sign-in; a temporary password is emailed).
9. `npm run build` in `frontend`, then `uv run python scripts/publish_site.py`. Give them the address it prints.

## Stage 6: first sign-in (theirs)

Open the address, sign in with the temporary password, choose a new one (12 characters or more), set up the **authenticator app**, and the email code if offered. Then the **setup guide** appears inside JobMeCloud. That screen is the check that website, sign-in and database all work. An error instead: read the API log group (`docs/operations.md`, "Where things are").

Tell them in two lines how to get back in if they lose their phone (`docs/account-recovery.md`).

## Stage 7: own address and report inbox (ChatGPT route)

Read [domain-and-email.md](domain-and-email.md) and do both parts.

## Finish

Record it in the progress file. Say what works now, remind them of the budget alert, and offer to continue with `jobme-features` (connect the AI, resume, what they are looking for, the daily search). The app does nothing until that is done.
