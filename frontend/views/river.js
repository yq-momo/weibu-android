// A fold keeps its colour as it moves from the action to the week. Its
// position is illustrative. Only the server's unit membership earns a boat.
function riverSeed(value) {
  let hash = 2166136261;
  for (const c of String(value)) hash = Math.imul(hash ^ c.codePointAt(0), 16777619);
  return hash >>> 0;
}
function paperBoat(key, x, y, width, delay = 0, accent = '') {
  const tile = riverSeed(key) % 4;
  return `<span class="paper-boat" aria-hidden="true" data-boat="${esc(key)}" style="left:${x}%;top:${y}%;width:${width}%;--launch:${delay}ms">
    <span class="sail"><span class="fold" style="background-position:${(tile % 2) * 100}% ${tile < 2 ? 0 : 100}%"></span>${accent}</span>
  </span>`;
}

const MAX_BERTHS = 8;
function foldLines() {
  return `<path class="hull" d="M6 17.5 16 20 22 12 28 20 38 17.5 31 27H13Z"/>
    <path class="facet" d="M6 17.5 22 21.5 13 27ZM31 27 22 21.5 13 27ZM16 20 22 21.5 22 12Z"/>
    <path class="crease" d="M16 20 22 21.5 28 20M13 27 22 21.5 31 27M22 12V21.5"/>`;
}

function crossings(folds) {
  // Left to right in plan order. Leave the ferry, reflected sun and near
  // reeds clear. Adding an unearned option never displaces a basic boat.
  const shown = folds.filter(f => !f.extra || f.lit);
  const berths = shown.length <= 5
    ? [[14,84,15],[32,76,12],[46,89,14.8],[67,88,12.8],[80,81,10.7]]
    : [[10,85,12.8],[19,73,10],[27,88,13],[37,77,11],[45,89,13],[60,89,12],[72,75,10],[79,86,11.8]];
  if (shown.length === 1) berths[0] = [26,84,17];
  return shown.slice(0,MAX_BERTHS).map(({id,extra,lit},i) => {
    const [x,y,w] = berths[i];
    if (lit) {
      const sparkle = extra ? `<svg class="bonus-light" viewBox="0 0 22 22" aria-hidden="true">
        <path d="M10 0Q10 9 18 10Q10 10 10 20Q9 10 1 10Q9 9 10 0M19 1Q19 4 22 4Q19 5 19 8Q18 5 16 4Q18 4 19 1"/></svg>` : '';
      return paperBoat(id,x,y,w,0,sparkle);
    }
    return `<span class="paper-boat unlit" data-berth="${esc(id)}" aria-hidden="true" style="left:${x}%;top:${y}%;width:${w}%">
      <span class="sail"><svg class="paper-line" viewBox="0 0 44 44">${foldLines()}
        <path class="wake" d="M11 29.4L20 29.1 29 29.5M18 31.5L32 31.2M15 33.5L21 33.6"/></svg></span></span>`;
  }).join('');
}

// A quiet way to follow a boat back to the work that put it there. This
// gesture only locates a unit. It never changes completion or opens an edit.
function locateBoat(scene, event) {
  if (selection || activeDialog || !event.detail) return;
  let nearest, shortest = Infinity;
  scene.querySelectorAll('[data-boat], [data-berth]').forEach(boat => {
    const box = boat.getBoundingClientRect();
    const d = Math.hypot(event.clientX-box.left-box.width/2,event.clientY-box.top-box.height/2);
    if (d < shortest && d <= Math.max(22,box.width*.42)) {
      shortest = d;
      nearest = boat.dataset.boat || boat.dataset.berth;
    }
  });
  if (!nearest) return;
  const matches = [...document.querySelectorAll('.task')].filter((row,i) => tasks()[i]?.unit === nearest);
  const first = matches.find(row => !row.classList.contains('done')) || matches[0];
  if (!first) return;
  const frame = $('main').getBoundingClientRect();
  const rect = first.getBoundingClientRect();
  if (rect.bottom > frame.bottom || rect.top < frame.top)
    first.scrollIntoView({block:'center',behavior:reducedMotion() ? 'auto' : 'smooth'});
  for (const row of matches) {
    clearTimeout(row.lightTimer);
    row.classList.add('located');
    row.lightTimer = setTimeout(() => row.classList.remove('located'), 1750);
  }
}

