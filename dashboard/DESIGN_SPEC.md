# Dashboard design specification

This is the build specification for P06. It is meant to be complete: if it does not say how something looks or behaves, the simplest option consistent with it is right, and the question goes in the P06 pass log under "Spec questions" for P09 to answer. Never add a number, colour, size or behaviour that is not here or in the tokens file.

Companion files:
- `CONTRACT.md` (data)
- `QA_SPEC.md` (automated checks)
- `TASKS_FOR_SOL.md` (ordered work list)
- `src/styles/tokens.css` (the tokens below, as CSS variables)
- `src/state/presets.ts` (the presets)
- `src/state/mode.ts` (the two modes)
- `src/engine/` (all explore statistics)

Decisions: [D-079] stack, [D-080] contract and the two classes of number, [D-081] modes, [D-082] palette and type, [D-083] guards, [D-084] presets, [D-086] lead-lag variants, [D-087] KPI cards.

---

## 1. Audience, job and tone

- **Reader:** an investment committee deciding whether to hedge or rebalance equity exposure when crude or the rupee moves sharply. Members are financially literate but not econometricians. The second reader is the evaluator, who checks every number against its source.
- **Job of the page:** answer the committee's question first (headline, action, confidence), then show the evidence in the order a sceptic would ask for it, then show how every number can be traced.
- **Register:** the research pages of a serious markets publication. The page is calm, dense and legible, with no decoration, gradients, glow, animated counters or emoji. Sentences are short and plain, and every chart title states its takeaway.
- **Light theme is primary.** Dark is priority 2 (§11).
- **Language rules (AGENTS.md §9):**
  - No causal verbs. Write "moves with", "is associated with", "coincident with", never "drives", "causes" or "predicts" for an in-sample fit.
  - Events are "coincident with" a break.
  - Every FX element carries "USD/INR is INR per 1 USD; a positive return means the rupee weakens."

## 2. Design idea

The one memorable element is **the headline with its interval**. The key number appears in the sentence. Directly under the sentence sits a single thin horizontal interval glyph: a 2px line from CI low to CI high on a small zero-anchored scale, with a 10px tick at the point estimate and a hairline at zero. The page opens on the claim and its uncertainty together, which is the whole argument of the study (one number, one interval, one action).

Everything else stays quiet:
- one surface colour;
- hairline rules between sections (no cards with shadows);
- left-aligned text;
- a single accent (`--accent`) used only for interface state (focus, active toggle, links).

Data colours belong to the five series only.

## 3. Design tokens

All values live in `src/styles/tokens.css`. Components use the CSS variables, never raw hex. ECharts reads the same values through `src/charts/theme.ts`, which P06 writes by reading `getComputedStyle(document.documentElement)` so there is one source.

### 3.1 Neutrals and interface colours (light)

| Token | Hex | Use | Contrast (WCAG 2) |
|---|---|---|---|
| `--page` | `#f3f5f7` | page background | — |
| `--surface` | `#ffffff` | sections, top bar, charts | — |
| `--ink` | `#16232f` | primary text, numbers | 15.96 on surface, 14.61 on page |
| `--ink-2` | `#4a5866` | secondary text, subtitles, axis titles | 7.29 / 6.67 |
| `--ink-3` | `#5d6a77` | source lines, footnotes, ticks | 5.54 / 5.07 |
| `--hairline` | `#dde3e9` | section rules, table rules | — |
| `--rule` | `#c5ced7` | control borders | — |
| `--grid` | `#e7ebef` | chart gridlines (horizontal only) | — |
| `--axis` | `#b8c2cc` | axis lines, zero lines | — |
| `--accent` | `#1b4f72` | focus ring, active toggle, links | 8.72 / 7.98; white on accent 8.72 |
| `--accent-wash` | `#e6eef4` | active toggle background | — |
| `--explore-bg` / `--explore-ink` | `#fbb315` / `#16232f` | explore label | 8.79 |
| `--fixture-bg` / `--fixture-ink` | `#b42829` / `#ffffff` | fixture banner | 6.41 |
| `--unfrozen-bg` / `--unfrozen-ink` | `#fff4d6` / `#7a4f00` | unfrozen banner | 6.51 |
| `--good` / `--bad` | `#0a7a1e` / `#b42829` | gate pass and fail ticks (always with ✓ / ✗ and a word) | ≥ 4.5 on surface |
| `--holdout-wash` | accent at 6% | holdout period shading | — |
| `--anomaly-wash` | amber at 16% | anomaly window shading | — |

Every text pairing above is ≥ 4.5:1. No text is set in a series colour (dataviz rule: text wears text tokens).

### 3.2 Series colours (fixed across every chart, never re-ordered) [D-082]

| Series | Token | Light | Dark (P2) | Label |
|---|---|---|---|---|
| Brent, USD | `--s-brent-usd` | `#f47230` | `#e76624` | Brent (USD) |
| Brent, INR | `--s-brent-inr` | `#6a4ce2` | `#9887ef` | Brent (INR) |
| USD/INR | `--s-usdinr` | `#00b894` | `#00a888` | USD/INR |
| Nifty 50 | `--s-n50` | `#257de0` | `#338ced` | Nifty 50 |
| Nifty 500 | `--s-n500` | `#ee7fac` | `#e24d8b` | Nifty 500 |

These are slots from the dataviz reference palette in a validated order, checked with `validate_palette.js`:
- **Light, adjacent pairs:** all PASS. Worst CVD ΔE 13.1, worst normal-vision ΔE 23.0.
- **Dark, adjacent pairs:** all PASS. Worst CVD ΔE 15.1, normal-vision ΔE 19.4.
- **Pairs that share a chart, all-pairs mode:** {N50, N500}, {Brent-USD, Brent-INR} and {Brent-USD, USD/INR, Brent-INR} all PASS in both modes.
- **The full five, all-pairs:** FAIL by design (aqua vs magenta). So no chart draws more than three series at once, except small multiples, where each panel has one series.
- **Contrast WARN:** orange, aqua and magenta are below 3:1 on white. The required relief is that every line chart with series colours has direct end-labels **and** a data-table toggle (both are mandatory below).

Pairs are drawn in the colour of their **first-named factor** (Brent-USD–N500 is orange). When two indices are shown for one factor, N50 is a solid line and N500 a dashed line (6 4), so identity never rests on colour alone.

