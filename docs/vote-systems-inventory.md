# Voting systems we already have

NIL TV has two working vote paths, built for different events by different
services. Neither has run a public vote on prod yet. This compares them, so the
proposal for the next event can start from what exists instead of from
scratch. Read alongside [vote-current-state.md](vote-current-state.md).

Checked on 2026-12-04 against `niltv-app` at `0095371` and `niltv-dashboard`
`dev` (its default branch) at `044f429`.

## The two systems in one line each

- **Account votes (NIL Star):** a signed-in NIL TV account taps Vote, and the
  vote counts at once. Lives in `niltv-app` (AWS: API Gateway, Lambda,
  DynamoDB, Cognito). Used by `/vote/` on the site and the event screen in the
  mobile app.
- **Email votes (Community Star):** anyone enters an email address, and the
  vote counts only after they press Confirm in the email we send. Lives in
  `niltv-dashboard` (FastAPI, Postgres). Used by `/communitystar/` on the site
  only.

## Side by side

| | Account votes (NIL Star) | Email votes (Community Star) |
|---|---|---|
| Who can vote | A NIL TV account whose stored birthdate makes them 18+ | Anyone with a working, non-temporary email address |
| Proof of identity | Cognito sign-up with a confirmation code to the email, or Apple/Google sign-in | Clicking a single-use confirm link sent to the email |
| Age check | Self-entered birthdate, frozen when the account is confirmed. Apple/Google accounts can't vote until they enter a birthdate in the app | None on the vote itself. The rules page covers it, and the vote form asks for no age |
| One vote per | Account per event | Normalized email per season (case, `+tags` and Gmail dots ignored) |
| How duplicates are stopped | The vote row is keyed by account and event, and the database refuses a second one | A unique constraint on `(season, email_norm)` |
| Where votes are stored | DynamoDB, one fact row per vote (account, event, entry, time), plus a per-entry counter for display | Postgres, one row per vote with status `pending` / `confirmed` / `void`, IP, user agent, and confirm IP and time |
| When a vote counts | Immediately | Only after Confirm, within 48 hours of the email and before voting closes |
| Change your vote | No | Yes while pending (a setting), no once confirmed |
| Bot checks | AWS WAF: 1,000 vote requests per IP per 5 minutes, plus AWS's general managed rule set. No CAPTCHA or bot detection | Cloudflare Turnstile on every vote, a hidden honeypot field, and 100 votes per IP per hour (the default) |
| Email checks | Cognito's own, at sign-up | Rejects 10,000+ disposable domains and domains that can't receive mail (MX lookup) |
| Fraud review | An audit export that recounts from the vote rows and compares with the display counters | Staff flags for IP bursts (10 votes in 10 minutes), confirms under 5 seconds after the email, and 3+ look-alike addresses. Staff can void and restore votes; nothing is voided automatically |
| Results while voting | Exact vote count on every card | Top 5 by rank and name only, no counts. Staff can hide the board or set a minimum number of votes before it shows |
| Card order | Rotated by the server every minute, so no entry is always first | Alphabetical or shuffled (a setting) |
| Results after voting | Leaderboard frozen onto the event when it ends, with counts and a champion | Board frozen at close (rank and name). Top 5 and winners appear only when staff publish them |
| Opening and closing | Status flipped by scheduled jobs, and the vote also checks the clock | Fixed times in config, a staff pause switch, and a rehearsal clock on dev |
| Where you can vote | Website `/vote/` and the mobile app | Website `/communitystar/` only |
| Ran a real vote? | No. Season 1's entries and votes are not in the API | No. Voting was set for Dec 11 to 14, 2026, and the page is now paused until 2027 |

## Account votes (NIL Star) in more detail

Code: `niltv-app/backend/src/handlers/vote.ts`,
`niltv-app/backend/src/lib/vote.ts`, `niltv-app/backend/lib/edge-stack.ts`.

**Checks on every vote, in order (each one refuses the vote if it fails):**

1. **Origin:** only CloudFront may call the API.
2. **Signed in:** there must be a valid token, or the API answers 401.
3. **Age:** the token's `is18plus` claim must be exactly `"true"`, or `AGE_GATE`.
   The claim comes from the stored account record, not from what the browser
   sends.
