# Creator Outreach & Campaign Manager

Run influencer and UGC creator campaigns end to end — pipeline, vetting,
fair rates, outreach follow-ups, deliverables, disclosure, usage rights,
performance and client-ready reports — from one local Python CLI.

A standard-library-only tool (no API key, no network, no subscription)
built for freelancers, small brands and agencies who run creator
campaigns out of a spreadsheet because the dedicated platforms are priced
for enterprise marketing teams.

## The problem and the gap

Creator marketing is now a normal growth channel for small brands, but
the tooling is split in two bad directions:

- **Dedicated platforms** (Modash, GRIN, Heepsy, Aspire and similar)
  typically start around **$49–200+ per month**, often with annual
  contracts and seat limits. That is hard to justify when you run two
  campaigns a quarter with fifteen creators.
- **Spreadsheets** are free but break in predictable ways: nobody knows
  who was contacted when, follow-ups get forgotten, a creator quotes
  $2,500 for an audience that is mostly bought followers, a post goes
  live without the #ad disclosure, usage rights quietly expire while the
  ad is still running, and at the end nobody can say what the campaign
  actually returned per dollar.

Generic CRMs sit in the middle but need manual setup and know nothing
about engagement rates, CPM, disclosure or usage rights.

This tool fills that gap locally and for free: it keeps the whole
workflow in one JSON file you own, checks creators before you pay them,
tells you who to chase today, and proves the results afterwards.

## Who it benefits

- **Freelancers** running creator outreach for clients: a pipeline with
  follow-up dates instead of sticky notes, and a Markdown/HTML campaign
  report you can send the client.
- **Small brands** booking creators directly: vetting scores and
  fair-rate checks before money changes hands.
- **Small agencies**: budgets committed vs spent per campaign, overdue
  deliverables, expiring usage rights and unpaid live posts on one
  dashboard.

## Features

- **Creator pipeline** — add/list/show/edit/remove creators across
  Instagram, TikTok, YouTube, X, LinkedIn and Facebook: handle, niche,
  followers, average views, engagement rate, email, rate per post,
  location, tags, pipeline status (prospect → contacted → replied →
  negotiating → booked, plus declined/ghosted), last-contacted date and
  notes. Clear, field-level validation errors.
- **Vetting score (0–100, grade A–F)** — engagement vs platform
  benchmark, views/followers ratio, contactability, rate sanity and
  profile completeness, with every reason spelled out. Fake-follower
  risk flags: very low engagement for the audience size, views far
  below followers, suspiciously high engagement, missing email.
- **Fair-rate estimator** — estimated rate range from platform, expected
  views and engagement, plus the CPM/CPE of the quoted rate and an
  underpriced / fair / overpriced verdict.
- **Campaigns** — brand/client, budget, dates, goal, status, with budget
  **committed vs spent vs remaining** tracked from real assignments.
- **Assignments (deliverables)** — creator × campaign with deliverable
  type (reel/post/story/video/UGC/live), due date, fee + product value,
  usage-rights expiry, disclosure required/confirmed, status
  (agreed → content-due → submitted → approved → live → paid), post URL
  and post metrics (views, likes, comments, shares, saves, clicks,
  orders, revenue).
- **Outreach** — pitch, follow-up-1 and follow-up-2 templates with merge
  fields (creator name/handle/niche/platform, brand, campaign, fee,
  deliverable), a mark-contacted action, and an automatic follow-up
  list: 3 days no reply → follow-up 1, 7 days → follow-up 2, 14 days →
  suggest marking ghosted.
- **Performance** — per-assignment, per-creator and per-campaign CPM,
  CPE, CPC, cost per order, ROAS, ROI and engagement rate, plus a
  best-to-worst creator ranking. Unposted deliverables never drag down
  ROAS; cancelled work never counts.
- **Dashboard + alerts** — pipeline counts, follow-ups due, overdue and
  due-soon deliverables, live posts missing confirmed disclosure, usage
  rights expiring within 14 days, unpaid live deliverables, campaigns
  over budget, and booked creators with no assignment.
- **Import/export** — CSV creator import that understands spreadsheet
  header aliases (`Username`, `Subscribers`, `ER %`, `Rate Per Post`…),
  deduplicates on handle+platform and reports bad rows instead of
  aborting. Export creators to CSV; export campaign reports as
  Markdown, JSON, CSV or a self-contained HTML file (inline CSS, no
  JavaScript).
- **Safe local storage** — atomic JSON store with a `.bak` backup (a
  crash mid-write cannot corrupt your data; a damaged file recovers
  from the backup). All money is integer cents, so budget maths is
  exact. `--data` chooses the file.