### 3.3 Correlation scale (heatmap and any cell that encodes r) [D-082]

This is a stepped diverging scale. The arms are matched in OKLCH lightness, and the midpoint is neutral grey. It is a piecewise `visualMap` with these bins (inclusive lower edge):

| r range | Fill | Cell label ink |
|---|---|---|
| −1.00 … −0.60 | `--div-neg-3` #75181a | white (11.0:1) |
| −0.60 … −0.40 | `--div-neg-2` #b23132 | white (6.2:1) |
| −0.40 … −0.30 | `--div-neg-1` #e66f69 | ink (5.2:1) |
| −0.30 … −0.20 | `--div-neg-0b` #f19a93 | ink (7.4:1) |
| −0.20 … −0.10 | `--div-neg-0a` #f8c3bd | ink |
| −0.10 … +0.10 | `--div-mid` #efefef | ink (13.9:1) |
| +0.10 … +0.20 | `--div-pos-0a` #b6d5f8 | ink |
| +0.20 … +0.30 | `--div-pos-0b` #84b9f3 | ink (7.8:1) |
| +0.30 … +0.40 | `--div-pos-1` #519ced | ink (5.6:1) |
| +0.40 … +0.60 | `--div-pos-2` #1b64be | white (5.8:1) |
| +0.60 … +1.00 | `--div-pos-3` #0e3d7e | white |

The 450 steps of the reference ramp are skipped because neither ink nor white reaches 4.5:1 on them. Non-significant cells (CI contains 0; for annual, |r| below the critical r) keep their fill at 35% opacity over the surface **and** get a 45° hatch ("Lines" texture, 1px `--ink-3` at 6px spacing) **and** their label reads `+0.04 (n.s.)`. That way significance is never colour-only. Diagonal cells are `--surface` with an em dash.

The legend is a horizontal stepped bar under the heatmap, labelled −1, −0.6, −0.4, −0.2, 0, +0.2, +0.4, +0.6, +1 (whitelisted scale labels, not facts).

### 3.4 Typography [D-082]

- **Families:** IBM Plex Sans (400, 500, 600) for everything; IBM Plex Mono (400, 500) for `.num`. Both are SIL OFL 1.1 (LICENSING.md), Latin subset, woff2, inlined. Plex was chosen because its tabular figures are distinct from its text, its Mono partner shares metrics for aligned columns, and it is not a default system face.
- **Where each face goes:**
  - `.num` (Plex Mono, tabular) for KPI values, table cells, axis ticks, sha256 and IDs.
  - `.fact` inside prose stays in Plex Sans with `tabular-nums lining-nums`, so numbers in a sentence do not change face.
- **Scale** (rem at 16px root):

| Token | Size | Weight | Use |
|---|---|---|---|
| `--fs-hero` | 36px / 1.2 | 500 | headline sentence (28px under 900px) |
| `--fs-xl` | 28px / 1.2 | 500 (Mono) | KPI values |
| `--fs-lg` | 22px / 1.25 | 600 | section titles (h2) |
| `--fs-md` | 17px / 1.35 | 600 | chart titles (h3), top-bar title |
| `--fs-base` | 15px / 1.5 | 400 | body, subtitles (ink-2) |
| `--fs-sm` | 13px / 1.45 | 400 | captions, table cells, chips |
| `--fs-xs` | 12px / 1.4 | 400 | axis ticks, source lines, footer |

- **Measure:** prose blocks max 72ch; the headline sentence max 30ch, with `text-wrap: balance`.
- **Case:** sentence case everywhere. No all-caps labels, and no letter-spaced eyebrows above headings. The only uppercase strings are the literal state words FIXTURE, UNFROZEN and the action codes inside the chip's `data-action` (the chip's visible text is title case: "Act", "Review", "Monitor", "No action").

### 3.5 Space, shape, elevation

- **Spacing scale** (4px base): 4, 8, 12, 16, 24, 32, 48, 64 (`--sp-1` … `--sp-8`).
  - Section padding: 32px top, 24px sides.
  - Gap between charts: 24px.
  - Chart internal padding: 16px.
- **Radii:**
  - `--radius-sm` 3px for chips, toggles and inputs.
  - `--radius-md` 6px for the drawer and tooltips.
  - Sections have no radius: they are full-width bands separated by hairlines.
- **Shadows:** only the sticky top bar has one (a 1px hairline). Tooltips use a 1px `--rule` border, no shadow.

### 3.6 Number formatting (all reading numbers come pre-formatted from facts)

- Facts render `Fact.display` verbatim. Never re-format a fact.
- CI text is `formatCI(fact)` → "−0.96 to −0.70", always prefixed "95% CI ".
- Formatting of chart data in tooltips and data tables (`src/format/chart.ts`, P06) mirrors the fact kinds:
  - correlations `+0.12` (2 dp, sign always shown);
  - betas `+0.12`;
  - returns `+1.23%` (2 dp, sign);
  - levels `25,648.50`;
  - probabilities `12.3%`;
  - pp `+4.5 pp`;
  - dates `2026-11-27`;
  - lags `k = +1`.
- The minus sign is U+2212 "−" in all rendered text (the facts already use "-"; display swaps it only in chart data, never in facts, so parity holds).
- **Units are always shown:** "% per 1% move", "pp", "USD/bbl", "INR/bbl", "INR per USD", "index points", "sessions".
- Tabular numerals for every number.

## 4. Copy glossary (use these words, nothing else)

| Thing | Label | Short |
|---|---|---|
| r_brent_usd | Brent crude, priced in dollars | Brent (USD) |
| r_brent_inr | Brent crude, priced in rupees | Brent (INR) |
| r_usdinr | US dollar in rupees (USD/INR) | USD/INR |
| r_n50 | Nifty 50 total return | Nifty 50 |
| r_n500 | Nifty 500 total return | Nifty 500 |
| pair x__y | "Brent (USD) and Nifty 500" | Brent (USD) · N500 is NOT allowed; always "and" |
| signed-off view | Signed-off view | — |
| explore | Exploring selected period — not the signed-off result | — |
| CI | 95% confidence interval / "95% CI" | — |
| holdout | Holdout (2024–26, sealed until the protocol was frozen) | Holdout |

