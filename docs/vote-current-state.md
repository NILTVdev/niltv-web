# /vote: current state

What the `/vote/` page is, what it shows today, and what happens when someone
opens it on prod. This is the baseline for the voting proposal that follows.
Checked on 2026-12-04 against `main` at `4d2094b`.

## Summary

- `/vote/` is not a static mock-up. It is a live voting screen: it reads
  events from the API, lists the entries of an open event with a Vote button,
  and sends votes to the API for signed-in, 18+ accounts.
- The only event in the API is NIL Star Season 1, which has ended and has no
  entries and no recap stored. So the page shows the Season 1 header followed
  by "Entries are on the way.", which reads as if something is coming.
- Prod never ships the page. `niltv.com/vote/` redirects (302) to
  `/not-found.html`, which answers 200, so visitors see "Off the Field / That
  page does not exist" and search engines see a soft 404.
- Nothing on the site links to `/vote/`. Anyone landing there came from an old
  link, a social post, or a typed URL.

## Fixed since

This document records `/vote/` as it was at `4d2094b`. Three of the problems
below were fixed on the `tdoherty/vote-proposal` branch that added it:

- **The closed state:** an ended event without stored results now says
  voting has closed, names the champion, and links to the season recap and to
  Competitions, instead of "Entries are on the way." An ended event never
  shows Vote buttons, and with no events at all the page says no vote is open.
- **The Vote buttons:** after a vote, every card updates together, so the other
  entries' buttons are disabled at once instead of after a reload.
- **Prod:** the prod deploy now writes a small `/vote/` page that forwards to
  `/competitions/` (noindex), instead of leaving visitors on the not-found page.
  The `deploy.ps1` comment that said niltv.com answers 404 is corrected.

Still open: the event data (dates and the "10 finalists" blurb), Season 1's
missing results, and a proper 301 rule in Amplify to replace the forwarding
page.

## How the page is built

| Piece | Where |
|---|---|
| Page shell: hero ("Vote", "Fan voting decides every NIL Star event. Windows open with each competition.") and an empty `#vote-mount` | [scripts/builders/build-sections.py](../scripts/builders/build-sections.py) (`VOTE PAGE`, around line 1019) |
| Promoted to `vote/index.html` with title "Vote \| NIL TV" | [scripts/builders/promote.py](../scripts/builders/promote.py) |
| Everything inside the mount: event lookup, entry cards, the vote call | `renderVote`, `renderVoteEvent` and `voteEntryCard` in [assets/js/app.js](../assets/js/app.js) (around line 2514) |

The nav marks Competitions as active on this page. There is no Vote item in
the nav.

### What the renderer does

1. `GET /v1/events`, drops the retired `evt-nilrapstar-s1`, and picks the first
   `live` event, else the first `upcoming` one, else the first event of any
   status.
2. `GET /v1/events/{id}` for that event's detail and entries.
3. Draws one of four states:

| Event state | What the page shows |
|---|---|
| `upcoming` | Start date, "Entries are being collected now" and a Submit Your Audition button when the event has a `submitUrl` |
| `ended` with a `recap` | A Final Leaderboard: rank, name and vote count, with the champion highlighted |
| `live` (or `ended` with no recap) with entries | A card per entry: photo, name, school and sport, bio, vote count, an Audition button and a Vote button |
| Any state with no entries | "Entries are on the way." |

If either request fails, it shows "Events are unavailable right now."

### Casting a vote

- The Vote button needs a NIL TV account. Signed-out visitors get the sign-in
  dialog first, and the vote goes through once they sign in.
- The call is `POST /v1/events/{id}/vote` with `{ entryId }` and the account's
  token. The API lives in `niltv-app`;
  [vote-systems-inventory.md](vote-systems-inventory.md) covers how it checks
  votes.
- The page shows the API's error codes as plain messages:

| Code | Message |
|---|---|
| `AGE_GATE` | You must be 18 or older to vote. |
| `WINDOW_CLOSED` | Voting is closed for this event. |
| `ALREADY_VOTED` | You already voted in this event. |
| `INVALID_ENTRY` | That entry is no longer available. |

- After a vote, that card's button changes to "✓ Your Vote" and its count goes
  up by one in the browser; the count is not re-read from the API. The other
  cards keep their Vote buttons until the page reloads, and pressing one gets
  "You already voted in this event." because an account gets one vote per
  event. On a later visit, a signed-in voter sees every button disabled.

## What it shows today

Rendered headlessly against both APIs on 2026-12-04. Both return one event,
`evt-nilstar-s1`, with status `ended`, no entries and no recap.

| | Dev API | Prod API |
|---|---|---|
| Header | Ended · NIL STAR · Season 1 | Ended · NIL STAR · Season 1 |
| Dates shown | July 13 - July 19 | July 12 - July 19 |
| Blurb | Champion: Bella Calvanese | $10,000 grand prize · 10 finalists |
| Body | Entries are on the way. | Entries are on the way. |

Problems in what the page says:

- **"Entries are on the way."** is the empty-entries message, and an ended
  event with no recap falls through to it. For a finished season it reads as
  if voting is about to start.
- **No results.** The Season 1 entries and vote counts were never stored in
  the API, so the page cannot show the Final Leaderboard it was built for.
  The 1M+ fan votes quoted on the recap page did not go through this API.
- **The dates disagree.** The dev and prod events store different times (the
  prod window starts at midnight UTC, which is July 12 in US time zones), and
  both end on July 19, while the season recap has Round 2 voting opening July
  13 and the champion crowned July 22.
- **The prod blurb says "10 finalists"**, while the recap page and
  Competitions say Top 20.

## What happens on prod

- `deploy.ps1` leaves `vote` out of the prod artifact. It is added only to the
  dev list (`$items`, around line 241), and the comment above `$pages` says
  "Prod additionally excludes vote/partners (dev-only)".
- `scripts/build-pages.mjs` adds `vote/` to the sitemap only when the build
  is not for prod.
- Opening `https://niltv.com/vote/` (or `www.niltv.com/vote/`) returns:

  ```
  HTTP/1.1 302 Moved Temporarily
  Location: /not-found.html
  ```

  and `/not-found.html` answers `200` with "Off the Field / That page does not
  exist. The action is back on the network." and buttons to the homepage and
  Channels.

- That redirect comes from a catch-all rule in the Amplify console, not from
  this repo, and it applies to every missing path. Reading the Amplify rules
  needs `amplify:GetApp` access, which this review didn't have, so the rule
  text itself is unconfirmed.
- The comment in `deploy.ps1` about `communitystar` says "niltv.com answers
  404 for it". In practice it is a 302 to a 200 page, for `/vote/` and any
  other missing path.

Why visitors leave: someone who followed a Season 1 "vote" link gets a "page
does not exist" screen with no mention of NIL Star, the result, or what comes
next. Nothing points them to the Season 1 recap or to Competitions.

## Open questions for the team

- Where were the Season 1 votes cast and counted, given they never reached
  the events API? That is the only record of how the first season was run.
- Should the Season 1 entries and final leaderboard be loaded into the API so
  `/vote/` (and the app) can show the real result?
- Which dates and finalist count are correct for the Season 1 event record?
- Who has access to the Amplify redirect rules? The forwarding page now covers
  `/vote/`, but a 301 rule there would be cleaner, and the same catch-all
  turns every missing page into a 302 to a page that answers 200.
