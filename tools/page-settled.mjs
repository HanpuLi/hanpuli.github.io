// Wait until a page has finished setting itself, then let the caller measure.
//
// Poems are set again after load: once for each batch of webfonts, and once for
// each kanbun frame that reports ready. In the frame between a kanbun edition
// appearing and the plain verse being cleared, the verse is hidden but still
// marked active, and every node held from before a reflow is stale. A fixed
// pause only guesses when that is over.
//
// Settled means: fonts loaded, every shown kanbun frame ready, and no change to
// the document's nodes, classes or size for several frames in a row. A page that
// never settles is an error, not something to measure anyway.
export async function pageSettled(page, {quietMs = 100, quietFrames = 3, timeoutMs = 15000} = {}) {
  const pending = await page.evaluate(({quietMs, quietFrames, timeoutMs}) => new Promise(resolve => {
    const root = document.documentElement;
    const started = performance.now();
    let since = started, frames = 0, size = '', last = 'load';
    const reset = why => { since = performance.now(); frames = 0; last = why; };
    const watch = new MutationObserver(() => reset('nodes or classes changed'));
    watch.observe(root, {childList:true, subtree:true, attributes:true, attributeFilter:['class','hidden']});
    const tick = () => {
      const now = `${root.scrollWidth}x${root.scrollHeight}`;
      if (now !== size) { size = now; reset('size changed'); }
      const waitingFrames = root.dataset.poetryKunten === 'on' ?
        [...document.querySelectorAll('[data-poetry-kanbun-viewer]')]
          .filter(stage => !stage.hidden && stage.dataset.kanbunReady !== 'true').length : 0;
      if (document.fonts.status !== 'loaded') reset('fonts loading');
      else if (waitingFrames) reset(waitingFrames + ' kanbun frames not ready');
      else frames += 1;
      const quiet = performance.now() - since >= quietMs && frames >= quietFrames;
      if (!quiet && performance.now() - started < timeoutMs) { requestAnimationFrame(tick); return; }
      watch.disconnect();
      resolve(quiet ? null : last);
    };
    requestAnimationFrame(tick);
  }), {quietMs, quietFrames, timeoutMs});
  if (pending) throw new Error(`page never settled within ${timeoutMs}ms at ${page.url()}: ${pending}`);
}