Banned words anywhere in the UI: proves, causes, caused by, drives, guaranteed, alpha, predicts (for in-sample fits), plus the banned claims list in AGENTS.md invariant 14.

## 5. Layout, top bar and modes

### 5.1 Grid

- **Desktop first, 1440px:** content max width 1392px (24px gutters), 12 columns, 24px gaps.
- **1280px:** same grid; charts shrink.
- **Under 900px:** a single column. Small multiples stack two-up under 900px and one-up under 600px. The top-bar filters collapse into a "Filters" disclosure button.
- Sections follow §6 in order. Each is a `<section>` with an `h2` (the takeaway question) and a subtitle `p` (plain English), separated by a 1px `--hairline` rule and 32px padding.

### 5.2 Sticky top bar

```
┌──────────────────────────────────────────────────────────────────────────────────────────────┐
│ Crude, Rupee and Nifty            Data as of 2026-11-27            [Signed-off view]         │
│ Period [Full sample ▾] 2016-04-01 → 2026-11-27   Frequency (Daily|Weekly|Monthly|FY)         │
│ Crude priced in (USD|INR|Both)   Index (Nifty 50|Nifty 500|Both)          [Reset]            │
└──────────────────────────────────────────────────────────────────────────────────────────────┘
```

- **Row 1:**
  - title (`--fs-md` 600);
  - "Data as of " + the cutoff fact (`data-fact-id`);
  - the mode badge, right-aligned: "Signed-off view" (outline) or "Exploring" (amber fill).
- **Row 2 — Period control:**
  - A preset select (`src/state/presets.ts`: Full sample, Pre-COVID, COVID 2020, Russia–Ukraine 2022, West Asia 2026, Holdout 2024–26, Custom).
  - Two `<input type="date">` fields bounded to [analysis_start, cutoff]. Choosing dates sets the select to Custom.
  - The selected preset shows its anchor in a tooltip, for example "Anchored on 2022-02-24: Russian military operations in Ukraine begin (R-042)".
- **Row 2 — Frequency:** a segmented control Daily, Weekly, Monthly, FY. FY is disabled in explore mode, with the tooltip "Annual figures exist only for the full sample (n = 10 years)".
- **Row 3:**
  - Crude priced in: USD, INR, Both.
  - Index: Nifty 50, Nifty 500, Both.
  - Reset (returns all filters to default and the mode to signed-off; disabled when already default).
- **Controls:** native elements or `role="radiogroup"` with arrow-key support, each with a visible label.
- **URL hash state:** `#p=<preset|custom>&s=YYYY-MM-DD&e=YYYY-MM-DD&f=d|w|m|fy&c=usd|inr|both&i=n50|n500|both`. Loading a hash restores the view. An invalid hash falls back to the defaults with a one-line notice. No server is involved.

### 5.3 Banners (above the top bar, not sticky)

- **FIXTURE** (`meta.data_source = fixture`): red, role="alert", "⚠ FIXTURE — NOT REAL DATA: synthetic numbers for building and testing only."
- **UNFROZEN** (`meta.frozen = false`): pale amber, role="status", "UNFROZEN: facts are not yet signed off; numbers may change."
- **Placeholders** (`meta.placeholders` non-empty): inside the affected section only, a grey note "Pending: <file> is exported after <pass>."

### 5.4 The two modes [D-081]

- **Signed-off view (default).** Renders only `facts.json` values and precomputed results. Filters at their defaults: Full sample, Daily, crude USD, index Both. The footer shows the facts sha256, build time and commit. Crude unit, index and the heatmap frequency toggle switch between precomputed signed-off results and do **not** enter explore mode.
- **Explore mode.** Entered when the date range or the top-bar frequency leaves its default (`isExplore` in `src/state/mode.ts`). Then:
  - The badge turns amber, "Exploring".
  - A persistent amber label is pinned under the top bar: "Exploring selected period — not the signed-off result" with a [Reset to signed-off] button. It is never dismissible while exploring.
  - Charts that depend on the period are recomputed client-side through `src/engine` only: heatmap (daily, weekly, monthly), rolling chart (filtered and recomputed for the window), lead-lag bars, KPI strip "latest vs history" recomputed within the period, beta cards (OLS point estimates).
  - Every recomputed number is chart data with an explore marker (`data-explore="true"`). It is never a fact and never carries `data-fact-id`.
  - Recomputed betas show "OLS point estimate; HAC intervals are in the signed-off view."
  - Recomputed correlations show the Fisher CI and n.
  - Disable the shock-type filter and show “Daily shock-type data is unavailable. See Regimes for bucket-level results.” The signed-off Regimes section retains its shock-type panel [D-058, D-088].
  - Sections built only from frozen analyses (Q5 tables, regimes, decision tests, data notes) stay on signed-off values and show the note "Signed-off result (full sample); not recomputed for the selected period."
  - The headline, commentary and playbook **never** change and never show explore values.
- **Insufficient data.** The engine returns `{kind: "insufficient", message}`. The chart area shows the message in `--ink-2` on the surface, with the n and the minimum (for example "Not enough data for a correlation: 12 observations in this selection; at least 20 needed."). The chart is never blank, and no NaN appears.

## 6. Sections (in this order)

Every section has:
- an `h2` (the IC question);
- a plain-English subtitle;
- a "How to read this chart" button (ⓘ, `aria-expanded`) that opens a small panel with the text given below.

Every chart has:
- a takeaway title (`h3`) built from facts;
- the chart;
- a source line in `--ink-3` (`--fs-xs`): "Source: <publishers>; analysis: <result file>; <FX phrase if FX shown>";
- a "Show data table" toggle.

### 6.1 Headline banner

- **Question:** What should the committee do, and how sure are we?
- **Components:**
  1. Sentence (`narrative.headline.sentence`, sentinels → facts).
  2. Interval glyph (§2) for `key_fact_id`: 240px wide, its scale symmetric around zero to max(|ci_lo|, |ci_hi|) × 1.2, with the CI text "95% CI −0.96 to −0.70" beside it (`data-fact-part="ci"`).
  3. Action chip (`headline.action`):
     - ACT → filled `--accent`, white text, icon ▲;
     - REVIEW → outline `--accent`, icon ◆;
     - MONITOR → outline `--ink-2`, icon ●;
     - NO-ACTION → outline `--rule`, icon ○;
     - PENDING → dashed outline, "Pending H3 sign-off".
  4. Action sentence.
  5. Confidence line.
  6. "Data as of <cutoff fact> (last date common to all four series)" plus "Brent latest <native date>" from `meta.native_latest`.
