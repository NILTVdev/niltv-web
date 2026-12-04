# Voting for the next competition: proposal

Status: draft for team review.

How fan voting should work for the next NIL TV competition. It builds on
[vote-current-state.md](vote-current-state.md) (what `/vote/` does today) and
[vote-systems-inventory.md](vote-systems-inventory.md) (the two vote systems
we already have). Each section ends with a recommendation and the decisions
it needs from the team.

## Summary

**What to decide**, one line per section:

1. **Storage:** one vote store for every competition, in `niltv-app`. The
   official result is a recount of the individual votes after a staff review
   window, not the running counter.
2. **Fake votes:**
   - Turnstile and rate limits at the door.
   - One vote per person, backed by a confirmed email.
   - Flags that point staff at suspicious patterns.
   - Void and restore, by a person, before the result freezes.
3. **Who and where:** voters sign in to a NIL TV account, on both the website
   and the app. Sign-up gets Apple and Google on the website first. Community
   Star 2027 keeps the email voting its rules promise.
4. **Results:** no exact counts while voting is open, in the API as well as on
   the page. A rank-only top 5 at most, final standings after review, and a
   `/vote/` page that always points somewhere useful.

**What to build before the next event:**

- **`niltv-app`:**
  - vote status and void records
  - a web/app source on each vote
  - hashed fraud signals
  - recount at close
  - counts off the public event API during voting
- **Staff tools:** flags, surge alerts, void and restore, and the review window.
- **Website:**
  - Apple and Google sign-in
  - Turnstile on sign-up and votes, with its CSP change
  - the upcoming, voting and review states in section 4 (the closed and
    no-event states are done)
- **Prod:** ship the real `/vote/` page in the release that opens the event.
  Until then, the prod deploy's forwarding page sends visitors to
  `/competitions/` (done).
- **Rules and legal:**
  - voter age
  - void and disqualify wording
  - retention of fraud signals in the privacy policy

Each section's "Decisions needed" lists what the team has to settle first.

## 1. Where votes are stored

### Recommendation

Keep **one vote store for every competition**: the `niltv-app` DynamoDB table
that the account votes already use. Extend its vote rows with the pieces
Community Star proved out: a status, void and restore records, and the
signals staff need for fraud review. The **official result is always a recount
of the vote rows**, never the display counter.

### Why one store, and why this one

Today NIL Star votes go to DynamoDB through `niltv-app`, and Community Star
votes go to Postgres through `niltv-dashboard`. Running a third event on
either one alone would leave us with two sets of fraud rules, two tallies to
audit and two staff screens. Choosing one store:

| | `niltv-app` DynamoDB | `niltv-dashboard` Postgres |
|---|---|---|
| Website and mobile app can both use it | Yes, both already call this API | Website only; the app would need a second API |
| Event lifecycle (scheduled open and close, frozen recap, push alerts) | Built | Built only for Community Star's one season |
| One vote per voter, safe under a rush | Conditional write on the vote key | Unique constraint |
| Fraud review (pending, void, restore, flags) | Missing | Built |
| Staff screens | Events and entries pages in the admin app | Community Star panels in the dashboard |
| Recounting from vote rows | Audit export | Every leaderboard read |

The app's store wins on what's hard to add later: it already serves both the
website and the app, and it owns the event lifecycle. What it lacks (statuses
and void records) is a handful of fields and one staff action. Moving the app
onto Postgres would mean rebuilding the event lifecycle and a second API for
the app.

### What a vote row holds

One row per voter per event, as today (`USER#{voter}` / `VOTE#{eventId}`, with
the `EVENT#{eventId}` index copy for counting). Fields marked **new** are the
additions.

| Field | Purpose |
|---|---|
| `eventId`, `entryId`, `createdAt` | Who they voted for and when (exists) |
| `voterKey` **new** | The account ID, or for an email vote a hash of the normalized email, so the one-per-person rule works for both |
| `method` **new** | `account` or `email` |
| `source` | `web` or `app`. Exists, but the API writes `app` for every vote today, so it needs a way to tell them apart (for example a header each client sends) |
| `status` **new** | `pending` (email not yet confirmed), `counted`, or `void` |
| `confirmedAt` **new** | When an email vote was confirmed |
| `voidReason`, `voidedBy`, `voidedAt`, `restoredBy`, `restoredAt` **new** | A record of every staff decision, never a silent delete |
| `ipHash`, `userAgent` **new** | Fraud review signals (section 2). The IP is stored hashed with a per-event secret, so staff can see "50 votes from one network" without keeping raw addresses |

