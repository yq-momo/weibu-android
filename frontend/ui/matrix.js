function syncMatrixPosition() {
  const frame = $('.matrix-scroll');
  if (!frame) return;
  const max = frame.scrollWidth - frame.clientWidth;
  frame.classList.toggle('scrollable',max > 1);
  const {columns,visible} = frame.dataset;
  const p = max > 1 ? Math.max(0,Math.min(1,frame.scrollLeft/max)) : 0;
  const start = Math.round((columns-visible)*p), end = start+Number(visible);
  const label = `事项 ${start+1}${end === start+1 ? '' : '–'+end} / ${columns}`;
  const position = $('.matrix-position');
  if (position.textContent !== label) position.textContent = label;
  const mark = frame.querySelector('.matrix-corner');
  const range = Math.max(.12,visible / columns);
  mark.style.setProperty('--range',range*100+'%');
  mark.style.setProperty('--position',p*(1-range)*100+'%');
}

// The row header belongs to the horizontal scrollport, the column header
// to main. Pin both throughout the week, including the far end of a wash.
function pinMatrix() {
  const frame = $('.matrix-scroll');
  if (!frame || !frame.clientWidth) return;
  const head = frame.querySelector('thead');
  const edge = $('.switcher').getBoundingClientRect().bottom;
  const offset = Math.max(0,Math.min(edge-frame.getBoundingClientRect().top,frame.clientHeight-head.offsetHeight));
  head.style.setProperty('--shift',Math.round(offset)+'px');
  head.classList.toggle('pinned',offset > 0);
}
$('main').addEventListener('scroll',pinMatrix,{passive:true});

function fitMatrix() {
  const frame = $('.matrix-scroll');
  if (!frame || !frame.clientWidth) return;
  const table = frame.querySelector('table');
  const labels = table.querySelectorAll('.matrix-stamp button span, .matrix-stamp small');
  const longest = Math.max(0,...Array.from(labels,node => node.offsetWidth));
  frame.style.setProperty('--label-width',(longest+7)+'px');
  const dayWidth = table.querySelector('.matrix-corner').offsetWidth;
  const available = Math.max(1,frame.clientWidth-dayWidth);
  const columns = table.querySelectorAll('.matrix-group').length;
  const preferred = Math.max(101,parseFloat(getComputedStyle(table).fontSize)*7.1);
  const visible = Math.max(1,Math.min(columns,Math.floor(available/preferred)));
  frame.dataset.visible = visible;
  frame.dataset.columns = columns;
  table.style.width = columns > visible ? Math.round(dayWidth+available*columns/visible)+'px' : '100%';
  syncMatrixPosition();
  pinMatrix();
}

function closeMatrixReader(refocus = false) {
  const reader = $('#matrix-reader');
  if (!reader || reader.hidden) return false;
  const anchor = $('.matrix-action[aria-expanded=true]');
  anchor?.setAttribute('aria-expanded','false');
  reader.hidden = true;
  reader.textContent = '';
  if (refocus) anchor?.focus({preventScroll:true});
  syncAndroidBack();
  return true;
}

function readMatrix(button,keyboard = false,restore = false) {
  const reader = $('#matrix-reader');
  if (!reader || activeDialog && !restore || selection) return;
  const n = Number(button.dataset.peek);
  const t = planTasks(n).find(t => t.id === button.dataset.ref);
  if (!t) return;
  if (button.getAttribute('aria-expanded') === 'true') return closeMatrixReader();
  $('.matrix-action[aria-expanded=true]')?.setAttribute('aria-expanded','false');
  button.setAttribute('aria-expanded','true');
  reader.className = [...button.closest('td').classList].filter(s => s !== 'matrix-cell').join(' ');
  reader.innerHTML = matrixDetail(t,n);
  reader.hidden = false;
  reader.scrollTop = 0;
  const close = reader.querySelector('[data-fold]');
  close.onclick = () => closeMatrixReader(true);
  const edit = reader.querySelector('[data-matrix-edit]');
  if (edit) edit.onclick = () => editTask(t.id);
  syncAndroidBack();
  if (keyboard) (edit || close).focus({preventScroll:true});
  if (restore) return;
  if (!reducedMotion() && reader.animate) reader.animate([
    {opacity:.4,transform:'translateY(14px)'},{opacity:1,transform:'none'},
  ],{duration:205,easing:'cubic-bezier(.18,.8,.25,1)'});
  // Do not move the card away from the second tap of an edit gesture.
  const main = $('main'), y = main.scrollTop;
  const reveal = () => {
    if (!reader.isConnected || reader.hidden || activeDialog || selection ||
        button.getAttribute('aria-expanded') !== 'true' || Math.abs(main.scrollTop-y)>1) return;
    const box = button.getBoundingClientRect();
    const overlap = box.bottom - reader.getBoundingClientRect().top + 10;
    const room = box.top - $('.matrix thead th').getBoundingClientRect().bottom - 6;
    const delta = Math.min(room,overlap);
    if (delta > 0) main.scrollBy({top:delta,behavior:reducedMotion() ? 'auto' : 'smooth'});
  };
  if (keyboard || !edit) requestAnimationFrame(reveal);
  else setTimeout(reveal,420);
}