- **Chart type:** none. A sentence plus an interval glyph, because the job is one number with its uncertainty.
- **How to read:** "The sentence is the study's main finding. The bar under it shows the 95% confidence interval: if it does not touch the zero line, the relationship is distinguishable from no relationship at the 5% level. The action comes from a rule fixed before the 2024–26 data were examined."
- **States:** if `narrative.json` is a placeholder, show "Headline pending: it is chosen by the pre-registered rule at sign-off (H3)" and no number.
- **Wireframe (desktop):**

```
┌──────────────────────────────────────────────────────────────────────────────┐
│▌ For every 1% the rupee weakens, the Nifty 500 moves −0.83% on the same     │
│▌ day, while crude's coefficient changes sign across periods.                 │
│▌ ├──────────■────┤ 0      95% CI −0.96 to −0.70                              │
│▌ [● Monitor]  Descriptive, full sample to 2026-11-27; gate not passed.       │
│▌ Monitor and stress-test; no mechanical rebalance.                           │
│▌ Data as of 2026-11-27 (last common date) · Brent latest 2026-12-01          │
└──────────────────────────────────────────────────────────────────────────────┘
```

### 6.2 Key metrics

- **Question:** Where are the five series now, and is today's relationship unusual?
- **Subtitle:** "Latest levels, this year's change, and how today's 60-day correlations compare with their own history."
- **A. Five level cards** (grid 5 × span 12/5; 2-up under 900px) [D-087]:
  - order: Brent (USD), Brent (INR), USD/INR, Nifty 50, Nifty 500;
  - value: `kpi.level.native.<s>` (`*_pri` for indices; the label says "price index");
  - unit;
  - "as of" + `kpi.level.native_date.<s>`;
  - "Year to date" + `kpi.ytd.cy2026.<s>` (labelled "simple % change since 31 Dec 2025");
  - second line "FY27 to date" + `kpi.ytd.fy27.<s>`.
  - The USD/INR card carries "Higher = weaker rupee".
  - No sparkline: levels are context, not evidence (invariant 1).
- **B. Correlation KPI strip:** one row per pair, for the six factor–index pairs in the active crude unit and index filter (signed-off: q2_kpi). Each row shows:
  - pair label;
  - the latest 60-session r (fact) with its CI;
  - a 200px range bar from hist_min to hist_max with a shaded P10–P90 band, a tick at the historical mean and a ▼ marker at the latest value;
  - "percentile <pctile fact>";
  - text "History: mean <hist_mean fact>".
  - This is NOT a full-sample static number (the assignment asks for current vs history).
  - Explore: recomputed inside the period from `rollingCorr(…, 60)`, labelled "within selected period".
- **C. Beta cards (2 × 2):** N50 and N500 on Brent (USD) and on USD/INR from the daily two-factor spec (q5_models `two_factor`, daily). Each card shows:
  - beta fact;
  - "95% CI" text;
  - a mini interval glyph;
  - "% move in the index per 1% move in the factor";
  - n.
  - The USD/INR cards repeat the FX phrase.
  - Explore: `olsBeta2` point estimates with the HAC note (§5.4).
- **How to read (B):** "Each bar spans the lowest to highest 60-day correlation since 2016. The shaded part holds the middle 80% of history; the triangle is today. A triangle outside the shaded part means today's relationship is unusual by its own standards."
- **Empty:** a missing pair shows "Not available for this selection".
- **Wireframe:**

```
┌─────────────┬─────────────┬─────────────┬─────────────┬─────────────┐
│Brent (USD)  │Brent (INR)  │USD/INR      │Nifty 50     │Nifty 500    │
│  98.28      │ 9,283.03    │  92.91      │ 25,648.50   │ 24,049.25   │
│USD/bbl ·12-01│INR/bbl·11-27│INR per USD  │price index  │price index  │
│YTD +60.2%   │YTD +68.3%   │YTD +3.3%    │YTD −1.8%    │YTD +0.7%    │
└─────────────┴─────────────┴─────────────┴─────────────┴─────────────┘
 Brent (USD) and Nifty 500   −0.20 (95% CI …)  ├──[▒▒▒│▒▒▒]──▼─┤ pctile 8.0%
 USD/INR and Nifty 500       …
 ┌ N50 on Brent ┐ ┌ N50 on USD/INR ┐ ┌ N500 on Brent ┐ ┌ N500 on USD/INR ┐
```

### 6.3 Correlation heatmap (Q1)

- **Question:** How strongly do the five series move together at each frequency?
- **Subtitle:** "Correlation of returns (not prices). Blue means they tend to move together, red means opposite directions."
- **Chart type:** a 5 × 5 heatmap (lower triangle plus diagonal blank). It is the standard compact form for a symmetric matrix of one measure, and the assignment requires it.
- **Controls inside the section:** a frequency toggle (Daily, Weekly, Monthly, FY; follows the top bar but may differ in signed-off view) and a crude toggle (USD view: rows and columns brent_usd, usdinr, n50, n500, plus brent_inr greyed; INR view: brent_inr instead of brent_usd; Both: the full 5 × 5).
- **Cells:**
  - fill per §3.3;
  - label = the fact display of r, with `data-fact-id`;
  - "(n.s.)" and hatch when not significant.
- **Hover tooltip:** "Brent (USD) and Nifty 500, daily: r = +0.05; 95% CI +0.01 to +0.09 (Fisher); bootstrap CI +0.00 to +0.10; Spearman +0.04; n = 2,524 days."
- **FY:** prints the caveat under the chart in `--ink-2`, prefixed ⚠: `meta.annual_caveat`. It is descriptive only, and significance uses `r_crit`.
- **Explore:** daily, weekly and monthly recomputed with `pearson` and `spearman`. Significance comes from the Fisher CI. FY is unavailable, with a message. Insufficient cells show "—" with tooltip text taken from the insufficient message.
- **Data table:** a pair list with r, CI, Spearman, n, significance.
- **Takeaway title template:** "Daily: the strongest link is <pair with max |r| among factor–index pairs> (<fact>)", built by selecting the max |r| cell (a selection rule on displayed facts, not a computed number).
- **Wireframe:**