The email address itself stays out of the vote row. For email votes, it lives
only on the pending-confirmation record long enough to send the link.

### Counting

- **Display counter:** keep the per-entry counter for fast page loads, but
  treat it as a cache. Only `counted` rows move it, and voiding or restoring a
  vote moves it in the same transaction.
- **Official tally:** when voting closes, recount the `counted` rows from the
  event index. The recap freezes from that recount, not from the counter. The
  existing audit export already does this recount; it becomes the step that
  produces the result instead of a check after the fact.
- **Review window:** allow a set period (for example 24 hours) between the
  close and the frozen result, so staff can void flagged votes first. The
  result is announced after the freeze.
- **Deleted accounts:** keep today's behavior, where a deleted account's votes
  are anonymized, not removed, so the tally never changes after the fact.

### Keeping it private

- **Fraud signals:** delete `ipHash` and `userAgent` 90 days after the result
  is final, or sooner if legal prefers.
- **Pending email votes:** delete unconfirmed records, with their email
  addresses, once voting closes.
- **Public pages:** they never receive voter details, only entry names and
  whatever results section 4 settles on.
- **Privacy policy:** the current policy mentions device information such as
  IP address in general terms. Legal should confirm it covers vote fraud
  review, or add a line for it.

### Cost and load

- **Cost:** on-demand DynamoDB pricing puts each vote at a few write units
  (the vote row, its index copy and the counter), which is a few dollars per
  million votes.
- **Load:** the limit to watch is one entry's counter during a surge, since
  every vote for that entry updates the same row. The vote path already
  retries collisions. If a final ever needs more than roughly a thousand
  votes a second on one entry, the counter can be split into shards without
  touching the vote rows.

### Season 1

Season 1's votes are not in this store (see the current-state doc). Unless the
team can supply its final standings, the next event is the first one recorded
here, and `/vote/` should not try to show a Season 1 leaderboard.

### Decisions needed

- Agree on a single store in `niltv-app`, rather than extending the dashboard's
  Community Star tables.
- The length of the review window between close and result.
- The retention period for fraud signals (90 days proposed), confirmed by
  legal along with the privacy policy wording.
- Whether Community Star's 2027 run moves onto this store, or finishes on the
  dashboard as built and the move starts with the event after it.

## 2. Stopping fake votes

### What we can promise

No public vote is fraud-proof. Someone with enough real email addresses, or
enough friends, can always add votes. The aim is that:

- automated voting is blocked at the door
- every vote costs a real person a real step
- anything that slips through is visible to staff before the result is final

The official rules should promise exactly that, and keep the right to void
votes and disqualify entries that benefit from them, as the Community Star
rules already do.

### Recommendation: four layers

**Layer 1, at the door (stops scripts):**

- **Cloudflare Turnstile on the website vote**, and on account sign-up if
  voting uses accounts (section 3). Community Star already runs it and fails
  closed when Cloudflare can't answer. It needs the CSP change listed in
  DEVELOPING.md.
- **AWS WAF rate limits**, kept as they are: per IP, set high enough that a
  campus sharing one address is never blocked. Add the same kind of limit to
  sign-up.
- **The mobile app:** Turnstile doesn't fit a native app. Use Apple App Attest
  and Google Play Integrity to prove a vote came from the real app. This can
  wait until after the first event if app voting is small, because the
  account rule still applies.

**Layer 2, on the voter (makes each vote cost a real person):**

- **One vote per person per event,** enforced by the vote row's key (section 1).
- **A confirmed email behind every vote,** whether that's a confirmed account
  or a confirmed vote link.
- **Email checks:**
  - normalize addresses: ignore `+tags`, Gmail dots and case
  - block disposable domains
  - refuse domains that can't receive mail

  Community Star's `vote_guard.py` already does all three, and they should
  apply at sign-up too.
- **18+ check:** keep the birthdate check if the rules require it. It's
  self-declared, so it's a rule we can enforce when caught, not a barrier.

**Layer 3, flags for staff (makes slipped-through votes visible):**

Start from Community Star's flags and add the ones accounts make possible.
Flags only point; a person decides.

