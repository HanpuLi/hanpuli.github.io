(() => {
  'use strict';
  const root = document.documentElement;
  const controls = document.querySelector('.poetry-layout-controls');
  if (!controls || !window.PoetryFlow) return;
  const key = 'hanpuli.poetryLayout.v1';
  const records = [];
  for (const article of document.querySelectorAll('.reader-poem[data-poetry-classical]')) {
    const source = article.querySelector('.poem-version.source');
    const body = source.querySelector('.body');
    const title = source.querySelector('h2');
    const composition = document.createElement('div');
    composition.className = 'poetry-composition';
    title.before(composition);
    composition.append(title, body);
    const titles = [...article.querySelectorAll('.poem-version h2')];
    titles.forEach(heading => { heading.textContent = heading.dataset.poetryTitle || heading.textContent; });
    const dates = article.querySelector('.poetry-dates');
    if (article.dataset.poetryLabel) {
      const label = document.createElement('span');
      label.className = 'poetry-authorial-label';
      label.textContent = article.dataset.poetryLabel;
      dates.prepend(label, ' · ');
    }
    const text = body.textContent, chars = Array.from(text);
    const rhymes = new Set((body.dataset.poetryRhymes || '').split(',').filter(Boolean).map(Number));
    // The closing full stop is the poem's one resting vermilion point.
    const end = /[。！？]/u.test(chars.at(-1) || '') ? chars.length - 1 : -1;
    // Reading layers (off by default): 標律 circles and notes, 入聲 rings, pinyin.
    const pairs = name => (body.dataset[name] || '').split(',').filter(Boolean).map(item => item.split(':'));
    const cipu = new Map(pairs('poetryCipu').map(([index, mark, after]) => [Number(index), {mark, after}]));
    const rusheng = new Set(pairs('poetryRusheng').map(([index]) => Number(index)));
    const pinyin = new Map(pairs('poetryPinyin').map(([index, reading]) => [Number(index), reading]));
    const kanon = new Map(pairs('poetryKanon').map(([index, kan, go, common]) => [Number(index), {kan, go, common:common === 'c'}]));
    records.push({body, title, composition, text, chars, rhymes, end, cipu, rusheng, pinyin, kanon,
      hiddenTitle:title.classList.contains('visually-hidden')});
  }
  // Rhyme and end marks wrap single characters; offsets count code points of
  // the authored body, so text, clipboard and line breaks stay unchanged.
  const layerOn = id => root.dataset['poetryLayer' + id[0].toUpperCase() + id.slice(1)] === 'on';
  function marked(record, start, stop) {
    const nodes = [];
    let run = '';
    const cipuOn = record.cipu.size && layerOn('cipu');
    const rushengOn = (record.rusheng.size || record.pinyin.size) && layerOn('rusheng');
    const kanonOn = record.kanon.size && layerOn('kanon');
    for (let index = start; index < stop; index++) {
      const kind = record.rhymes.has(index) ? 'poetry-rhyme' : index === record.end ? 'poetry-end' : '';
      const tone = cipuOn && record.cipu.get(index);
      const entering = rushengOn && record.rusheng.has(index);
      const reading = rushengOn && record.pinyin.get(index);
      const sound = kanonOn && record.kanon.get(index);
      if (!kind && !tone && !entering && !reading && !sound) { run += record.chars[index]; continue; }
      if (run) { nodes.push(document.createTextNode(run)); run = ''; }
      // Innermost first: the character, its 入聲 ring, its pinyin, its 標律
      // circle, then the rhyme mark; each paints only in its own box.
      let node = document.createTextNode(record.chars[index]);
      const wrap = (tag, className) => {
        const element = document.createElement(tag);
        if (className) element.className = className;
        element.append(node);
        node = element;
        return element;
      };
      if (entering) wrap('span', 'poetry-rusheng');
      if (reading) {
        const ruby = wrap('ruby', 'poetry-pinyin');
        const rt = document.createElement('rt');
        rt.textContent = reading;
        ruby.append(rt);
      }
      if (sound) {
        // 呉音 under (left in vertical text), 漢音 over (right); a reading
        // common to both is written once, over, with a vermilion side line.
        const annotate = (className, reading, rtClass) => {
          const ruby = wrap('ruby', className);
          const rt = document.createElement('rt');
          rt.textContent = reading;
          rt.lang = 'ja';
          if (rtClass) rt.className = rtClass;
          ruby.append(rt);
        };
        if (sound.go) annotate('poetry-kanon-go', sound.go);
        if (sound.kan) annotate('poetry-kanon-kan', sound.kan, sound.common ? 'poetry-kanon-common' : '');
      }
      if (tone) wrap('span', 'poetry-cipu').dataset.cipu = tone.mark;
      if (kind) wrap('span', kind);
      nodes.push(node);
      if (tone && tone.after) {
        // 句/讀/韻/叶 follow the character in small type; generated content
        // keeps them out of the copied text.
        const note = document.createElement('span');
        note.className = 'poetry-cipu-after';
        note.dataset.note = tone.after;
        note.setAttribute('aria-hidden', 'true');
        nodes.push(note);
      }
    }
    if (run) nodes.push(document.createTextNode(run));
    return nodes;
  }
  const rhymeKey = 'hanpuli.poetryRhymes.v1';
  const rhymeToggle = controls.querySelector('[data-poetry-rhymes-toggle]');
  if (rhymeToggle) {
    let rhymesOn = false;
    try { rhymesOn = localStorage.getItem(rhymeKey) === 'on'; } catch { /* Storage is optional. */ }
    const syncRhymes = () => {
      root.dataset.poetryRhymes = rhymesOn ? 'on' : 'off';
      rhymeToggle.setAttribute('aria-pressed', String(rhymesOn));
    };
    rhymeToggle.hidden = !records.some(record => record.rhymes.size);
    rhymeToggle.addEventListener('click', () => {
      rhymesOn = !rhymesOn;
      try { localStorage.setItem(rhymeKey, rhymesOn ? 'on' : 'off'); } catch { /* Storage is optional. */ }
      syncRhymes();
    });
    syncRhymes();
  }
  // Each reading layer has its own remembered switch. Text layers redraw the
  // original; block layers show their prepared sections.
  const layerSwitches = [];
  for (const toggle of controls.querySelectorAll('[data-poetry-layer-toggle]')) {
    const id = toggle.dataset.poetryLayerToggle;
    const storageKey = `hanpuli.poetryLayer.${id}.v1`;
    const property = 'poetryLayer' + id[0].toUpperCase() + id.slice(1);
    let on = false;
    try { on = localStorage.getItem(storageKey) === 'on'; } catch { /* Storage is optional. */ }
    const sync = () => {
      root.dataset[property] = on ? 'on' : 'off';
      toggle.setAttribute('aria-pressed', String(on));
      for (const element of document.querySelectorAll(
        `[data-poetry-layer-note="${id}"],[data-poetry-layer-source="${id}"],[data-poetry-layer-block="${id}"]`)) {
        element.hidden = !on;
      }
    };
    const set = value => {
      on = value;
      try { localStorage.setItem(storageKey, on ? 'on' : 'off'); } catch { /* Storage is optional. */ }
      sync();
    };
    toggle.addEventListener('click', () => {
      set(!on);
      // 漢音・呉音 and kunten both write beside the characters: one at a time.
      if (on && toggle.dataset.poetryLayerExclusive === 'kunten') setKunten('off');
      if (toggle.dataset.poetryLayerMode === 'text') apply();
    });
    sync();
    layerSwitches.push({toggle, set, isOn:() => on});
  }
  // A modern poem's page offers block layers only; its layout is its own.
  if (!controls.querySelector('[data-poetry-layout]')) {
    controls.hidden = false;
    return;
  }
  function setKunten(marks) {
    if (!root.dataset.poetryKuntenMarks || root.dataset.poetryKuntenMarks === marks) return;
    root.dataset.poetryKuntenMarks = marks;
    try { localStorage.setItem('hanpuli.poetryKunten.v2', marks); } catch { /* Storage is optional. */ }
    const url = new URL(location.href);
    if (url.searchParams.has('kunten')) {
      url.searchParams.set('kunten', marks);
      history.replaceState(history.state, '', url);
    }
  }
  function releaseKunten() {
    for (const layer of layerSwitches) {
      if (layer.toggle.dataset.poetryLayerExclusive === 'kunten' && layer.isOn()) layer.set(false);
    }
  }
  // The kunten host reports its starting choice (it may come from ?kunten=on).
  addEventListener('poetry-kunten-change', () => {
    if (root.dataset.poetryKuntenMarks === 'on' && root.dataset.poetryLayout === 'vertical' &&
        layerSwitches.some(layer => layer.toggle.dataset.poetryLayerExclusive === 'kunten' && layer.isOn())) {
      releaseKunten();
      apply();
    }
  });
  const requested = new URL(location.href).searchParams.get('layout');
  let preferred;
  try { preferred = localStorage.getItem(key); } catch { /* Page controls still work. */ }
  if (!['horizontal', 'vertical'].includes(preferred)) {
    const traditionalOriginal = document.querySelector(
      '.reader-poem[data-poetry-classical] .poem-version.source[lang^="zh-Hant"]');
    preferred = traditionalOriginal ? 'vertical' : 'horizontal';
  }
  if (['horizontal', 'vertical'].includes(requested)) preferred = requested;

  // Japanese classical pages offer one three-way choice: horizontal,
  // vertical, or vertical with kunten marks (owned by poetry-kunten-host.js).
  function syncButtons() {
    const simple = root.hasAttribute('data-reading-simple');
    const layout = root.dataset.poetryLayout, marks = root.dataset.poetryKuntenMarks || 'on';
    for (const button of controls.querySelectorAll('[data-poetry-layout]')) {
      const choice = button.dataset.poetryKuntenChoice;
      button.setAttribute('aria-pressed', String(button.dataset.poetryLayout === layout && (!choice || choice === marks)));
      button.disabled = simple && button.dataset.poetryLayout === 'vertical';
      button.title = button.disabled ? controls.dataset.simpleLabel : '';
    }
  }
  addEventListener('poetry-kunten-change', syncButtons);
  function apply() {
    const simple = root.hasAttribute('data-reading-simple');
    const layout = simple ? 'horizontal' : preferred;
    root.dataset.poetryLayout = layout;
    for (const record of records) {
      const {body, title, composition, text, chars, hiddenTitle} = record;
      title.classList.toggle('visually-hidden', hiddenTitle && layout !== 'vertical');
      body.replaceChildren();
      if (layout === 'vertical') {
        let offset = 0;
        text.split('\n\n').forEach((stanza, index) => {
          const paragraph = document.createElement('p');
          paragraph.className = 'poetry-stanza';
          paragraph.dataset.poetryStanza = String(index);
          const length = Array.from(stanza).length;
          paragraph.append(...marked(record, offset, offset + length));
          offset += length + 2;
          if (index) body.append(document.createTextNode('\n\n'));
          body.append(paragraph);
        });
      } else body.append(...marked(record, 0, chars.length));
      PoetryFlow.update(composition, title, body);
    }
    syncButtons();
    dispatchEvent(new Event('poetry-layout-applied'));
  }
  controls.addEventListener('click', event => {
    const button = event.target.closest('[data-poetry-layout]');
    if (!button || button.disabled) return;
    preferred = button.dataset.poetryLayout;
    try { localStorage.setItem(key, preferred); } catch { /* Storage is optional. */ }
    const url = new URL(location.href);
    url.searchParams.set('layout', preferred);
    const marks = button.dataset.poetryKuntenChoice;
    if (marks === 'on') releaseKunten();
    if (marks) {
      root.dataset.poetryKuntenMarks = marks;
      try { localStorage.setItem('hanpuli.poetryKunten.v2', marks); } catch { /* Storage is optional. */ }
      url.searchParams.set('kunten', marks);
    }
    history.replaceState(history.state, '', url);
    apply();
  });
  new MutationObserver(mutations => {
    if (mutations.some(mutation => mutation.attributeName === 'data-reading-simple')) apply();
  }).observe(root, {attributes:true, attributeFilter:['data-reading-simple']});
  apply();
  controls.hidden = false;

  // Font loading and vertical bands can move an initial deep-link target after
  // the browser's first anchor scroll. Restore it once after the measured layout,
  // while leaving readers who have already interacted where they are.
  const initialHash = location.hash;
  if (initialHash) {
    let interacted = false;
    const markInteraction = () => { interacted = true; };
    const events = ['wheel', 'touchmove', 'pointerdown', 'keydown'];
    events.forEach(name => addEventListener(name, markInteraction, {passive:true}));
    const restoreAnchor = () => document.fonts.ready.then(() => {
      PoetryFlow.schedule();
      requestAnimationFrame(() => requestAnimationFrame(() => {
        events.forEach(name => removeEventListener(name, markInteraction));
        if (interacted || location.hash !== initialHash) return;
        try {
          document.getElementById(decodeURIComponent(initialHash.slice(1)))
            ?.scrollIntoView({block:'start', behavior:'instant'});
        } catch { /* An invalid or unavailable fragment has no target. */ }
      }));
    });
    if (document.readyState === 'complete') restoreAnchor();
    else addEventListener('load', restoreAnchor, {once:true});
  }
})();