```
            Brent(USD) USD/INR  Nifty 50  Nifty 500
Brent(USD)      —
USD/INR       +0.02       —
Nifty 50      +0.05    −0.27       —
Nifty 500     +0.04    −0.27    +0.97        —
[legend −1 … +1 stepped]   ⚠ caveat when FY
```

### 6.4 Rolling correlation (Q2)

- **Question:** Has the relationship changed over time?
- **Subtitle:** "The correlation measured over the previous 60 (or 180) trading days, recalculated every day since 2016."
- **Chart type:** a line with a CI band, because the job is change over time. There is one y-axis (−1 to +1, zero line emphasised). No dual axes.
- **Controls:** window 60 or 180; pair selector (the seven key pairs; default Brent (USD) and Nifty 500, plus USD/INR and Nifty 500 when index = N500).
- **Series:** at most 2 lines (colour of the first-named factor; N50 solid, N500 dashed) with their Fisher bands at 12% opacity. Direct end-labels show the pair names.
- **Layers, bottom to top:**
  1. holdout shading from `meta.holdout_start` with the label "Holdout";
  2. anomaly shading (`q2_anomalies`, amber wash) for the shown pairs, with a tooltip of z-score and peak;
  3. the lines;
  4. event pins: vertical hairlines at `events.json` dates with a small numbered circle at the top (numbers are the event order, whitelisted as list ordinals).
- **Pin tooltip:** "<label> (<date>), <category>. Coincident with this period; not a stated cause. Source: <source_url as text> (grade <A|B|C>)". Grade C pins say "context". There are no live links offline; the URL is shown as selectable text.
- **Regime ribbon underneath** (24px tall, same x-axis): three thin rows (oil trend, rupee trend, volatility) coloured by state with neutral greys and hatch for the second state. They are not series colours; each row is labelled at the left.
- **Zoom:** a dataZoom slider under the ribbon; the default view is the full sample. Explore filters the x-range and recomputes with `rollingCorr` on the selected returns, so a window needs full data inside the range (insufficient message otherwise).
- **Takeaway title template:** "The 60-day correlation of <pair> has ranged from <q2.rolling60_min.daily.<pair>.full> to <q2.rolling60_max.daily.<pair>.full>" when both facts exist (engine_api.md guarantees them for Brent (USD) and Nifty 500); otherwise "The 60-day correlation of <pair> since 2016".
- **How to read:** "Each point is the correlation over the previous 60 trading days. The shaded band is its 95% interval; where it crosses zero the link is not distinguishable from none. Amber areas are statistically unusual stretches found by a rule fixed in advance. Pins mark verified events coincident with the highlighted periods."
- **Wireframe:**

```
+1 ┤
   │      ╭╮    ░░amber░░          ┆pin3            ▒▒holdout▒▒▒▒▒
 0 ┼──────╯╰────────╮╭──────────────┆────────╮╭──────────────────── Brent(USD)·N500
   │                ╰╯                       ╰╯                     USD/INR·N500
−1 ┤
   └ 2016 ──────── 2018 ──────── 2020 ──────── 2022 ──────── 2024 ──────── 2026
   oil ████░░░░████   rupee ░░░████   vol ██░░   shock ▒▒██      [==slider==]
```

### 6.5 Lead-lag (Q3)

- **Question:** Does crude or the rupee move first, or only at the same time?
- **Subtitle:** "Correlation between today's crude or rupee move and the index move k days later. Positive k: crude or the rupee moves first."
- **Chart type:** a bar chart, k = −20 … +20 (daily) or −8 … +8 (weekly, follows frequency). Bars are the natural form for one value per discrete lag.
- **Layers:**
  - a shaded horizontal band ± `maxstat_band` (`--accent-wash`, labelled "Family-wise 95% band (all lags tested together)");
  - the pointwise band as a dotted outline, labelled "Single-lag band (for reference only)";
  - bars in the factor colour;
  - bars outside the family-wise band get a solid outline and a "*" above;
  - k = +1 is always highlighted with an outline and a callout.
- **"Three clocks" tooltip on k = +1:** "Why +1 day? Nifty closes at 15:30 IST. Brent's daily price is set at the London close, after Nifty has shut, and FBIL fixes USD/INR at about 12:00 IST. So crude news from day t can only reach Nifty on day t+1, mostly at the open. This is a timing effect, not a tradable lead (see the overnight/intraday panel)."
- **Selectors:** factor (Brent (USD) / Brent (INR) / USD/INR, following the crude filter), index, and a toggle "Next-day index return: close to close | open to close" (daily only; open to close uses the intraday return, so the overnight gap is excluded) [D-086].
- **Companion panel (right, span 4): "Where does the next-day move happen?"** A dot-and-whisker chart of `q3_tz_split`. Rows: overnight and intraday × Brent (USD) and USD/INR for the selected index. Dots are betas, whiskers the HAC CI, with a zero line. Labels are facts. Caption: "Overnight = previous close to today's open; intraday = open to close."
  - Read with the toggle: if the k = +1 bar shrinks when switching to open to close, the next-day link lives in the opening gap [D-012, D-086].
- **Explore:** `crossCorr(x, y, 20)`. The family-wise band is not recomputed (it needs a bootstrap); it is hidden with the note "Family-wise band shown only for the full sample." The pointwise band is recomputed as ±1.96/√n_k.
- **Insufficient:** the message.
- **Wireframe:**

```
 ρ(k)                                   │  Where does the next-day move happen?
 +0.1 ┤      ░░░░░░░░ family band ░░░░░░│   overnight · Brent   ─────●─────
    0 ┼▁▂▁▃▁▂▁▁▂▃▅█▃▁▂▁▁▂▁▁▂▁▁▂▁▁▂▁▁▂▁▁▂ │   intraday  · Brent      ─●─
 −0.1 ┤                  ▲k=+1 callout  │   overnight · USD/INR ──●──
      −20        −10    0   +1     +20  │   intraday  · USD/INR   ─●─      | 0
```

