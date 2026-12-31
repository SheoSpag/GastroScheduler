# Production readiness checklist

## Status: PILOT READY, with conditions

**The software is ready for an assisted pilot with one restaurant. The operation is not until the section [Before the first customer](#before-the-first-customer) is complete.** It is not a *production candidate*, because it has never been installed on a real server, and it cannot be called *production verified* without that.

Last review: 31 December 2026, branch `mejoras-revision-2`.

## The acceptance criteria

| | State | Evidence |
|---|---|---|
| **Technical** | | |
| No P0 or P1 open in the code | ✔ verified | [audit](PRODUCTION_AUDIT.md) |
| Critical tests pass | ✔ verified | [954 of 954](TESTING_REPORT.md) |
| What existed still works | ✔ verified | the 383 earlier tests, and the scenario on three browsers |
| Migrations | ✔ verified | on PostgreSQL 17, also from an old database and going back one version |
| Reproducible builds | ◐ not verified outside | versions with hashes and images by digest. The image has never been built |
| **Security** | | |
| No known critical or high vulnerability | ✔ verified | [security](SECURITY_AUDIT.md) |
| Isolation checked independently | ✔ verified | 661 requests by an auditor, and a test |
| Secrets | ✔ verified | none in the code; one old key in the history, that production refuses |
| **Reliability** | | |
| Automatic backups | ◐ not verified outside | tried locally, not on a server |
| Restore tried | ◐ not verified outside | the same |
| Monitoring | ◐ not verified outside | log, `/health` and alerts tried. The external monitors need your accounts |
| Update and going back | ◐ not verified outside | tried with a simulated Docker |
| **Product** | | |
| Managers plan, correct and publish | ✔ verified | end to end |
| Employees see their shifts on a phone | ✔ verified | end to end; not on a real iPhone |
| The assistant of the guide | ◐ not verified outside | tried with a simulated Claude and with the real one, with invented restaurants, not with real owners. Without a key it is switched off and the guide works the same |
| Notices by email and on the telephone | ◐ not verified outside | tried with a simulated mail server and simulated notices, not with a real provider nor a real telephone |
| Time clock by place or network | ◐ not verified outside | end to end with an invented place. A real telephone needs HTTPS |
| Covering an absence | ✔ verified | end to end |
| Five languages | ◐ not verified outside | no text is missing nor breaks a screen. No native speaker has read them |
| **Commercial** | | |
| How to start with a customer | ✔ written | [business](SAAS_READINESS.md) |
| Subscription | ✔ verified, by console | trial, active, past due, cancelled, expired, suspended |
| Payments | ✘ not done, on purpose | needs your decision and your account. Invoices until then |
| Legal | ✘ needs a lawyer | [legal](GDPR_AND_LEGAL_READINESS.md) |
| Costs | ◐ estimated | 10 to 30 € a month |

## Before the first customer

**You decide**

- [x] Licence and repository: public, MIT. [Decision](SAAS_READINESS.md#1-licence-and-repository--decided-public-mit)
- [ ] Price, trial and market

**A lawyer**

- [ ] Processing contract, privacy, imprint, terms, and what to do with "sick" ([list](GDPR_AND_LEGAL_READINESS.md#what-is-missing))

**You contract**

- [ ] Domain
- [ ] Server in the EU, with its processing contract signed
- [ ] Email provider in the EU, with its contract, SPF, DKIM and DMARC
- [ ] Bucket at another provider, with a key that cannot delete, and Object Lock or versions
- [ ] Monitors of the site and of the backups
- [ ] Only if the guide is going to have its chat: a key of Claude Console with a limit of spending, its processing contract, and the [opinion of the lawyer](GDPR_AND_LEGAL_READINESS.md#the-assistant-of-the-guide)

**It is tried** ([how](DEPLOYMENT.md#rehearsal-before-the-first-customer))

- [ ] The four checks of GitHub Actions are green
- [ ] First installation on a staging server — date:
- [ ] Update, and one that fails — date:
- [ ] Restore from the off-site copy, with the stored private key, on an **empty new server** — date, and how long it took:
- [ ] A real email arrives in three different providers — date:
- [ ] The monitors warn when it is stopped — date:
- [ ] The portal on a real iPhone and a real Android: marking the hours at the door and outside, and a notice that arrives with the screen locked (on an iPhone, after adding it to the home screen) — date:

**With the restaurant, before signing**

- [ ] Nobody works two shifts on the same day, or it is built first
- [ ] Somebody of the team has read the application in each language that they are going to use
- [ ] They know that it does not guarantee that a week is legal, nor that the record of hours is enough for the law ([what to ask](GDPR_AND_LEGAL_READINESS.md#the-time-clock-the-notices-on-the-phone-and-covering-absences))
- [ ] If there is a works council, it has agreed to the time clock before it is turned on
- [ ] They know that up to 24 h can be lost
- [ ] A week that they already worked was planned, and they would have used it

## Before opening the sign-up

- [ ] That it does not say which addresses are registered (O6)
- [ ] Turns of the planner (O7) and names of companies in the subject of emails
- [ ] Second factor for owners
- [ ] Payments
- [ ] Test by an external company

## By stage of the work

| Stage | What was done | Reviewed by |
|---|---|---|
| A. Audit | three rounds, 61 findings | product, independent reviewer, security, QA |
| B. Foundations | accounts, links, limits, backups, containers | security, QA |
| C. Product | publication, portal, requests, rules, rush hours | independent reviewer, QA |
| D. Infrastructure | update, going back, restore, CI, log, runbooks | independent reviewer, QA |
| E. Commercial | subscription by console, exports, retention. Payments left out | independent reviewer, product |
| F. Verification | the results above | — |
