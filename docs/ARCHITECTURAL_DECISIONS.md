# Architectural decisions

How each one was made: the lead architect proposed it with its alternatives, and an independent reviewer who had not taken part, a security engineer and a product analyst answered. When they disagreed, here is who was right and why.

Facts that limit every decision: one operator with no on-call team, no customers yet, one FastAPI process, PostgreSQL 17, an interface without a build step, and 383 tests that had to keep passing.

| | Decision | Reviewer | Result |
|---|---|---|---|
| D1 | Working copy and immutable published versions | with changes | accepted, with one disagreement |
| D2 | `employee` role in the same table of accounts | with changes | accepted |
| D3 | Signed links instead of a table of tokens | with changes | accepted |
| D4 | Queue of emails in PostgreSQL | with changes | accepted |
| D5 | Nightly backups that are restored on trial | with changes | accepted |
| D6 | Administration from the console | yes | accepted |
| D7 | Audit with automatic session events | **no** | **the reviewer's option** |
| D8 | One gateway for the isolation, no row-level security | with changes | accepted |
| D9 | Rules of each company, in a safe range | with changes | accepted |
| D10 | Stripe now | **no** | **the reviewer's option** |
| D11 | Inactive people; companies are deleted from the console | with changes | accepted |
| D12 | One server in the EU with Compose | yes | accepted |
| D13 | Time zone of each company | with changes | accepted |

## D1. Draft and published weeks

**Decision.** `shift` stays as the working copy. Publishing copies the week to `schedule_version` and `published_shift`, which are never changed. Employees only read those.

- *A state in each shift*: every existing query, rule and the planner would have to choose which copy they mean.
- *A JSON for each version*: simple, but it cannot be searched by person nor cleaned for the GDPR.

**From the reviewer.** Publish with the branch locked for oneself. Check everything again on publishing, because an absence can arrive after the review. Store the names of area and job as text, so that deleting an area does not delete history. Do not invent versions for old weeks. All accepted.

**Changed from the proposal.** The counter of changes became a hash of the content of the week (`_revision`). A counter has to be raised in every place that touches a shift, cascades included, and one that is forgotten publishes something nobody saw. The later audits added the errors and the breaks to it: before, accepting one error also accepted a second one that had just appeared.

**Disagreement.** The reviewer wanted to remove `shift.version`, because an optional check protects nobody. It was kept, because the interface **always** sends it. Without it, two managers with the same shift open overwrite each other without knowing.

## D2. Access of employees

**Decision.** A third role in `account`, linked to one employee, with an invitation in which they choose their password. If they have no email, a user name and a link that the manager hands over.

- *A link by email each time*: it depends on an email that much of a kitchen does not look at.
- *A permanent secret link*: rejected. It ends up in the WhatsApp group.

**From the reviewer.** `visible()` treated any role that was not owner as a manager: with this, an employee would have seen wages. Now an unknown role gets nothing, and `branch_id` is empty for employees, so even a forgotten check returns nothing. Sessions of 30 days on their phones.

**Known limit.** An address belongs to one account in the whole platform: whoever works for two customers needs two. A table of memberships would solve it and touches every query, so it waits for a real case.

## D3. Links by email

**Decision.** Signed (JWT with a purpose), and tied to a mark of the password and the address. Using one changes the password, so it works only once, without a table. 60 minutes to recover a password, 7 days for an invitation.

**From the reviewer.** The proposal tied them to `token_version`, which changes on logging out: somebody who closed their session would have cancelled their own link. Accepted. Changing the email also asks for the password on confirming, after the security audit.

- *A table of random tokens*: can be cancelled one by one and does not depend on `SECRET_KEY`. More code and more to clean, for nothing that is needed now.

## D4. Emails and notices

**Decision.** A queue in PostgreSQL that a thread of the same process sends, through any SMTP provider.

- *`BackgroundTasks`*, as before: they are lost on a restart or if the provider fails.
- *Celery with Redis*: two more services for some hundreds of emails a day.

The product analyst would have postponed it. It was kept because "the employees were told" is precisely what is being sold. **From the reviewer:** the queue never stores the link, because it would be in every backup. **From the audits:** an email that cannot be made does not stop the others, those of the account go first, and the manager sees when somebody's do not arrive.

## D5. Backups

**Decision.** Every night, restored on trial, encrypted with a public key, off-site with a key that cannot delete, and an external service that notices the silence. See [DISASTER_RECOVERY.md](DISASTER_RECOVERY.md).

**Changed from the proposal.** Every night and not every six hours, and the trial restore is done every time and not weekly. The table `job_run` was removed: an application that is down cannot say that it is down.

- *Point-in-time recovery*: loses minutes instead of a day, and is much more to operate alone. Better with a managed PostgreSQL, later.
- *Only snapshots of the provider*: the same provider, and nobody tries them.

## D6. Administration of the platform

**Decision.** Commands on the server. SSH protects them, and there is no web page that can be attacked. A web panel makes sense when somebody who does not use a console gives support.

## D7. Record of activity

**The proposal was rejected.** It wrote it with events of SQLAlchemy. The reviewer showed that these miss the most important: planning again erases shifts with one query, and deleting a job erases its shifts by cascade, both without events.

**Decision.** Each function calls `record()`, and a test tries every route that changes something and fails if it leaves nothing. That removes the only disadvantage, that somebody forgets it. It keeps which fields changed, never wages, notes or reasons. Two years.

## D8. Isolation between companies