### 6.6 Rupees vs dollars (Q5)

- **Question:** Is crude priced in rupees a better signal than crude priced in dollars?
- **Subtitle:** "Brent in rupees is Brent in dollars plus the rupee move. We test whether splitting it into its two parts explains equities better."
- **A. Model comparison table** (span 7): rows are the four specs for the selected index and frequency; columns are R², adj. R², AIC, BIC, out-of-sample R², n.
  - Below the table: "Wald test that crude and the rupee have equal coefficients: p <q5.wald_p.<freq>.<index>.two_factor>" (prefix "χ² <stat fact>, " only when the statistic fact exists).
  - The best AIC row gets a ✓ and "lowest AIC" text (not colour).
- **B. Coefficient dot-and-whisker** (span 5): betas with HAC CI for each spec's terms, grouped by spec, with a zero line. Dots take the factor colour plus a shape (Brent (USD) circle, Brent (INR) diamond, USD/INR square).
- **C. Variance anatomy:** a single horizontal 100% stacked bar of Brent (INR) daily variance split into "oil share" and "rupee share" (`q5_variance.share_oil` and `share_fx`), with the remainder labelled. Direct labels with facts, plus "corr(Brent INR, Brent USD) = <fact>". There is a 2px surface gap between segments.
- **D. Rolling two-factor betas** (full width under A–C): two small multiples (beta to Brent (USD), beta to USD/INR), each with N50 solid and N500 dashed and a HAC band. Separate panels because the two betas differ in scale (no dual axis).
- **Explore:** A–C stay signed-off, with the note. D filters the x-range only.
- **How to read (C):** "If almost all of rupee-priced crude's variation comes from dollar crude, then 'crude in rupees' mostly repeats 'crude in dollars', and the rupee's own signal is diluted."
- **Wireframe:**

```
┌ Model           R²    adjR²  AIC     BIC   OOS R²  n ┐ ┌ Brent(USD) ─●─        │
│ Brent USD only  …                                    │ │ Brent(INR)   ─◆─      │
│ Brent INR only  …                                    │ │ USD/INR   ─■──        │
│ USD/INR only    …                                    │ │ two-factor: ●  ■      │
│ Two-factor   ✓  …                                    │ └───────────────| 0 ────┘
└ Wald χ² …, p …                                       ┘
 Brent (INR) variance: [██████████ oil share ████████████|▒ rupee ▒]
 β to Brent (USD) over time            β to USD/INR over time
```

### 6.7 Broad market vs large caps (Q4)

- **Question:** Does the Nifty 500 react differently from the Nifty 50?
- **Subtitle:** "We compare the two indices on the same days, so any difference is not an artefact of different samples."
- **A. Paired betas** (span 6): dot-and-whisker per factor (Brent (USD), USD/INR) showing N50 (circle, solid whisker), N500 (circle, dashed whisker), and below them "N500 − N50" with its joint-date bootstrap CI (`q4.beta_diff.*`), in `--ink` with a square marker. Zero line.
- **B. Spread correlation by frequency** (span 6): a small table (daily, weekly, monthly, FY) of r(spread, factor) with CI; FY carries the caveat.
- **C. Sector context bars** (full width): horizontal paired bars per sector, N50 (solid fill) vs N500 (40% fill with outline), with direct value labels (facts). Title: "Sector weights (context, 30 Nov 2026 factsheet)". Caption: "Context for interpretation only; weights at one date do not establish why the indices differ." Zero-based x-axis in percent.
- **D. Rolling 180-session spread betas:** a line per factor in a two-panel small multiple.
- **Explore:** A–C signed-off with the note; D filters the range.

### 6.8 Regimes

- **Question:** When does the relationship break down?
- **Subtitle:** "The same statistics split by market conditions known on the previous day: crude rising or falling, rupee weakening or strengthening, calm or volatile markets, and the type of crude shock."
- **Chart type:** small multiples, one panel per regime split (4 panels, 2 × 2; 1-up on mobile). Each panel is a dot-and-whisker chart with rows = pairs (Brent (USD) and the selected index; USD/INR and the selected index) and two states per row:
  - raw ρ (filled dot);
  - Forbes–Rigobon-adjusted ρ (hollow dot, high-volatility state only, where the adjustment applies);
  - in a second column of the same panel, β with CI (square).
  - State labels are text at the left ("High volatility", "Low volatility"), never colour alone.
- **Under each panel:** "State difference: ρ <fact> (p <fact>), β <fact> (p <fact>)." Name the two states in subtraction order.
- **Fixed note:** "A change in source variance can change the correlation even when the slope is stable. Compare the slopes and their intervals. The adjusted correlation shows sensitivity to the Forbes–Rigobon assumptions."
- **H3 strip:** demand-dominated vs supply-dominated days, ρ with CIs and the difference (`h3.*`).
- **H6 strip:** crude beta CY2022 vs CY2026 to the cutoff (`regime.h6.*`, `h6.abs_beta_diff.*`).
- **Explore:** signed-off with the note.
- **Wireframe:**

```
┌ Crude trend ───────────────┐ ┌ Rupee trend ───────────────┐
│ ρ      rising  ─●─         │ │ ...                        │
│        falling   ─●─       │ │                            │
│ β      rising  ─■─    | 0  │ │                            │
└ diff ρ +0.04 (p 0.41) …    ┘ └────────────────────────────┘
┌ Volatility (○ = adjusted) ─┐ ┌ Shock type ────────────────┐
```

### 6.9 Decision tests

- **Question:** If the committee had followed a rule fixed in advance, would it have helped on unseen 2024–26 data?
- **Subtitle:** "Three tests were written down before the 2024–26 data were opened. They are reported whether they passed or not."
- **When P07 has not run:** each sub-panel shows the placeholder note.

**A. Shock study:**
- A paired bar chart: P(loss ≤ −2% over the next 5 sessions) after a trigger vs baseline, for N50 and N500 (bars from zero, CI whiskers, direct labels as facts).
- To its right, the episode count fact and the holdout dates.
- **Gate checklist:** one row per gate condition, "✓ Pass" (`--good`) or "✗ Fail" (`--bad`) as text plus icon, with the condition label, the threshold text and the deciding value (fact).
- Under it, the gate outcome as the action chip (same styles as §6.1).
- **Event table toggle:** trigger date, episode, magnitude, N50/N500 outcomes, loss flags.

