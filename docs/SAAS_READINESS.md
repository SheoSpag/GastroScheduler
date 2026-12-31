# SaaS readiness

**It can be sold as an assisted pilot, not yet as a product that people buy by themselves.** You create the company, help to load the team and answer the phone. Each step in the way of the first customer is in the [checklist](PRODUCTION_READINESS_CHECKLIST.md).

## Who it is for first

An owner in Germany, first the ones who speak Spanish because you can help them, with one site and 10 to 30 people, who today plans on paper or in a spreadsheet. What is worth paying for is the **automatic plan**: planning by hand is free elsewhere. It is a hypothesis: speak with five owners before building more.

Ask in each conversation:

1. Does somebody work two separate shifts on the same day? **It cannot be entered today**, and it can be the reason not to buy.
2. Which language do the manager and the team read? There are five: Spanish, German, English, Turkish and Italian. The translations were not read by a native speaker.
3. How do they record the hours worked today? The time clock does it from each telephone. **Ask whether everybody has one and wants to use it.**
4. Are there people under 16, or a works council?

## The first customer, step by step

1. Contract and data processing agreement signed ([legal](GDPR_AND_LEGAL_READINESS.md#what-is-missing)).
2. `create-owner` on the server, and `subscription --status trial --paid-until …`.
3. With the owner, one session: branch and hours, areas with their minimums, jobs, people with contract. A guide on the first screen takes them through it. Write down how long it takes.
4. **Plan a week that they already worked** and compare. If something is absurd, it is found here and not in front of the team.
5. Plan the next one, correct it, publish it, and only then invite the employees.
6. For two weeks, call on Monday. On day 21, the decision.

## What a company can do

| | State |
|---|---|
| Plan, correct, draft, review, publish, versions, tell only who is affected | done |
| Portal for the telephone, holidays, announcements | done |
| Invite with or without email | done |
| Several branches, with a manager in each one | done |
| Rules, time zone, currency, retention, export | done |
| Load the team from a file | no. By hand, with your help |
| Time clock by location or network, hours worked next to the planned ones, export | done. Not tried on real telephones nor looked at by a lawyer |
| Ask who can cover an absence, choose, and pass the shift | done |
| Notices on the phone | done. Not tried on real telephones |
| Five languages, for everybody | done. A native speaker has to read them |
| Swap shifts between employees, hours of availability, calendar | no. Ask the pilot before |
| Wages | no, on purpose |

## Subscription

| State (`app.cli subscription`) | Until the date | After the date |
|---|---|---|
| `none` | everything, without a limit | — |
| `trial`, `active`, `past_due`, `canceled` | everything | **only reading**: export and delete work, and employees still see their shifts |
| `suspend` | nobody can enter | |

"Expired" is any of them with the date in the past. Nothing is deleted when it ends. Renewing is writing another date. The limits of people and branches only protect the server: **there are no commercial plans nor prices in the code, because you have to decide them.**

### Charging

**Now: invoice and bank transfer.** For five customers it is some minutes a month and has no commission. **Then: Stripe with SEPA.** What is missing for that day: a table of events so that none is processed twice, one address for the notices with its signature verified and outside the CSRF check, and the identifier of the customer in `company`. The states already fit. It needs an account of yours, so it was not built: nobody could have tried it.

| On 49 € + VAT | Approximate cost | |
|---|---|---|
| Invoice and transfer | 0 € | work by hand |
| Stripe with Billing and Tax | 1.05 € (SEPA) to 1.80 € (card) | you sell and declare the VAT |
| Paddle | 3.40 € | they sell and declare the VAT |

## Monthly cost

Estimates from public prices, not quotes. Nothing was contracted.

| | |
|---|---|
| Server in the EU, 4 GB | 5 to 10 € |
| Off-site copies | 0 to 5 € |
| Email | 0 to 15 €, depending on the quantity |
| Domain | about 1 € |
| Monitors | 0 € |
| **Total** | **some 10 to 30 €** |

Apart, and larger: the lawyer (once), the insurance, and above all your hours.

## What others charge

Seen on 29 December 2026: Shiftbase, free up to 15 people and then 30 € for 6 and 4 € each; Planday, 2.99 € a person; gastromatic, from 69.50 €; Papershift, 64 € for 16 people; Ordio, 89 € a site. Most of them also record hours; now this one too.

## Decisions that only you can take

The architect and the independent reviewers agree on the first one. The others are the recommendation of the product analyst, that the architect shares. **None is tested with customers.**

### 1. Licence and repository — decided: public, MIT

**Decided by the owner on 30 December 2026: this work is published in the public repository, with the MIT licence.** It is going to be reviewed when there is a first sale. Anybody can copy, host and sell it.

| | For | Against |
|---|---|---|
| Private and proprietary (it was the recommendation) | you control what you sell | it is not seen in your portfolio: you can show it in an interview, or publish the previous version |
| AGPL | whoever hosts it changed has to publish the changes | somebody can compete with you legally, and some companies avoid it |
| **MIT** (chosen) | the best for a portfolio | you give away the product |

What is already published stays MIT for ever. Making the repository private later protects only what is written from then on.

### 2. Market

| | For | Against |
|---|---|---|
| **Spanish speakers in Germany** (recommended) | you can start tomorrow, and speak with them | a small market |
| Germans | large | the interface is translated, but support and contracts in German are missing, and there are strong competitors |
| Spain | the language | other laws, that have not been looked at |

### 3. Price

| | For | Against |
|---|---|---|
| **49 € net a month for each site, up to 30 people; the first five, 29 € for a year** (recommended) | easy to understand, does not punish hiring extras | more expensive than others for a very small team |
| For each person | usual in the market | very little money at the beginning |

At 29 €, five customers are 145 € a month: it proves that they pay, it is not an income.

### 4. Trial

**30 days with your help and without a card** (recommended): several weekly plans. 14 days is what others give, and hardly two weeks are planned.

### 5. "Sick"

Keep it as it is, or write only "absent". **Recommended: ask the lawyer in the same conversation**, and "absent" if they doubt. Changing it is small.
