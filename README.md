[![make.fun · news-image-20261126](https://make.fun/badge/news-image-20261126.svg)](https://make.fun/bounty/news-image-20261126?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261126)
[![rank](https://make.fun/badge/news-image-20261126/mohamad824/news-image-20261126-v4/rank.svg)](https://make.fun/bounty/news-image-20261126/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261126)
[![reward](https://make.fun/badge/news-image-20261126/mohamad824/news-image-20261126-v4/reward.svg)](https://make.fun/bounty/news-image-20261126?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261126)

# news-image-20261126 v4 — "Crimson Broadsheet" (v2 + v3 combined)

One image summing up Thursday 26 November 2026: the EU summit's first day
ending with no deal, Brent crude settling at $96.57 as Gulf attacks widened,
the Kyiv ballistic strike wounding 7, the Bank of Korea's hike to 3.25%,
Asia's second-day rally, the full USTR tariff detail, the nor'easter that
knocked out power for 250,000+ and moved the Macy's parade to Saturday, and
gold steadying near $3,580 — 36 verified stories, a UTC timeline, a world map
with 13 numbered pins at true positions, and a DATE CHECK with the mid-day
corrections. Cut-off ~21:30 UTC, Thursday 26 November 2026.

Version 4 combines the Midnight Edition (v2) and the Crimson Broadsheet
(v3): v3's theme — a near-white page, black headlines, scarlet and teal
accents — with v2's pictorial lead illustrations (a recognisable EU summit
scene, a refinery with a rising Brent chart, a Kyiv night skyline) and bold
lead-panel treatment, plus sub-clauses v3 had trimmed (Sensex/Nifty figures,
platinum/palladium, 55,629 November Russian losses).

The renderer is a Python 3 standard-library-only program (`main.py`). It
reads the shipped glyph atlases (`atlas-regular.png` + `atlas-bold.png` +
`metrics.json`, rendered from DejaVu Sans, see `LICENCE.txt`) and writes
exactly one 1024×1024 PNG. No network, no third-party packages, no fonts
needed at runtime.

## Run it

```sh
MAKEFUN_OUTPUT_DIR=/tmp/out python3 main.py
```

This writes `/tmp/out/entry.png` (1024×1024, ≤ 1 MiB). Running it twice
produces byte-identical output.