function bindMatrixScroll(frame) {
  let keyTarget = null, settle;
  const takeOver = () => {
    keyTarget = null;
    clearTimeout(settle);
  };
  const align = () => {
    if (!frame.isConnected || keyTarget == null) return;
    const x = keyTarget;
    takeOver();
    // A compositor can deliver the tail of a touch fling after a key press.
    if (Math.abs(frame.scrollLeft-x) >= 1) frame.scrollLeft = x;
  };
  frame.onscroll = () => {
    syncMatrixPosition();
    if (keyTarget != null) {
      clearTimeout(settle);
      settle = setTimeout(align,130);
    }
  };
  frame.addEventListener('wheel',takeOver,{passive:true});
  frame.addEventListener('pointerdown',takeOver,{passive:true});
  frame.onkeydown = e => {
    if (e.altKey || e.metaKey || e.ctrlKey || e.target !== frame) return;
    const w = frame.querySelector('.matrix-group').getBoundingClientRect().width;
    const x = keyTarget ?? (Math.round(frame.scrollLeft/w)*w);
    const left = {ArrowLeft:x-w,ArrowRight:x+w,Home:0,End:frame.scrollWidth}[e.key];
    if (left == null) return;
    e.preventDefault();
    keyTarget = Math.min(frame.scrollWidth-frame.clientWidth,Math.max(0,Math.round(left)));
    clearTimeout(settle);
    settle = setTimeout(align,185);
    frame.scrollTo({left:keyTarget,behavior:reducedMotion() ? 'auto' : 'smooth'});
  };
  // Native touch and trackpad pans keep inertia. A mouse can also take hold
  // of any blank stretch or card without accidentally activating it.
  let drag;
  frame.onpointerdown = e => {
    if (e.pointerType === 'mouse' && e.button === 0 && frame.scrollWidth > frame.clientWidth+1)
      drag = {x:e.clientX,start:frame.scrollLeft,id:e.pointerId};
  };
  frame.onpointermove = e => {
    if (e.pointerId !== drag?.id || !(e.buttons&1)) return;
    const dx = drag.x-e.clientX;
    if (!drag.active && Math.abs(dx)>6) {
      frame.setPointerCapture(drag.id);
      frame.style.scrollSnapType = 'none';
      drag.active = true;
    }
    if (drag.active) frame.scrollLeft = drag.start+dx;
  };
  frame.onpointerup = frame.onpointercancel = frame.onlostpointercapture = e => {
    if (e.pointerId !== drag?.id) return;
    if (drag.active) frame.style.removeProperty('scroll-snap-type');
    drag = null;
  };
}

const matrixObserver = new ResizeObserver(fitMatrix);
function bindMatrix() {
  matrixObserver.disconnect();
  const frame = $('.matrix-scroll');
  syncAndroidBack();
  if (!frame) return;
  matrixObserver.observe(frame);
  matrixObserver.observe($('.switcher'));
  matrixObserver.observe(frame.querySelector('thead'));
  fitMatrix();
  bindMatrixScroll(frame);
  frame.querySelectorAll('[data-stack]').forEach(button => {
    button.onclick = () => {
      if (selection || activeDialog) return;
      closeMatrixReader();
      const open = button.getAttribute('aria-expanded') === 'true';
      button.setAttribute('aria-expanded',String(!open));
      pinMatrix();
    };
  });
  frame.querySelectorAll('[data-peek]').forEach(button => {
    let last = 0;
    button.onkeydown = e => {
      if (selection || e.key !== 'Enter' || !button.dataset.edit) return;
      e.preventDefault();
      if (!e.repeat) editTask(button.dataset.edit);
    };
    button.onclick = e => {
      if (selection || activeDialog) return;
      const now = performance.now();
      if (button.dataset.edit && e.detail && last && now-last < 420) {
        last = 0;
        closeMatrixReader();
        editTask(button.dataset.edit);
        return;
      }
      last = e.detail ? now : 0;
      readMatrix(button,!e.detail);
    };
  });
}
