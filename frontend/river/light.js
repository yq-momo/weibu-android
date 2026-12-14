// Hand-mixed inks along a solar clock. This is an imagined river, not an
// ephemeris. Only the business date and its civil time are used.
const bankPalette = [
  // hour, high sky, low sky, sun/moon, halo, far land, middle land, ink, far water, near water, glint
  [0, '031636 416492 fff2ca 80b6dd 4c7293 174467 071f34 285577 052540 ffe8b0'],
  [3.6,'071b39 42789e f5f6dc 9ed9f5 58819d 23577a 0c293f 356781 0d334f e4ebce'],
  [4.8,'305885 a3a0b7 fff4d8 f7c5b1 828aa2 3e6986 16334c 638495 1e4359 fdd4ad'],
  [5.55,'8397b7 ffac88 fff0cb ff997a ba8e89 7c6b89 283c54 a77676 334e6d ffbd81'],
  [6.3,'b8c4c7 ffd494 ff7e35 ffad42 e59677 647983 263e50 f3c698 4b7380 ffe197'],
  [7.3,'d3e5d7 ffe0a3 ff6929 ffaf44 c8ad81 53857b 183d46 f6d995 4e9085 ffd172'],
  [9.8,'a2d0ca f9edbf ff7834 ffc85c 97b5a2 458983 103f46 c5d6af 3b8883 ffd273'],
  [12.4,'69b8c5 ffefc4 fffff1 fff4ae 84b4ad 308984 0e4349 c0d5c7 247c80 fff1bb'],
  [14.8,'83bac7 ffe8ac ffeed0 ffd796 a0b4a3 497e78 133f48 f1c79a 367777 ffe3a5'],
  [16.3,'ebbd9e ffc27d fff4c8 ffb663 c68876 6a7280 213f51 e69c72 406879 ffc476'],
  [17.35,'fa9370 ffc760 fff3bd ffa93b e37357 925966 323048 d67d58 534e65 ffb33b'],
  [18.1,'885883 ff8554 ffd783 ff672c b85757 594863 1c2648 b06369 233957 ffa441'],
  [18.95,'364578 ef8174 fff3d1 ff8970 975e79 43446a 15273f 835d78 182d52 ffbd68'],
  [20.4,'11234c 707398 ffe6a9 e1beb5 6e6a9a 323e67 101e40 3b526d 0b2948 ffce72'],
  [22.5,'051c3d 446c91 ffecc5 a0bdde 437193 1e4966 0a2136 284f71 082a40 fdd791'],
  [24,'031636 416492 fff2ca 80b6dd 4c7293 174467 071f34 285577 052540 ffe8b0'],
];
const inkClamp = (x,lo=0,hi=1) => Math.max(lo,Math.min(hi,x));
function smoothInk(a,b,x) {
  const v=inkClamp((x-a)/(b-a));
  return v*v*(3-2*v);
}
function inkRandom(label) {
  let v = riverSeed(label);
  return () => {
    v = Math.imul(v,1664525)+1013904223 >>> 0;
    return v/4294967296;
  };
}
function riverLight(day,hour) {
  // Longer light in summer, shorter light in winter. Do not jump at midnight.
  const year = (Date.parse(day)/86400000 + hour/24 - 171)/365.2425;
  const turn = .46*Math.cos(2*Math.PI*year);
  const clock = [0,6-turn,12,18+turn,24];
  const i = inkClamp(clock.findIndex(k=>hour<=k),1,4);
  const t = 6*(i-1+(hour-clock[i-1])/(clock[i]-clock[i-1]));
  const n = Math.max(1,bankPalette.findIndex(row=>t<=row[0]));
  const [a,c0] = bankPalette[n-1], [b,c1] = bankPalette[n], u = (t-a)/(b-a);
  const right = c1.split(' ');
  const [sky,low,sun,halo,far,mid,ink,water,deep,glint] = c0.split(' ').map((s,i) => {
    const channel = j => Math.round((1-u)*parseInt(s.slice(j,j+2),16)+u*parseInt(right[i].slice(j,j+2),16));
    return 'rgb('+channel(0)+','+channel(2)+','+channel(4)+')';
  });
  const night = 1-smoothInk(4.6,6.15,t)+smoothInk(17.6,20.4,t);
  return {sky,low,sun,halo,far,mid,ink,water,deep,glint,t,night};
}

let ricePaper;
// An original tile of short fibres, grain and pools of pigment. Noise is
// generated once, independently of the time. A moving grain reads as static.
function inkPaper() {
  if (ricePaper) return ricePaper;
  const tile = document.createElement('canvas'), N=192;
  const r=inkRandom('unbleached');
  tile.width=tile.height=N;
  const g=tile.getContext('2d');
  const img=g.createImageData(N,N), tones=img.data;
  const wash=new Float32Array(N*N);
  for (const [step,amp] of [[64,36],[32,39],[16,32],[8,38],[4,39],[2,52],[1,66]]) {
    const k=N/step, points=Array.from({length:k*k},()=> (r()-.5)*amp);
    for(let y=0; y<N; y++) {
      const v=Math.floor(y/step), fy=y/step-v, top=v*k, bottom=(v+1)%k*k;
      for(let x=0; x<N; x++) {
        const u=Math.floor(x/step), fx=x/step-u, v=(u+1)%k;
        wash[y*N+x]+=(points[top+u]*(1-fx)+points[top+v]*fx)*(1-fy) +
          (points[bottom+u]*(1-fx)+points[bottom+v]*fx)*fy;
      }
    }
  }
  for(let i=0; i<wash.length; i++) {
    const tone=129+wash[i];
    tones[i*4]=tone+3; tones[i*4+1]=tone; tones[i*4+2]=tone-4; tones[i*4+3]=255;
  }
  g.putImageData(img,0,0);
  for(let i=0;i<430;i++) {
    const x=r()*N,y=r()*N,d=(r()-.5)*17;
    g.beginPath();
    g.moveTo(x,y);
    g.quadraticCurveTo(x+d*.45,y+(r()-.5)*7,x+d,y+r()*8-4);
    g.strokeStyle=i%2 ? '#fffdeb' : '#4c4237';
    g.lineWidth=r()*.9+.3;
    g.globalAlpha=.1+r()*.4;
    g.stroke();
  }
  return ricePaper=tile;
}

