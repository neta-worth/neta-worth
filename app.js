(() => {
  const statsCache = new Map();
  const data = Object.freeze(
    (window.NETAWORTH_INITIAL_DATA || []).map(d =>
      Object.freeze({ ...d, filings: Object.freeze(d.filings.map(f => Object.freeze({ ...f }))) })
    )
  );

  const SUGGESTED_COMPARE_IDS = [
    'himanta-biswa-sarma-jalukbari-mla',
    'rahul-gandhi-rae-bareli-mp',
    'amit-shah-gandhinagar-mp',
    'narendra-modi-varanasi-mp',
    'omar-abdullah-ganderbal-mla',
    'd-k-shivakumar-kanakapura-mla',
    'gaurav-gogoi',
    'shashi-tharoor-thiruvananthapuram-mp',
    'mamata-banerjee'
  ];

  function resolveInitialId(preferredIds) {
    for (const id of preferredIds) {
      if (data.some(d => d.id === id)) return id;
    }
    const multi = data.find(d => d.filings.length >= 2);
    return (multi || data[0])?.id || '';
  }

  function resolveInitialCompareIds() {
    const picks = ['rahul-gandhi-rae-bareli-mp', 'himanta-biswa-sarma-jalukbari-mla', 'omar-abdullah-ganderbal-mla']
      .filter(id => data.some(d => d.id === id));
    if (picks.length >= 2) return picks;
    return data.filter(d => d.filings.length >= 2).slice(0, 3).map(d => d.id);
  }

  const state = {
    view: 'directory',
    metric: 'net',
    selectedId: resolveInitialId(['himanta-biswa-sarma-jalukbari-mla', 'rahul-gandhi-rae-bareli-mp']),
    chartMode: 'line',
    showOverlay: true,
    filingsNewestFirst: true,
    compareIds: resolveInitialCompareIds(),
    compareScale: 'idx',
    compareQuery: '',
    page: 1,
    pageSize: 50,
    bucketSize: 50000000,
    activeBucketKey: null,
    mapStat: 'median',
    mapHouse: 'ALL',
    mapSort: 'median_desc',
    mapSelectedState: 'Maharashtra',
    filters: { search: '', house: 'ALL', state: 'ALL', party: 'ALL', trend: 'ALL', sort: 'latest_desc' }
  };

  function getMetricValue(f, metric = state.metric) {
    return metric === 'gross' ? f.assets : (f.assets - f.liabilities);
  }

  function formatINRCompact(val) {
    const sign = val < 0 ? '-' : '';
    const abs = Math.abs(val);
    if (abs >= 1e7) return `${sign}₹${(abs / 1e7).toFixed(2)} Cr`;
    if (abs >= 1e5) return `${sign}₹${(abs / 1e5).toFixed(2)} L`;
    if (abs >= 1e3) return `${sign}₹${(abs / 1e3).toFixed(1)} K`;
    return `${sign}₹${Math.round(abs)}`;
  }

  function formatINRFull(val) {
    const sign = val < 0 ? '-' : '';
    return `${sign}₹${Math.round(Math.abs(val)).toLocaleString('en-IN')}`;
  }

  function formatPct(pct) {
    if (pct === null || pct === undefined || !isFinite(pct)) return '—';
    return `${pct > 0 ? '+' : ''}${pct.toFixed(1)}%`;
  }

  function escapeHtml(str) {
    return String(str).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function getInitials(name) {
    return name.split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0].toUpperCase()).join('');
  }

  function computeStats(neta, metric = state.metric) {
    const key = `${neta.id}|${metric}`;
    const cached = statsCache.get(key);
    if (cached) return cached;

    const sorted = [...neta.filings].sort((a, b) => a.year - b.year);
    const first = sorted[0];
    const latest = sorted[sorted.length - 1];
    const prev = sorted.length > 1 ? sorted[sorted.length - 2] : null;
    const firstVal = getMetricValue(first, metric);
    const latestVal = getMetricValue(latest, metric);
    const prevVal = prev ? getMetricValue(prev, metric) : null;
    const overallDiff = latestVal - firstVal;
    const overallPct = (sorted.length > 1 && firstVal !== 0) ? (overallDiff / Math.abs(firstVal)) * 100 : null;
    const lastDiff = prev !== null ? latestVal - prevVal : 0;
    const lastPct = (prev !== null && prevVal !== 0) ? (lastDiff / Math.abs(prevVal)) * 100 : null;
    const span = Math.max(1, latest.year - first.year);
    const cagr = (sorted.length > 1 && firstVal > 0 && latestVal > 0 && latest.year > first.year)
      ? (Math.pow(latestVal / firstVal, 1 / span) - 1) * 100 : null;

    let hadReduction = false;
    for (let i = 1; i < sorted.length; i++) {
      if (getMetricValue(sorted[i], metric) < getMetricValue(sorted[i - 1], metric)) {
        hadReduction = true;
        break;
      }
    }

    const result = {
      sorted, first, latest, prev, firstVal, latestVal, prevVal,
      overallDiff, overallPct, lastDiff, lastPct, cagr, hadReduction,
      yearsInOffice: Math.max(0, 2026 - neta.firstElectedYear)
    };
    statsCache.set(key, result);
    return result;
  }

  function renderSparklineSVG(neta) {
    const stats = computeStats(neta);
    const pts = stats.sorted.map(f => getMetricValue(f));
    const w = 96, h = 28, pad = 4;
    if (pts.length === 1) {
      return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-hidden="true">
        <line x1="16" y1="14" x2="80" y2="14" stroke="var(--border)" stroke-width="1.5" stroke-dasharray="3 3" />
        <circle cx="48" cy="14" r="3.2" fill="var(--muted)" />
      </svg>`;
    }
    const min = Math.min(...pts), max = Math.max(...pts);
    const span = max - min || 1;
    const coords = pts.map((v, i) => ({
      x: pad + (i / (pts.length - 1)) * (w - 2 * pad),
      y: h - pad - ((v - min) / span) * (h - 2 * pad),
      v
    }));
    const poly = coords.map(c => `${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(' ');
    const stroke = stats.lastDiff < 0 ? 'var(--error)' : 'var(--success)';
    const dots = coords.map((c, idx) => {
      const dip = idx > 0 && coords[idx].v < coords[idx - 1].v;
      return `<circle cx="${c.x.toFixed(1)}" cy="${c.y.toFixed(1)}" r="${idx === coords.length - 1 ? 2.8 : 1.8}" fill="${dip ? 'var(--error)' : stroke}" />`;
    }).join('');
    return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-hidden="true">
      <polyline fill="none" stroke="${stroke}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" points="${poly}" />
      ${dots}
    </svg>`;
  }

  function populateFilters() {
    const stateSel = document.getElementById('filter-state');
    const partySel = document.getElementById('filter-party');
    const cs = state.filters.state;
    const cp = state.filters.party;

    const stateCounts = new Map();
    const partyCounts = new Map();
    for (const d of data) {
      stateCounts.set(d.state, (stateCounts.get(d.state) || 0) + 1);
      partyCounts.set(d.party, (partyCounts.get(d.party) || 0) + 1);
    }

    const states = [...stateCounts.keys()].sort((a, b) => a.localeCompare(b));
    const parties = [...partyCounts.keys()].sort((a, b) => {
      const diff = partyCounts.get(b) - partyCounts.get(a);
      return diff !== 0 ? diff : a.localeCompare(b);
    });

    stateSel.innerHTML = `<option value="ALL">All States &amp; UTs (${states.length})</option>` +
      states.map(s => `<option value="${escapeHtml(s)}">${escapeHtml(s)} (${stateCounts.get(s)})</option>`).join('');

    partySel.innerHTML = `<option value="ALL">All Parties (${parties.length})</option>` +
      parties.map(p => `<option value="${escapeHtml(p)}">${escapeHtml(p)} (${partyCounts.get(p)})</option>`).join('');

    stateSel.value = states.includes(cs) ? cs : 'ALL';
    partySel.value = parties.includes(cp) ? cp : 'ALL';

    const lsCount = data.filter(d => d.houseLabel === 'Lok Sabha').length;
    const rsCount = data.filter(d => d.houseLabel === 'Rajya Sabha').length;
    const mlaCount = data.filter(d => d.house === 'MLA').length;
    document.getElementById('dataset-meta').textContent =
      `${data.length.toLocaleString('en-IN')} profiles (${lsCount} LS MPs · ${rsCount} RS MPs · ${mlaCount.toLocaleString('en-IN')} MLAs) · ${states.length} States & UTs`;
  }

  const SEARCH_TITLES = new Set([
    'yogi', 'shri', 'sri', 'smt', 'shrimati', 'dr', 'prof', 'adv', 'pm', 'cm',
    'mahant', 'swami', 'sadhvi', 'baba', 'pandit', 'maulana', 'sardar', 'mr', 'mrs', 'ms'
  ]);
  const SEARCH_ALIASES = [
    ['adityanath', 'yogi adityanath ajay singh bisht'],
    ['kangna ranaut', 'kangana ranaut'],
    ['hemamalini', 'hema malini'],
    ['kalvakuntla chandrashekar rao', 'kcr'],
    ['kalvakuntla taraka rama rao', 'ktr'],
    ['chandrababu naidu', 'cbn n chandrababu naidu'],
    ['subrahmanyam jaishankar', 's jaishankar'],
    ['bolangir', 'balangir'],
    ['odisha', 'orissa'],
    ['bengaluru', 'bangalore'],
    ['mumbai', 'bombay'],
    ['kolkata', 'calcutta'],
    ['chennai', 'madras'],
    ['puducherry', 'pondicherry'],
    ['varanasi', 'banaras'],
    ['prayagraj', 'allahabad'],
    ['gurugram', 'gurgaon'],
    ['thiruvananthapuram', 'trivandrum'],
    ['guwahati', 'gauhati'],
    ['ayodhya', 'faizabad']
  ];

  function editDistanceLe1(a, b) {
    const la = a.length, lb = b.length;
    if (Math.abs(la - lb) > 1) return false;
    let i = 0, j = 0, edits = 0;
    while (i < la && j < lb) {
      if (a[i] === b[j]) { i++; j++; continue; }
      if (++edits > 1) return false;
      if (la > lb) i++;
      else if (lb > la) j++;
      else { i++; j++; }
    }
    if (i < la || j < lb) edits++;
    return edits <= 1;
  }

  const searchIndex = new Map();
  function getSearchEntry(neta) {
    let entry = searchIndex.get(neta.id);
    if (!entry) {
      const raw = `${neta.name} ${neta.constituency} ${neta.state} ${neta.party} ${neta.house} ${neta.houseLabel}`.toLowerCase();
      let norm = raw.replace(/[^a-z0-9\s]/g, ' ').replace(/\s+/g, ' ').trim();
      for (const [needle, extra] of SEARCH_ALIASES) {
        if (norm.includes(needle)) norm += ' ' + extra;
      }
      entry = { norm, compact: norm.replace(/\s+/g, ''), words: norm.split(' ') };
      searchIndex.set(neta.id, entry);
    }
    return entry;
  }

  function matchesSearch(neta, rawQuery) {
    const q = String(rawQuery || '').toLowerCase().replace(/[^a-z0-9\s]/g, ' ').replace(/\s+/g, ' ').trim();
    if (!q) return true;
    const { norm, compact, words } = getSearchEntry(neta);
    let tokens = q.split(' ');
    const nonTitleTokens = tokens.filter(t => !SEARCH_TITLES.has(t));
    if (nonTitleTokens.length > 0) tokens = nonTitleTokens;
    for (let i = 0; i < tokens.length; i++) {
      const tok = tokens[i];
      if (norm.includes(tok) || (tok.length >= 2 && compact.includes(tok))) continue;
      if (tok.length >= 5 && words.some(w => w.length >= 4 && editDistanceLe1(tok, w))) continue;
      return false;
    }
    return true;
  }

  function getFilteredList() {
    const q = state.filters.search.trim();
    const out = [];
    for (const neta of data) {
      if (state.filters.house === 'MP' && neta.house !== 'MP') continue;
      if (state.filters.house === 'MP_LS' && neta.houseLabel !== 'Lok Sabha') continue;
      if (state.filters.house === 'MP_RS' && neta.houseLabel !== 'Rajya Sabha') continue;
      if (state.filters.house === 'MLA' && neta.house !== 'MLA') continue;
      if (state.filters.state !== 'ALL' && neta.state !== state.filters.state) continue;
      if (state.filters.party !== 'ALL' && neta.party !== state.filters.party) continue;
      if (state.filters.trend === 'MULTI' && neta.filings.length < 2) continue;

      if (q && !matchesSearch(neta, q)) continue;

      const stats = computeStats(neta);
      if (state.filters.trend === 'GREW' && (neta.filings.length < 2 || stats.overallDiff <= 0)) continue;
      if (state.filters.trend === 'REDUCED' && !stats.hadReduction) continue;
      if (state.filters.trend === 'DEBT_FREE' && stats.latest.liabilities > 0) continue;

      out.push({ neta, stats });
    }

    out.sort((a, b) => {
      switch (state.filters.sort) {
        case 'latest_asc': return a.stats.latestVal - b.stats.latestVal;
        case 'growth_desc': return (b.stats.overallPct ?? -9e9) - (a.stats.overallPct ?? -9e9);
        case 'last_change_asc': return (a.stats.lastPct ?? 9e9) - (b.stats.lastPct ?? 9e9);
        case 'first_year_asc': return a.neta.firstElectedYear - b.neta.firstElectedYear;
        case 'filings_desc': return (b.neta.filings.length - a.neta.filings.length) || (b.stats.latestVal - a.stats.latestVal);
        default: return b.stats.latestVal - a.stats.latestVal;
      }
    });
    return out;
  }

  function renderKPIs(items) {
    const label = state.metric === 'net' ? 'Net Worth' : 'Gross Assets';
    const vals = items.map(i => i.stats.latestVal).sort((a, b) => a - b);
    const total = vals.reduce((s, v) => s + v, 0);
    const med = vals.length
      ? (vals.length % 2 ? vals[(vals.length - 1) / 2] : (vals[vals.length / 2 - 1] + vals[vals.length / 2]) / 2)
      : 0;
    const filings = items.reduce((s, i) => s + i.neta.filings.length, 0);
    const multiCount = items.filter(i => i.neta.filings.length >= 2).length;
    const dipped = items.filter(i => i.stats.hadReduction).length;

    const cards = [
      { l: `Combined ${label}`, v: formatINRCompact(total), s: `Across ${items.length.toLocaleString('en-IN')} listed reps` },
      { l: `Median ${label}`, v: formatINRCompact(med), s: 'Less skewed by outliers' },
      { l: 'Affidavits Indexed', v: filings.toLocaleString('en-IN'), s: `${multiCount.toLocaleString('en-IN')} with 2+ election filings` },
      { l: 'Had a Net Worth Dip', v: dipped.toLocaleString('en-IN'), s: `Out of ${multiCount.toLocaleString('en-IN')} multi-filing reps` }
    ];
    document.getElementById('kpi-strip').innerHTML = cards.map(c => `
      <div class="kpi-card">
        <div class="kpi-label">${c.l}</div>
        <div class="kpi-value tabular-nums">${c.v}</div>
        <div class="kpi-sub">${c.s}</div>
      </div>
    `).join('');
  }

  function formatBucketNum(n) {
    if (Math.abs(n - Math.round(n)) < 1e-6) return String(Math.round(n));
    return Number(n.toFixed(2)).toString();
  }

  function formatBucketAmount(val) {
    if (val === 0) return '₹0';
    const sign = val < 0 ? '-' : '';
    const abs = Math.abs(val);
    if (abs >= 1e7) return `${sign}₹${formatBucketNum(abs / 1e7)} Cr`;
    if (abs >= 1e5) return `${sign}₹${formatBucketNum(abs / 1e5)} L`;
    if (abs >= 1e3) return `${sign}₹${formatBucketNum(abs / 1e3)} K`;
    return `${sign}₹${Math.round(abs)}`;
  }

  function formatShortBound(val) {
    if (val === 0) return '0';
    if (val >= 1e7) return `${formatBucketNum(val / 1e7)}C`;
    if (val >= 1e5) return `${formatBucketNum(val / 1e5)}L`;
    return `${Math.round(val)}`;
  }

  function describeSelection() {
    const parts = [];
    const houseNames = {
      ALL: 'All Houses',
      MP: 'All MPs',
      MP_LS: 'Lok Sabha MPs',
      MP_RS: 'Rajya Sabha MPs',
      MLA: 'State MLAs'
    };
    parts.push(houseNames[state.filters.house] || 'All Houses');
    if (state.filters.state !== 'ALL') parts.push(state.filters.state);
    if (state.filters.party !== 'ALL') parts.push(state.filters.party);
    const trendNames = {
      MULTI: 'Multi-Filing (2+)',
      GREW: 'Net Worth Grew',
      REDUCED: 'Had Reduction',
      DEBT_FREE: 'Zero Liabilities'
    };
    if (state.filters.trend !== 'ALL' && trendNames[state.filters.trend]) parts.push(trendNames[state.filters.trend]);
    if (state.filters.search.trim()) parts.push(`Search: "${state.filters.search.trim()}"`);
    return parts.join(' · ');
  }

  function niceCountMax(maxCount) {
    if (maxCount <= 4) return Math.max(1, maxCount);
    const rawStep = maxCount / 4;
    const mag = Math.pow(10, Math.floor(Math.log10(rawStep)));
    const norm = rawStep / mag;
    let niceStep;
    if (norm <= 1) niceStep = 1 * mag;
    else if (norm <= 2) niceStep = 2 * mag;
    else if (norm <= 2.5) niceStep = 2.5 * mag;
    else if (norm <= 5) niceStep = 5 * mag;
    else niceStep = 10 * mag;
    return Math.ceil(maxCount / niceStep) * niceStep;
  }

  function buildHistogramBins(items, bucketSize, maxMainBins = 12) {
    const B = Math.max(1e5, Number(bucketSize) || 5e7);
    const isCrMode = B >= 1e7;
    const negItems = [];
    const posItems = [];

    for (const item of items) {
      if (item.stats.latestVal < 0) negItems.push(item);
      else posItems.push(item);
    }

    const bins = [];
    if (negItems.length > 0) {
      bins.push({
        key: 'neg',
        isNeg: true,
        isOverflow: false,
        min: -Infinity,
        max: 0,
        tick: '<0',
        rangeLabel: 'Negative (< ₹0)',
        items: negItems,
        count: negItems.length
      });
    }

    let hasOverflow = false;
    let cap = B;
    if (posItems.length > 0) {
      let maxPos = 0;
      for (const item of posItems) {
        if (item.stats.latestVal > maxPos) maxPos = item.stats.latestVal;
      }
      const neededBins = Math.max(1, Math.floor(maxPos / B) + 1);
      const mainBinCount = Math.min(maxMainBins, neededBins);
      cap = mainBinCount * B;
      hasOverflow = neededBins > maxMainBins;

      const mainGroups = Array.from({ length: mainBinCount }, () => []);
      const overGroup = [];
      for (const item of posItems) {
        const v = item.stats.latestVal;
        if (hasOverflow && v >= cap) {
          overGroup.push(item);
        } else {
          const idx = Math.min(mainBinCount - 1, Math.floor(v / B));
          mainGroups[idx].push(item);
        }
      }

      for (let i = 0; i < mainBinCount; i++) {
        const lo = i * B;
        const hi = (i + 1) * B;
        const tick = isCrMode
          ? `${formatBucketNum(lo / 1e7)}–${formatBucketNum(hi / 1e7)}`
          : `${formatShortBound(lo)}–${formatShortBound(hi)}`;
        bins.push({
          key: `b_${i}`,
          isNeg: false,
          isOverflow: false,
          min: lo,
          max: hi,
          tick,
          rangeLabel: `${formatBucketAmount(lo)} – ${formatBucketAmount(hi)}`,
          items: mainGroups[i],
          count: mainGroups[i].length
        });
      }

      if (hasOverflow && overGroup.length > 0) {
        const tick = isCrMode
          ? `${formatBucketNum(cap / 1e7)}+`
          : `${formatShortBound(cap)}+`;
        bins.push({
          key: 'over',
          isNeg: false,
          isOverflow: true,
          min: cap,
          max: Infinity,
          tick,
          rangeLabel: `${formatBucketAmount(cap)} & above`,
          items: overGroup,
          count: overGroup.length
        });
      }
    }

    return { bins, isCrMode, cap, hasOverflow, hasNeg: negItems.length > 0, bucketSize: B };
  }

  function renderDistribution(items) {
    const metricLabel = state.metric === 'net' ? 'Net Worth' : 'Gross Assets';
    const titleEl = document.getElementById('dist-title');
    const subEl = document.getElementById('dist-subtitle');
    const container = document.getElementById('dist-chart-container');
    const tooltip = document.getElementById('dist-chart-tooltip');
    const legendEl = document.getElementById('dist-legend');
    const clearBtn = document.getElementById('btn-clear-bucket');

    titleEl.textContent = `${metricLabel} Distribution`;
    tooltip.classList.add('hidden');

    if (!items.length) {
      state.activeBucketKey = null;
      clearBtn.classList.add('hidden');
      subEl.textContent = `${describeSelection()} · 0 matching representatives`;
      container.innerHTML = `<div class="dist-empty">No representatives in the current selection to plot.</div>`;
      legendEl.innerHTML = '';
      return { activeBucket: null };
    }

    const hist = buildHistogramBins(items, state.bucketSize, 12);
    const { bins, isCrMode, hasOverflow, hasNeg, bucketSize } = hist;
    const activeBucket = state.activeBucketKey ? (bins.find(b => b.key === state.activeBucketKey) || null) : null;
    if (!activeBucket) state.activeBucketKey = null;
    clearBtn.classList.toggle('hidden', !activeBucket);

    const vals = items.map(i => i.stats.latestVal).sort((a, b) => a - b);
    const medianVal = vals.length % 2
      ? vals[(vals.length - 1) / 2]
      : (vals[vals.length / 2 - 1] + vals[vals.length / 2]) / 2;

    subEl.textContent = `${describeSelection()} · ${items.length.toLocaleString('en-IN')} reps · Bucket: ${formatBucketAmount(bucketSize)} · Median: ${formatINRCompact(medianVal)}`;

    const maxCount = Math.max(1, ...bins.map(b => b.count));
    const yMax = niceCountMax(maxCount);

    const W = 880;
    const H = 228;
    const padL = 52;
    const padR = 20;
    const padT = 26;
    const padB = 42;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;
    const slotW = plotW / bins.length;
    const barW = Math.min(54, Math.max(16, slotW * 0.72));
    const yToPx = c => padT + plotH - (c / yMax) * plotH;

    let gridSvg = '';
    const ticks = 4;
    for (let t = 0; t <= ticks; t++) {
      const cVal = Math.round((yMax / ticks) * t);
      const y = yToPx(cVal);
      gridSvg += `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="var(--border)" stroke-dasharray="${t === 0 ? 'none' : '3 3'}" />`;
      gridSvg += `<text x="${padL - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end" fill="var(--muted)" font-size="12" class="tabular-nums">${cVal.toLocaleString('en-IN')}</text>`;
    }

    let barsSvg = '';
    bins.forEach((bin, idx) => {
      const cx = padL + idx * slotW + slotW / 2;
      const x = cx - barW / 2;
      const y = bin.count > 0 ? Math.min(padT + plotH - 2, yToPx(bin.count)) : (padT + plotH);
      const h = Math.max(0, (padT + plotH) - y);
      const fill = bin.isNeg ? 'var(--error)' : (bin.isOverflow ? 'var(--chart-3)' : 'var(--chart-1)');
      const isSelected = activeBucket && activeBucket.key === bin.key;
      const opacity = activeBucket ? (isSelected ? 1 : 0.34) : 0.92;
      const strokeAttr = isSelected ? `stroke="var(--fg)" stroke-width="2"` : '';
      const countText = bin.count > 0 ? bin.count.toLocaleString('en-IN') : '0';
      const labelY = Math.max(14, y - 6);

      barsSvg += `
        <g class="dist-bar-group" data-bin-idx="${idx}" role="button" tabindex="0" aria-label="${escapeHtml(bin.rangeLabel)}: ${bin.count} representatives">
          <rect x="${(padL + idx * slotW).toFixed(1)}" y="${padT}" width="${slotW.toFixed(1)}" height="${plotH + padB - 6}" fill="transparent" />
          <rect class="dist-bar-rect" x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="4" fill="${fill}" fill-opacity="${opacity}" ${strokeAttr} />
          <text x="${cx.toFixed(1)}" y="${labelY.toFixed(1)}" text-anchor="middle" fill="${isSelected ? 'var(--fg)' : 'var(--muted)'}" font-size="12" font-weight="${isSelected ? '700' : '600'}" class="tabular-nums">${countText}</text>
          <text x="${cx.toFixed(1)}" y="${(H - 18).toFixed(1)}" text-anchor="middle" fill="${isSelected ? 'var(--fg)' : 'var(--muted)'}" font-size="12" font-weight="${isSelected ? '700' : '400'}" class="tabular-nums">${escapeHtml(bin.tick)}</text>
        </g>`;
    });

    const axisUnit = isCrMode ? 'Bucket range (₹ Crores)' : 'Bucket range (₹ Lakhs / Crores)';
    container.innerHTML = `<svg viewBox="0 0 ${W} ${H}" class="chart-svg" role="img" aria-label="${escapeHtml(metricLabel)} distribution histogram">
      ${gridSvg}
      ${barsSvg}
      <text x="${W - padR}" y="${H - 2}" text-anchor="end" fill="var(--muted)" font-size="12">${axisUnit}</text>
    </svg>`;

    const legendItems = [
      `<span><span class="legend-swatch" style="background:var(--chart-1)"></span>Uniform ${formatBucketAmount(bucketSize)} buckets</span>`
    ];
    if (hasOverflow) {
      legendItems.push(`<span><span class="legend-swatch" style="background:var(--chart-3)"></span>Top tail bucket (${formatBucketAmount(hist.cap)}+)</span>`);
    }
    if (hasNeg) {
      legendItems.push(`<span><span class="legend-swatch" style="background:var(--error)"></span>Negative ${metricLabel.toLowerCase()} (&lt; ₹0)</span>`);
    }

    const rightHint = activeBucket
      ? `<span class="dist-active-pill">Filtered: ${escapeHtml(activeBucket.rangeLabel)} (${activeBucket.count.toLocaleString('en-IN')})</span>`
      : `<span>Click any bar to filter the table below</span>`;

    legendEl.innerHTML = `<div class="legend-items">${legendItems.join('')}</div>${rightHint}`;

    container.querySelectorAll('[data-bin-idx]').forEach(el => {
      const idx = Number(el.getAttribute('data-bin-idx'));
      const bin = bins[idx];
      const showTip = () => {
        const share = items.length ? ((bin.count / items.length) * 100).toFixed(1) : '0.0';
        const sumVal = bin.items.reduce((s, it) => s + it.stats.latestVal, 0);
        const containsMedian = (bin.isNeg && medianVal < 0) || (!bin.isNeg && medianVal >= bin.min && medianVal < bin.max);
        const samples = bin.items.slice(0, 2).map(it =>
          `${escapeHtml(it.neta.name)} (${escapeHtml(it.neta.party)}, ${formatINRCompact(it.stats.latestVal)})`
        );
        tooltip.innerHTML = `
          <div><strong>${escapeHtml(bin.rangeLabel)}</strong>${containsMedian ? ' <span class="latest-pill">Median</span>' : ''}</div>
          <div class="tip-row"><span class="muted">Representatives</span><strong class="tabular-nums">${bin.count.toLocaleString('en-IN')} (${share}%)</strong></div>
          <div class="tip-row"><span class="muted">Combined ${metricLabel}</span><span class="tabular-nums">${formatINRCompact(sumVal)}</span></div>
          ${samples.length ? `<div class="tip-divider muted">${samples.join('<br/>')}</div>` : ''}
          <div class="tip-divider muted">${activeBucket && activeBucket.key === bin.key ? 'Click bar again to clear filter' : 'Click bar to filter directory below'}</div>`;
        tooltip.classList.remove('hidden');
        const cx = padL + idx * slotW + slotW / 2;
        const leftPct = Math.min(72, Math.max(2, (cx / W) * 100 - 12));
        tooltip.style.left = `${leftPct}%`;
        tooltip.style.top = '8px';
      };

      const toggleBin = () => {
        if (bin.count === 0) return;
        state.activeBucketKey = state.activeBucketKey === bin.key ? null : bin.key;
        state.page = 1;
        renderDirectory();
      };

      el.addEventListener('mouseenter', showTip);
      el.addEventListener('touchstart', showTip, { passive: true });
      el.addEventListener('mouseleave', () => tooltip.classList.add('hidden'));
      el.addEventListener('click', toggleBin);
      el.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          toggleBin();
        }
      });
    });

    return { activeBucket };
  }

  function renderDirectory() {
    const items = getFilteredList();
    renderKPIs(items);
    const { activeBucket } = renderDistribution(items);
    const displayItems = activeBucket ? activeBucket.items : items;
    document.getElementById('col-metric-header').textContent = state.metric === 'net' ? 'Last Filed Net Worth' : 'Last Filed Gross Assets';

    const tbody = document.getElementById('directory-table-body');
    const cards = document.getElementById('directory-card-list');
    const empty = document.getElementById('directory-empty');
    const paginationBar = document.getElementById('pagination-bar');

    if (!displayItems.length) {
      document.getElementById('results-count').textContent = `Showing 0 of ${data.length.toLocaleString('en-IN')} representatives`;
      tbody.innerHTML = '';
      cards.innerHTML = '';
      empty.classList.remove('hidden');
      paginationBar.classList.add('hidden');
      return;
    }
    empty.classList.add('hidden');

    const totalPages = Math.max(1, Math.ceil(displayItems.length / state.pageSize));
    state.page = Math.min(Math.max(1, state.page), totalPages);
    const startIdx = (state.page - 1) * state.pageSize;
    const endIdx = Math.min(startIdx + state.pageSize, displayItems.length);
    const pageItems = displayItems.slice(startIdx, endIdx);

    const bucketSuffix = activeBucket ? ` in bucket ${activeBucket.rangeLabel}` : '';
    document.getElementById('results-count').textContent =
      `Showing ${(startIdx + 1).toLocaleString('en-IN')}–${endIdx.toLocaleString('en-IN')} of ${displayItems.length.toLocaleString('en-IN')} matching${bucketSuffix} (${data.length.toLocaleString('en-IN')} total)`;

    if (displayItems.length > state.pageSize) {
      paginationBar.classList.remove('hidden');
      document.getElementById('pagination-info').textContent =
        `Showing ${(startIdx + 1).toLocaleString('en-IN')}–${endIdx.toLocaleString('en-IN')} of ${displayItems.length.toLocaleString('en-IN')} representatives`;
      document.getElementById('pagination-page').textContent = `Page ${state.page} of ${totalPages}`;
      document.getElementById('btn-page-prev').disabled = state.page <= 1;
      document.getElementById('btn-page-next').disabled = state.page >= totalPages;
    } else {
      paginationBar.classList.add('hidden');
    }

    tbody.innerHTML = pageItems.map(({ neta, stats }) => {
      const filingLabel = `${neta.filings.length} ${neta.filings.length === 1 ? 'filing' : 'filings'}`;
      const changeCell = neta.filings.length > 1
        ? `<div class="rep-name tabular-nums ${stats.overallDiff < 0 ? 'neg' : 'pos'}">${formatPct(stats.overallPct)}</div>
           <div class="rep-meta tabular-nums ${stats.lastDiff < 0 ? 'neg' : 'pos'}">Last: ${formatPct(stats.lastPct)}</div>`
        : `<div class="rep-meta">Single filing</div>
           <div class="rep-meta tabular-nums">Baseline ${stats.latest.year}</div>`;

      return `
      <tr class="clickable" data-open-id="${escapeHtml(neta.id)}">
        <td>
          <div class="rep-cell">
            <div class="avatar">${getInitials(neta.name)}</div>
            <div>
              <div class="rep-name">${escapeHtml(neta.name)}</div>
              <div class="rep-meta"><strong>${escapeHtml(neta.party)}</strong> · ${filingLabel}</div>
            </div>
          </div>
        </td>
        <td>
          <div class="rep-name">${escapeHtml(neta.constituency)}</div>
          <div class="rep-meta">${escapeHtml(neta.house)} · ${escapeHtml(neta.state)}</div>
        </td>
        <td>
          <div class="rep-name tabular-nums">${neta.firstElectedYear}</div>
          <div class="rep-meta">${escapeHtml(neta.firstRole)}</div>
        </td>
        <td class="num">
          <div class="rep-name tabular-nums" title="${formatINRFull(stats.latestVal)}">${formatINRCompact(stats.latestVal)}</div>
          <div class="rep-meta tabular-nums">Filed ${stats.latest.year}</div>
        </td>
        <td class="num">${changeCell}</td>
        <td class="center">${renderSparklineSVG(neta)}</td>
        <td class="num">
          <button type="button" class="btn-secondary" data-open-id="${escapeHtml(neta.id)}">View Filings</button>
        </td>
      </tr>
    `;
    }).join('');

    cards.innerHTML = pageItems.map(({ neta, stats }) => {
      const deltaLine = neta.filings.length > 1
        ? `<div class="rep-meta tabular-nums ${stats.lastDiff < 0 ? 'neg' : 'pos'}">Latest: ${formatPct(stats.lastPct)} · Overall: ${formatPct(stats.overallPct)}</div>`
        : `<div class="rep-meta">Single ECI filing (${stats.latest.year})</div>`;

      return `
      <article class="rep-card" data-open-id="${escapeHtml(neta.id)}">
        <div class="rep-card-head">
          <div class="rep-cell">
            <div class="avatar">${getInitials(neta.name)}</div>
            <div>
              <div class="rep-name">${escapeHtml(neta.name)}</div>
              <div class="rep-meta">${escapeHtml(neta.party)} · ${escapeHtml(neta.house)} · ${escapeHtml(neta.constituency)}, ${escapeHtml(neta.state)}</div>
            </div>
          </div>
          <span class="est-badge tabular-nums">Est. ${neta.firstElectedYear}</span>
        </div>
        <div class="rep-card-foot">
          <div>
            <div class="rep-meta">Last Filed (${stats.latest.year})</div>
            <div class="kpi-value tabular-nums">${formatINRCompact(stats.latestVal)}</div>
            ${deltaLine}
          </div>
          <div>${renderSparklineSVG(neta)}</div>
        </div>
      </article>
    `;
    }).join('');

    document.querySelectorAll('[data-open-id]').forEach(el => {
      el.addEventListener('click', (e) => {
        e.stopPropagation();
        openProfile(el.getAttribute('data-open-id'));
      });
    });
  }

  function openProfile(id) {
    state.selectedId = id;
    setView('profile');
  }

  function buildEciLookupUrl(neta, filing = null) {
    const parts = ['site:affidavit.eci.gov.in', `"${neta.name}"`];
    const constituency = (filing && filing.constituency) || neta.constituency;
    if (constituency) parts.push(`"${constituency}"`);
    if (filing && filing.year) parts.push(String(filing.year));
    return `https://www.google.com/search?q=${encodeURIComponent(parts.join(' '))}`;
  }

  function renderProfile() {
    const neta = data.find(d => d.id === state.selectedId) || data[0];
    if (!neta) return;
    state.selectedId = neta.id;
    const stats = computeStats(neta);
    const metricName = state.metric === 'net' ? 'Net Worth' : 'Gross Assets';
    const isMulti = neta.filings.length > 1;

    const sameState = data
      .filter(d => d.state === neta.state)
      .sort((a, b) => a.name.localeCompare(b.name));
    document.getElementById('profile-switcher').innerHTML =
      `<optgroup label="${escapeHtml(neta.state)} (${sameState.length})">` +
      sameState.map(d =>
        `<option value="${escapeHtml(d.id)}" ${d.id === neta.id ? 'selected' : ''}>${escapeHtml(d.name)} (${escapeHtml(d.constituency)} · ${escapeHtml(d.house)})</option>`
      ).join('') +
      `</optgroup>`;

    document.getElementById('btn-toggle-compare-current').textContent =
      state.compareIds.includes(neta.id) ? '✓ In Compare' : '+ Compare';

    const tenureParts = [];
    if (neta.firstMlaYear) tenureParts.push(`Became MLA: <strong>${neta.firstMlaYear}</strong>`);
    if (neta.firstMpYear) tenureParts.push(`Became MP: <strong>${neta.firstMpYear}</strong>`);

    const latestSourceUrl = stats.latest.sourceUrl || `https://www.myneta.info/search_myneta.php?q=${encodeURIComponent(neta.name)}`;
    const eciLookupUrl = buildEciLookupUrl(neta, stats.latest.year >= 2019 ? stats.latest : null);

    document.getElementById('profile-hero').innerHTML = `
      <div class="hero-top">
        <div class="hero-identity">
          <div class="hero-avatar">${getInitials(neta.name)}</div>
          <div>
            <div class="hero-name-row">
              <h2 class="hero-name">${escapeHtml(neta.name)}</h2>
              <span class="party-badge">${escapeHtml(neta.party)}</span>
              <span class="edition-tag">${escapeHtml(neta.house)} · ${escapeHtml(neta.houseLabel)}</span>
            </div>
            <div class="rep-meta" style="margin-top:6px;">
              <strong>Constituency:</strong> ${escapeHtml(neta.constituency)}, ${escapeHtml(neta.state)} ·
              ${neta.age ? `<strong>Age:</strong> ${neta.age} · ` : ''}
              <strong>Education:</strong> ${escapeHtml(neta.education || 'N/A')} ·
              <strong>Criminal Cases:</strong> ${neta.criminalCases ?? 0}
            </div>
            <div>
              <span class="tenure-pill">First Elected: <strong>${neta.firstElectedYear}</strong> · ${escapeHtml(neta.firstRole)}${stats.yearsInOffice > 0 ? ` (${stats.yearsInOffice} yrs)` : ' (Current term)'}</span>
              ${tenureParts.length > 1 ? `<span class="tenure-pill">${tenureParts.join(' · ')}</span>` : ''}
            </div>
          </div>
        </div>
        <div class="hero-worth-box">
          <div class="rep-meta">Last Filed ${metricName} (${stats.latest.year})</div>
          <div class="hero-worth-amount tabular-nums">${formatINRCompact(stats.latestVal)}</div>
          <div class="rep-meta tabular-nums">${formatINRFull(stats.latestVal)}</div>
        </div>
      </div>

      <div class="hero-metrics-grid">
        <div>
          <div class="rep-meta">Overall Change (${isMulti ? `${stats.first.year}→${stats.latest.year}` : stats.first.year})</div>
          <div class="rep-name tabular-nums ${isMulti ? (stats.overallDiff < 0 ? 'neg' : 'pos') : 'muted'}">${isMulti ? formatPct(stats.overallPct) : 'Baseline'}</div>
          <div class="rep-meta tabular-nums">${isMulti ? `${stats.overallDiff >= 0 ? '+' : ''}${formatINRCompact(stats.overallDiff)}` : '1 filing recorded'}</div>
        </div>
        <div>
          <div class="rep-meta">Latest Cycle (${stats.prev ? stats.prev.year + '→' + stats.latest.year : 'Single'})</div>
          <div class="rep-name tabular-nums ${stats.prev ? (stats.lastDiff < 0 ? 'neg' : 'pos') : 'muted'}">${stats.prev ? formatPct(stats.lastPct) : '—'}</div>
          <div class="rep-meta tabular-nums">${stats.prev ? (stats.lastDiff >= 0 ? '+' : '') + formatINRCompact(stats.lastDiff) : 'No prior filing'}</div>
        </div>
        <div>
          <div class="rep-meta">Annualized Rate (CAGR)</div>
          <div class="rep-name tabular-nums">${stats.cagr !== null ? formatPct(stats.cagr) + '/yr' : '—'}</div>
          <div class="rep-meta">${isMulti ? `Across ${stats.latest.year - stats.first.year} filing years` : 'Requires 2+ filings'}</div>
        </div>
        <div>
          <div class="rep-meta">Last Declared Liabilities</div>
          <div class="rep-name tabular-nums">${formatINRCompact(stats.latest.liabilities)}</div>
          <div class="rep-meta">Gross Assets: ${formatINRCompact(stats.latest.assets)}</div>
        </div>
      </div>

      <div class="hero-sources-bar">
        <a href="https://affidavit.eci.gov.in/" target="_blank" rel="noopener noreferrer" class="source-pill primary-eci" title="Official Election Commission of India Affidavit Portal (select Election, State &amp; Constituency for signed Form 26 PDFs from 2019+)">
          Official ECI Affidavit Portal ↗
        </a>
        <a href="${eciLookupUrl}" target="_blank" rel="noopener noreferrer" class="source-pill" title="Locate ${escapeHtml(neta.name)}'s official profile page on affidavit.eci.gov.in">
          Find ${escapeHtml(neta.name)} on ECI Portal ↗
        </a>
        <a href="${escapeHtml(latestSourceUrl)}" target="_blank" rel="noopener noreferrer" class="source-pill" title="Full itemized ECI Form 26 affidavit breakdown (${stats.latest.year})">
          Latest Form 26 Breakdown (${stats.latest.year}) ↗
        </a>
        <span class="source-note">Signed PDFs (2019+) live on affidavit.eci.gov.in</span>
      </div>
    `;

    document.getElementById('chart-mode-line').classList.toggle('active', state.chartMode === 'line');
    document.getElementById('chart-mode-delta').classList.toggle('active', state.chartMode === 'delta');
    document.getElementById('overlay-toggle-wrap').classList.toggle('hidden', state.chartMode !== 'line');
    document.getElementById('chart-title').textContent = state.chartMode === 'line'
      ? `${metricName} Growth & Reduction Over Filings`
      : `Cycle-to-Cycle ${metricName} Growth / Reduction (%)`;

    renderProfileChart(neta, stats);
    renderFilingsTable(neta, stats);
  }

  function renderProfileChart(neta, stats) {
    const container = document.getElementById('profile-chart-container');
    const tooltip = document.getElementById('profile-chart-tooltip');
    const legend = document.getElementById('chart-legend');
    const filings = stats.sorted;
    const W = 760, H = 310;
    const pad = { top: 34, right: 32, bottom: 48, left: 78 };
    const plotW = W - pad.left - pad.right;
    const plotH = H - pad.top - pad.bottom;

    if (state.chartMode === 'line') {
      const years = filings.map(f => f.year);
      const minYear = Math.min(...years), maxYear = Math.max(...years);
      const yrSpan = Math.max(1, maxYear - minYear);

      const vals = filings.map(f => getMetricValue(f));
      let allY = [...vals];
      if (state.showOverlay) allY = allY.concat(filings.map(f => f.assets), filings.map(f => f.liabilities));
      const minY = Math.min(0, ...allY);
      const maxY = Math.max(...allY) * 1.14 || 1;
      const ySpan = maxY - minY || 1;

      const xOf = yr => pad.left + (filings.length === 1 ? plotW / 2 : ((yr - minYear) / yrSpan) * plotW);
      const yOf = val => pad.top + plotH - ((val - minY) / ySpan) * plotH;

      let gridSvg = '';
      for (let i = 0; i <= 4; i++) {
        const val = minY + (ySpan * i) / 4;
        const y = yOf(val);
        gridSvg += `
          <line x1="${pad.left}" y1="${y.toFixed(1)}" x2="${W - pad.right}" y2="${y.toFixed(1)}" stroke="var(--border)" stroke-dasharray="${i === 0 ? '' : '3 4'}" />
          <text x="${pad.left - 10}" y="${(y + 4).toFixed(1)}" text-anchor="end" fill="var(--muted)" font-size="12" class="tabular-nums">${formatINRCompact(val)}</text>
        `;
      }

      const milestones = [];
      if (neta.firstMlaYear && neta.firstMlaYear >= minYear && neta.firstMlaYear <= maxYear) {
        milestones.push({ year: neta.firstMlaYear, label: `Became MLA (${neta.firstMlaYear})` });
      }
      if (neta.firstMpYear && neta.firstMpYear >= minYear && neta.firstMpYear <= maxYear && neta.firstMpYear !== neta.firstMlaYear) {
        milestones.push({ year: neta.firstMpYear, label: `Became MP (${neta.firstMpYear})` });
      }
      const milestoneSvg = milestones.map((m, idx) => {
        const mx = xOf(m.year);
        const anchor = mx > W - 160 ? 'end' : (mx < pad.left + 120 ? 'start' : 'middle');
        const dx = anchor === 'end' ? -6 : (anchor === 'start' ? 6 : 0);
        return `
          <line x1="${mx.toFixed(1)}" y1="${pad.top - 6}" x2="${mx.toFixed(1)}" y2="${pad.top + plotH}" stroke="var(--warning)" stroke-width="1.5" stroke-dasharray="4 3" />
          <text x="${(mx + dx).toFixed(1)}" y="${pad.top - 12 - idx * 14}" text-anchor="${anchor}" fill="var(--warning)" font-size="12" font-weight="600">${m.label}</text>
        `;
      }).join('');

      const liabBarsSvg = state.showOverlay ? filings.map(f => {
        if (f.liabilities <= 0) return '';
        const cx = xOf(f.year), baseY = yOf(0), topY = yOf(f.liabilities);
        return `<rect x="${(cx - 10).toFixed(1)}" y="${topY.toFixed(1)}" width="20" height="${Math.max(2, baseY - topY).toFixed(1)}" rx="3" fill="var(--error)" opacity="0.22" />`;
      }).join('') : '';

      const grossPathSvg = (state.showOverlay && state.metric === 'net' && filings.length > 1 && filings.some(f => f.liabilities > 0))
        ? `<polyline fill="none" stroke="var(--chart-2)" stroke-width="1.8" stroke-dasharray="5 4" points="${filings.map(f => `${xOf(f.year).toFixed(1)},${yOf(f.assets).toFixed(1)}`).join(' ')}" opacity="0.85" />`
        : '';

      const zeroY = yOf(0);
      const areaSvg = filings.length > 1
        ? `<polygon points="${[
            `${xOf(filings[0].year).toFixed(1)},${zeroY.toFixed(1)}`,
            ...filings.map(f => `${xOf(f.year).toFixed(1)},${yOf(getMetricValue(f)).toFixed(1)}`),
            `${xOf(filings[filings.length - 1].year).toFixed(1)},${zeroY.toFixed(1)}`
          ].join(' ')}" fill="url(#nwGrad)" />`
        : '';

      let segmentsSvg = '';
      for (let i = 1; i < filings.length; i++) {
        const v0 = getMetricValue(filings[i - 1]), v1 = getMetricValue(filings[i]);
        segmentsSvg += `<line x1="${xOf(filings[i - 1].year).toFixed(1)}" y1="${yOf(v0).toFixed(1)}" x2="${xOf(filings[i].year).toFixed(1)}" y2="${yOf(v1).toFixed(1)}" stroke="${v1 < v0 ? 'var(--error)' : 'var(--chart-1)'}" stroke-width="3" stroke-linecap="round" />`;
      }

      const pointsSvg = filings.map((f, i) => {
        const val = getMetricValue(f);
        const isDip = i > 0 && val < getMetricValue(filings[i - 1]);
        const cx = xOf(f.year), cy = yOf(val);
        return `
          <g class="chart-hit" style="cursor:pointer" data-idx="${i}">
            <circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="16" fill="transparent" />
            <circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="5.5" fill="var(--surface)" stroke="${isDip ? 'var(--error)' : 'var(--chart-1)'}" stroke-width="2.5" />
            ${isDip ? `<text x="${cx.toFixed(1)}" y="${(cy - 12).toFixed(1)}" text-anchor="middle" fill="var(--error)" font-size="12" font-weight="600">▼ Dip</text>` : ''}
            ${filings.length === 1 ? `<text x="${cx.toFixed(1)}" y="${(cy - 14).toFixed(1)}" text-anchor="middle" fill="var(--fg)" font-size="12" font-weight="700" class="tabular-nums">${formatINRCompact(val)}</text>` : ''}
            <text x="${cx.toFixed(1)}" y="${H - 18}" text-anchor="middle" fill="var(--fg)" font-size="12" font-weight="600" class="tabular-nums">${f.year}</text>
            <text x="${cx.toFixed(1)}" y="${H - 4}" text-anchor="middle" fill="var(--muted)" font-size="12">${escapeHtml(f.role)}</text>
          </g>
        `;
      }).join('');

      container.innerHTML = `
        <svg viewBox="0 0 ${W} ${H}" class="chart-svg" role="img" aria-label="Net worth chart for ${escapeHtml(neta.name)}">
          <defs>
            <linearGradient id="nwGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="var(--chart-1)" stop-opacity="0.22" />
              <stop offset="100%" stop-color="var(--chart-1)" stop-opacity="0.02" />
            </linearGradient>
          </defs>
          ${gridSvg}${milestoneSvg}${liabBarsSvg}${areaSvg}${grossPathSvg}${segmentsSvg}${pointsSvg}
        </svg>
      `;

      const note = neta.firstElectedYear < minYear
        ? `First elected in <strong>${neta.firstElectedYear}</strong> (${escapeHtml(neta.firstRole)}) — predates ${minYear} digitized archive`
        : `Entered legislature in <strong>${neta.firstElectedYear}</strong> (marked on chart)`;

      legend.innerHTML = `
        <div class="legend-items">
          <span><span class="legend-swatch" style="background:var(--chart-1)"></span>Growth</span>
          <span><span class="legend-swatch" style="background:var(--error)"></span>Reduction</span>
          ${milestones.length ? `<span><span class="legend-swatch" style="border-top:2px dashed var(--warning);height:0"></span>Became MP/MLA</span>` : ''}
          ${state.showOverlay ? `<span><span class="legend-swatch" style="background:var(--error);opacity:0.35;height:10px"></span>Liabilities</span>` : ''}
          ${state.showOverlay && state.metric === 'net' && filings.length > 1 ? `<span><span class="legend-swatch" style="border-top:2px dashed var(--chart-2);height:0"></span>Gross Assets</span>` : ''}
        </div>
        <div>${note}</div>
      `;
    } else {
      const deltas = [];
      for (let i = 1; i < filings.length; i++) {
        const v0 = getMetricValue(filings[i - 1]), v1 = getMetricValue(filings[i]);
        const diff = v1 - v0;
        deltas.push({ idx: i, label: `${filings[i - 1].year}→${filings[i].year}`, diff, pct: v0 !== 0 ? (diff / Math.abs(v0)) * 100 : 0 });
      }
      if (!deltas.length) {
        container.innerHTML = `<div class="empty-state"><p class="empty-title">Single ECI Filing (${filings[0].year})</p><p class="empty-sub">First-term representative — cycle-to-cycle growth/reduction bars appear once a second election affidavit is filed.</p></div>`;
        legend.innerHTML = `<div>Baseline filing recorded in <strong>${filings[0].year}</strong> (${escapeHtml(filings[0].election)})</div>`;
        return;
      }
      const maxAbs = Math.max(25, ...deltas.map(d => Math.abs(d.pct))) * 1.22;
      const hasNeg = deltas.some(d => d.pct < 0);
      const minPct = hasNeg ? -maxAbs : 0;
      const span = maxAbs - minPct || 1;
      const yOf = p => pad.top + plotH - ((p - minPct) / span) * plotH;
      const zeroY = yOf(0);
      const ticks = hasNeg ? [-maxAbs, -maxAbs / 2, 0, maxAbs / 2, maxAbs] : [0, maxAbs * 0.25, maxAbs * 0.5, maxAbs * 0.75, maxAbs];
      const gridSvg = ticks.map(t => {
        const y = yOf(t);
        return `<line x1="${pad.left}" y1="${y.toFixed(1)}" x2="${W - pad.right}" y2="${y.toFixed(1)}" stroke="var(--border)" stroke-dasharray="${t === 0 ? '' : '3 4'}" stroke-width="${t === 0 ? 1.5 : 1}" />
          <text x="${pad.left - 10}" y="${(y + 4).toFixed(1)}" text-anchor="end" fill="var(--muted)" font-size="12" class="tabular-nums">${t > 0 ? '+' : ''}${Math.round(t)}%</text>`;
      }).join('');

      const step = plotW / Math.max(1, deltas.length);
      const barW = Math.min(68, step * 0.54);
      const barsSvg = deltas.map((d, i) => {
        const cx = pad.left + step * i + step / 2;
        const yVal = yOf(d.pct);
        const yTop = Math.min(zeroY, yVal);
        const bh = Math.max(4, Math.abs(yVal - zeroY));
        const fill = d.pct < 0 ? 'var(--error)' : 'var(--success)';
        return `<g class="chart-hit" style="cursor:pointer" data-idx="${d.idx}">
          <rect x="${(cx - barW / 2).toFixed(1)}" y="${yTop.toFixed(1)}" width="${barW.toFixed(1)}" height="${bh.toFixed(1)}" rx="5" fill="${fill}" opacity="0.88" />
          <text x="${cx.toFixed(1)}" y="${(d.pct < 0 ? yTop + bh + 15 : yTop - 8).toFixed(1)}" text-anchor="middle" fill="${fill}" font-size="12" font-weight="700" class="tabular-nums">${formatPct(d.pct)}</text>
          <text x="${cx.toFixed(1)}" y="${H - 14}" text-anchor="middle" fill="var(--fg)" font-size="12" font-weight="600" class="tabular-nums">${d.label}</text>
        </g>`;
      }).join('');

      container.innerHTML = `<svg viewBox="0 0 ${W} ${H}" class="chart-svg" role="img" aria-label="Cycle change chart">${gridSvg}${barsSvg}</svg>`;
      legend.innerHTML = `
        <div class="legend-items">
          <span><span class="legend-swatch" style="background:var(--success);height:10px"></span>Net Worth Grew</span>
          <span><span class="legend-swatch" style="background:var(--error);height:10px"></span>Net Worth Reduced</span>
        </div>
        <div>Percentage change between consecutive election affidavits</div>
      `;
    }

    container.querySelectorAll('.chart-hit').forEach(hit => {
      const show = (e) => {
        const idx = Number(hit.getAttribute('data-idx'));
        const f = filings[idx], prev = idx > 0 ? filings[idx - 1] : null;
        const nw = f.assets - f.liabilities;
        const prevNw = prev ? prev.assets - prev.liabilities : null;
        const diff = prevNw !== null ? nw - prevNw : null;
        const pct = (prevNw !== null && prevNw !== 0) ? (diff / Math.abs(prevNw)) * 100 : null;
        tooltip.innerHTML = `
          <div style="font-weight:700">${f.year} · ${escapeHtml(f.election)}</div>
          <div class="muted">${escapeHtml(f.constituency)} (${escapeHtml(f.role)})</div>
          <div class="tip-divider tabular-nums">
            <div class="tip-row"><span class="muted">Assets:</span><span>${formatINRCompact(f.assets)}</span></div>
            <div class="tip-row"><span class="muted">Liabilities:</span><span>${formatINRCompact(f.liabilities)}</span></div>
            <div class="tip-row" style="font-weight:700"><span>Net Worth:</span><span>${formatINRCompact(nw)}</span></div>
            ${prev ? `<div class="tip-row tip-divider ${diff < 0 ? 'neg' : 'pos'}" style="font-weight:700"><span>vs ${prev.year}:</span><span>${formatPct(pct)} (${diff >= 0 ? '+' : ''}${formatINRCompact(diff)})</span></div>` : ''}
          </div>
        `;
        tooltip.classList.remove('hidden');
        const box = container.parentElement.getBoundingClientRect();
        const cx = e.touches ? e.touches[0].clientX : e.clientX;
        const cy = e.touches ? e.touches[0].clientY : e.clientY;
        let left = cx - box.left + 14;
        if (left + 225 > box.width) left = Math.max(8, cx - box.left - 225);
        tooltip.style.left = `${left}px`;
        tooltip.style.top = `${Math.max(6, Math.min(cy - box.top - 16, box.height - 145))}px`;
      };
      hit.addEventListener('mouseenter', show);
      hit.addEventListener('mousemove', show);
      hit.addEventListener('touchstart', show, { passive: true });
      hit.addEventListener('mouseleave', () => tooltip.classList.add('hidden'));
    });
  }

  function renderFilingsTable(neta, stats) {
    const asc = stats.sorted;
    const rows = asc.map((f, i) => {
      const nw = f.assets - f.liabilities;
      const prev = i > 0 ? asc[i - 1] : null;
      const prevNw = prev ? prev.assets - prev.liabilities : null;
      const diff = prevNw !== null ? nw - prevNw : null;
      const pct = (prevNw !== null && prevNw !== 0) ? (diff / Math.abs(prevNw)) * 100 : null;
      return { f, nw, prev, diff, pct, isLatest: i === asc.length - 1 };
    });
    const out = state.filingsNewestFirst ? [...rows].reverse() : rows;
    document.getElementById('btn-flip-filings').textContent = state.filingsNewestFirst ? 'Order: Newest First' : 'Order: Oldest First';

    document.getElementById('filings-table-body').innerHTML = out.map(({ f, nw, prev, diff, pct, isLatest }) => {
      const links = [];
      if (f.sourceUrl) {
        const isAdrPdf = f.sourceUrl.includes('adrindia.org');
        const lbl = isAdrPdf ? 'ADR Report ↗' : 'Form 26 ↗';
        const tip = isAdrPdf
          ? `View official ADR ${f.year} ECI affidavit analysis PDF`
          : `View full ${f.year} Form 26 affidavit breakdown`;
        links.push(`<a href="${escapeHtml(f.sourceUrl)}" target="_blank" rel="noopener noreferrer" class="source-link" title="${tip}">${lbl}</a>`);
      }
      if (f.year >= 2019) {
        links.push(`<a href="${buildEciLookupUrl(neta, f)}" target="_blank" rel="noopener noreferrer" class="source-link eci-link" title="Locate ${f.year} affidavit on official affidavit.eci.gov.in">ECI ↗</a>`);
      }
      if (!links.length) {
        links.push(`<a href="https://www.myneta.info/search_myneta.php?q=${encodeURIComponent(neta.name)}" target="_blank" rel="noopener noreferrer" class="source-link">Archive ↗</a>`);
      }
      return `
      <tr>
        <td>
          <div class="rep-name tabular-nums">${f.year}${isLatest ? '<span class="latest-pill">Latest</span>' : ''}</div>
          <div class="rep-meta">${escapeHtml(f.election)}</div>
        </td>
        <td>
          <div class="rep-name">${escapeHtml(f.constituency)}</div>
          <div class="rep-meta">${escapeHtml(f.role)}</div>
        </td>
        <td class="num tabular-nums" title="${formatINRFull(f.assets)}">${formatINRCompact(f.assets)}</td>
        <td class="num tabular-nums ${f.liabilities > 0 ? 'neg' : 'muted'}" title="${formatINRFull(f.liabilities)}">${f.liabilities > 0 ? formatINRCompact(f.liabilities) : 'Nil'}</td>
        <td class="num rep-name tabular-nums" title="${formatINRFull(nw)}">${formatINRCompact(nw)}</td>
        <td class="num">
          ${prev === null ? '<span class="muted">Baseline filing</span>' : `
            <div class="rep-name tabular-nums ${diff < 0 ? 'neg' : 'pos'}">${diff < 0 ? '▼' : '▲'} ${formatPct(pct)}</div>
            <div class="rep-meta tabular-nums">${diff >= 0 ? '+' : ''}${formatINRCompact(diff)} vs ${prev.year}</div>
          `}
        </td>
        <td class="num"><div class="source-links-cell">${links.join('')}</div></td>
      </tr>
    `;
    }).join('');
  }

  function renderCompareSuggestions() {
    const q = state.compareQuery.trim().toLowerCase();
    const wrap = document.getElementById('compare-suggestions');
    let matches = [];

    if (q) {
      for (const d of data) {
        if (state.compareIds.includes(d.id)) continue;
        if (matchesSearch(d, state.compareQuery)) matches.push(d);
      }
      matches.sort((a, b) => (b.filings.length - a.filings.length) || a.name.localeCompare(b.name));
      matches = matches.slice(0, 12);
    } else {
      for (const id of SUGGESTED_COMPARE_IDS) {
        if (state.compareIds.includes(id)) continue;
        const found = data.find(d => d.id === id);
        if (found) matches.push(found);
      }
      if (matches.length < 6) {
        for (const d of data) {
          if (matches.length >= 6) break;
          if (!state.compareIds.includes(d.id) && !matches.includes(d) && d.filings.length >= 3) matches.push(d);
        }
      }
    }

    if (!matches.length) {
      wrap.innerHTML = `<span class="muted-label">No matching representatives found for "${escapeHtml(state.compareQuery)}".</span>`;
      return;
    }

    const prefix = q ? '' : `<span class="muted-label" style="align-self:center;margin-right:4px;">Quick add:</span>`;
    wrap.innerHTML = prefix + matches.map(d => `
      <button type="button" class="chip-btn" data-cmp-add="${escapeHtml(d.id)}">
        + ${escapeHtml(d.name)} <span class="muted">(${escapeHtml(d.state)} · ${d.filings.length}f)</span>
      </button>
    `).join('');

    wrap.querySelectorAll('[data-cmp-add]').forEach(btn => {
      btn.addEventListener('click', () => {
        toggleCompareId(btn.getAttribute('data-cmp-add'));
      });
    });
  }

  function renderCompare() {
    const colors = ['var(--chart-1)', 'var(--chart-2)', 'var(--chart-3)', 'var(--chart-4)'];
    const selected = state.compareIds.map(id => data.find(d => d.id === id)).filter(Boolean);

    document.getElementById('compare-scale-abs').classList.toggle('active', state.compareScale === 'abs');
    document.getElementById('compare-scale-idx').classList.toggle('active', state.compareScale === 'idx');

    const picker = document.getElementById('compare-picker');
    if (selected.length) {
      picker.innerHTML = selected.map((d, idx) => `
        <button type="button" class="chip-btn active" data-cmp-id="${escapeHtml(d.id)}" title="Click to remove from comparison">
          <span class="dot" style="background:${colors[idx]}"></span>
          ${escapeHtml(d.name)} <span class="muted">(${escapeHtml(d.state)})</span>
          <span aria-hidden="true" style="margin-left:2px;font-weight:700">×</span>
        </button>
      `).join('');
    } else {
      picker.innerHTML = `<span class="muted-label">No representatives selected. Use the search box below to add up to 4 MPs or MLAs.</span>`;
    }
    picker.querySelectorAll('[data-cmp-id]').forEach(btn => {
      btn.addEventListener('click', () => toggleCompareId(btn.getAttribute('data-cmp-id')));
    });

    renderCompareSuggestions();

    const container = document.getElementById('compare-chart-container');
    const tooltip = document.getElementById('compare-chart-tooltip');
    if (!selected.length) {
      container.innerHTML = `<div class="empty-state"><p class="empty-sub">Select at least one representative above.</p></div>`;
      document.getElementById('compare-table-body').innerHTML = '';
      return;
    }

    const W = 760, H = 310;
    const pad = { top: 24, right: 28, bottom: 40, left: 78 };
    const plotW = W - pad.left - pad.right, plotH = H - pad.top - pad.bottom;
    const allYears = selected.flatMap(n => n.filings.map(f => f.year));
    const minYr = Math.min(...allYears), maxYr = Math.max(...allYears);
    const yrSpan = maxYr - minYr;

    const series = selected.map((neta, sIdx) => {
      const sorted = [...neta.filings].sort((a, b) => a.year - b.year);
      const base = getMetricValue(sorted[0]) || 1;
      return {
        neta, color: colors[sIdx], stats: computeStats(neta),
        pts: sorted.map(f => {
          const raw = getMetricValue(f);
          return { year: f.year, raw, yVal: state.compareScale === 'abs' ? raw : ((raw - base) / Math.abs(base)) * 100, filing: f };
        })
      };
    });

    const allY = series.flatMap(s => s.pts.map(p => p.yVal));
    const minY = Math.min(0, ...allY), maxY = Math.max(...allY) * 1.12 || 1;
    const ySpan = maxY - minY || 1;
    const xOf = yr => pad.left + (yrSpan === 0 ? plotW / 2 : ((yr - minYr) / yrSpan) * plotW);
    const yOf = val => pad.top + plotH - ((val - minY) / ySpan) * plotH;

    let gridSvg = '';
    for (let i = 0; i <= 4; i++) {
      const val = minY + (ySpan * i) / 4;
      const y = yOf(val);
      const lbl = state.compareScale === 'abs' ? formatINRCompact(val) : `${val >= 0 ? '+' : ''}${Math.round(val)}%`;
      gridSvg += `<line x1="${pad.left}" y1="${y.toFixed(1)}" x2="${W - pad.right}" y2="${y.toFixed(1)}" stroke="var(--border)" stroke-dasharray="${i === 0 ? '' : '3 4'}" />
        <text x="${pad.left - 10}" y="${(y + 4).toFixed(1)}" text-anchor="end" fill="var(--muted)" font-size="12" class="tabular-nums">${lbl}</text>`;
    }

    const uniqYears = [...new Set(allYears)].sort((a, b) => a - b);
    const xTicks = uniqYears.filter((yr, i) => i === 0 || i === uniqYears.length - 1 || yr - uniqYears[i - 1] >= 2);
    const xAxisSvg = xTicks.map(yr => `<text x="${xOf(yr).toFixed(1)}" y="${H - 12}" text-anchor="middle" fill="var(--muted)" font-size="12" class="tabular-nums">${yr}</text>`).join('');

    const linesSvg = series.map((s, sIdx) => {
      const poly = s.pts.map(p => `${xOf(p.year).toFixed(1)},${yOf(p.yVal).toFixed(1)}`).join(' ');
      const dots = s.pts.map((p, pIdx) => `<g class="cmp-hit" style="cursor:pointer" data-s="${sIdx}" data-p="${pIdx}">
        <circle cx="${xOf(p.year).toFixed(1)}" cy="${yOf(p.yVal).toFixed(1)}" r="12" fill="transparent" />
        <circle cx="${xOf(p.year).toFixed(1)}" cy="${yOf(p.yVal).toFixed(1)}" r="4.5" fill="var(--surface)" stroke="${s.color}" stroke-width="2.5" />
      </g>`).join('');
      return `${s.pts.length > 1 ? `<polyline fill="none" stroke="${s.color}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" points="${poly}" />` : ''}${dots}`;
    }).join('');

    container.innerHTML = `<svg viewBox="0 0 ${W} ${H}" class="chart-svg" role="img" aria-label="Comparison chart">${gridSvg}${xAxisSvg}${linesSvg}</svg>`;

    container.querySelectorAll('.cmp-hit').forEach(hit => {
      const show = (e) => {
        const s = series[Number(hit.getAttribute('data-s'))];
        const p = s.pts[Number(hit.getAttribute('data-p'))];
        tooltip.innerHTML = `
          <div style="font-weight:700;display:flex;align-items:center;gap:6px"><span class="dot" style="background:${s.color}"></span>${escapeHtml(s.neta.name)}</div>
          <div class="muted">${p.year} · ${escapeHtml(p.filing.election)}</div>
          <div class="tip-divider tabular-nums">
            <div class="tip-row"><span>${state.metric === 'net' ? 'Net Worth' : 'Assets'}:</span><strong>${formatINRCompact(p.raw)}</strong></div>
            <div class="tip-row"><span>vs First Filing:</span><strong>${formatPct(((p.raw - getMetricValue(s.stats.first)) / Math.abs(getMetricValue(s.stats.first) || 1)) * 100)}</strong></div>
          </div>
        `;
        tooltip.classList.remove('hidden');
        const box = container.parentElement.getBoundingClientRect();
        const cx = e.touches ? e.touches[0].clientX : e.clientX;
        const cy = e.touches ? e.touches[0].clientY : e.clientY;
        let left = cx - box.left + 12;
        if (left + 210 > box.width) left = Math.max(8, cx - box.left - 210);
        tooltip.style.left = `${left}px`;
        tooltip.style.top = `${Math.max(6, cy - box.top - 12)}px`;
      };
      hit.addEventListener('mouseenter', show);
      hit.addEventListener('mousemove', show);
      hit.addEventListener('touchstart', show, { passive: true });
      hit.addEventListener('mouseleave', () => tooltip.classList.add('hidden'));
    });

    document.getElementById('compare-table-body').innerHTML = series.map(s => `
      <tr class="clickable" data-open-cmp="${escapeHtml(s.neta.id)}">
        <td><span class="dot" style="background:${s.color};margin-right:8px;vertical-align:middle"></span><strong>${escapeHtml(s.neta.name)}</strong> <span class="muted">(${escapeHtml(s.neta.party)})</span></td>
        <td class="muted">${escapeHtml(s.neta.constituency)}, ${escapeHtml(s.neta.state)}</td>
        <td class="tabular-nums">${s.neta.firstElectedYear}</td>
        <td class="num tabular-nums">${formatINRCompact(s.stats.firstVal)} <span class="muted">(${s.stats.first.year})</span></td>
        <td class="num rep-name tabular-nums">${formatINRCompact(s.stats.latestVal)} <span class="muted">(${s.stats.latest.year})</span></td>
        <td class="num rep-name tabular-nums ${s.neta.filings.length > 1 ? (s.stats.overallDiff < 0 ? 'neg' : 'pos') : 'muted'}">${s.neta.filings.length > 1 ? formatPct(s.stats.overallPct) : '—'}</td>
        <td class="num tabular-nums">${s.stats.cagr !== null ? formatPct(s.stats.cagr) : '—'}</td>
      </tr>
    `).join('');
    document.querySelectorAll('[data-open-cmp]').forEach(r => r.addEventListener('click', () => openProfile(r.getAttribute('data-open-cmp'))));
  }

  function toggleCompareId(id) {
    const idx = state.compareIds.indexOf(id);
    if (idx !== -1) state.compareIds.splice(idx, 1);
    else {
      if (state.compareIds.length >= 4) state.compareIds.shift();
      state.compareIds.push(id);
    }
    renderAll();
  }

  const MAP_RAMP = ['#dbeafe', '#93c5fd', '#3b82f6', '#1d4ed8', '#1e3a8a'];
  const MAP_RAMP_TEXT = ['#0f172a', '#0f172a', '#ffffff', '#ffffff', '#ffffff'];

  function matchesMapHouse(neta) {
    if (state.mapHouse === 'MP') return neta.house === 'MP';
    if (state.mapHouse === 'MP_LS') return neta.houseLabel === 'Lok Sabha';
    if (state.mapHouse === 'MP_RS') return neta.houseLabel === 'Rajya Sabha';
    if (state.mapHouse === 'MLA') return neta.house === 'MLA';
    return true;
  }

  function computeStateStats() {
    const mapSpec = window.NETAWORTH_INDIA_MAP;
    const grouped = new Map();
    if (mapSpec && Array.isArray(mapSpec.states)) {
      for (const s of mapSpec.states) grouped.set(s.name, []);
    }
    const nationalVals = [];
    for (const neta of data) {
      if (!matchesMapHouse(neta)) continue;
      const stats = computeStats(neta);
      if (!grouped.has(neta.state)) grouped.set(neta.state, []);
      grouped.get(neta.state).push({ neta, stats, val: stats.latestVal });
      nationalVals.push(stats.latestVal);
    }

    const stateMap = new Map();
    for (const [name, entries] of grouped.entries()) {
      const count = entries.length;
      if (count === 0) {
        stateMap.set(name, {
          name, count: 0, median: null, mean: null, total: 0,
          min: null, max: null, richest: null, lsCount: 0, rsCount: 0, mlaCount: 0
        });
        continue;
      }
      entries.sort((a, b) => a.val - b.val);
      const mid = Math.floor(count / 2);
      const median = count % 2 ? entries[mid].val : (entries[mid - 1].val + entries[mid].val) / 2;
      let total = 0;
      let lsCount = 0, rsCount = 0, mlaCount = 0;
      for (const e of entries) {
        total += e.val;
        if (e.neta.houseLabel === 'Lok Sabha') lsCount++;
        else if (e.neta.houseLabel === 'Rajya Sabha') rsCount++;
        else mlaCount++;
      }
      const mean = total / count;
      stateMap.set(name, {
        name, count, median, mean, total,
        min: entries[0].val,
        max: entries[count - 1].val,
        richest: entries[count - 1],
        lsCount, rsCount, mlaCount
      });
    }

    nationalVals.sort((a, b) => a - b);
    const natCount = nationalVals.length;
    const natMedian = natCount
      ? (natCount % 2 ? nationalVals[(natCount - 1) / 2] : (nationalVals[natCount / 2 - 1] + nationalVals[natCount / 2]) / 2)
      : 0;
    const natMean = natCount ? nationalVals.reduce((s, v) => s + v, 0) / natCount : 0;

    return { stateMap, natCount, natMedian, natMean };
  }

  function openStateInDirectory(stateName) {
    state.filters = {
      search: '',
      house: state.mapHouse,
      state: stateName,
      party: 'ALL',
      trend: 'ALL',
      sort: 'latest_desc'
    };
    state.activeBucketKey = null;
    state.page = 1;
    document.getElementById('search-input').value = '';
    document.getElementById('filter-house').value = state.mapHouse;
    document.getElementById('filter-state').value = stateName;
    document.getElementById('filter-party').value = 'ALL';
    document.getElementById('filter-trend').value = 'ALL';
    document.getElementById('sort-select').value = 'latest_desc';
    setView('directory');
  }

  function renderIndiaMap() {
    const mapSpec = window.NETAWORTH_INDIA_MAP;
    const metricLabel = state.metric === 'net' ? 'Net Worth' : 'Gross Assets';
    const statField = state.mapStat === 'mean' ? 'mean' : 'median';
    const statLabel = statField === 'mean' ? 'Mean' : 'Median';

    document.getElementById('map-title').textContent = `India State-wise ${metricLabel} Map`;
    document.getElementById('map-subtitle').textContent =
      `Shaded by state ${statLabel} ${metricLabel} (log scale). Hover or click any of the 36 States & Union Territories to inspect both Median & Mean.`;
    document.getElementById('map-stat-median').classList.toggle('active', statField === 'median');
    document.getElementById('map-stat-mean').classList.toggle('active', statField === 'mean');
    document.getElementById('map-filter-house').value = state.mapHouse;
    document.getElementById('map-sort-select').value = state.mapSort;

    const { stateMap, natCount, natMedian, natMean } = computeStateStats();
    const activeRows = [...stateMap.values()].filter(r => r.count > 0);

    // KPI Strip
    const byMedian = [...activeRows].sort((a, b) => b.median - a.median);
    const byMean = [...activeRows].sort((a, b) => b.mean - a.mean);
    const highMed = byMedian[0];
    const lowMed = byMedian[byMedian.length - 1];
    const highMean = byMean[0];
    const kpiCards = [
      {
        l: `Highest State Median`,
        v: highMed ? formatINRCompact(highMed.median) : '—',
        s: highMed ? `${highMed.name} (${highMed.count} ${highMed.count === 1 ? 'rep' : 'reps'})` : 'No data'
      },
      {
        l: `Lowest State Median`,
        v: lowMed ? formatINRCompact(lowMed.median) : '—',
        s: lowMed ? `${lowMed.name} (${lowMed.count} ${lowMed.count === 1 ? 'rep' : 'reps'})` : 'No data'
      },
      {
        l: `Highest State Mean`,
        v: highMean ? formatINRCompact(highMean.mean) : '—',
        s: highMean ? `${highMean.name} (Med: ${formatINRCompact(highMean.median)})` : 'No data'
      },
      {
        l: `All-India Median / Mean`,
        v: `${formatINRCompact(natMedian)}`,
        s: `Mean: ${formatINRCompact(natMean)} · ${natCount.toLocaleString('en-IN')} reps`
      }
    ];
    document.getElementById('map-kpi-strip').innerHTML = kpiCards.map(c => `
      <div class="kpi-card">
        <div class="kpi-label">${c.l}</div>
        <div class="kpi-value tabular-nums">${c.v}</div>
        <div class="kpi-sub">${escapeHtml(c.s)}</div>
      </div>
    `).join('');

    // Log-scaled perceptual color mapping for the chosen stat (median or mean)
    const activeVals = activeRows.map(r => Math.max(0, r[statField]));
    const minVal = activeVals.length ? Math.min(...activeVals) : 0;
    const maxVal = activeVals.length ? Math.max(...activeVals) : 1e7;
    const minLog = Math.log1p(minVal / 1e7);
    const maxLog = Math.max(minLog + 0.05, Math.log1p(maxVal / 1e7));

    function getStep(row) {
      if (!row || row.count === 0) return -1;
      const t = (Math.log1p(Math.max(0, row[statField]) / 1e7) - minLog) / (maxLog - minLog);
      return Math.min(MAP_RAMP.length - 1, Math.max(0, Math.floor(t * MAP_RAMP.length * 0.9999)));
    }

    if (!stateMap.has(state.mapSelectedState) && activeRows.length) {
      state.mapSelectedState = activeRows[0].name;
    }

    const mapContainer = document.getElementById('india-map-container');
    const tooltip = document.getElementById('map-tooltip');
    tooltip.classList.add('hidden');

    if (mapSpec && Array.isArray(mapSpec.states)) {
      const pathsSvg = mapSpec.states.map(s => {
        const row = stateMap.get(s.name);
        const step = getStep(row);
        const fill = step >= 0 ? MAP_RAMP[step] : 'var(--surface-subtle)';
        const isSel = s.name === state.mapSelectedState;
        const label = row && row.count > 0
          ? `${s.name}: Median ${formatINRCompact(row.median)}, Mean ${formatINRCompact(row.mean)}`
          : `${s.name}: 0 matching reps`;
        return `<path class="india-state-path${isSel ? ' selected' : ''}" data-state="${escapeHtml(s.name)}" d="${s.d}" fill="${fill}" tabindex="0" role="button" aria-label="${escapeHtml(label)}" />`;
      }).join('');

      const labelsSvg = mapSpec.states.filter(s => !s.small).map(s => {
        const row = stateMap.get(s.name);
        const step = getStep(row);
        const textFill = step >= 0 ? MAP_RAMP_TEXT[step] : 'var(--muted)';
        return `<text class="india-state-label" x="${s.cx}" y="${s.cy}" fill="${textFill}">${escapeHtml(s.abbr)}</text>`;
      }).join('');

      mapContainer.innerHTML = `<svg viewBox="${mapSpec.viewBox}" class="india-map-svg" role="img" aria-label="Interactive India Map of State-wise ${escapeHtml(metricLabel)}">${pathsSvg}${labelsSvg}</svg>`;

      // Small States & Union Territories clickable chips
      const utChipsHtml = mapSpec.states.filter(s => s.small).map(s => {
        const row = stateMap.get(s.name);
        const step = getStep(row);
        const swatch = step >= 0 ? MAP_RAMP[step] : 'var(--border)';
        const isSel = s.name === state.mapSelectedState;
        const valText = row && row.count > 0 ? formatINRCompact(row[statField]) : '—';
        const shortName = s.name === 'Dadra & Nagar Haveli and Daman & Diu'
          ? 'DNH & DD'
          : (s.name === 'Andaman & Nicobar Islands' ? 'Andaman & Nicobar' : s.name);
        return `<button type="button" class="map-ut-chip${isSel ? ' selected' : ''}" data-state-chip="${escapeHtml(s.name)}">
          <span class="dot" style="background:${swatch}"></span>
          <span>${escapeHtml(shortName)}</span>
          <span class="muted tabular-nums">${valText}</span>
        </button>`;
      }).join('');
      document.getElementById('map-ut-strip').innerHTML = utChipsHtml;
    }

    // Color scale legend
    const rampSpans = MAP_RAMP.map(c => `<span style="background:${c}"></span>`).join('');
    document.getElementById('map-color-legend').innerHTML = `
      <div class="map-ramp">
        <span class="tabular-nums">${formatINRCompact(minVal)}</span>
        <div class="map-ramp-bar" aria-hidden="true">${rampSpans}</div>
        <span class="tabular-nums">${formatINRCompact(maxVal)}</span>
      </div>
      <span>Shaded by <strong>${statLabel} ${metricLabel}</strong> (log scale)</span>`;

    // Selected State Spotlight Card
    const sel = stateMap.get(state.mapSelectedState) || activeRows[0];
    const spotlightEl = document.getElementById('map-selected-card');
    if (sel) {
      const breakdownParts = [];
      if (sel.lsCount) breakdownParts.push(`${sel.lsCount} Lok Sabha`);
      if (sel.rsCount) breakdownParts.push(`${sel.rsCount} Rajya Sabha`);
      if (sel.mlaCount) breakdownParts.push(`${sel.mlaCount} MLAs`);
      const breakdown = breakdownParts.length ? breakdownParts.join(' · ') : 'No matching reps in this house filter';
      const skewRatio = (sel.count > 0 && sel.median > 0) ? (sel.mean / sel.median).toFixed(1) + '×' : '—';
      const richestHtml = sel.richest
        ? `<button type="button" class="link-btn" data-open-richest="${escapeHtml(sel.richest.neta.id)}">${escapeHtml(sel.richest.neta.name)} (${formatINRCompact(sel.richest.val)})</button>`
        : '<span class="muted">—</span>';

      spotlightEl.innerHTML = `
        <div class="map-spotlight-head">
          <div>
            <h3 class="map-spotlight-title">${escapeHtml(sel.name)}</h3>
            <div class="rep-meta">${sel.count.toLocaleString('en-IN')} ${sel.count === 1 ? 'representative' : 'representatives'} · ${breakdown}</div>
          </div>
          ${sel.count > 0 ? `<button type="button" class="btn-primary" id="btn-map-open-state">View Reps →</button>` : ''}
        </div>
        <div class="map-stat-pair">
          <div class="map-stat-box${statField === 'median' ? ' accent' : ''}">
            <div class="kpi-label">Median ${metricLabel}</div>
            <div class="map-stat-value tabular-nums">${sel.count > 0 ? formatINRCompact(sel.median) : '—'}</div>
            <div class="kpi-sub">Typical rep (50th percentile)</div>
          </div>
          <div class="map-stat-box${statField === 'mean' ? ' accent' : ''}">
            <div class="kpi-label">Mean ${metricLabel}</div>
            <div class="map-stat-value tabular-nums">${sel.count > 0 ? formatINRCompact(sel.mean) : '—'}</div>
            <div class="kpi-sub">Mean/Median: ${skewRatio} · Sum: ${sel.count > 0 ? formatINRCompact(sel.total) : '—'}</div>
          </div>
        </div>
        <div class="map-spotlight-foot">
          <div><span class="muted">Highest declared: </span>${richestHtml}</div>
          <span class="muted tabular-nums">Range: ${sel.count > 0 ? `${formatINRCompact(sel.min)} – ${formatINRCompact(sel.max)}` : '—'}</span>
        </div>`;

      const openStateBtn = document.getElementById('btn-map-open-state');
      if (openStateBtn) openStateBtn.addEventListener('click', () => openStateInDirectory(sel.name));
      const richestBtn = spotlightEl.querySelector('[data-open-richest]');
      if (richestBtn) richestBtn.addEventListener('click', () => openProfile(richestBtn.getAttribute('data-open-richest')));
    }

    // All 36 States & UTs Table
    const tableRows = [...stateMap.values()].sort((a, b) => {
      if (state.mapSort === 'name_asc') return a.name.localeCompare(b.name);
      if (state.mapSort === 'reps_desc') return (b.count - a.count) || a.name.localeCompare(b.name);
      if (state.mapSort === 'mean_desc') return (b.mean ?? -1e18) - (a.mean ?? -1e18);
      return (b.median ?? -1e18) - (a.median ?? -1e18);
    });

    document.getElementById('map-table-body').innerHTML = tableRows.map(r => {
      const isSel = r.name === state.mapSelectedState;
      const step = getStep(r);
      const swatch = step >= 0 ? MAP_RAMP[step] : 'var(--border)';
      return `
        <tr class="clickable${isSel ? ' map-row-active' : ''}" data-state-row="${escapeHtml(r.name)}">
          <td>
            <span class="dot" style="background:${swatch};margin-right:7px;vertical-align:middle"></span>
            <strong>${escapeHtml(r.name)}</strong>
          </td>
          <td class="num tabular-nums muted">${r.count.toLocaleString('en-IN')}</td>
          <td class="num tabular-nums ${statField === 'median' ? 'rep-name' : ''}">${r.count > 0 ? formatINRCompact(r.median) : '—'}</td>
          <td class="num tabular-nums ${statField === 'mean' ? 'rep-name' : ''}">${r.count > 0 ? formatINRCompact(r.mean) : '—'}</td>
        </tr>`;
    }).join('');

    // Wire interactive hover tooltips & click selection
    const showStateTip = (stateName, evt) => {
      const r = stateMap.get(stateName);
      if (!r) return;
      if (r.count === 0) {
        tooltip.innerHTML = `<div><strong>${escapeHtml(r.name)}</strong></div><div class="muted">0 representatives in this house filter</div>`;
      } else {
        tooltip.innerHTML = `
          <div><strong>${escapeHtml(r.name)}</strong> <span class="muted">(${r.count} ${r.count === 1 ? 'rep' : 'reps'})</span></div>
          <div class="tip-row"><span class="muted">Median ${metricLabel}</span><strong class="tabular-nums">${formatINRCompact(r.median)}</strong></div>
          <div class="tip-row"><span class="muted">Mean ${metricLabel}</span><strong class="tabular-nums">${formatINRCompact(r.mean)}</strong></div>
          <div class="tip-row"><span class="muted">Combined</span><span class="tabular-nums">${formatINRCompact(r.total)}</span></div>
          ${r.richest ? `<div class="tip-divider muted">Top: ${escapeHtml(r.richest.neta.name)} (${formatINRCompact(r.richest.val)})</div>` : ''}`;
      }
      tooltip.classList.remove('hidden');
      const stageRect = mapContainer.getBoundingClientRect();
      if (evt && evt.clientX && stageRect.width > 0) {
        const relX = evt.clientX - stageRect.left;
        const relY = evt.clientY - stageRect.top;
        const leftPx = Math.min(Math.max(8, relX + 14), Math.max(8, stageRect.width - 230));
        const topPx = Math.min(Math.max(8, relY - 16), Math.max(8, stageRect.height - 140));
        tooltip.style.left = `${leftPx}px`;
        tooltip.style.top = `${topPx}px`;
      } else {
        tooltip.style.left = '12px';
        tooltip.style.top = '12px';
      }
    };

    const selectState = (stateName) => {
      state.mapSelectedState = stateName;
      renderIndiaMap();
    };

    mapContainer.querySelectorAll('[data-state]').forEach(el => {
      const name = el.getAttribute('data-state');
      el.addEventListener('mouseenter', e => showStateTip(name, e));
      el.addEventListener('mousemove', e => showStateTip(name, e));
      el.addEventListener('mouseleave', () => tooltip.classList.add('hidden'));
      el.addEventListener('click', () => selectState(name));
      el.addEventListener('keydown', e => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          selectState(name);
        }
      });
    });

    document.querySelectorAll('[data-state-chip]').forEach(el => {
      const name = el.getAttribute('data-state-chip');
      el.addEventListener('mouseenter', () => showStateTip(name, null));
      el.addEventListener('mouseleave', () => tooltip.classList.add('hidden'));
      el.addEventListener('click', () => selectState(name));
    });

    document.querySelectorAll('[data-state-row]').forEach(el => {
      const name = el.getAttribute('data-state-row');
      el.addEventListener('click', () => selectState(name));
    });
  }

  function setView(view) {
    state.view = view;
    ['directory', 'map', 'profile', 'compare'].forEach(v => {
      document.getElementById(`view-${v}`).classList.toggle('hidden', v !== view);
      document.getElementById(`tab-${v}`).classList.toggle('active', v === view);
    });
    renderAll();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function renderAll() {
    document.getElementById('metric-net').classList.toggle('active', state.metric === 'net');
    document.getElementById('metric-gross').classList.toggle('active', state.metric === 'gross');
    document.getElementById('compare-count-badge').textContent = state.compareIds.length;
    if (state.view === 'directory') renderDirectory();
    if (state.view === 'map') renderIndiaMap();
    if (state.view === 'profile') renderProfile();
    if (state.view === 'compare') renderCompare();
  }

  // Bindings
  document.getElementById('tab-directory').addEventListener('click', () => setView('directory'));
  document.getElementById('tab-map').addEventListener('click', () => setView('map'));
  document.getElementById('tab-profile').addEventListener('click', () => setView('profile'));
  document.getElementById('tab-compare').addEventListener('click', () => setView('compare'));
  document.getElementById('map-stat-median').addEventListener('click', () => { state.mapStat = 'median'; renderIndiaMap(); });
  document.getElementById('map-stat-mean').addEventListener('click', () => { state.mapStat = 'mean'; renderIndiaMap(); });
  document.getElementById('map-filter-house').addEventListener('change', e => { state.mapHouse = e.target.value; renderIndiaMap(); });
  document.getElementById('map-sort-select').addEventListener('change', e => { state.mapSort = e.target.value; renderIndiaMap(); });
  document.getElementById('btn-back-directory').addEventListener('click', () => setView('directory'));
  document.getElementById('metric-net').addEventListener('click', () => { state.metric = 'net'; state.activeBucketKey = null; state.page = 1; renderAll(); });
  document.getElementById('metric-gross').addEventListener('click', () => { state.metric = 'gross'; state.activeBucketKey = null; state.page = 1; renderAll(); });

  const themeBtn = document.getElementById('btn-theme-toggle');
  themeBtn.addEventListener('click', () => {
    const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
    document.documentElement.setAttribute('data-theme', isDark ? 'light' : 'dark');
    themeBtn.textContent = isDark ? 'Dark Mode' : 'Light Mode';
  });

  document.getElementById('search-input').addEventListener('input', e => { state.filters.search = e.target.value; state.activeBucketKey = null; state.page = 1; renderDirectory(); });
  document.getElementById('sort-select').addEventListener('change', e => { state.filters.sort = e.target.value; state.page = 1; renderDirectory(); });
  document.getElementById('filter-house').addEventListener('change', e => { state.filters.house = e.target.value; state.activeBucketKey = null; state.page = 1; renderDirectory(); });
  document.getElementById('filter-state').addEventListener('change', e => { state.filters.state = e.target.value; state.activeBucketKey = null; state.page = 1; renderDirectory(); });
  document.getElementById('filter-party').addEventListener('change', e => { state.filters.party = e.target.value; state.activeBucketKey = null; state.page = 1; renderDirectory(); });
  document.getElementById('filter-trend').addEventListener('change', e => { state.filters.trend = e.target.value; state.activeBucketKey = null; state.page = 1; renderDirectory(); });
  document.getElementById('btn-toggle-filters').addEventListener('click', () => document.getElementById('secondary-filters').classList.toggle('collapsed'));
  document.getElementById('btn-reset-filters').addEventListener('click', () => {
    state.filters = { search: '', house: 'ALL', state: 'ALL', party: 'ALL', trend: 'ALL', sort: 'latest_desc' };
    state.activeBucketKey = null;
    state.page = 1;
    document.getElementById('search-input').value = '';
    ['filter-house', 'filter-state', 'filter-party', 'filter-trend'].forEach(id => document.getElementById(id).value = 'ALL');
    document.getElementById('sort-select').value = 'latest_desc';
    renderDirectory();
  });

  const bucketSelectEl = document.getElementById('dist-bucket-select');
  const customWrapEl = document.getElementById('dist-custom-wrap');
  const customInputEl = document.getElementById('dist-bucket-custom');
  bucketSelectEl.addEventListener('change', e => {
    if (e.target.value === 'custom') {
      customWrapEl.classList.remove('hidden');
      const cr = Math.max(0.1, Number(customInputEl.value) || 5);
      state.bucketSize = Math.round(cr * 1e7);
      customInputEl.focus();
    } else {
      customWrapEl.classList.add('hidden');
      state.bucketSize = Number(e.target.value) || 50000000;
      customInputEl.value = formatBucketNum(state.bucketSize / 1e7);
    }
    state.activeBucketKey = null;
    state.page = 1;
    renderDirectory();
  });
  customInputEl.addEventListener('input', e => {
    const cr = Number(e.target.value);
    if (!isFinite(cr) || cr < 0.05) return;
    state.bucketSize = Math.round(cr * 1e7);
    state.activeBucketKey = null;
    state.page = 1;
    renderDirectory();
  });
  document.getElementById('btn-clear-bucket').addEventListener('click', () => {
    state.activeBucketKey = null;
    state.page = 1;
    renderDirectory();
  });

  document.getElementById('btn-page-prev').addEventListener('click', () => {
    if (state.page > 1) {
      state.page -= 1;
      renderDirectory();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  });
  document.getElementById('btn-page-next').addEventListener('click', () => {
    state.page += 1;
    renderDirectory();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  });

  document.getElementById('profile-switcher').addEventListener('change', e => { state.selectedId = e.target.value; renderProfile(); });
  document.getElementById('btn-toggle-compare-current').addEventListener('click', () => toggleCompareId(state.selectedId));
  document.getElementById('chart-mode-line').addEventListener('click', () => { state.chartMode = 'line'; renderProfile(); });
  document.getElementById('chart-mode-delta').addEventListener('click', () => { state.chartMode = 'delta'; renderProfile(); });
  document.getElementById('toggle-assets-overlay').addEventListener('change', e => { state.showOverlay = e.target.checked; renderProfile(); });
  document.getElementById('btn-flip-filings').addEventListener('click', () => { state.filingsNewestFirst = !state.filingsNewestFirst; renderProfile(); });
  document.getElementById('compare-scale-abs').addEventListener('click', () => { state.compareScale = 'abs'; renderCompare(); });
  document.getElementById('compare-scale-idx').addEventListener('click', () => { state.compareScale = 'idx'; renderCompare(); });
  document.getElementById('compare-search').addEventListener('input', e => { state.compareQuery = e.target.value; renderCompareSuggestions(); });

  document.getElementById('btn-export-json').addEventListener('click', () => {
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'netaworth-affidavits.json';
    a.click();
    URL.revokeObjectURL(url);
  });

  function trackEvent(eventName, params = {}) {
    if (typeof window.gtag === 'function') {
      window.gtag('event', eventName, params);
    }
  }

  if (window.innerWidth <= 600) document.getElementById('secondary-filters').classList.add('collapsed');
  populateFilters();

  // Support deep links from static SEO pages (/?rep=<id> or /?state=<StateName>)
  const urlParams = new URLSearchParams(window.location.search);
  const deepRep = urlParams.get('rep');
  const deepState = urlParams.get('state');
  if (deepRep && data.some(d => d.id === deepRep)) {
    state.selectedId = deepRep;
    setView('profile');
    const chosen = data.find(d => d.id === deepRep);
    if (chosen) trackEvent('view_profile', { rep_name: chosen.name, state: chosen.state, house: chosen.houseLabel });
  } else {
    if (deepState) {
      const stMatch = data.find(d => d.state.toLowerCase() === deepState.trim().toLowerCase());
      if (stMatch) {
        state.filters.state = stMatch.state;
        document.getElementById('filter-state').value = stMatch.state;
      }
    }
    setView('directory');
  }
})();
