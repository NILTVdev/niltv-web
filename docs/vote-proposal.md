# Voting for the next competition: proposal

Status: draft for team review.

How fan voting should work for the next NIL TV competition. It builds on
[vote-current-state.md](vote-current-state.md) (what `/vote/` does today) and
[vote-systems-inventory.md](vote-systems-inventory.md) (the two vote systems
we already have). Each section ends with a recommendation and the decisions
it needs from the team.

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
