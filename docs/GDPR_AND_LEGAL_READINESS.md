# GDPR and legal readiness

> **This is a technical inventory, not legal advice.** It was written without a lawyer. No text here nor in the application may be presented as legally reviewed. The articles are there so that a professional can check them quickly.

**State: the technical part is done. The legal part is not started, and it is a condition to have a customer with real data.**

## Who is who

- **The restaurant is the controller**: it decides which people it plans and why.
- **You are the processor**: you keep and process that data by its order. That needs a **written contract (article 28)** with each restaurant, before they load the first real name.
- For the accounts of the owners (their email, invoices) you are the controller.
- The hosting, email and backup providers are your **subprocessors**: a contract with each one, and the restaurants have to know the list.
- **Anthropic is one more, only if you set `ANTHROPIC_API_KEY`.** See [The assistant of the guide](#the-assistant-of-the-guide).

## Which data there is

| | Why | Who sees it | How long |
|---|---|---|---|
| Name, job, contracted hours | to plan | owner, manager of the branch | until they are erased |
| Hourly wage or monthly salary, and bonuses (optional) | to estimate what a week costs. It is not payroll | owner, manager of the branch. **Never** employees: the portal does not show them, not even their own | the same |
| Preferences: role, days, morning or evening, and how much of their time is management (optional) | the planner follows them when it can | owner, manager of the branch. The manager writes them, so an employee does not see them in the portal | the same |
| Shifts and published versions | the plan | the same, and each person theirs | `retention_months` of each company, if it chooses one |
| Absences: wish, holiday, **sick** | not to plan them | the same, and each person theirs | the same |
| Hours worked: start, breaks, end, and whether it was by location, by network or without a check | time clock, only if the branch turns it on | owner, manager of the branch, and each person theirs | `retention_months`, but 24 months at least, unless the person, the branch or the company is deleted: then they go at once, and the screen and the console say so first |
| Hours that somebody was going to work and did not, with the reason of the absence | hours of sickness apart | owner, manager of the branch, and each person theirs | like the absences |
| Who was asked to cover a shift, and their answer | to cover absences | owner, manager; each person theirs. **Colleagues never see who is missing nor why** | `retention_months` |
| Address and keys of a browser that wants notices | notices on the phone | nobody | until they are turned off, access is removed or the browser refuses them |
| Place and network address of each **branch** | time clock | owner, manager | until they are changed |
| "16 or 17 years old" | rules for minors | owner, manager | until they are erased |
| Email, language | access and notices | owner, manager, themselves | until access is removed |
| Chat with the assistant of the guide (optional) | to set up a branch | owner | until the guide is confirmed or skipped, or 7 days after the last answer |
| What the assistant cost: company, model, tokens, amount | its limits | you | 90 days |
| Record of activity | who did what | owner | 2 years |
| Emails sent | delivery | nobody: kind and account, and the content is deleted once sent | 30 days |
| Log of the server | faults | you. Without names, emails nor addresses | 50 MB |
| Backups | recovery | you, with the key | `BACKUP_KEEP_DAYS`, and the rule of the bucket |

**"Sick" is health data (article 9).** It is the most delicate one. The application asks for no diagnosis, does not show it to colleagues and does not write in the record why somebody is absent, nor that the reason changed. Whoever manages the branch and that person do see it, and the screen says so. A lawyer has to say whether it should be kept at all: the alternative is to write only "absent", which is a small change.

Not collected: date of birth, address, telephone, identity number, bank account, photograph. **Where somebody is**: the telephone sends it when they mark the start or the end, it is compared with the place of the branch, and it is not saved nor written in any log. There are no cookies apart from the session, nor analytics, nor external fonts or scripts. The browser also keeps some things of its own ([which ones](../web/README.md#what-stays-in-the-browser)). The rule about cookies (TDDDG §25) covers those too, so a lawyer has to confirm that no notice is needed.

## Implemented

| Right or duty | How |
|---|---|
| Access and copy (15, 20) | each employee downloads theirs from the portal; the owner, that of a person or of the whole company |
| Correction (16) | the manager; each one their email and language |
| Erasure (17) | deleting a person, or the branch where they are, removes their data, leaves the published shifts without a name, and empties the details of what the record says about them, their shifts and what they covered (who did what and when stays). A company, from the console |
| Limited time (5) | `retention_months` deletes shifts, absences, requests and versions every hour. **It comes switched off: the company chooses** |
| Minimum data (5) | pay and email are optional; employees do not see drafts, pay nor reasons of others |
| Access of the employee (15) | the copy that they download themselves leaves out their pay and their preferences, and says so. The one that the manager downloads has those too, and gives it to them. Neither has the record of activity nor the versions of a week that were replaced: if somebody asks for them, they have to be looked up |
| Security (32) | [SECURITY_AUDIT.md](SECURITY_AUDIT.md) |
| Record of who changes, and of who downloads the data of a person or of the company | *Actividad*, also of what the support does. Looking at a screen is not written down |
| Links to privacy, imprint and terms | `PRIVACY_URL`, `IMPRINT_URL`, `TERMS_URL`, on the login page |

**Erasing and backups.** What is erased stays in the encrypted backups until they expire (30 days by default). After a restore, the erasures have to be [repeated](DISASTER_RECOVERY.md#restore-on-the-same-server). Keep a list with date and number, without names, of the companies that were deleted.

## The assistant of the guide

It is switched off without a key, and then nothing goes out of the server. With one, whoever sets up a branch can do it by chatting with Claude, of Anthropic (United States), and next to the field it says that an artificial intelligence answers.

- **What is sent**: what the owner writes in that chat, and the draft of the branch: hours, names of areas and jobs, how many people, rules. The application never adds people, wages, absences, emails, nor the name of the company or its address.
- **It is a free text**, so the owner could write a name anyway. The screen asks not to, and the assistant says that it is not needed and is told not to repeat it. That does not prevent it from having been sent.
- **How long**: here, what the table says; it can also stay in the backups until they expire. According to the commercial documentation of Anthropic (read on 30 December 2026), it deletes what is sent and answered within 30 days, keeps up to 2 years what its systems mark as a violation of its rules, and up to 7 the marks themselves, and does not train models with it without an express permission. **Check it again in the contract that you sign.**
- **Where**: its API cannot be limited to the European Union, only to the United States or without a limit. So it is a transfer outside the EU (articles 44 to 49).
- It decides nothing about people: it proposes hours, areas and numbers, which the owner reviews and confirms.

**Before setting the key in production**: accept the processing contract of Anthropic, add it to the list of subprocessors and to the privacy notice, and have the lawyer look at the transfer and at whether the notice on the screen is enough (AI Act, article 50). Until then leave the key empty: the guide does the same with its questions.

## The time clock, the notices on the phone and covering absences

They are switched off until somebody turns them on: the time clock in each branch, and the notices with `VAPID_PRIVATE_KEY` and by each person in their browser. **Before the first real person marks an hour:**

- **Tell the team** which data is kept, why and for how long (articles 13 and 14). The screen where it is turned on says so, but the text is the restaurant's.
- **Works council.** A system that records hours needs its agreement (BetrVG §87.1.6). Without it, it may not be used.
- **Do not lean on consent.** Between a restaurant and its employees it is hardly free. A lawyer has to say which basis applies (the duty to record the hours seems to be one), and that there is **another way for who does not want to use their own telephone or share where they are**: the network of the work, or that a manager writes it.
- Whether an impact assessment is necessary (article 35), because it is checking employees.
- **Notices on the phone** pass through Google, Apple, Mozilla or Microsoft, according to the browser. The text is encrypted for that browser, so they cannot read it, but they know that this server wrote to it and when. Name them in the privacy notice, and have the lawyer look at the transfer.
- **Covering**: the message only says area, day and times. In a small team, the colleagues will know who is missing anyway.

## A breach

The procedure is in [OPERATIONS.md](OPERATIONS.md#security-incident). You tell the restaurant **without delay** (article 33.2), and it has 72 hours to tell its authority. Prepare now the telephone of each customer and a list of the subprocessors.

## Working time

The application **checks some rules and does not guarantee that a plan is legal**. It says so where the plan is published.

| Checked | Source |
|---|---|
| Shifts of 8 h at most, breaks included. A company can raise it to 10, and then has to watch the average itself | ArbZG §3 |
| Breaks: 30 min over 6 h, 45 over 9 h | ArbZG §4 |
| Rest of 11 h between shifts. On the night when the clocks go forward it is only a **warning**: the planner itself can leave 10 real hours | ArbZG §5 |
| Up to 48 h a week by default: a warning | ArbZG §3 |
| 16 and 17 years: from 6 to 22, up to 8 h, 12 h of rest, their breaks | JArbSchG §§8, 11, 13, 14 |
| Notice of 4 days: a warning | TzBfG §12 (on-call work) |

**Not checked**, and the interface says it: the average of 8 h, free Sundays and holidays, night work, minors under 16, school days, pregnancy, disability, other jobs, collective agreements.

**The record of hours.** German hospitality has to write down the start, end and duration of each day, within seven days, and keep it two years (MiLoG §17). With the time clock turned on, the application notes the start, the breaks, the end and who corrected them, keeps them 24 months at least (unless somebody deletes the person, the branch or the company), and exports them. What was marked before a correction stays only in *Actividad*. **That it is enough for an inspection has not been checked by any lawyer.** If the subscription ends, the team can go on marking and the managers can go on correcting and approving. Without the time clock there is only a plan, and that is not a record. Say it to the customer in writing.

**Works council.** Where there is one, it decides together with the owner about schedules and about systems that can control people (BetrVG §87). The restaurant has to ask it **before** using the application.

## What is missing

**With a lawyer, before the first real name:**

1. Processing contract (AVV, article 28), with its annex of technical measures. [SECURITY_AUDIT.md](SECURITY_AUDIT.md) and [DISASTER_RECOVERY.md](DISASTER_RECOVERY.md) have the content.
2. Privacy notice of the platform, and a model that the restaurant can give to its employees.
3. Imprint (*Impressum*, DDG §5).
4. Terms: what is promised, up to 24 h of data that can be lost, that it does not guarantee that a week is legal nor that its record of hours is enough, liability.
5. Whether "sick" is kept.
6. Whether an impact assessment is necessary (article 35), and the record of activities (article 30).
7. Whether the copy that an employee downloads may leave out their pay and their preferences and say where to ask for it (article 15), as it does now.
8. What a restaurant has to know when it plans fewer hours than a contract says: they may have to be paid all the same (BGB §615, and TzBfG §12 for work on call). The planner looks for the fewest hours, and the review before publishing only says "Según el contrato, estas horas pueden tener que pagarse igual". Check that text, and whether the terms have to mention it.

9. The time clock, the notices on the phone and covering absences ([above](#the-time-clock-the-notices-on-the-phone-and-covering-absences)): basis, information for the team, impact assessment, and whether the record of hours is enough. Also:
    - whether *Actividad* may keep that somebody who was erased existed, by their number;
    - whether hours that were rejected or corrected are explained well enough for an inspection, with the first ones only in *Actividad* and for two years;
    - whether 12 months of absences are enough to count the six weeks of sick pay (EFZG §3), if a company chooses that limit;
    - that nothing is ever deleted unless the company chooses a limit, sick days included;
    - whether what stays in the browser, above all the list that makes it open faster (`gs-first`), is strictly necessary (TDDDG §25).
10. Whether the assistant of the guide can be used with customers, with a provider in the United States ([above](#the-assistant-of-the-guide)).

**You decide:** the legal form of the business; the providers, all of them in the EU with a signed contract, except Anthropic if you use the assistant; how long the backups are kept; which `retention_months` is recommended.

**Licence.** The repository is public with the MIT licence: anybody may copy, host and sell it, this work included. See [SAAS_READINESS.md](SAAS_READINESS.md#decisions-that-only-you-can-take).