**B. Hedge test:**
- A table of U, S, C (and B as reference) with columns: annualised volatility, 5-day 5% CVaR, max drawdown, cost drag, turnover, average notional.
- A dot-and-whisker of C − S and C − U differences with bootstrap CIs.
- Sentence: "Equal-notional comparison: C and S hedge the same amount on average, so any difference comes from timing."
- If paths exist: cumulative value lines U, S, C on one axis (indexed to 100) and a step chart of the monthly hedge ratio with stress-on months shaded. Otherwise "Paths not exported."

**C. Downside model:**
- A calibration plot: predicted (x) vs observed (y) frequency by decile, with a 45° reference line and n per point in the tooltip.
- Brier skill vs vol-only and vs climatology as two dot-and-whisker rows with a zero line.
- The verdict sentence from the gate language ("no incremental skill" stated plainly when so).

**D. Decision replay:**
- A horizontal timeline with four clock markers: "Brent close (day t, about 21:30 IST)" → "FBIL fix (t+1, about 12:00–13:00 IST)" → "NSE open (t+1, 09:15 IST)" → "Sessions t+1 … t+5 (15:30 IST)". Each marker shows what was known (`timeline[].known`) and its value fact if any.
- Below: a line of the realised cumulative N50 and N500 return over sessions 0–5 against the baseline fan (p05–p95 light, p25–p75 darker grey), y in %, with a zero line.
- Caption: "Selected by a rule fixed before the holdout: the holdout episode with the largest trigger."

**Explore:** this whole section is signed-off only, with the note.

```
┌ Shock study ───────────────────────┐ ┌ Gate ──────────────────────────┐
│ P(loss) after trigger  ██▌ 22.1%   │ │ ✓ Pass  Episodes ≥ 15   21     │
│ baseline               █▌  12.6%   │ │ ✗ Fail  RD ≥ +10 pp     +0.7 pp│
│   N50 | N500                       │ │ ...           [● Monitor]      │
└────────────────────────────────────┘ └────────────────────────────────┘
┌ Hedge ─ U S C table + C−S whiskers ┐ ┌ Model ─ calibration + BSS ─────┐
┌ Replay: ●Brent close ── ●FBIL ── ●NSE open ── ● t+1 … ● t+5 ─────────────┐
│  realised path vs baseline fan                                           │
```

### 6.10 Commentary and recommendation

- **Question:** What does this mean for the committee?
- **Components:** `narrative.commentary` blocks rendered by the markdown-subset renderer (h2/h3, p, ul, ol, table; text only, no HTML), sentinels → facts. Then the playbook table (`narrative.playbook`: signal state, evidence, action). Then `results/hypotheses.json` as a compact scorecard (H1–H6, claim, status word with icon: ✓ supported, ✗ not supported, ? inconclusive, … pending), each linking to the section that holds its evidence.
- **Note line:** "Drafted with AI assistance from fact placeholders only; every number was checked against facts.json by an automated gate and by the author."
- **Never changes in explore mode.**

### 6.11 Data notes and audit drawer

- **Question:** Where does every number come from, and what are the limits?
- **Visible part:**
  - Sources table (`meta.sources`: series, publisher, source ID, timestamp note, unit, licence note, R-IDs).
  - "Native latest dates vs the analytical cutoff" (`meta.native_latest` + cutoff).
  - Build time IST, git commit, facts sha256, frozen state.
  - Limitations (`narrative.limitations`).
- **Audit drawer:** `<details>` elements, each a collapsible table:
  - calendar audit by year (`data_audit.calendar`) with exclusion reasons;
  - outliers (count, statuses; "no value was excluded");
  - SOURCE_GAP explanations count;
  - identity check;
  - data dictionary (searchable by a text filter);
  - robustness battery (`robustness.json`);
  - controls (`controls.json`);
  - event log (`narrative.event_log`, every accepted and rejected candidate);
  - methodology summary;
  - AI usage note;
  - licence notes.
- **No external links to local files** (offline). URLs are shown as text.

## 7. Chart rules

1. **One wrapper.**
   - Every chart is created by `src/charts/base.ts`, which:
     - applies the theme (§3);
     - registers only the ECharts modules used (`echarts/core` with LineChart, BarChart, HeatmapChart, ScatterChart, CustomChart; GridComponent, TooltipComponent, MarkAreaComponent, MarkLineComponent, VisualMapPiecewiseComponent, DataZoomSliderComponent, AriaComponent; SVGRenderer);
     - handles resize with a ResizeObserver;
     - renders the title, source line and data-table toggle;
     - disposes on re-render.
   - Use the SVG renderer: it is crisp in print and screenshots and fast enough at these sizes.
2. **Forms.**
   - No dual axes; two scales means two panels.
   - No 3D, no pie or donut charts, no area fills under single lines, and no price-level overlays used as evidence.
   - Levels appear only as KPI values.
3. **Zero.** Bars start at zero. Correlation axes are fixed at −1 … +1 except the lead-lag (symmetric ±max(|ρ|, band) × 1.2). Beta and difference charts always draw the zero line in `--axis`, 1px.
4. **Labels.**
   - Direct labels at line ends for ≤ 3 lines.
   - A legend appears only when ≥ 2 series and direct labelling would collide.
   - Never a value on every point.
   - Axis titles carry units.
5. **Titles.** Takeaway style, built from facts or fixed text. They never contain a computed number that is not a fact.
6. **Source line under every chart**, including the FX phrase when USD/INR is shown and "Holdout = 2024-01-01 onward" when shaded.
7. **Hover.**
   - Line charts get a crosshair with one tooltip for all series at that date.
   - Bars, dots and cells get a per-mark tooltip.
   - The hit target is larger than the mark (bars full column width).
   - Tooltip text uses ink colours; a small colour swatch carries identity.
8. **Mark specs** (dataviz):
   - lines 2px;
   - CI bands 12% fill of the series colour;
   - markers ≥ 8px;
   - bar width ≤ 70% of the band with 4px rounded ends at the data end only;
   - 2px surface gap between adjacent or stacked fills.
9. **Animation off** (`animation: false`); the page has no motion except the drawer opening.

## 8. Accessibility

