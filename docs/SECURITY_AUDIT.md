# Security audit

**Result: no known critical nor high vulnerability is open in the code.** This does not mean that it is secure: nobody from outside has tried to break it, and the infrastructure has not been audited running. Before many customers, pay for an external penetration test.

Two independent audits: one of the code as it was, and one of the new version, with the application running and a simulated mail server. The findings and what happened with each one are in [PRODUCTION_AUDIT.md](PRODUCTION_AUDIT.md) (A6–A8, A12, A16–A18, A21–A22, B8–B9, B15–B19, B22–B24).

## Who could attack

| | What they would want | What stops them |
|---|---|---|
| A customer against another one | the data or the shifts of the competition | `visible()`, 404 for everything that belongs to somebody else |
| An employee | wages, absences and notes of others, or to change shifts | the role only reaches `/me`, that accepts no ids of people |
| A manager | another branch, or to become owner | the branch comes from the account and not from the request |
| Somebody from outside | to guess passwords, take somebody's account | limits, same answer for everything, links that work once |
| Somebody who is not at work | to mark hours from home | the place or the network, compared on the server. **A telephone can be made to lie**: it makes it harder, it does not make it impossible. What was not checked waits for a manager, and every correction is recorded |
| Another web page | to act in the name of somebody with an open session | header, origin and `SameSite` |
| Whoever writes to the assistant of the guide | other instructions, data of others, or to spend your money | it has no tools and is sent nothing but that guide; its answer is checked like a form; limits of messages, length and dollars |
| Whoever steals a backup | everybody's data | encrypted with a key that is not on the server |
| Whoever enters the server | everything | **they can read it.** It only limits the damage: it cannot read the old copies, nor delete the off-site ones. **Nor overwrite them, only if the bucket keeps versions** |

## What was tried

| | Result |
|---|---|
| **Isolation.** 661 requests to every route as nobody, employee, manager and owner, against another company and another branch | all 401, 403 or 404. A test repeats it, and fails if a new route is not included |
| Ids of others inside the body | refused |
| Sessions after logging out, changing the password, disabling, moving to another branch | closed at once |
| `alg: none`, another key, a link used for something else, used twice, six at the same time | one works, the rest do not |
| CSRF: without the header, another origin, `null`, `text/plain`, empty Bearer | refused |
| Passwords: known and unknown address | the same answer and the same time (269 ms). Limit from the 11th attempt |
| HTML in names, addresses, announcements and notes | shown as text on 11 screens and in emails |
| Formulas in the CSV (12) | harmless |
| Bodies over 1 MB, very deep JSON, enormous numbers, `NaN`, paths with `..` | clean 4xx |
| False `X-Forwarded-For`, unknown `Host` | ignored, refused |
| A computer that several people use | nothing on the screen after logging out, and nothing in the browser with names, days or hours. Preferences, the language and a few numbers without a meaning outside the application stay ([list](../web/README.md#what-stays-in-the-browser)) |
| Packages | `pip-audit`: no known vulnerabilities. It is repeated in every change and every week |

## OWASP Top 10 (2021)

| | |
|---|---|
| A01 Access control | one gateway, and a test over every route |
| A02 Cryptography | bcrypt; HTTPS with HSTS; encrypted backups. **The disk of the server is not encrypted by us**: ask the provider for it |
| A03 Injection | SQLAlchemy with parameters; the interface writes text as text; strict CSP: of the code inside the page, only the two scripts that the server writes in it, by their hash |
| A04 Design | limits of attempts and size, drafts apart, links that work once |
| A05 Configuration | it does not start in production with a weak key or without HTTPS; `/docs` disabled; the application, Caddy and the backups run without privileges and read-only; the database, without new privileges |
| A06 Components | versions and hashes fixed, Dependabot, `pip-audit` |
| A07 Authentication | 12 characters at least, common ones refused, limits. **No second factor** |
| A08 Integrity | images by digest and actions by commit. Versions of the application are not signed |
| A09 Logging | record of activity, JSON log without personal data, alerts |
| A10 Requests from the server | it calls the mail provider and Anthropic, whose addresses do not come from the user, and the service of notices that the browser says: only on `https`, only the known names of Google, Mozilla, Apple and Microsoft, without following redirections |

Sessions: `HttpOnly`, `Secure`, `SameSite=Lax`, `__Host-`; 12 hours for whoever plans and 30 days for employees. There is no CORS: only its own page can use the API from a browser. No files are uploaded.

## What remains

| Sev. | | Recommendation |
|---|---|---|
| P2 | **An old `SECRET_KEY` is in the public history** (`app/auth/jwt_auth.py`, commit `48afd09`) | production does not accept it, because it is too short. **If you ever used it anywhere, change it there.** Deleting it from the history does not help: it has already been public |
| P2 | Whoever controls the server can overwrite the off-site copies if the bucket allows it | Object Lock or versions, in the [requirements](DEPLOYMENT.md#what-is-needed) |
| P2 | No second factor for owners | before opening the sign-up, or if a customer asks |
| P2 | An address can be reserved by another company for 8 days with an invitation | table of memberships ([D2](ARCHITECTURAL_DECISIONS.md#d2-access-of-employees)) |
| P3 | `test_db.sqlite3`, an old test database, is in the public history | its 15 versions were looked at: invented employees, in one of them two first names without surnames. No accounts |
| P3 | The sign-up tells whether an address is registered | it is closed by default. Correct it before opening it |
| P3 | A company name can carry a deceitful text to the subject of an email, though without links | the same |
| P3 | Failed logins are counted but not recorded | a line in the log, before many customers |
| P3 | Backups are encrypted but not signed: whoever can write in the bucket could leave a false one | they are restored without privileges. Compare the date and the size before restoring |
| P3 | The user of the application can delete rows of the record of activity, if somebody took control of it | a separate database user |
| P3 | `iniciar.cmd` opens the development version without HTTPS on the local network | only with invented data |

## Not tried

Caddy, Docker and the firewall running; the production mode behind HTTPS; a real mail provider; a denial of service; an external test.

## Rules for whoever changes the code

1. A new route goes in the private router, and in the list of `tests/test_permissions.py` (it fails without it).
2. Never read data of customers without starting in `visible()`.
3. Never write emails, names, links, passwords or messages of the assistant in the log or in the record of activity.
4. Every change calls `record()`.
5. The place of an employee is compared and forgotten: never save it, nor write it in the log.
6. A notice to colleagues never says who is missing nor why.
7. Never put a value of `.env.production` in the repository, an issue or a message.
