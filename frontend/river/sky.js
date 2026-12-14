// One visible river at a time. Reuse the actual still canvas on a command
// refresh; repaint it only when the time, reach of river or size changes.
const riverPrints = new Map();
let riverWindow = null;
let waterTime = 14;
function mountRiver(stage, travel = 0) {
  riverWindow?.dispose();
  riverWindow = null;
  if (!stage) return;
  const garden = Boolean(stage.closest('.garden'));
  const air = document.createElement('canvas');
  air.className = 'river-air';
  air.setAttribute('aria-hidden','true');
  if (!air.getContext('2d')) return;
  stage.classList.remove('river-playing');
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  let scene, ground, timer, frame, visible = true, dead = false;
  let lastFrame = 0, interval = 72, attention = null;
  const size = new ResizeObserver(() => refresh());
  const horizon = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    sync();
  });
  function stop() {
    clearTimeout(timer);
    cancelAnimationFrame(frame);
    timer = frame = lastFrame = 0;
  }
  function resting() {
    return dead || !stage.isConnected || document.hidden || !visible || activeDialog;
  }
  function paint() {
    if (!scene || dead) return;
    const age = attention ? waterTime - attention.t : 10;
    const impulse = age<4 ? Math.sin(age*6.5)*Math.exp(-age*.89) : 0;
    const touch = impulse && attention ? { [attention.kind]:impulse } : null;
    riverAir(air,scene,waterTime,touch);
  }
  function draw(now) {
    frame = 0;
    // A queued frame can see reduced motion before the media change
    // listener runs. Stop the CSS boat and the canvas together.
    if (resting() || motion.matches) return sync();
    const dt = lastFrame ? Math.min(180,now-lastFrame) : 0;
    waterTime += dt/1000;
    lastFrame = now;
    const start = performance.now();
    paint();
    // Let slow WebViews spend less time painting; never queue catch-up frames.
    const cost = performance.now()-start;
    if (cost>12 || dt>interval+52) interval = Math.min(180,interval+16);
    else interval = Math.max(72,interval-2);
    timer = setTimeout(() => { timer = 0; frame = requestAnimationFrame(draw); },
      Math.max(36,interval-cost-8));
  }
  function sync() {
    const playing = !resting() && !motion.matches;
    stage.classList.toggle('river-playing',playing);
    if (!playing) stop();
    else if (scene && !timer && !frame) frame = requestAnimationFrame(draw);
  }
  function refresh() {
    if (dead || !stage.isConnected || document.hidden) return;
    const w = stage.clientWidth, h = stage.clientHeight;
    if (!w || !h) return;
    const {day,hour} = businessClock();
    const d = Math.min(devicePixelRatio,2,1000/w,Math.sqrt(965000/(w*h)));
    const width = Math.ceil(w*d), height = Math.ceil(h*d);
    const key = [day,Math.floor(hour*60+.001),width,height,travel].join('/');
    let record = riverPrints.get(garden);
    if (ground && record?.key === key && ground === record.canvas) return sync();
    if (record?.key !== key) {
      const canvas = document.createElement('canvas');
      canvas.width = width;
      canvas.height = height;
      canvas.className = 'river-print';
      canvas.setAttribute('aria-hidden','true');
      const landscape = inkScene(w,h,day,hour,garden,travel);
      if (!canvas.getContext('2d',{alpha:false,willReadFrequently:true})) return;
      paintRiver(canvas,landscape);
      record = {key,canvas,landscape};
      riverPrints.set(garden,record);
    }
    if (ground && ground !== record.canvas) ground.remove();
    ground = record.canvas;
    scene = record.landscape;
    const ratio = Math.min(1,820/width,Math.sqrt(635000/(width*height)));
    air.width = Math.ceil(width*ratio);
    air.height = Math.ceil(height*ratio);
    paint();
    stage.prepend(ground,air);
    stage.classList.add('painted');
    stage.dataset.light = day+'T'+String(Math.floor(hour)).padStart(2,'0')+':'+
      String(Math.floor(hour*60+.001)%60).padStart(2,'0');
    sync();
  }
  function touch(e) {
    if (!scene || !garden || !e.isPrimary || motion.matches || selection) return;
    const box=stage.getBoundingClientRect();
    const x=(e.clientX-box.left)*scene.W/box.width, y=(e.clientY-box.top)*scene.H/box.height;
    if (x<214 && y<scene.B*.88) attention={t:waterTime,kind:'willow'};
    const boat=scene.ferry;
    if (boat && Math.abs(x-boat.x)<73 && Math.abs(y-boat.y)<46)
      attention={t:waterTime,kind:'ferry'};
  }
  function dispose() {
    dead = true;
    stop();
    size.disconnect();
    horizon.disconnect();
    motion.removeListener(sync);
    document.removeEventListener('visibilitychange',resume);
    if (garden) stage.removeEventListener('pointerdown',touch);
  }
  function resume() {
    if (!document.hidden) refresh();
    sync();
  }
  riverWindow = {refresh,sync,dispose};
  size.observe(stage);
  horizon.observe(stage);
  motion.addListener(sync);
  document.addEventListener('visibilitychange',resume);
  if (garden) stage.addEventListener('pointerdown',touch);
  refresh();
}
