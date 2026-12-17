# Finale kit (live pitch, Sun 20 Dec 2026, New Delhi)

| File | What it is |
|---|---|
| [PITCH_SCRIPT.md](PITCH_SCRIPT.md) | 10-minute run sheet, presented from the live site in presenter mode (`?present=1`, ← →) |
| [QA_PREP.md](QA_PREP.md) | 25 likely judge questions (non-technical and technical) with short, evidence-backed answers |
| [BACKUP.md](BACKUP.md) | Fallback ladder (live → recorded run → laptop server → file → PDF → video) and the pre-flight checklist |
| [deck.html](deck.html) → [`submission/Crucible_Finale_Deck.pdf`](../../submission/Crucible_Finale_Deck.pdf) | 12-slide deck generated from `reports/*.json` |

## Slide list (deck mirrors the pitch)
1. We build exams for AI programmers, and then we test the exams
2. Auto-generated coding exams are often secretly broken
3. A factory that inspects its own exams (+ everyday word ↔ Harbor term)
4. Meet one exam: Duration ("1h30m")
5. The 7 inspections, with real results
6. Spot the bluffer: the marking grid for exam A (the live demo moment)
7. Factory replay: exam C blames and repairs its answer key
8. Five different kinds of change · Variation Score
9. Real AI programmers sat the exams: the same trap on exam C
10. Anyone can re-run it · cost
11. How Crucible meets each judging criterion
12. Close + links

## Regenerate
```bash
python -m crucible.cli timeline            # reports/timeline.json + reports/plain.json (no LLM)
python scripts/build_deck.py               # deck.html + PDF (needs Playwright + Edge/Chromium)
python scripts/snapshot_data.py            # offline data snapshot for the site
python scripts/snapshot_data.py --record https://13-207-138-23.sslip.io   # recorded real runs (fallback)
python scripts/check_numbers.py            # every number in the pitch material matches numbers.json
```

If the organisers require the official Google Slides template, copy each slide's title and content from `deck.html` (one `<section>` per slide). Speaker notes are the matching sections of PITCH_SCRIPT.md.
