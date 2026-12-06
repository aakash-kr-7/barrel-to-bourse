// Rounded display summaries only. See docs/public_evidence_inventory.md in the study checkout.
const periods = {
  full: {
    title: 'Full study', first: '4 April 2016', last: '27 November 2026', count: 2524,
    estimates: [[-.33,-.38,-.27],[-.32,-.37,-.27],[.06,-.05,.12],[.06,-.03,.13],[0,-.04,.06]],
    interpretation: 'The rupee had the clearer link with both indices. When USD/INR rose, equity returns tended to be lower. Brent’s links with equities were near zero.',
  },
  earlier: {
    title: '2024–25', first: '2 January 2024', last: '31 December 2025', count: 472,
    estimates: [[-.27,-.37,-.16],[-.27,-.36,-.16],[-.02,-.13,.08],[0,-.10,.09],[.11,-.01,.22]],
    interpretation: 'Both indices tended to fall when the rupee weakened. Their daily links with Brent were near zero.',
  },
  current: {
    title: '2026 through 27 November', first: '2 January 2026', last: '27 November 2026', count: 213,
    estimates: [[-.46,-.58,-.28],[-.44,-.56,-.27],[-.22,-.39,-.04],[-.19,-.34,-.03],[.15,.02,.29]],
    interpretation: 'Both indices moved more strongly against USD/INR than in 2024–25. Brent also moved against both indices. The range for the change in the Nifty 500 rupee link includes zero.',
  },
  recent: {
    title: '2024–26 through 27 November', first: '2 January 2024', last: '27 November 2026', count: 685,
    estimates: [[-.35,-.45,-.23],[-.34,-.45,-.23],[-.12,-.22,-.01],[-.10,-.19,0],[.13,.05,.20]],
    interpretation: 'Across the combined recent period both indices had a negative link with USD/INR. Their links with Brent were negative and smaller.',
  },
};

const pairs = [
  'USD/INR and Nifty 500', 'USD/INR and Nifty 50', 'Brent in dollars and Nifty 500',
  'Brent in dollars and Nifty 50', 'Brent in dollars and USD/INR',
];
const dateRange = ({ first, last }) => `${first} to ${last}`;
const sample = (period) => `${dateRange(period)} · ${period.count.toLocaleString('en-GB')} trading sessions`;
const number = (value) => `${value < 0 ? '−' : value > 0 ? '+' : ''}${Math.abs(value).toFixed(2)}`;
const range = (low, high) => `${number(low)} to ${number(high)}`;
const estimate = ([point, low, high]) => `${number(point)} (95% range ${range(low, high)})`;
const dailyMethod = 'Match dates with returns available for Brent, USD/INR and both Nifty total-return indices. Calculate the correlation on those dates. To estimate the 95% range, repeat the calculation on samples that keep blocks of nearby trading days together.';
const dailyLimit = 'The benchmarks are recorded at different times. The same-date comparison describes how returns moved together. It cannot establish a lead or a cause.';
const headlineChange = 'The 2026 reading minus 2024–25 was −0.18, with a 95% range of −0.35 to +0.02. That range includes zero.';
let selected = periods.full;

