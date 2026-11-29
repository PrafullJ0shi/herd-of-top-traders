# social finder

Collects full Hyperliquid wallet addresses that are tied to a public handle, so identifiable traders can be fed into the same screens as every other wallet.

Source: `research/social_finder.py`. Output: `data/universe/social.json`, ingested by `research/fastscan.py`.

## Purpose

Anonymous leaderboard rows say little about who is behind them. Some traders publish their address on purpose: in the display name of their wallet, in a Telegram alert channel, in a repository, in a post. Those addresses are a different sample from the leaderboard, and a public handle makes the track record checkable by anyone. The finder harvests them with their source link and nothing else.

![Social finder flow](social-finder-flow.svg)

## Sources

| Source | How | What is kept |
|---|---|---|
| Leaderboard display names | one read of the public leaderboard file; rows with an owner-chosen name | address, the name, and the X handle when the name contains `x.com/<handle>` or `@<handle>`; names shaped like e-mail addresses are dropped |
| Telegram channel previews | public web preview `https://t.me/s/<channel>`, paged backwards with `?before=<id>` (25 pages per channel, 0.4 s apart) | address, channel, link to the message |
| GitHub files | repository search, then the file tree, then raw text files (`md`, `json`, `csv`, `txt`, `py`, `yaml`, `ts`, under 400 kB) | address, repository owner, link to the file |
| X posts | read-only results of the X plugin (full-archive search, user bios) saved as JSON in `research/social/x_raw/`; the finder parses them offline | address, `@handle` from the post URL, link to the post |

Reddit blocks anonymous scripted access (HTTP 403), so Reddit posts are read through a normal web search and entered by hand into `data/census_src/candidates.json`. Hyperdash's API needs a key and its pages are rendered in the browser; Dune dashboards need a login. Neither is used.

## Install and run

```bash
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m research.social_finder          # all sources; reads research/social/x_raw/*.json if present
.venv/bin/python -m research.fastscan ingest        # pull social.json into the scan table
```

The X step does not call X itself. Run the searches with the X plugin, save each result file under `research/social/x_raw/`, then run the finder. X's limits apply to those reads: 30 calls a minute, 1,000 a day, 25 posts per call.

## Command line

| Argument | Meaning |
|---|---|
| none | run every source and write the output |
| `--x` | force the X import even if the folder is empty |

Constants at the top of the file: the Telegram channel list (`TG`), the GitHub queries (`GH_QUERIES`), and the GitHub API budget (40 unauthenticated calls per run).

## Rate limits

Telegram previews are fetched one page every 0.4 seconds. GitHub's unauthenticated API allows 60 requests an hour, so the finder stops at 40 and the raw file downloads do not count against it. The leaderboard is one file. Nothing here touches the Hyperliquid info API; that budget is spent later by fastscan.

## Output schema

`data/universe/social.json` is a JSON array. One element per address, platform and handle:

```json
{"address": "0x...", "platform": "telegram", "handle": "t.me/<channel>", "url": "https://t.me/<channel>/<id>"}
```

| Field | Meaning |
|---|---|
| `address` | 42-character lower-case address |
| `platform` | `leaderboard-name`, `telegram`, `github` or `x` |
| `handle` | the public handle or channel, as published |
| `url` | link to the exact public page or message |
| `x_handle` | leaderboard names only: true when the name carries an X handle |

A summary is written to `data/universe/social_report.json`: addresses per platform and the total after removing duplicates.

## Checkpoint and resume

The finder is a single short pass and rewrites its output each time, so there is nothing to resume. Fastscan's `ingest` is idempotent, so running the finder again only adds new addresses and new source tags.

## From address to verdict

A harvested address goes through fastscan stages A, B and C like any other. Being named or having a handle gives no credit and no exemption: a famous wallet that is a market maker is rejected as a market maker.

## Limits and caveats

- Shortened addresses such as `0x1234...abcd` are common in posts and cannot be resolved to a full address, so they are discarded.
- A posted address proves only that someone posted it. It is not evidence that the poster owns it, and posts can be promotion.
- The X reads are shallow: about 19 searches returned three usable addresses, none of them a retail trader. Handles in display names and Telegram alert channels give far more.
- Telegram channels that publish alerts often list market makers and funds; the screens remove those.

## Ethics

Public pages only, public handles only. The finder reads and never posts, follows, messages or contacts anyone. It stores a handle only where the owner published it next to the address (a wallet display name, a channel, a repository, a post), keeps the link to that source, and drops e-mail style names. The site shows such a trader only by that public handle with the source link. If someone asks to be removed, delete their rows from `social.json` and re-run the merge.

## Per-source counts (29 Nov 2026, 11:03 AM IST)

Wallets in the fastscan universe by source (a wallet can have several): leaderboard 46,956; vault leaders 6,846; GitHub 4,148; trade feed 3,400; leaderboard names 1,482; Telegram 1,239; Hypurrscan aliases 475; leaderboard all-windows 400; explorer feed 398; vaults 362; web (hypertide 180, underhyper 176, alphayou 100, github 31, wangr 20, hydromancer 10, reddit 5); public labels 27; X 3. Total distinct: 57,749. Measured finder rate: Telegram and GitHub pulls take seconds per source; the limit is the downstream stage A to C screen, not discovery.
