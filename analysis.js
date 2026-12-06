import evidence from './analysis-data.js';

const series = {
  brent_usd: 'Brent (USD)', brent_inr: 'Brent (INR)', usdinr: 'USD/INR',
  n50: 'Nifty 50', n500: 'Nifty 500',
};
const fits = {
  brent_usd_only: 'Dollar Brent', brent_inr_only: 'Rupee Brent', usdinr_only: 'Rupee alone',
  two_factor: 'Dollar Brent and the rupee',
};
const eventYears = { 2020: 'Pandemic market disruption', 2022: 'Russia invades Ukraine' };
const pairName = (key) => key.split('__').map((id) => series[id]).join(' and ');
const decimal = (value, digits = 3) => value === null ? '—' : value.toFixed(digits).replace('-', '−');
const count = (value) => value?.toLocaleString('en-GB') ?? '—';
const interval = (low, high) => low === null ? '—' : `${decimal(low)} to ${decimal(high)}`;
const $ = (id) => document.getElementById(id);

function node(tag, text, className) {
  const result = document.createElement(tag);
  if (text !== undefined) result.textContent = text;
  if (className) result.className = className;
  return result;
}

function table(caption, headings, rows) {
  const frame = node('div', undefined, 'analysis-scroll');
  const result = node('table', undefined, 'frequency');
  const head = node('tr');
  for (const label of headings) {
    const cell = node('th', label);
    cell.scope = 'col';
    head.append(cell);
  }
  const body = node('tbody');
  for (const [label, ...values] of rows) {
    const row = node('tr');
    const title = node('th', label);
    title.scope = 'row';
    row.append(title, ...values.map((value) => {
      const cell = node('td');
      cell.append(value);
      return cell;
    }));
    body.append(row);
  }
  const thead = node('thead');
  thead.append(head);
  result.append(node('caption', caption), thead, body);
  frame.append(result);
  return frame;
}

function details(label, content) {
  const disclosure = node('details');
  disclosure.append(node('summary', label), content);
  return disclosure;
}

function options(id, values, initial) {
  const select = $(id);
  for (const [value, label] of values) {
    const option = node('option', label);
    option.value = value;
    select.append(option);
  }
  select.value = initial ?? select.options[0].value;
}

function enable(exhibit, controls, render) {
  for (const control of controls) $(control).addEventListener('change', render);
  render();
  $(exhibit).hidden = false;
}

function svgNode(tag, attributes) {
  const shape = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [key, value] of Object.entries(attributes)) shape.setAttribute(key, value);
  return shape;
}

function lineChart(values, extent, label, markers = [], band = null) {
  const x = (index) => 24 + index / (values.length - 1) * 452;
  const y = (value) => 80 - value / extent * 66;
  const svg = svgNode('svg', { viewBox: '0 0 500 160', role: 'img', 'aria-label': label, class: 'analysis-chart' });
  if (band !== null) svg.append(svgNode('rect', { x: 24, y: y(band), width: 452, height: y(-band) - y(band), class: 'reference-band' }));
  svg.append(svgNode('line', { x1: 24, y1: y(0), x2: 476, y2: y(0), class: 'chart-reference' }));
  for (const [index, label] of markers) {
    svg.append(svgNode('line', { x1: x(index), y1: 14, x2: x(index), y2: 145, class: 'chart-reference' }));
    const text = svgNode('text', { x: x(index), y: 14, 'text-anchor': 'middle' });
    text.textContent = label;
    svg.append(text);
  }
  svg.append(svgNode('polyline', {
    points: values.map((value, index) => `${x(index)},${y(value)}`).join(' '),
    fill: 'none', stroke: 'currentColor', 'stroke-width': 2,
  }));
  return svg;
}

