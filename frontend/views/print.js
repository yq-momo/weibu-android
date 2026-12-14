// A local woodcut for a single civil day. The calendar owns the land.
// The receipt minute changes the light. The picture is not a weather
// report or a map of a person's whereabouts. No titles or IDs enter it.
function printLight(hour) {
  // Palette keys: zenith, low sky, sun, far shore, near shore, open water,
  // print ink, reflected light. Blend inks through the hours between keys.
  const night = '0b2443 446780 f6e8ba 3b5770 15384b 0f3450 0a2338 9dbec4';
  const keys = [
    [0, night],
    [4, '112747 597890 e7e5d4 415c71 1f475a 224f67 0d2b41 b2cad1'],
    [5.7, '627ea1 ffc6a0 fff1c2 98778c 485778 446581 132f4d ffd49e'],
    [7, 'bdd6c1 ffda8f f86d32 ac9874 3e7774 689a8c 123d44 fff1bf'],
    [10, '75bece fff1bd f57532 75a7a2 2f7d78 469094 123d44 fceec3'],
    [13, '4da5bd ffeab9 fff2c9 7aa8aa 2a7274 32878d 113d4a ebd8a5'],
    [16, '93bbc2 ffd581 ff6e2d ee9061 3d767a 4f8586 103e4d fcf3bf'],
    [17.6, 'f38c5a ffc468 fff5be b35041 524567 4c4a61 232745 ffd58d'],
    [18.7, '765d8d ff9770 ffe8ad a7575e 393452 393c59 15283f ffaf71'],
    [20.5, '182d55 8e748a fde7bc 5b5471 183352 183d5a 11233f e7ab8b'],
    [23, night],
    [24, night],
  ];
  const i = keys.findIndex(([k]) => k >= hour);
  const [start, a] = keys[Math.max(0,i-1)], [finish, b] = keys[i];
  const u = finish === start ? 0 : (hour-start)/(finish-start);
  const right = b.split(' ');
  return a.split(' ').map((s,k) => {
    const mix = j => {
      const x = parseInt(s.slice(j,j+2),16);
      const y = parseInt(right[k].slice(j,j+2),16);
      return Math.round(x+(y-x)*u);
    };
    return 'rgb('+mix(0)+','+mix(2)+','+mix(4)+')';
  });
}