| Flag | What it catches |
|---|---|
| Burst from one network | 10+ votes from one hashed IP within 10 minutes (exists in Community Star) |
| Fast confirm | Confirmed under 5 seconds after the email was sent (exists) |
| Look-alike addresses | 3+ addresses with the same stem, like `fan1@`, `fan2@` (exists) |
| New accounts voting together | Accounts created within the same hour that vote for the same entry |
| Same device signature | Many votes sharing an identical user agent and network |
| Entry surge | One entry's vote rate jumps far above its own average. Shown on the staff screen and sent as an alert, so staff can look while voting is still open |

**Layer 4, review and decisions (keeps the result fair and defensible):**

- **Void and restore:** staff void flagged votes during the review window
  (section 1). Every decision records who, when and why, and can be undone.
- **Disqualification:** clear-cut abuse that benefits one entry goes to the
  hosts, per the rules. Voiding votes is the normal response, and
  disqualifying the entry is for when the entrant was involved.
- **The freeze:** the result freezes only after review. Later voids don't
  change an announced result; they get recorded for the next event.

### What we are not proposing

- **Phone verification (SMS codes):** strong, but it costs money per vote,
  shuts out some fans, and adds a privacy burden. Revisit it only if a
  high-stakes event shows email isn't enough.
- **Automatic voiding:** flags catch real fans too (a team watch party on one
  campus network looks like a burst), so a person always decides.
- **CAPTCHAs that make people solve puzzles:** Turnstile is usually invisible,
  and a puzzle on every vote would cost more real votes than it stops.

### Who does what during an event

- **Before voting opens:**
  - Turnstile, WAF and email checks are live on prod
  - the staff vote screen shows flags
  - someone is named to watch it
- **While voting is open:** check flags and surge alerts at least daily, and
  pause voting with the staff switch if an attack is under way.
- **After voting closes:** work the flag list in the review window, then
  freeze, then announce.

### Decisions needed

- Whether the rules require voters to be 18+, and how the rules describe vote
  voiding and disqualification.
- Who on staff reviews flags during an event, and in the review window.
- Whether app attestation is needed for the first event, or can follow it.

## 3. Who can vote, and where

Two linked choices:

- **Identity:** voters prove who they are either by confirming an email for
  each vote, or by signing in to a NIL TV account.
- **Platform:** voting lives on the website, the app, or both.

### Option A: confirm an email per vote (Community Star's way)

The voter picks an entry, types an email, opens the email and presses Confirm.

- **For:**
  - No account and no password.
  - It's the shortest path for a fan arriving from an Instagram link.
- **Against:**
  - Every vote is a trip to the inbox, and some votes are lost there. The
    vote doesn't count until the voter comes back.
  - Identity is just an email address. One person with several addresses gets
    several votes, and we learn nothing about the voter for next time.
  - The mobile app would need its own email-confirm flow, or no voting at all.

### Option B: sign in to a NIL TV account (NIL Star's way)

The voter taps Vote, signs in or creates an account (the vote goes through as
soon as they finish), and it counts immediately.

- **For:**
  - One identity for the website and the app, so one vote per person covers
    both.
  - Returning fans vote in one tap, for this event and the next.
  - Accounts carry an 18+ check, push alerts when voting opens, and newsletter
    consent, so each event grows an audience we can reach.
  - The stronger base for fraud review (section 2): account age and sign-up
    patterns become signals.
- **Against:**
  - Sign-up on the website today asks for name, email, password and
    birthdate, then a code from the email. That is more work than one confirm
    link.
  - People abandon sign-up forms, and some fans will leave there.

### Option C: both (email votes on the website, accounts in the app)

- **Rejected for the next event:**
  - It needs two pipelines with separate fraud handling.
  - It needs dedupe across them, so the same person can't vote once by email
    and again with an account.
  - It needs rules that explain both.

  It could return later if Option B's sign-up loses too many voters.

### Recommendation

**Option B, on both the website and the app,** with the sign-up made
voter-friendly before the event:

- **Apple and Google sign-in on the website.** The account system already has
  both for the app, and the website only offers email and password. Of
  everything here, this probably does the most to cut drop-off.
- **Keep the vote through sign-up.** Both clients already do this: tapping
  Vote while signed out opens sign-in, and the vote goes through when it
  finishes. Test it end to end on both, including new sign-ups that stop to
  fetch the email code.
- **Ask only what voting needs.** Email, birthdate (if the rules require 18+)
  and a password, or none for Apple and Google. Anything else can be asked
  later.
- **Consider password-free sign-in:** a one-time code by email instead of a
  password. Cognito supports it, but only on its Essentials plan, which costs
  more per monthly active user than the current Lite plan. Price it against
  expected voters before committing.