// The surface is complete at rest. A touch sends a short wave outward;
// distance determines when each boat lifts. No render loop or data writes.
function ripple(scene, x, y) {
  if (!scene || reducedMotion() || selection || !scene.animate) return;
  const field = scene.getBoundingClientRect();
  const r = document.createElement('i');
  r.className = 'eddy';
  r.setAttribute('aria-hidden', 'true');
  r.style.left = (x - field.left) + 'px';
  r.style.top = (y - field.top) + 'px';
  scene.append(r);
  const spread = r.animate([
    { transform: 'scale(.06)', opacity: .95 },
    { transform: 'scale(.54)', opacity: .48, offset: .37 },
    { transform: 'scale(1)', opacity: 0 },
  ], { duration: 930, easing: 'ease-out' });
  spread.onfinish = spread.oncancel = () => r.remove();
  scene.querySelectorAll('.sail').forEach(sail => {
    const rect = sail.getBoundingClientRect();
    const dx = rect.left + rect.width / 2 - x;
    const dy = rect.top + rect.height / 2 - y;
    const distance = Math.hypot(dx, dy * 1.65);
    if (distance > 140) return;
    const lift = Math.max(1, 5.5 - distance / 31);
    const tilt = (dx < 0 ? -1 : 1) * lift * 1.65;
    sail.wave?.cancel();
    sail.wave = sail.animate([
      { transform: 'translateY(0) rotate(0)' },
      { transform: `translateY(-${lift}px) rotate(${tilt}deg)`, offset: .27 },
      { transform: `translateY(${lift*.36}px) rotate(${-tilt*.6}deg)`, offset: .64 },
      { transform: 'translateY(0) rotate(0)' },
    ], { duration: 870, delay: distance * 2.4, easing: 'ease-out' });
  });
}
function bindWater(scene = $('#page .river-scene')) {
  if (!scene) return;
  if (scene.closest('.landing')) {
    scene.onclick = e => locateBoat(scene, e);
    return;
  }
  let last = 0;
  function skim(e) {
    if (!e.isPrimary || !e.buttons || selection || reducedMotion() || e.target.closest('.river-dates')) return;
    const box = scene.getBoundingClientRect();
    if (e.clientY < box.top + box.height * (scene.closest('.garden') ? .31 : .63)) return;
    if (e.type === 'pointermove' && performance.now() - last < 185) return;
    last = performance.now();
    ripple(scene, e.clientX, e.clientY);
  }
  scene.onpointerdown = scene.onpointermove = skim;
}

// A sideways gesture moves between known dates or stamped minutes. Vertical
// scrolling and a regular tap on the surface retain their native meanings.
function bindScrub(area, count, select, tap) {
  let press = null, dragged = false;
  area.addEventListener('pointerdown', e => {
    if (!e.isPrimary) { press = null; return; }
    if (selection || e.button !== 0) return;
    press = {x:e.clientX,y:e.clientY,id:e.pointerId,index:-1};
    dragged = false;
  });
  // A fast horizontal fling can consume the very next tap even with
  // touch-action:pan-y. Stop that fling only after a one-finger scrub has
  // claimed the strip. Vertical scroll and pinch zoom stay native.
  area.addEventListener('touchmove', e => {
    if (press && dragged && e.touches.length === 1 && e.cancelable) e.preventDefault();
  }, {passive:false});
  area.addEventListener('pointermove', e => {
    if (!press || e.pointerId !== press.id || !e.buttons) return;
    if (!dragged) {
      const dx = Math.abs(e.clientX-press.x), dy = Math.abs(e.clientY-press.y);
      if (dy > dx && dy > 8) { press = null; return; }
      if (dx < 9 || dy > dx) return;
      dragged = true;
      area.setPointerCapture(e.pointerId);
    }
    const rect = area.getBoundingClientRect();
    const i = Math.min(count-1,Math.max(0,Math.floor(count*(e.clientX-rect.left)/rect.width)));
    if (press.index !== i) select(i);
    press.index = i;
  });
  const end = e => {
    // Implicit capture starts on the hit child. Its bubbling loss is the
    // transfer to this strip, not the end of the user's swipe.
    if (e.type === 'lostpointercapture' && e.target !== area) return;
    if (press?.id === e.pointerId) press = null;
  };
  for (const type of ['pointerup','pointercancel','lostpointercapture']) area.addEventListener(type,end);
  if (tap) area.addEventListener('click',e => {
    if (!dragged || !e.detail) tap(e);
  });
}

