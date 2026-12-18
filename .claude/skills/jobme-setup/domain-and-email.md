# Own web address and report inbox

Used by the `jobme-setup` skill after the site already works. Also the way to add ChatGPT reports later. Background: `docs/deploy.md` ("Optional: use your own address") and `docs/email-ingest.md`.

Every AWS command needs the profile and region set, as in Stage 4. Both parts end in a deploy, and each deploy must carry **every** `-c` setting from the progress file plus the new ones. Show `cdk diff` and get a yes first, and run `build_lambdas.py` before deploying.

The DNS records are **theirs** to add. Give each as a small table (Type, Name, Target) and, on Cloudflare, say **DNS only** (grey cloud). Cloudflare adds the domain to the Name itself, so give the part before the domain. Verify each with `nslookup` before waiting on AWS.

## Part A: `jobs.<their domain>`

1. `aws acm request-certificate --domain-name jobs.<domain> --validation-method DNS --region us-east-1` (always `us-east-1`).
2. `aws acm describe-certificate --certificate-arn <arn> --region us-east-1` shows one CNAME to add.
3. Wait until the status is `ISSUED` (usually minutes).
4. Deploy with `-c site_domain=jobs.<domain> -c certificate_arn=<arn>` added.
5. They add a CNAME `jobs` pointing to the `DistributionDomain` output.
6. Run `publish_site.py`, then they open `https://jobs.<domain>` and sign in.

## Part B: the report address on `mail.<their domain>`

1. Make an address that cannot be guessed, for example `reports-` plus 8 random characters `@mail.<domain>`. Tell them not to publish it.
2. `aws sesv2 create-email-identity --email-identity mail.<domain>`
3. `aws sesv2 get-email-identity --email-identity mail.<domain>` lists three DKIM tokens. For each they add a CNAME: name `<token>._domainkey.mail`, target `<token>.dkim.amazonses.com`.
4. They add one MX record: name `mail`, value `inbound-smtp.<region>.amazonaws.com`, priority `10`.
5. Wait until `VerifiedForSendingStatus` is `true`.
6. Deploy with `-c inbound_address=<report address> -c inbound_sender=<spare Gmail>` added, then run `migrate_db.py`. If the deploy stops because another SES rule set is active, explain its message; do not replace their rule set.
7. Save both new settings and the report address in the progress file.

Do not send a test email yet: reading it needs the AI connected. `jobme-features` does the test.