## Install and run

Requires Python 3.9+. No dependencies to install.

```bash
git clone https://github.com/hasnaat-anjum/creator-outreach-campaign-manager.git
cd creator-outreach-campaign-manager
python3 -m creator_outreach --help
```

Data lives in `creator-outreach.json` by default; pass
`--data path/to/file.json` before the command to use another file.

## Demo

```bash
python3 -m creator_outreach --data demo.json demo
python3 -m creator_outreach --data demo.json dashboard
python3 -m creator_outreach --data demo.json creators vet omar.travels
python3 -m creator_outreach --data demo.json campaigns report 1
python3 -m creator_outreach --data demo.json performance rankings
```

The demo seeds 10 creators across all six platforms, 2 campaigns and 8
assignments (including one 920k-follower account the vetting score
correctly fails, an over-budget campaign, and a live post missing its
disclosure confirmation). Sample outputs generated from the demo are in
[`examples/`](examples/).

## Usage examples

```bash
# Add a creator (money is in dollars, stored as exact cents)
python3 -m creator_outreach creators add --name "Maya Chen" \
  --handle maya.glows --platform instagram --niche skincare \
  --followers 85000 --avg-views 42000 --engagement-rate 4.2 \
  --email maya@example.com --rate 400 --location "Toronto, Canada"

# Vet before you pay, and check the quoted rate
python3 -m creator_outreach creators vet maya.glows
python3 -m creator_outreach creators rate maya.glows

# Import an existing spreadsheet export
python3 -m creator_outreach creators import creators.csv

# Campaign + deliverable
python3 -m creator_outreach campaigns add --name "Spring Glow Launch" \
  --brand "Lumière Skincare" --budget 3500 --status active
python3 -m creator_outreach assignments add --creator maya.glows \
  --campaign 1 --deliverable reel --fee 400 --product 50 \
  --due 2026-01-10 --usage-expiry 2026-04-10

# Outreach
python3 -m creator_outreach outreach template pitch \
  --creator maya.glows --campaign 1
python3 -m creator_outreach outreach mark-contacted maya.glows
python3 -m creator_outreach outreach follow-ups

# After posting: record metrics, then report
python3 -m creator_outreach assignments metrics 1 --views 60000 \
  --likes 4200 --comments 180 --shares 240 --saves 380 \
  --clicks 900 --orders 45 --revenue 1350 --status live
python3 -m creator_outreach assignments update 1 \
  --disclosure-confirmed --post-url https://example.com/post
python3 -m creator_outreach campaigns report 1 --format html -o report.html

# Daily check
python3 -m creator_outreach dashboard
```

## How the numbers work

- **Cost** of an assignment = fee + product value.
- **CPM** = cost per 1,000 views; **CPE** = cost per engagement
  (likes + comments + shares + saves); **CPC** = cost per click;
  **cost per order**, **ROAS** = revenue ÷ cost, **ROI** =
  (revenue − cost) ÷ cost. Metrics with a zero denominator show `n/a`
  instead of a made-up number.
- **Vetting benchmarks** are documented rules of thumb per platform
  (typical engagement rate, views/followers ratio and base CPM), not
  scraped data — the score always shows its reasons so you can overrule
  it. See `creator_outreach/vetting.py`.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

104 tests covering money parsing, validation, vetting and fair-rate
maths, follow-up cadence, performance metrics, dashboard alerts, CSV
import aliases/dedup, store atomicity/backup recovery, report exports
and CLI workflows.

## Technologies

Python 3 standard library only (`argparse`, `csv`, `json`, `datetime`).
No third-party packages, no network calls, no API keys.

## Project structure

```
creator_outreach/
  cli.py          command-line interface
  models.py       records + validation
  store.py        atomic JSON store with .bak backup
  money.py        integer-cents money helpers
  vetting.py      vetting score + fair-rate estimator
  outreach.py     pitch/follow-up templates + cadence
  performance.py  CPM/CPE/CPC/ROAS, budgets, rankings
  alerts.py       dashboard + alerts
  exports.py      CSV import/export, Markdown/JSON/CSV/HTML reports
  demo.py         realistic demo data
tests/            unittest suite (104 tests)
examples/         sample outputs generated from the demo
```

## Author

**Hasnaat Anjum** — [github.com/hasnaat-anjum](https://github.com/hasnaat-anjum)

Part of the Daily Project Series: one complete, practical project a day
across AI automation, digital marketing, SEO, eBay dropshipping,
marketplace tools and frontend development.

## License

MIT — see [LICENSE](LICENSE).