function bankBrush(g) {
  function paint(c,alpha=1) {
    g.fillStyle=c; g.globalAlpha=inkClamp(alpha); g.fill();
  }
  function line(c,width=1,alpha=1) {
    g.strokeStyle=c; g.globalAlpha=inkClamp(alpha); g.lineWidth=width; g.stroke();
  }
  function box(x,y,w,h,c,alpha=1) {
    g.fillStyle=c; g.globalAlpha=inkClamp(alpha); g.fillRect(x,y,w,h);
  }
  function oval(x,y,rx,ry,c,alpha=1,angle=0) {
    g.beginPath(); g.ellipse(x,y,rx,ry,angle,0,Math.PI*2); paint(c,alpha);
  }
  function fade(y,len,colors) {
    const ramp=g.createLinearGradient(0,y,0,y+len);
    colors.forEach((c,i)=>ramp.addColorStop(i/(colors.length-1),c));
    return ramp;
  }
  function glow(x,y,w,h,c,alpha) {
    if (alpha<=0) return;
    g.save(); g.translate(x,y); g.scale(w,h);
    const grad=g.createRadialGradient(0,0,0,0,0,1);
    grad.addColorStop(0,c); grad.addColorStop(1,c.replace('rgb(','rgba(').replace(')',',0)'));
    box(-1,-1,2,2,grad,alpha);g.restore();
  }
  return {paint,line,box,oval,fade,glow};
}

function skyOverBank(g,scene,pen) {
  const {W,B,K,L,X,Y,moon,R} = scene;
  const {sky,low,halo,sun,night,glint,t} = L;
  const {box,fade,oval,glow,paint}=pen;
  const r=inkRandom('sky');
  box(0,0,W,B+5,fade(0,B,[sky,low]));
  const warm=smoothInk(14,17,t)*(1-smoothInk(18,20,t));
  const light=scene.power;
  glow(X,Y,360,270*K,halo,(moon ? .19 : .42)*light);
  glow(X,Y,137,126,sun,(moon ? .27 : .25)*light);
  glow(X,B*.81,376,54*K,glint,.22*light*warm);
  if (night>0) {
    for(let i=0;i<90;i++) {
      const x=r()*W, y=r()*B*.73, d=.35+r()**4*1.6;
      const behind = (x-X)**2+(y-Y)**2 < (R+6)**2;
      const intensity = night*(.22+r()*.58);
      if (behind) continue;
      oval(x,y,d,d,sun,intensity);
    }
  }
  // The orb sinks behind the first ridge before the other luminary rises.
  g.save();
  const solar=moon ? 1 : 1-smoothInk(10,12,t)+smoothInk(14,17,t);
  glow(X,Y,R*2.6,R*2.6,glint,light*(moon ? .4 : .24));
  glow(X,Y,R*1.44,R*1.44,sun,.58*light);
  oval(X,Y,R,R,fade(Y-R,2*R,[sun,sun,glint]),light*.99);
  g.save();g.clip();
  const bloom=inkRandom('mineral');
  for(let i=0;i<75;i++){
    const x=X+(bloom()-.5)*R*2, y=Y+(bloom()-.5)*R*2;
    const d=bloom()*R*.34;
    if(moon) glow(x,y,d*1.28,d,L.mid,light*(.03+bloom()*.16));
    else oval(x,y,d,d,low,.041*solar*light);
  }
  g.restore();g.restore();
  // Gently broken veils of cloud catch more colour as the light lowers.
  const c=inkRandom('vapor');
  for(let i=0;i<18;i++){
    const x=c()*W, y=(.07+c()*.68)*B, w=42+c()**2*236, h=(3+c()*15)*K;
    const s=warm*.16+.06+c()*.1;
    const color=i%3===0 ? L.far : (i%3===1 ? low : glint);
    g.beginPath(); g.moveTo(x-w,y);
    for(let m=0;m<=44;m++) {
      const f=m/44, a=f*2-1;
      const d=(1-a*a)*(.64+.19*Math.sin(32*f+i)+c()*.16+.28*Math.sin(8*f+i));
      g.lineTo(x+a*w,y-d*h);
    }
    g.quadraticCurveTo(x,y+1.8*K,x-w,y);
    paint(color,s*(1-night*.84));
    for(let k=0;k<3;k++)box(x-w*c(),y+c()*6*K,w*c(),.6+c(),glint,s*(1-night));
  }
}
