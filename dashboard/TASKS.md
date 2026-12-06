# dashboard implementation stage work list (ChatGPT)

Work top to bottom. Tick each item in the dashboard implementation stage pass log with its evidence: the command run and its output line, a test name or a screenshot path.

**Scope (AGENTS.md §11):**
- You own: `dashboard/src/{components,charts,sections,state,format,styles}`, `dashboard/scripts/` (new files), `dashboard/tests/`, `src/crn/verify/parity.py`, `tests/dashboard/*`, and one small edit to `src/crn/cli.py` (the `verify parity` command).
- Do not touch: `dashboard/src/engine/`, `dashboard/schema/`, `dashboard/fixtures/`, `src/crn/{stats,decision,analysis,export}`, docs, facts.
- If the engine or the contract looks wrong, write it under "Spec questions" and work around it without editing.

**Read first:** DESIGN_SPEC.md (the design), CONTRACT.md (the data), QA_SPEC.md (the checks).

**Starting point:** `npm ci` in `dashboard/`, then `uv run crn dashboard build --fixture` must already work, and `npm test` must already pass.

## A. Foundations

1. **Tokens and type.** `src/styles/tokens.css` and `fonts.css` exist (dashboard design stage). Add `src/charts/theme.ts`, which reads the CSS variables at runtime, and `src/format/chart.ts` (chart-data formatters, DESIGN_SPEC.md §3.6).
   - *Accept:* `grep` finds no hex colour outside `tokens.css` and `theme.ts`; Vitest covers each chart formatter, including the U+2212 minus.
2. **Chart wrapper** `src/charts/base.ts` (DESIGN_SPEC.md §7.1). It covers the tree-shaken ECharts modules, the SVG renderer, theme, resize, dispose, takeaway title, source line, "Show data table" toggle and `role="img"` with `aria-label`.
   - *Accept:* the bundle contains no unused chart types (`npx vite build` size report: JS ≤ 1.2 MB); a jsdom test mounts and disposes a chart without leaks (no listener left).
3. **State.** Filter state with defaults from `src/state/mode.ts`; `src/state/presets.ts` drives the preset select; URL hash read and write (§5.2); mode derived through `isExplore`. Disable the shock-type filter in explore mode and show the availability note from the contract [D-088].
   - *Accept:* Vitest hash round trip for all presets and a custom range; an invalid hash falls back with a notice.
4. **Shell.** Banners (fixture, unfrozen, placeholders), the sticky top bar with all controls (§5.2), the explore label with Reset (§5.4), and the footer with sha256, build time and commit.
   - *Accept:* a jsdom test shows that changing the period shows the exact label text and Reset restores the defaults; a keyboard-only screenshot shows the focus ring on each control.
5. **Narrative renderer** `src/format/markdown.ts`. It renders the narrative blocks (h, p, ul, ol, table) as text nodes only, with sentinels turned into `data-fact-id` spans through `parseSentinels`.
   - *Accept:* Vitest shows `<script>` text is rendered inert and a tampered sentinel throws.

## B. Sections (DESIGN_SPEC.md §6, in order; each is a module in `src/sections/`)

Each section gets: h2 question, subtitle, "How to read" panel text exactly as specified, the fixed note in explore mode where specified, insufficient and placeholder states, and `data-fact-id` on every reading number.

6. §6.1 Headline: add the interval glyph and the native-latest line to the existing scaffold.
   - *Accept:* the glyph renders for the fixture key fact; the PENDING placeholder state is tested.
7. §6.2 Key metrics: level cards, the correlation KPI strip with range bars, and the beta cards. Explore recomputes through the engine only.
   - *Accept:* every card value has `data-fact-id`; in explore the strip says "within selected period".
8. §6.3 Heatmap: stepped scale, hatch with "(n.s.)", tooltip text, crude and frequency toggles, FY caveat, explore recompute.
   - *Accept:* screenshot; the FY caveat is visible; a 5-session explore shows "—" cells with the message.