enable('matrix-exhibit', ['matrix-frequency'], () => {
  const frequency = $('matrix-frequency').value;
  const { n, pairs } = evidence.correlations[frequency];
  const markets = Object.keys(series);
  const rows = markets.map((from) => [series[from], ...markets.map((to) => {
    if (from === to) return '—';
    const [r, low, high, sample] = pairs[`${from}__${to}`] ?? pairs[`${to}__${from}`];
    const tile = node('span', decimal(r), r < 0 ? 'heat-negative' : 'heat-positive');
    tile.title = `95% range ${interval(low, high)}, ${count(sample)} observations`;
    return tile;
  })]);
  const intervals = Object.entries(pairs).map(([key, [r, low, high, sample]]) =>
    [pairName(key), decimal(r), interval(low, high), count(sample)]);
  $('matrix-output').replaceChildren(
    table(`Return correlations · ${count(n)} periods`, ['Series', ...Object.values(series)], rows),
    node('p', frequency.startsWith('annual') ? 'A handful of years makes the annual readings imprecise.' : 'Negative readings mean the two returns usually moved in opposite directions.', 'note'),
    details('See estimates, 95% ranges and sample sizes', table('Return correlation evidence', ['Pair', 'Correlation', '95% range', 'Periods'], intervals)),
  );
});

const closingPairs = Object.keys(evidence.current).map((key) => [key, pairName(key)]);
options('rolling-pair', closingPairs, 'brent_usd__n500');
enable('rolling-exhibit', ['rolling-pair', 'rolling-window'], () => {
  const pair = $('rolling-pair').value;
  const window = $('rolling-window').value;
  const years = Object.entries(evidence.rolling[`${pair}:${window}`]);
  const markers = years.flatMap(([year], index) => eventYears[year] ? [[index, year]] : []);
  const [latest, average] = evidence.current[pair];
  $('rolling-output').replaceChildren(
    lineChart(years.map(([, value]) => value), 1, `${pairName(pair)}, annual median of ${window}-session rolling correlations`, markers),
    node('p', `Latest 60-session correlation: ${decimal(latest[0])} (${interval(latest[1], latest[2])}). Historical average: ${decimal(average)}.`, 'note'),
    details('See yearly values and event markers', table('Yearly rolling-correlation medians', ['Year', 'Correlation', 'Context'],
      years.map(([year, value]) => [year, decimal(value), eventYears[year] ?? '—']))),
  );
});

const lagPairs = Object.keys(evidence.lags).filter((key) => key.endsWith(':daily')).map((key) => key.split(':')[0]);
options('lag-pair', lagPairs.map((key) => [key, pairName(key)]), 'brent_usd__n500');
enable('lag-exhibit', ['lag-pair', 'lag-frequency'], () => {
  const pair = $('lag-pair').value;
  const frequency = $('lag-frequency').value;
  const { band, values } = evidence.lags[`${pair}:${frequency}`];
  const extent = Math.max(0.08, band ?? 0, ...values.map(([, r]) => Math.abs(r))) * 1.2;
  $('lag-output').replaceChildren(
    lineChart(values.map(([, r]) => r), extent, `${pairName(pair)}, lag correlations`, [[values.findIndex(([lag]) => lag === 0), 'Same date']], band),
    node('p', `Left: Nifty moves first. Right: the selected input moves first. The shaded band accounts for scanning multiple lags${band === null ? '.' : ` (±${decimal(band)}).`}`, 'note'),
    details('See every lag and its sample size', table('Lead and lag estimates', ['Lag', 'Correlation', 'Periods'], values.map(([lag, r, n]) => [String(lag), decimal(r), count(n)]))),
  );
});

options('regime-split', Object.keys(evidence.regimes).map((key) => [key, key]));
enable('regime-exhibit', ['regime-split'], () => {
  const rows = evidence.regimes[$('regime-split').value].map(([state, pair, [r, low, high, n]]) =>
    [state, pairName(pair), decimal(r), interval(low, high), count(n)]);
  $('regime-output').replaceChildren(table('Matched returns under different conditions', ['Condition', 'Pair', 'Correlation', '95% range', 'Sessions'], rows));
});

enable('beta-exhibit', [], () => {
  $('beta-output').replaceChildren(table('Equity return sensitivity', ['Input', 'Index', 'Beta', '95% range', 'Sessions'],
    // The index-difference rows have their own table above, with the bootstrap range.
    evidence.betas.filter(([, index]) => index !== 'spread')
      .map(([factor, index, beta, low, high, n]) => [series[factor], series[index], decimal(beta), interval(low, high), count(n)])));
});

enable('fit-exhibit', ['fit-frequency'], () => {
  const rows = evidence.fit.filter(([frequency]) => frequency === $('fit-frequency').value).map(([, index, spec, fit, n]) =>
    [fits[spec], series[index], decimal(fit), count(n)]);
  $('fit-output').replaceChildren(table('Same-period model fit', ['Inputs', 'Index', 'R²', 'Periods'], rows));
});