function drawDay(canvas, day, mark, height = 456) {
  const g = canvas?.getContext('2d');
  if (!g) return;
  let seed = riverSeed(day);
  const random = () => {
    seed = Math.imul(1664525,seed) + 1013904223 >>> 0;
    return seed/4294967296;
  };
  // If a date has no trustworthy minute the print wears a constant wash.
  const hour = mark ? +mark.slice(0,2) + +mark.slice(3)/60 : 12;
  const [sky,low,sun,far,near,lake,ink,shine] = printLight(hour);
  // More room on a quiet day opens up the sky and the water. Never stretch
  // the sun, the town or the ridges to fill a taller page.
  const W = 800, H = height, bank = Math.round(H * .61), lift = bank - 278;
  canvas.width = W;
  canvas.height = H;
  const {sin,cos,PI} = Math;
  function gradient(y,h,stops) {
    const ramp = g.createLinearGradient(0,y,0,y+h);
    stops.forEach((c,i) => ramp.addColorStop(i/(stops.length-1),c));
    return ramp;
  }
  function wash(x,y,w,h,color,alpha=1) {
    g.globalAlpha = alpha;
    g.fillStyle = color;
    g.fillRect(x,y,w,h);
  }
  function disc(x,y,r,color,alpha=1) {
    g.beginPath();
    g.arc(x,y,r,0,2*PI);
    g.globalAlpha = alpha;
    g.fillStyle = color;
    g.fill();
  }
  function print(color,alpha=1) {
    g.fillStyle = color;
    g.globalAlpha = alpha;
    g.fill();
  }
  function line(color,width=1,alpha=1) {
    g.strokeStyle = color;
    g.lineWidth = width;
    g.globalAlpha = alpha;
    g.stroke();
  }
  const night = hour < 5 || hour >= 19;
  const t = night ? (hour + (hour < 5 ? 24 : 0)-19)/10 : (hour-5)/14;
  const x = 142 + 516*t, y = 133 - sin(t*PI)*70 + lift*.48;
  wash(0,0,W,H,gradient(0,bank,[sky,low]));
  const glow = g.createRadialGradient(x,y,12,x,y,235);
  glow.addColorStop(0,sun);
  glow.addColorStop(1,'rgba(255,225,164,0)');
  if (mark) wash(0,0,W,bank,glow,night ? .3 : .55);
  // Use a separate random stream for sky details so the shore stays put.
  const land = seed;
  if (night) {
    for (let i=0;i<116;i++)
      disc(random()*W,random()*(174+lift),.4+random()*1.4,sun,.19+random()*.65);
  }
  if (mark) disc(x,y,night ? 28 : 37,sun);
  for (let i=0;i<11;i++) {
    const a = random()*W, b = 39+random()*(137+lift), len = 42+random()*216;
    g.beginPath();
    g.moveTo(a-len*.6,b);
    g.bezierCurveTo(a-len*.28,b-1,a-8,b-8-random()*18,a+len*.32,b-5);
    g.lineTo(a+len*.68,b);
    print(low,night ? .12 : .38);
    wash(a-len*.4,b+4,len*.55,1.5,low,.46);
  }
  seed = land;
  // Each ridge has a long silhouette and shorter cuts at several scales.
  for (let k=0;k<5;k++) {
    const phase=random()*PI*2, crest=167+k*24+lift, height=53-5*k;
    const slope = random()>.5 ? 1 : -1;
    g.beginPath();
    g.moveTo(0,bank);
    for (let u=0;u<=W;u+=2) {
      const a = u/109+phase;
      const f = (.5+cos(a)*.26+sin(a*2.7)*.18+cos(a*5.8)*.068+sin(a*13.4)*.047);
      const valley = 1-Math.min(1,Math.abs(u-W*.54)/317);
      const v = crest + slope*(u-400)*.047 + (k+1)*valley*9 - height*f + random()*3;
      g.lineTo(u, Math.min(bank,v));
    }
    g.lineTo(W,bank);
    g.closePath();
    // The first ridge cuts the solar disc. The warm wash across it
    // is atmospheric light. It should never transmit a second sun.
    if (k===0) print(low);
    print(gradient(crest-height,110,[k<2 ? far : near, k<3 ? low : near]),.47+k*.13);
    for (let i=0;i<14;i++) {
      wash(random()*850-90,crest+random()*40,12+random()*178,1+random()*4,low,.14);
    }
  }
  // The bank and its print in the water share a horizon.
  wash(0,bank,W,H-bank,gradient(bank,H-bank,[near,lake]));
  for (let i=0;i<910;i++) {
    const depth = random();
    const len = 3+random()*(10+depth*57);
    const cy = bank+depth*(H-bank);
    wash(random()*(W+80)-50,cy,len,.6+depth*1.4,i%3 ? shine : ink,.04+random()*.28);
  }
  for (let i=0;i<190;i++) {
    const depth = random(), w = (12+depth*28)*random();
    const px = x+(random()-.5)*(38+depth*115);
    wash(px-w*.5,bank+depth*(H-bank),w,.6+depth*2.5,shine,(1-depth*.63)*random());
  }

  function pine(cx,cy,size) {
    g.beginPath();
    g.moveTo(cx-1,cy);
    g.lineTo(cx+1,cy);
    g.lineTo(cx-1,cy-size*1.02);
    print(ink);
    for(let j=1;j<=7;j++) {
      const z = j*size/10, oy = cy-size+z;
      const r = z*(.26+random()*.12);
      g.beginPath();
      g.moveTo(cx-r,oy+2);
      g.lineTo(cx,oy-size*.24);
      g.lineTo(cx+r*.88,oy+1);
      g.lineTo(cx,oy-size*.04);
      print(ink);
    }
  }
  function roofs(a,b,stories) {
    for (let i=0;i<stories;i++) {
      const w = 18-i*1.8, cy = b-i*11;
      wash(a-w*.48,cy-12,w*.96,13,ink);
      g.beginPath();
      g.moveTo(a-w,cy-14);
      g.quadraticCurveTo(a-w*.54,cy-11,a,cy-(i===stories-1 ? 23 : 19));
      g.quadraticCurveTo(a+w*.52,cy-11,a+w,cy-14);
      g.lineTo(a+w*.76,cy-10);
      g.lineTo(a-w*.74,cy-10);
      print(ink);
      if (night || hour > 16.7 || hour < 7.5) {
        wash(a-4,cy-8,2.5,4,shine);
        wash(a+1,cy-8,3,4,sun);
      }
    }
    if(stories>1) wash(a-.8,b-stories*11-25,1.7,22,ink);
  }
  const mirror = random()>.5;
  g.save();
  if (mirror) { g.translate(W,0); g.scale(-1,1); }
  const key = seed;
  function spit() {
    g.beginPath();
    g.moveTo(0,bank-46);
    g.bezierCurveTo(69,bank-48,98,bank-13,187,bank-16);
    g.quadraticCurveTo(232,bank-14,305,bank);
    g.lineTo(0,bank+1);
    print(ink);
    for(let j=0;j<42;j++) {
      const q = random()*225;
      pine(q,bank-12,Math.max(10,(222-q)*(.14+random()*.23)));
    }
    if (key%3===0) {
      // Stone bridge. Its span and the reflected half meet at the bank.
      g.beginPath();
      g.moveTo(238,bank-4);
      g.quadraticCurveTo(325,bank-69,412,bank);
      g.lineTo(374,bank);
      g.bezierCurveTo(361,bank-37,293,bank-37,279,bank);
      g.lineTo(239,bank);
      print(ink);
      for (let j=-7;j<=7;j++) {
        const u=j/7;
        wash(326+u*77,bank-40+u*u*28,2,9,ink);
      }
      g.beginPath();
      g.moveTo(247,bank-11);
      g.quadraticCurveTo(323,bank-68,404,bank-11);
      line(ink,1.5);
    }
    roofs(173,bank-10,key%3===0 ? 1 : key%3*2+1);
    roofs(217,bank-6,1);
    if (key%3!==0) roofs(254,bank-1,1);
  }
  spit();
  seed = key;
  g.save();
  g.translate(0,bank*1.57);
  g.scale(1,-.57);
  spit();
  g.restore();
  for (let i=0;i<130;i++)
    wash(random()*403,bank+random()*42,random()*36,.6+random()*2,shine,.33);
  g.restore();
  // A few birds, turning together.
  const flock = 2 + seed%4;
  const ox=(mirror ? 96 : 473)+random()*82, oy=59+random()*78+lift*.38;
  for (let i=0;i<flock;i++) {
    const a=ox+i*30+random()*13, b=oy+sin(i*1.2)*17+random()*20, l=7+random()*8;
    g.beginPath();
    g.moveTo(a-l,b-7);
    g.quadraticCurveTo(a-2,b-5,a,b);
    g.quadraticCurveTo(a+3,b-9,a+l,b-11);
    g.quadraticCurveTo(a+6,b-6,a+1,b+4);
    g.lineTo(a-1,b+4);
    g.quadraticCurveTo(a-4,b-4,a-l,b-7);
    print(ink,.92);
  }
  // Short hand-cut grasses frame the near water without obscuring a fold.
  for (const side of [0,1]) {
    g.save();
    if (side) { g.translate(W,0); g.scale(-1,1); }
    for (let j=0;j<55;j++) {
      const a=random()*141, dy=16+random()*(141-a)*.68;
      const bend=(random()-.27)*94, b=a+bend;
      g.beginPath();
      g.moveTo(a-3,H);
      g.quadraticCurveTo(a,H-dy*.69,b,H-dy);
      g.quadraticCurveTo(a+5,H-dy*.73,a+4,H);
      print(ink,.55+random()*.45);
      if (j%8===0) {
        g.beginPath();
        g.moveTo(b,H-dy);
        g.lineTo(b+bend*.16,H-dy-9);
        line(ink,3);
      }
    }
    g.restore();
  }
  // One small paper grain tile. The scene is redrawn only on an explicit
  // selection, never at animation cadence and never from a remote texture.
  const grain = document.createElement('canvas');
  grain.width = grain.height = 127;
  const ctx = grain.getContext('2d');
  if (ctx) {
    const tile = ctx.createImageData(127,127);
    for (let i=0;i<tile.data.length;i+=4) {
      const v = random()>.46 ? 255 : 0;
      tile.data[i]=tile.data[i+1]=tile.data[i+2]=v;
      tile.data[i+3]=random()*28;
    }
    ctx.putImageData(tile,0,0);
    wash(0,0,W,H,g.createPattern(grain,'repeat'),.65);
  }
  g.globalAlpha=1;
}