**Decision.** One function, `visible()`, where every query starts, and a test that attacks all the routes. Row-level security would be a second barrier, but it needs a variable in each transaction and does not exist in the SQLite tests. **Look at it again** with many customers or before opening the sign-up. The application no longer connects as superuser, which would have made it useless.

## D9. Rules of working time

**Decision.** Each company adjusts them within a range that the server and the database enforce: shift up to 10 h, rest of 11 h or more, up to 6 days. The hours in a week only warn on manual shifts. Breaks are calculated, and can be paid or not.

**Changed from the proposal.** The minimum rest is 11 h and not 10: hospitality may use 10 only if it is compensated later (ArbZG §5), and the product does not follow that. **From the reviewer:** with unpaid breaks, 40 hours of contract are not 40 hours of presence, and the planner had to know it.

What is not checked is written in the interface: averages, free Sundays, night work, school days. The product **never** says "legal". A person has to check it: see [GDPR_AND_LEGAL_READINESS.md](GDPR_AND_LEGAL_READINESS.md#working-time).

## D9b. What the planner looks for

**Decision.** To cover what each hour needs with the fewest hours in total. Until the end of 2026 it filled the contracts, and a quiet week had twice the people it needed. Now the contract is a maximum, and the hours there are go first to the largest contracts.

- It is a list of priorities (see *How a week is planned* in the README), written as weights so that each one outweighs all that the following ones can save. The minimum of management goes **before** the total hours: otherwise leaving it empty would always be cheaper.
- Two steps: first which shifts are needed, without names, and then who does each one. Deciding both at once is only possible with small teams. If nobody can do exactly those shifts, it goes back to covering first and improving later, so no week that could be solved before stops being solved.
- It stops when it cannot be better, and not when its time ends. Shifts are first looked for among the ones that can matter (they start or end where the need changes), and all the others only if those are not enough.
- Fewer hours go before a perfectly fair share. In a tight week, somebody with a larger contract can end some points below somebody with a smaller one, if correcting it needs more hours.

**What it costs.** An employee can get fewer hours than their contract says, and in Germany they may have to be paid anyway (BGB §615). The review before publishing shows who and how much, without stopping anything.

## D10. Subscriptions

**The proposal was rejected.** It built Stripe now. The reviewer and the product analyst agreed: with no customers nor price, it is code that nobody can try, and five customers can be charged by invoice.

**Decision.** State and "paid until" in the company, changed from the console. When it ends the company can only read, export and delete, and its employees still see their shifts. The states are the ones that Stripe needs, so it can be added without changing them. See [SAAS_READINESS.md](SAAS_READINESS.md#charging).

## D11. Deleting

**Decision.** Who leaves is marked as inactive and their history stays. Deleting a person is for ever, and their published shifts stay without a name. A company is deleted from the console, writing its name.

**Changed from the proposal.** Without a wait of 14 days that a process would have to remember: the operator does it, after speaking with the owner.

## D12. Where it runs

**Decision.** One server in the EU with Docker Compose, some 5 to 10 € a month. The next step, with several customers, is a managed PostgreSQL (some 30 to 60 €): point-in-time recovery and less to operate.

## D13. Time zone

**Decision.** Each company has one, and it decides what "today" is. Shifts keep the local time. On the two nights when the clock changes, the review measures the real rest and the real length, and warns. The planner does not leave the extra hour: demanding it could make a whole week impossible for one night a year.

## D14. Time clock

**Decision of the owner.** Employees mark start, break and end. It works at 50 metres (each branch can change it) or on the network of the work; if both fail, a manager approves it. Where somebody was is not kept.

**What it is not.** It does not prove who pressed the button, and a telephone can be made to say another place. It is a record that both sides can see. Only a manager can correct it: the person is told, and who did it and what it said before is in *Actividad*, which the owner reads. A device at the door would be the alternative, and it costs money.

## D15. Covering an absence

**Decision of the owner.** Notices by the application, by email and on the phone; several can say yes and the manager chooses; the shift passes to who covers it and the hours of who is ill are kept apart. **Changed by us:** the notice does not say who is missing nor why, because being ill is health data and the colleagues do not need it.

Neither SMS nor WhatsApp: they cost money for each message and would need the telephone number of everybody.

## D16. Five languages without a library

**Decision.** The Spanish text is the key. The files of the other languages have the same keys, and a test compares them with every text that the screens ask for. Without a build step this is the least that can break: a text without translation is seen in Spanish and not as a code. The translations are ours, not of a professional: a native speaker has to read them before selling.

## Decided during the audits

| | Decision | Why |
|---|---|---|
| Going back | The previous version can use newer tables, and production never downgrades them | undoing a migration, which only the tests do, would delete what was written since. It works from this release onwards: the older code cannot use migration `0003` |
| Safari | Columns with `flex` instead of nested `grid` | some eight nested grids blocked WebKit in "Tu cuenta". The end-to-end test found it |
| Accepting an email change | It asks for the password again | otherwise somebody could take another person's address, waiting for them to open the link |
| Invitations | Deleted a day after they expire, and the address is free again | a company could keep somebody else's address for itself. During that week it still can: a known limit |
| Notes of an absence | They go with the person to another branch of the same company | the owner moves the person and their file. The other branch had it before |
| Limits of size | 200 people in each branch and 100 branches (`app/crud/limits.py`) | only to protect the server. They are not commercial. To raise them, change that file and measure |
| Tests of deployment | With a simulated `docker` | there is none on the development computer. They try the decisions of the scripts, not Docker itself, which the CI does |
