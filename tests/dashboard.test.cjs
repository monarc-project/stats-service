const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { test } = require('node:test');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');

function dashboard() {
  const elements = new Map();
  const requests = [];
  const errors = [];
  const drawnCharts = [];
  const context = vm.createContext({
    navigator: { language: 'en' },
    console: { error: (...args) => errors.push(args) },
    d3: { schemeCategory10: [], schemeDark2: [], schemePaired: [] },
    document: {
      getElementById(id) {
        if (!elements.has(id)) {
          elements.set(id, {
            value: id.startsWith('display') ? 'averageRate' : '5',
            style: {},
            getContext: () => ({ canvas: {} }),
          });
        }
        return elements.get(id);
      },
    },
    fetch: async url => {
      requests.push(url);
      const levels = { 'Low risks': 0, 'Medium risks': 0, 'High risks': 0 };
      const risks = { informational: levels, operational: levels };
      return { json: async () => url.includes('/risks.json')
        ? { current: risks, residual: risks } : [] };
    },
  });
  // Execute the browser distribution without CommonJS module/require globals.
  vm.runInContext(fs.readFileSync(path.join(root, 'node_modules/chart.js/dist/chart.umd.js'), 'utf8'), context);
  const helpers = context.Chart.helpers;
  context.Chart = Object.assign(function Chart(canvas, config) {
    drawnCharts.push(config);
  }, { helpers });
  for (const script of ['utils', 'threatsCharts', 'vulnerabilitiesCharts', 'risksCharts', 'evolutionCharts']) {
    vm.runInContext(fs.readFileSync(path.join(root, `statsservice/static/js/${script}.js`), 'utf8'), context);
  }
  return { context, elements, requests, errors, drawnCharts };
}

test('chart configurations clone nested values while preserving callbacks', () => {
  const { context } = dashboard();
  const original = context.config_base_bar_chart;
  const cloned = context.Chart.helpers.clone(original);
  cloned.options.scales.y.reverse = true;
  assert.equal(original.options.scales.y.reverse, undefined);
  assert.equal(cloned.options.scales.y.ticks.callback, original.options.scales.y.ticks.callback);
  const risks = context.Chart.helpers.clone(context.config_base_bar_chart_risks);
  risks.data.datasets.push({ data: [1, 2, 3] });
  assert.equal(context.config_base_bar_chart_risks.data.datasets.length, 0);
});

test('home charts initialize with an empty database without CommonJS globals', async () => {
  const { context, requests, errors, drawnCharts } = dashboard();
  context.drawThreatsChart();
  context.drawVulnerabilitiesChart();
  context.drawRisksChart();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(requests.length, 3);
  assert.deepEqual(errors, []);
  assert.equal(drawnCharts.length, 2);
  assert.equal(context.config_base_bar_chart_risks.data.datasets.length, 0);
});

test('evolution uses supplied route URLs and displays empty-data messages', async () => {
  const { context, elements, requests, errors } = dashboard();
  const urls = {
    threats: '/dashboard/stats/threats.json?processor=threat_average_on_date&days=180',
    vulnerabilities: '/dashboard/stats/vulnerabilities.json?processor=vulnerability_average_on_date&days=180',
  };
  context.drawEvolutionChart(urls);
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(requests, Object.values(urls));
  assert.deepEqual(errors, []);
  for (const type of ['threats', 'vulnerabilities']) {
    assert.equal(elements.get(`spinner-${type}Evolution`).innerText, 'No data to display.');
  }
});