const core = ['eia', 'rbi', 'fbil', 'nse'];
const records = {
  headline: () => ({
    title: 'Does a Brent jump add to five-session loss risk?', dates: dateRange(periods.full), sources: core,
    method: 'Compare days with an unusually large rise in Brent in dollars and an unusually large weakening of the rupee with days when only the rupee move was unusually large. Use thresholds fixed from 2016–2023 and count a fall of at least 2% from the next Indian market open to the fifth close. Resample whole episodes for the ranges.',
    limit: 'Only 14 episodes had both moves, and the ranges are wide. Next-open entry is retrospective because Brent’s daily publication time is uncertain. The 2024–26 data had already been seen.',
    results: ['Nifty 500: +0.5 percentage points, 95% range −18.5 to +22.1.', 'Nifty 50: +10.6 percentage points, 95% range −10.5 to +33.3.'],
  }),
  period: () => ({
    title: `Daily returns · ${selected.title}`, dates: sample(selected), method: dailyMethod,
    limit: `${dailyLimit} Bounds are rounded to two decimal places. A bound very near zero can display as zero.`, sources: core,
    results: pairs.map((pair, index) => `${pair} · ${estimate(selected.estimates[index])}`),
  }),
  frequency: () => ({
    title: 'Returns by frequency', dates: dateRange(periods.full), sources: core,
    method: 'Use matched daily log returns. For weeks, months and years, calculate returns between the last common dates of successive periods. The daily comparison uses 2,524 sessions.',
    results: ['The Nifty 500 and USD/INR correlation was −0.33 daily, −0.34 weekly and −0.51 monthly.', 'Brent in dollars and Nifty 500 had a correlation of +0.86 across 10 financial years and +0.49 across nine calendar years. The calendar-year range includes zero.'],
    limit: 'Annual estimates use few observations. The private evaluator includes the full matrices, counts and ranges.',
  }),
  change: () => ({
    title: 'Changes over time', dates: dateRange(periods.full), sources: core,
    method: 'Recalculate return correlations using the trailing 60 or 180 trading sessions. Compare historical stretches using the same rules for unusual readings.',
    results: [headlineChange, 'The latest 60-session correlation of Brent in dollars and Nifty 500 was −0.31, versus a historical average of +0.05 across the rolling windows.'],
    limit: 'The windows overlap. Events provide context and cannot establish what caused a change. The public chart shows yearly medians of the rolling estimates.',
  }),
  volatility: () => ({
    title: 'Brent and equity volatility', sources: ['eia','nse'],
    method: 'Measure how much daily returns varied within the previous 20 aligned sessions. Compare Brent and Nifty 500 across these windows. Use blocks of adjacent windows to estimate the 95% ranges.',
    results: ['Full study. 5 May 2016 to 27 November 2026 · 2,505 windows · +0.69 (95% range +0.24 to +0.80).', 'Without any window touching 2020. Same first and last endpoints · 2,245 windows · +0.34 (95% range +0.09 to +0.54). This also removes windows ending in January 2021 that contain a 2020 session.', '2024–26. 2 January 2024 to 27 November 2026 · 685 windows · +0.26 (95% range −0.17 to +0.62).'],
    limit: 'Nearby windows share trading days. The recent comparison uses the end date of each window, so its earliest windows include late 2023 sessions. The comparisons are exploratory.',
  }),
  timing: () => ({
    title: 'Which market moved first?', dates: dateRange(periods.full), sources: core,
    method: 'Shift the market returns against each other across days and weeks. Each shift uses the dates with both returns available. Split the next aligned Nifty 500 price move at the open to check overnight and intraday changes.',
    results: ['One Brent lead stood out after allowing for the number of shifts tested. The next-date intervals for both the overnight and the intraday slopes included zero.'],
    limit: 'The exact Brent assessment time and what was available to trade at the next Indian open are uncertain. Use the lag chart for the rounded correlations and sample sizes.',
  }),
  indices: () => ({
    title: 'Compare the Nifty indices', dates: sample(periods.full), sources: core,
    method: 'Estimate both indices’ sensitivity to oil and the rupee on the same dates. Resample the two indices together to calculate a range for each difference.',
    results: ['For a 1% rise in Brent, the difference was −0.002 percentage points of equity return (95% range −0.007 to +0.002). For a 1% rise in USD/INR it was −0.017 (95% range −0.050 to +0.017).', '2026 through 27 November. Nifty 500: ' + estimate(periods.current.estimates[0]) + '. Nifty 50: ' + estimate(periods.current.estimates[1]) + '.'],
    limit: 'The two correlation ranges describe the individual indices. The separate sensitivity comparison tests the difference directly.',
  }),
  oil: () => ({
    title: 'Brent in dollars and rupees', dates: sample(periods.full), sources: core,
    method: 'Multiply the dollar Brent price by USD/INR to obtain rupee Brent. Compare the equity fits on the same dates, using oil alone, rupee Brent, the rupee alone or oil and the rupee separately.',
    results: ['The daily correlation between the two Brent measures rounded to +1.00. The separate oil and currency inputs gave a better same-day fit. The comparison on later data favoured separate inputs at daily and weekly frequency. The monthly check had too few training observations.'],
    limit: 'Same-day fit measures how closely the inputs track realised returns. It does not establish a usable forecast. The derived daily rupee Brent series stays in the private study.',
  }),
  decision: () => ({
    title: 'Evidence for keeping the allocation', dates: 'Test period: January 2024 to 27 November 2026', sources: ['eia','fbil','nse'],
    method: 'Fix the rules on data through 2023. Test next-week losses after oil shocks, a switched hedge against a comparable fixed hedge, and a loss forecast against one based on recent equity volatility.',
    results: ['Oil shock · −3.1 percentage points (95% range −18.0 to +13.8), 23 independent episodes.', 'Switched hedge · 0.72 percentage points worse in the worst five-session outcomes after costs (95% range +0.37 to +0.94).', 'Loss forecast · no demonstrated improvement from adding crude and currency inputs.'],
    limit: 'Few independent shock episodes. The hedge used a Nifty price index as a stand-in for futures, with assumed trading costs. Results apply to the test period.',
  }),
};