4. **Window:** the event must be stored as `live` and the clock must be inside
   its start and end times, or `WINDOW_CLOSED`. Both are checked, so a late
   scheduler or a manual status change can't extend voting.
5. **Entry:** the entry must belong to this event, or `INVALID_ENTRY`.
6. **One write:** the vote row and the counter update happen in one
   transaction. If the account already has a vote row for this event, nothing
   is written and the answer is `ALREADY_VOTED`. If a rush of votes collides
   on the counter, it retries up to six times, then answers `BUSY`; no vote is
   lost or double-counted.

**What this gets right:**
- Every accepted vote is its own row keyed by account, so the result can be
  recounted and audited independently of the display numbers.
- The WAF vote limit is set high on purpose. A campus shares one IP address,
  and a low limit would block real students; the one-vote-per-account rule
  does the real work.

**Gaps for a public competition:**
- **Accounts are the only defence.** Making many accounts needs only many
  email addresses, and there is no disposable-email or bot check at sign-up.
- **The age check is self-declared.** Anyone can enter an adult birthdate.
- **Exact live counts** show who is winning by how much, which invites
  last-minute vote drives and makes manipulation easy to measure.
- **Website votes are labeled `source: "app"`**, so we can't tell web votes
  from app votes afterwards.
- **No way to void a fraudulent vote.** The API never deletes votes, and the
  audit only compares counts.

## Email votes (Community Star) in more detail

Code: `niltv-dashboard/backend/routers/community_star_voting.py`,
`backend/onboarding/vote_guard.py`, `backend/onboarding/vote_outbox.py`,
`backend/migrations/034_community_star_voting.sql`. Setup steps for prod are
in this repo's [DEVELOPING.md](../DEVELOPING.md) under "Community Star voting".

**How a vote goes through:**

1. The voter picks a finalist, enters an email, and passes Turnstile.
2. The API checks:
   - voting is open and not paused
   - the IP is under the hourly limit
   - Turnstile accepts the token (if Cloudflare can't answer, the vote is refused)
   - the email is valid, not disposable, and can receive mail
   - the finalist is still in the running
3. It saves a `pending` row and emails a confirm link. Only a hash of the link's
   token is stored. A voter can ask for at most 3 emails, a minute apart.
4. The confirm page shows who the vote is for before the button. Only pressing
   Confirm my vote (a POST) counts the vote; opening the link does nothing on
   its own. The link works once.
5. The leaderboard is recounted from confirmed rows, and frozen once voting
   closes plus any grace period.

**What this gets right:**
- The confirm step means every counted vote reached a real inbox, which is
  what the official rules promise.
- Fraud handling is built around human judgment: flags point staff at
  suspicious patterns, and void/restore is recorded with who did it and when.
- The public page never sees counts, emails or IPs. Counts stay behind the
  staff API key.
- Settings the team hadn't decided on (leaderboard on or off, minimum votes,
  vote changes, card order, grace period) are switches, not code.

**Gaps for a bigger competition:**
- **Email is the identity.** One person with several real email addresses gets
  several votes, and the look-alike flag only catches obvious patterns.
- **No age check for voters**, if a future event needs one.
- **Website only.** The mobile app doesn't call this API.
- **The rate limit lives in server memory**, so it resets on a restart and
  isn't shared if the API runs on more than one server.
- **Prod still needs setup.** Turnstile and a CSP change must ship together
  before voting can open on prod.

## What this means for the next event

- **Vote storage:** both systems keep one row per vote and can recount. That
  part is settled; the question is which store, not whether to keep fact rows.
- **Fraud:**
  - Community Star has the better front door (Turnstile, disposable and MX
    checks, confirmation) and the better review tools (flags, void and restore).
  - The account system has the stronger one-per-person key (an account with
    an age claim) and a real per-IP edge limit.
- **Identity:** the real choice is between a confirmed email per vote (fewer
  steps, weaker identity) and a NIL TV account (more steps, reusable across
  events and the app). The proposal weighs this.
- **Where to vote:** only the account system works in both the website and
  the app today.
- **Results:** the two systems made opposite choices: exact live counts versus
  a top-5 rank with no counts. The proposal needs to pick one on purpose.