- **Turnstile on sign-up** (section 2), since sign-up is now where fake
  identities would be made.

### Website and app: what each one is for

| | Website (`/vote/`) | Mobile app |
|---|---|---|
| Role | Where links from Instagram, TikTok and email land. Most first-time voters arrive here | Where returning fans vote, with push alerts when voting opens and closes |
| Today | Working vote screen. Needs the fixes from the current-state doc, Apple and Google sign-in, and Turnstile | Working event screen with vote, confirm and share, and the vote resumes after sign-in. Needs app attestation later (section 2) |
| Rules | Same event, same entries, same one vote per person. A vote from either counts the same and blocks the other | |

The website matters most for the first event: almost every social link points
there, and many fans won't install an app to cast one vote.

### Community Star

Its official rules promise one vote per email, confirmed through an email
link, and its voting is built on the dashboard. Changing that after the rules
are published would mean rewriting them. So:

- **If the 2027 run is close:** run it as built (Option A).
- **For the event after it:** move it to accounts along with everything else.

### Decisions needed

- Accounts (Option B) for the next event, and voting on both the website and
  the app.
- Adding Apple and Google sign-in to the website before the event.
- Whether password-free sign-in is worth the Essentials plan cost.
- Whether Community Star 2027 keeps email voting as its rules describe.

## 4. How results are shown

### The two systems made opposite choices

- **NIL Star (`/vote/` and the app):** every entry card shows its exact vote
  count, live. The public event API (`GET /v1/events/{id}`) returns every
  entry's count, cached for 30 seconds, so hiding the numbers in the page
  alone would not hide them.
- **Community Star:** a top 5 by rank and name only, no counts. Staff can hide
  the board or set a minimum number of votes before it appears. Counts never
  leave the staff API.

Exact live counts invite trouble:

- They tell everyone how many votes it takes to win, which sets the target for
  a last-minute vote drive or a fraud attempt.
- They make an entry trailing by thousands look hopeless, so its fans stop
  voting.
- Any count staff void during review would visibly drop, which raises
  questions mid-event.

### Recommendation by stage

| Stage | Entry cards | Leaderboard | Voter sees |
|---|---|---|---|
| Upcoming | Entries in rotating order, no counts | None | "Voting opens {date}" and a get-notified option |
| Voting open | Rotating order, no counts | Top 5 by rank and name, no counts. Optionally hidden for the final 24 hours so the finish stays open | "✓ Your vote" on their pick, and a share prompt |
| Closed, in review | No counts | Hidden, or "Leaderboard at close" by rank only | "Voting has closed. Results are being confirmed." |
| Results announced | Final standing on each card | Final leaderboard from the frozen recount (section 1) | The winner, then the full standings |

On the counts themselves:

- **During voting, counts stay off the public API, not just the page.** The
  event detail should drop `votes` from entries while the event is live and in
  review, and return ranks only. Staff screens keep exact counts.
- **When results are announced**, publish the final ranks and the total
  number of valid votes. Whether each entry's own count is published is a
  team call: it's transparent, but it shows how close (or not) every entrant
  was.
- **Headline claims** like "1M+ fan votes" should come from the frozen recount
  of counted votes, so marketing and the result agree.

### What `/vote/` shows between events

`/vote/` should always say something true and point somewhere useful, never
"Entries are on the way." for an event that ended.

- **No event scheduled:** the latest results, if they're in the store, with
  links to Competitions and the season recap, plus newsletter or push sign-up
  for the next event.
- **Next event announced:** the upcoming state above.
- **An ended event with no stored results (Season 1 today):** the champion
  and a link to the season recap, not an empty entry list.

The no-event and ended states are done: `/vote/` shows them now.
"Latest results from the store" will follow once an event's results are
stored there.

On prod, until the next event is ready:

- **Keep the real `/vote/` page out of the build,** as now.
- **Send old links somewhere useful:** done in this repo. The prod deploy
  writes a small `/vote/` page that forwards to `/competitions/`, marked
  noindex, and a guard stops the build if the real page ever takes its place.
  A 301 rule in Amplify would be cleaner, if someone with access adds one.
- **Ship the page** in the release that opens the next event, and remove the
  forwarding page from `deploy.ps1` in the same release.

### Decisions needed

- Whether voting shows a rank-only top 5, and whether it goes dark for the
  final 24 hours.
- Whether final per-entry counts are published, or only ranks and the total.
- Whether someone with Amplify access should replace the forwarding page with
  a 301 rule.