// A visible confirmed check releases its own fold. Never hold up the next
// action, draw over a sheet, or scroll somebody back to the river.
function launchBoat(mark, id, reachedGoal) {
  const scene = $('.landing .river-scene');
  if (!scene || reducedMotion() || !mark.animate) return;
  if (reachedGoal) {
    $('.goal-seal')?.classList.add('sealed-now');
    $('.goal-letter')?.classList.add('posted-now');
    scene.classList.add('sundrop');
  }
  const boat = [...scene.querySelectorAll('[data-boat]')].find(n => n.dataset.boat === id);
  if (!boat) return;
  const start = mark.getBoundingClientRect();
  const end = boat.getBoundingClientRect();
  const field = scene.getBoundingClientRect();
  const frame = $('main').getBoundingClientRect();
  if (end.top < frame.top || start.bottom > frame.bottom) return;
  const x = end.left + end.width / 2, y = end.top + end.height / 2;
  // Follow the quiet margin while there is still text to read. Once over
  // water the little fold can open and coast to its own place on the river.
  const sx = start.left + start.width/2, sy = start.top + start.height/2;
  if (sx < field.left || sx > field.right || sy < field.bottom + 55) {
    ripple(scene,x,y);
    return;
  }
  const bank = field.bottom, edge = field.left+Math.min(17,Math.max(10,(sx-field.left)*.38));
  const lift = Math.min(1,(sy-bank)/105), run = x - edge;
  const size = Math.min(.84,21/end.width);
  const points = [
    [sx,sy,-23,.15,.1],
    [sx-9,sy-16*lift,-19,size,.96],
    [edge+3,sy-38*lift,-7,size],
    [edge,sy-58*lift,1,size*.95],
    [edge,bank+34*lift,3,size*.85],
    [edge+2,bank+13*lift,9,size*.9],
    [edge+8,bank-2,15,size],
    [edge+run*.23,bank-9,12,.92],
    [edge+run*.49,bank-14,6,1.04],
    [edge+run*.75,y-8,-4,1.09],
    [x-5,y-1,-5,1.02],
    [x+1,y+1,1,1],
    [x,y,0,1],
  ];
  let length = 0;
  const path = points.map(([tx,ty,angle,scale,opacity=1],i) => {
    if (i) length += Math.hypot(tx-points[i-1][0],ty-points[i-1][1]);
    return {
      transform: `translate(-50%,-50%) translate(${tx-x}px,${ty-y}px) rotate(${angle}deg) scale(${scale})`,
      offset:length,opacity,
    };
  });
  path.forEach(frame => frame.offset /= length);
  const duration = Math.min(890,515 + length*.46) + (reachedGoal ? 75 : 0);
  const copy = boat.cloneNode(true);
  // A flying shadow is decoration, not a second credited unit.
  copy.removeAttribute('data-boat');
  copy.classList.add('launched');
  copy.style.left = (x - field.left + scene.offsetLeft) + 'px';
  copy.style.top = (y - field.top + scene.offsetTop) + 'px';
  copy.style.width = end.width + 'px';
  scene.parentElement.append(copy);
  boat.style.visibility = 'hidden';
  const flight = copy.animate(path, {duration,easing:'cubic-bezier(.24,.10,.21,1)'});
  const land = () => {
    copy.remove();
    boat.style.removeProperty('visibility');
    if (!boat.isConnected) return;
    const at = boat.getBoundingClientRect();
    ripple(scene, at.left + at.width/2, at.top + at.height*.67);
  };
  flight.onfinish = flight.oncancel = land;
}