- All filters are reachable by keyboard in visual order. Segmented controls are radiogroups with arrow keys, and the preset select is native.
- A visible focus ring: 2px `--focus`, offset 2px.
- Every chart container has `role="img"` with an `aria-label` that states the takeaway title. The ECharts aria component is on. The "Show data table" toggle (`aria-expanded`, `aria-controls`) reveals a real `<table>` with `<caption>`, `<th scope>` and the same numbers.
- Nothing is encoded by colour alone:
  - significance → hatch + "(n.s.)";
  - N50/N500 → solid/dashed;
  - pass/fail → ✓/✗ + word;
  - regime states → hatch + label;
  - action → icon + word.
- Skip link to `#main`. Landmarks: header, main, footer, one h1 (the headline), h2 per section.
- The explore label is announced with `role="status"`. Insufficient messages use `aria-live="polite"`.
- Reduced motion is respected (there is no motion anyway).
- Target: zero serious or critical axe-core violations (QA_SPEC.md §3).

## 9. Performance budget

- First render (headline + key metrics visible) < 1.5 s on the laptop, from file:// open. This is measured as `window.__crn.renderMs` plus the navigation timing in QA.
- Sections below the fold render on idle (`requestIdleCallback`, with a `setTimeout` fallback) in order. Charts initialise when within 1 viewport of the screen (IntersectionObserver).
- `dist/index.html` ≤ 8 MB. Data ≤ 6 MB. Fonts about 100 KB. Bundle JS target ≤ 1.2 MB (ECharts tree-shaken).
- An explore recompute must finish < 300 ms for the full sample at daily frequency (the rolling 180 over about 2,500 rows is the slowest step).

## 10. Print

- `@media print`: the signed-off view prints to a clean multi-page PDF (A4 landscape).
- Hide: top-bar filters, the explore label (print forces signed-off: printing in explore mode shows a one-line notice "Printed in explore mode — not the signed-off result" at the top instead of hiding it), "How to read" buttons, data-table toggles.
- Expand the audit drawer's first three tables.
- Each section starts on a new page when it would otherwise split a chart (`break-inside: avoid` on chart blocks).
- Charts re-render at print width (SVG).
- Banners print in colour (`print-color-adjust: exact`).
- The footer with the sha256 repeats via `position: running` fallback: a footer line at the end is enough.

## 11. Dark theme (priority 2)

Only after everything else passes. It is selected, not flipped:
- surface `#191919`, page `#0f1113`, ink `#efefef`, ink-2 `#a9b3bc`, ink-3 `#929ca6`;
- series dark steps from §3.2;
- diverging arms use the same bins, with the mid `#383838`;
- contrast is re-checked with the validator against `#191919`.

It is toggled by `prefers-color-scheme` and a `[data-theme]` override. Print is always light.

## 12. Empty, pending and error states (one wording each)

| State | Text |
|---|---|
| Placeholder file | "Pending: <what> is produced in <pass>." |
| Insufficient data | engine message verbatim |
| FY in explore | "Annual figures exist only for the full sample (n = 10 years)." |
| Missing fact | render-time error box "A required number (<fact id>) is missing from facts.json." and `console.error`; QA fails on any such box |
| Render failure in one chart | an error box in that chart only; the rest of the page continues |

## 13. Self-guided layout (D-131, P13)

This section supersedes §2 (no cards), §5.1 to §5.2 (filters in the top bar), the §6.1 wireframe and §7 rule 9 (animation off) for the shell and the summary. Everything else above stands: tokens, series colours, the correlation scale, the two modes (D-081), every section's charts, tables, guards and wording rules.

**Reading order.** Summary → filter panel → Market snapshot → Relationships (Q1 heatmap, Q2 rolling, Q3 lead-lag, Q4 broad vs large caps, Q5 crude in rupees, regimes) → Decision tests → Recommendation and playbook → Sources, methods and limits. Section ids are unchanged.

**App bar** (`header.topbar.appbar`, sticky): title, "Data as of" fact, the mode badge, the view in words ("Full sample · Daily · Crude in USD · Both indices") and "Change filters", which moves to the filter panel and focuses the period select. While exploring, a full-width amber band holds the fixed explore label, the selected range and "Reset to signed-off".

**Chapter rail** (`nav.rail`): grouped links, `aria-current="location"` on the chapter being read. Under 1100 px it becomes a sticky, sideways-scrolling strip. In-page links scroll smoothly only for short distances, then move focus to the target.

**Summary** (`section#headline`): the heading question with "How to read"; the headline as a lead sentence and its detail; a "How sure" line (fact CI and the confidence line); an action card (chip, action sentence, the three decision-test verdicts with their key facts, each linking to `#decision-shock`, `#decision-hedge`, `#decision-model`, and the power caveat); the "why" chart, a dot-and-interval plot of the four two-factor daily betas drawn in HTML (`.forest`, values printed as facts, N500 dashed, the headline row marked); four paths into the evidence; the data-as-of line and the FX sign phrase.

**Filter panel** (`div.lens#filters`): placed above the evidence chapters, with the controls of §5.2 (same ids), a state pill and the sentence that the finding, the decision tests and the recommendation stay signed-off.

**Chapters.** Every section is a card with a kicker (its group), a scope tag ("Follows the evidence filters", "Signed-off tables · rolling charts follow the period", "Signed-off result · follows the index filter" or "Signed-off result · filters do not apply") and an "In short" takeaway. Takeaways are signed-off readings; every number in them is a fact bound by ID, and a takeaway is left out if a fact is missing. In explore, chapters that recompute get an amber edge and their tag says so; fixed chapters read identically in both modes. Decision tests carry numbered headings with their verdict (✓/✗ plus a word).

**Events.** Under the rolling chart, an "Events on the timeline" panel: previous/next stepping, a detail line (label, date, category, coincident wording, source and grade) and the numbered event buttons (`data-event-pin`, `aria-pressed`). The selected pin is drawn in the accent colour.

**Motion.** Only to help a reader follow a change: a ring on chapters a filter change recomputed (never a fade, so text keeps its contrast), the explore band sliding in, panels and disclosures revealing, the selected pin's highlight. Durations 140 to 700 ms. All motion is off under `prefers-reduced-motion` and in print; chart first draws stay instant.