9. §6.4 Rolling: window and pair selectors, Fisher band, holdout shading, anomaly shading, event pins with tooltips, three-row regime ribbon (oil, rupee and volatility), slider, explore recompute.
   - *Accept:* pins equal `events.json` length; the holdout label shows; no dual axis.
10. §6.5 Lead-lag: bars, family-wise band, pointwise outline, the k = +1 callout with the "three clocks" text verbatim, and the overnight/intraday panel. Explore hides the family-wise band with its note.
11. §6.6 Q5: model table, Wald line, coefficient chart with shapes, variance bar, rolling-beta small multiples.
12. §6.7 Q4: paired betas with the difference row, spread-correlation table, sector context bars with the exact title and caption, rolling spread betas.
13. §6.8 Regimes: 2 × 2 small multiples with raw, Forbes–Rigobon and β, the difference lines, the fixed note, and the H3 and H6 strips.
14. §6.9 Decision tests: shock bars, gate checklist with ✓ and ✗ words, hedge table and difference whiskers (paths only if exported), calibration plot and BSS, replay timeline with the fan.
   - *Accept:* with `status: pending`, each panel shows its placeholder text.
15. §6.10 Commentary, playbook and hypothesis scorecard, unchanged in explore.
16. §6.11 Data notes and audit drawer with every listed `<details>` table; dictionary text filter.

## C. Behaviour, performance, print

17. Lazy section rendering (idle + IntersectionObserver) and explore recompute < 300 ms (§9).
    - *Accept:* `offline.py` timings in the pass log.
18. Responsive: 1440, 1280 and 390 (§5.1).
    - *Accept:* screenshots with no horizontal scroll at 390px (`document.documentElement.scrollWidth <= 390`).
19. Print stylesheet (§10).
    - *Accept:* `signed_off.pdf` ≥ 4 pages, no chart split across pages on a visual check.
20. Budgets script `scripts/check_budget.mjs`: HTML ≤ 8 MB, data ≤ 6 MB, JS ≤ 1.2 MB. Run it from `npm run build` after `check_single_file.mjs`.

## D. Tests (Vitest + jsdom, `npm test`)

21. Formatters, filter state, hash, `isExplore`, mode switching (headline locked), insufficient rendering, markdown renderer, chart wrapper lifecycle.
    - *Accept:* `npm test` green; the count in the pass log.

## E. QA harness (QA_SPEC.md; run every item on the fixture build and paste each summary line)

22. `__crn` hooks: `setFilters`, `headlineText`, `exploreSample` (QA_SPEC.md hook table).
23. §1 `uv run crn verify parity` (`src/crn/verify/parity.py`; replace the stub in `cli.py`) plus `tests/dashboard/test_parity_cli.py`, which runs it on the fixture build.
24. §2 `dashboard/scripts/torture.py`, with the 20-case Python recompute.
25. §3 `dashboard/scripts/a11y.py`: axe, keyboard, data tables, colour-only checks.
26. §4 `dashboard/scripts/domtext.py`: numcheck on DOM text and the banned-phrase and FX-phrase scans.
27. §5 `dashboard/scripts/offline.py`: Chromium and Edge, file size, first render.
28. §6 `dashboard/scripts/screens.py`: screenshots and PDF to `build/figures/dashboard/`.
29. §7 `dashboard/scripts/qa_all.py --fixture`: every gate green.

## F. Close

30. `npm run lint`, `npm test`, `uv run pytest`, `uv run crn verify ledgers` all green. Write the pass log with a "Spec questions" list (can be empty), every item above ticked with evidence, and a CR for the `cli.py` edit.
    - Commit only dashboard implementation stage paths ("dashboard implementation stage: dashboard UI and QA harness (fixture)"), tag `pass-dashboard implementation stage`.
    - `dashboard/dist/` is git-ignored [D-085]: never force-add it.