function element(tag, content, className) {
  const node = document.createElement(tag);
  if (content) node.textContent = content;
  if (className) node.className = className;
  return node;
}

function intervalMark([point, low, high]) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 200 18');
  svg.setAttribute('preserveAspectRatio', 'none');
  svg.setAttribute('aria-hidden', 'true');
  const mark = (tag, attributes) => {
    const shape = document.createElementNS(ns, tag);
    for (const [name, value] of Object.entries(attributes)) shape.setAttribute(name, value);
    svg.append(shape);
  };
  const x = (value) => 100 + value * 100;
  mark('line', { x1: 100, x2: 100, y1: 0, y2: 18, 'stroke-width': 1, class: 'axis-mid' });
  mark('line', { x1: x(low), x2: x(high), y1: 9, y2: 9, stroke: 'currentColor', 'stroke-width': 3 });
  mark('rect', { x: x(point) - 1.8, y: 3, width: 3.6, height: 12, fill: 'currentColor', class: 'mid', 'stroke-width': .5 });
  return svg;
}

const chart = document.querySelector('#chart');
const controls = document.querySelector('#periods');
const summary = document.querySelector('#period-summary');
function renderPeriod(period) {
  const axis = element('div', '', 'chart-key');
  axis.append(element('span', '−1 · Opposite'), element('span', '0'), element('span', '+1 · Together'));
  const rows = period.estimates.map(([point, low, high], index) => {
    const row = element('div', '', 'chart-row');
    const label = element('div', '', 'chart-label');
    const value = element('span', '', 'chart-value');
    value.append(element('strong', number(point)), element('small', `(${range(low, high)})`));
    label.append(element('span', pairs[index]), value);
    row.append(label, intervalMark([point, low, high]));
    return row;
  });
  chart.replaceChildren(axis, ...rows);
  summary.replaceChildren(element('h3', period.title), element('p', sample(period)), element('p', period.interpretation));
  selected = period;
}
controls.addEventListener('change', (event) => renderPeriod(periods[event.target.value]));
renderPeriod(periods[controls.querySelector(':checked').value]);
controls.hidden = false;
chart.hidden = false;

const slideTitles = [
  'Keep the allocation and monitor the rupee', 'Separate the rupee from oil',
  'Five-session loss risk for both indices', 'When Brent becomes available',
  'The three trading checks', 'How AI claims were checked', 'Checking it in the offline dashboard',
  'When to review exposure',
  'Five research questions', 'Study assumptions', 'Results across alternative checks',
  'Who owns each decision',
];
const slideImage = document.querySelector('#slide-image');
const slidePosition = document.querySelector('#slide-position');
const slideBack = document.querySelector('#previous-slide');
const slideNext = document.querySelector('#next-slide');
let slideIndex = 0;
function showSlide(index) {
  slideIndex = index;
  const number = index + 1;
  const position = `Slide ${number} of ${slideTitles.length}`;
  slideImage.src = `previews/slide-${String(number).padStart(2, '0')}.webp`;
  slideImage.alt = `${position}: ${slideTitles[index]}`;
  slidePosition.textContent = position;
  slideBack.disabled = index === 0;
  slideNext.disabled = index === slideTitles.length - 1;
}
slideBack.addEventListener('click', () => showSlide(slideIndex - 1));
slideNext.addEventListener('click', () => showSlide(slideIndex + 1));
document.querySelector('#slide-controls').hidden = false;

// The compact chart beside the headline: the same two published estimates and ranges.
const proof = document.querySelector('#proof-chart');
const proofKey = element('div', '', 'chart-key');
proofKey.append(element('span', '−1'), element('span', '0'), element('span', '+1'));
for (const period of [periods.current, periods.earlier]) {
  const row = element('div', '', 'chart-row');
  row.append(element('span', period.title), intervalMark(period.estimates[0]));
  proof.append(row);
}
proof.append(proofKey);
proof.hidden = false;

// Illustrative simulation: a reader's choice against the published aggregate results.
const feedback = {
  keep: 'You chose the study’s recommendation. Across the test, alerts were not reliably followed by more losses than ordinary days, so the committee keeps the allocation and reviews exposure at its next meeting.',
  hedge: 'A stress hedge cushions a fall, but across the test the switched hedge had deeper worst-case losses than a fixed hedge once costs were counted. The study did not support switching on a hedge when an alert fires.',
  cut: 'Cutting exposure costs money on every alert. Across the test, alerts were not reliably followed by more losses than ordinary days, so the cut would usually have been a cost without a matching benefit.',
};
const simForm = document.querySelector('#sim-form');
const simReveal = document.querySelector('#sim-reveal');
const simHint = document.querySelector('#sim-hint');
const simOutcome = document.querySelector('#sim-outcome');
const simChoices = [...simForm.querySelectorAll('input[name="sim-choice"]')];
simForm.addEventListener('change', () => {
  simReveal.disabled = false;
  simHint.textContent = 'The study’s results stay hidden until you continue.';
});
simForm.addEventListener('submit', (event) => {
  event.preventDefault();
  const choice = simChoices.find((input) => input.checked);
  if (!choice) return;
  document.querySelector('#sim-choice-text').replaceChildren(element('strong', 'You chose: '), `${choice.nextElementSibling.textContent}.`);
  document.querySelector('#sim-feedback').textContent = feedback[choice.value];
  for (const input of simChoices) input.disabled = true;
  simReveal.disabled = true;
  simHint.textContent = 'Decision recorded. Reset the simulation to choose again.';
  simOutcome.hidden = false;
  simOutcome.focus();
});
document.querySelector('#sim-reset').addEventListener('click', () => {
  for (const input of simChoices) { input.checked = false; input.disabled = false; }
  simReveal.disabled = true;
  simHint.textContent = 'Choose one option to continue.';
  simOutcome.hidden = true;
  simChoices[0].focus();
});
simForm.hidden = false;

const dialog = document.querySelector('#source-dialog');
const sourceBody = document.querySelector('#source-body');
const sourceTitle = document.querySelector('#source-title');
let opener;
for (const button of document.querySelectorAll('[data-source]')) {
  button.setAttribute('aria-haspopup', 'dialog');
  button.addEventListener('click', () => {
    const record = records[button.dataset.source]();
    sourceTitle.textContent = record.title;
    const results = element('ul');
    results.append(...record.results.map((result) => element('li', result)));
    const sources = element('ul');
    for (const id of record.sources) {
      const link = document.querySelector(`#source-${id}`).cloneNode(true);
      link.removeAttribute('id');
      const item = element('li');
      item.append(link);
      sources.append(item);
    }
    sourceBody.replaceChildren();
    if (record.dates) sourceBody.append(element('p', record.dates));
    sourceBody.append(element('h3', 'What the study found'), results,
      element('h3', 'How it was calculated'), element('p', record.method),
      element('h3', 'Limits'), element('p', record.limit),
      element('h3', 'Original publishers'), sources);
    opener = button;
    dialog.showModal();
    dialog.scrollTop = 0;
  });
  button.hidden = false;
}
document.querySelector('#close-source').addEventListener('click', () => dialog.close());
dialog.addEventListener('close', () => opener?.focus());

if (matchMedia('(prefers-reduced-motion: no-preference)').matches) {
  const observer = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (entry.isIntersecting) {
        entry.target.classList.add('arrive');
        observer.unobserve(entry.target);
      }
    }
  }, { threshold: .2 });
  document.querySelectorAll('.finding h2, .headline-proof strong, .chapter h2, .answer h3, .comparison, .volatility, .publishers > div').forEach((node) => observer.observe(node));
}
