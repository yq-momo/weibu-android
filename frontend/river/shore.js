// Successive ink washes share the same headlands. Finer cuts and tree
// crowns come forward out of the mist. Upstream, the view shifts past them.
function inkRanges(g,scene,pen) {
  const {W,B,L,K,X,Y,travel} = scene;
  const {box,fade,glow,paint,line,oval} = pen;
  const {sin,cos,exp}=Math;
  for(let i=0;i<4;i++) {
    const r = inkRandom('range'+i);
    const tint = [L.far,L.far,L.mid,L.mid][i];
    const rise = [140,103,85,58][i]*K;
    const h = x => {
      const t = x+travel*(22+i*18);
      const hill = (a,b) => exp(-(((t-a)/b)**2));
      const peaks = [
        .64+.13*cos(t*.024)+.18*hill(230,106)+.19*hill(6,65),
        .42+.17*cos(t*.024+1)+.28*hill(683,79)+.43*hill(288,102),
        .18+.06*cos(t*.043-1)+.69*hill(72,140)+.49*hill(591,136)+.47*hill(945,95),
        .12+.061*sin(t*.036)+.69*hill(210,148)+.55*hill(380,61)+.62*hill(865,122),
      ][i];
      return B-K*[14,11,7,5][i]-rise*(peaks+
        .043*sin(t*.064+i)+.028*cos(t*.126-i)+.018*sin(t*.23)+.01*cos(t*.58+i));
    };
    const edge = [];
    for(let x=-4; x<W+5; x+=1.4) edge.push([x,h(x)-(r()-.44)*K*(3+i)]);
    const contour = (z) => {
      g.beginPath();g.moveTo(-5,B+3);
      for(const [x,y] of edge)g.lineTo(x,y+z*(1.5+r()*6));
      g.lineTo(W+5,B+3);g.closePath();
    };
    contour(-.44);
    paint(tint,.15);
    contour(0);
    paint(tint,[.49,.63,.77,.91][i]);
    g.save();g.clip();
    for(let n=0;n<167;n++) {
      const [x,y]=edge[Math.floor(r()*edge.length)];
      const w=6+r()*49;
      g.beginPath(); g.moveTo(x,y-1);
      g.bezierCurveTo(x-w*.6,y+w*.3,x-w*.5,y+w*.8,x-w*.9,y+w*1.4);
      g.lineTo(x+w*.56,y+w);
      paint(i%2 ? L.ink : L.low,.012+r()*.047);
    }
    for(let n=0;n<13;n++){
      const x=r()*W;
      glow(x,h(x)+18*K,45+r()*62,30*K,L.low,r()*.14);
    }
    const fogHeight = rise*(.57+r()*.36);
    const fog=fade(B-fogHeight,fogHeight,[L.low.replace('rgb(','rgba(').replace(')',',0)'),L.low]);
    box(0,B-fogHeight,W,fogHeight+1,fog,[.78,.72,.62,.65][i]);
    glow(X,B,150,170*K,L.halo,scene.power*(1-L.night)*(.44-i*.08));
    g.restore();
    if (i>=2) {
      for(let m=0;m<300;m++){
        const [x,y]=edge[Math.floor(r()*edge.length)];
        const size=(1+r()**3*(i*3+1))*K;
        if (y>=B-9*K) continue;
        g.beginPath();g.moveTo(x-size*.4,y+2);g.lineTo(x,y-size);
        g.lineTo(x+size*.28,y+1);g.lineTo(x+size*.79,y+2);
        paint(tint,r()*.43+.28);
      }
    }
  }
  const r=inkRandom('mist');
  for(let i=0;i<34;i++){
    const w=8+r()*190;
    oval(r()*W,B-(3+r()*20)*K,w,K*(.2+r()*1.1),L.low,.09+r()*.32);
  }
}

function bankVillage(g,scene,pen) {
  const {W,B,L,K,travel,garden}=scene;
  const {box,oval,paint,line,glow}=pen;
  const {sin,cos,sqrt}=Math;
  const r=inkRandom('dwelling');
  const light='rgb(255,191,95)';
  const on=smoothInk(.05,.7,L.night);
  const lit=(x,y,w) => {
    glow(x,y,w*4.8,w*3.6,light,.46*on);
    box(x,y,w,w*1.2,L.glint,.17+.74*on);
  };
  function pine(x,y,h) {
    const lean=(r()-.5)*h*.34;
    g.beginPath();g.moveTo(x,y);g.lineTo(x+lean,y-h);
    line(L.ink,h*.048,.85);
    for(let i=0;i<11;i++) {
      const p=(i+3)/14, w=h*(1.17-p)*.26, at=x+lean*p;
      g.beginPath();g.moveTo(at-w*(.6+r()*.58),y-p*h+2);
      g.lineTo(at,y-p*h-h*.26);
      g.lineTo(at+w*(.55+r()*.56),y-p*h+3);
      paint(L.ink,r()*.47+.43);
    }
  }
  function roof(x,y,w,n=1) {
    g.save();g.translate(x,y);
    for(let i=0;i<n;i++) {
      const d=w*(1-.045*i), a=d*.27;
      box(-a,-d*.24,2*a,d*.25,L.mid);
      box(-a,-d*.22,2*a,d*.16,L.ink,.62);
      if (n===1) box(-a*.81,-d*.16,1.3*a,d*.16,L.low,.36*(1-on));
      for(let u=-1;u<=1;u++) if (r()<.62) lit(u*a*.58,-.152*d,1.35*K);
      box(-d*.39,-d*.244,d*.78,1.7*K,L.ink);
      g.beginPath();g.moveTo(-d*.51,-d*.34);
      g.quadraticCurveTo(-d*.22,-d*.25,-d*.1,-d*.46);
      g.lineTo(d*.1,-d*.46);
      g.quadraticCurveTo(d*.21,-d*.25,d*.52,-d*.34);
      g.quadraticCurveTo(d*.33,-d*.18,0,-d*.212);
      g.quadraticCurveTo(-d*.39,-d*.18,-d*.51,-d*.34);
      paint(L.ink);
      g.beginPath();g.moveTo(-d*.52,-d*.345);
      g.quadraticCurveTo(-d*.22,-d*.255,-d*.1,-d*.464);
      g.lineTo(d*.1,-d*.464);line(L.low,.87,.7);
      g.translate(0,-d*.42);
    }
    if (n>1) {
      box(-.8*K,-15*K,1.6*K,16*K,L.ink);
      oval(0,-10*K,2*K,2*K,L.ink);
    }
    g.restore();
  }
  function bridge(x,y,k) {
    g.save(); g.translate(x,y);g.scale(k,k);
    // Three spans. The cutouts meet the reflected arches at water level.
    g.beginPath();g.moveTo(-137,2);
    g.bezierCurveTo(-68,-8,-50,-47,0,-47);
    g.bezierCurveTo(50,-47,68,-8,137,2);
    g.lineTo(90,3);
    g.bezierCurveTo(89,-18,61,-29,57,2);
    g.lineTo(43,3);
    g.bezierCurveTo(41,-51,-41,-51,-43,3);
    g.lineTo(-57,3);
    g.bezierCurveTo(-61,-29,-89,-18,-90,3);
    g.closePath();
    paint(L.ink,.81);
    g.beginPath();
    g.moveTo(-137,-2);g.bezierCurveTo(-68,-12,-50,-51,0,-51);
    g.bezierCurveTo(50,-51,68,-12,137,-2);
    line(L.ink,1.8,.83);
    for(let j=-10;j<=10;j++) {
      const u=Math.abs(j/10), a=u*134;
      const y=-51+49*(.31*u+.69*(1-cos(u*Math.PI))*.5);
      box(j*13-1,y-1,2,9,L.ink,.8);
      if (j===-4||j===4)lit(j*13,y+1,2);
    }
    g.restore();
  }
  // A bank with one low tower. Lights in a few inhabited roofs enter as
  // the last diffused light leaves the waterline.
  g.save(); g.translate(-travel*86,0);
  const spanX=garden ? 208 : 568;
  const left=garden ? 647 : 120;
  bridge(spanX,B,(garden ? .71:.87)*K);
  for (let i=0;i<2;i++) {
    const x=left+(i===1 ? (garden?-138:140) : 0);
    const y=B-(i===1?3:9)*K;
    const wide=(i===1?74:142)*K;
    for(let j=0;j<22;j++){
      const at=x+(r()-.5)*wide*1.8;
      const z=(1-Math.abs(at-x)/wide)*(3+r()*18)*K;
      oval(at,y-z*.33,8+r()*36,z*.69+7*K,L.ink,.17+r()*.35);
    }
    for(let j=0;j<28;j++){
      const at=x+(r()-.5)*wide*1.84;
      pine(at,y+(r()*5-2)*K,(5+Math.pow(r(),2)*(1-Math.abs(at-x)/wide)*42)*K);
    }
    if (!i) roof(x+(garden?1:-1)*17*K,y-3*K,32*K,garden?4:3);
    for(let j=0;j<6;j++) roof(x+(r()-.5)*wide*1.81,y+2,(15+r()*23)*K);
    oval(x,B-1,wide*1.32,5.2*K,L.ink,.82);
    oval(x,B-4*K,wide*1.13,4.7*K,L.ink,.92);
    box(x-wide*.93,B-1,wide*1.89,1.65,L.ink,.8);
  }
  for(const sign of [-1,1]) {
    const x=spanX+sign*113*K;
    oval(x,B-K,43*K,4*K,L.ink,.8);
    for(let i=0;i<19;i++){
      const at=x+sign*(i-4)*K*5;
      oval(at,B-r()*3*K,12*K,(1+r()*6)*K,L.ink,.58);
      if (i>6) pine(at,B-1,(5+r()*18)*K);
    }
  }
  g.restore();
}

function inkWater(g,scene,pen) {
  const {W,H,B,K,X,Y,L,garden,moon}=scene;
  const {box,fade,glow,paint,oval}=pen;
  const h=H-B, r=inkRandom('still river');
  box(0,B,W,h,fade(B,h,[L.water,L.deep,L.deep]));
  // Reflect only the distant ink. A few staggered strips break the stone
  // arch into light on the water without disturbing the far shore above it.
  const scale=g.canvas.width/W;
  const reflectHeight=Math.min(h*.48,95*K);
  const strip=document.createElement('canvas');
  strip.width=g.canvas.width;
  strip.height=Math.ceil(reflectHeight*scale*1.6)+3;
  const base=B*scale-strip.height;
  strip.getContext('2d',{willReadFrequently:true}).drawImage(g.canvas,0,-base);
  for(let y=0;y<reflectHeight;) {
    const p=y/reflectHeight, d=1+r()*2.2;
    const shift=(r()-.5)*(6+48*p);
    g.save();g.translate(shift,B+y+d);g.scale(1,-1);
    g.globalAlpha=.65*(1-p)**1.5;
    g.drawImage(strip,0,(B-(y+d)*1.48)*scale-base,g.canvas.width,d*1.48*scale,0,0,W,d+.4);
    g.restore();
    y+=d;
  }
  const power = scene.power;
  const strength = (garden ? .48:.86)*power;
  glow(X,B+h*.25,129,h*.93,L.glint,.46*strength);
  glow(X,B,210,62*K,L.glint,.4*strength);
  for(let i=0;i<1220;i++) {
    const p=r()**1.23,y=B+h*p,x=r()*W;
    const w=(.17+p*.84)*(3+r()**2*96);
    const d=(.2+r()**2*1.8)*(.53+p);
    const ink=i%3===0 ? L.ink : i%3===1 ? L.low : L.mid;
    oval(x,y,w,d,ink,(.043+r()*.17)*(garden ? .68:1),r()*.023-.011);
  }
  // A line of broken hot pigment from the moving light source.
  for(let j=0;j<176;j++) {
    const p=r(), y=B+Math.pow(p,1.27)*h;
    const m=(r()+r()-1);
    const a=inkClamp(1-Math.abs(m));
    const x=X+m*(50+p*125)+Math.sin(p*41)*p*6;
    const w=(10+r()**2*51)*(.4+p*.85);
    const d=(.26+r()**1.7*1.91)*(.72+p);
    g.beginPath();g.moveTo(x-w,y);g.lineTo(x+w*.24,y-d);
    g.lineTo(x+w,y);g.lineTo(x+1,y+d*.6);
    paint(j%5===0 ? '#fff4c2':L.glint,(.4+r()*.6)*a*strength);
  }
  for(let i=0;i<230;i++) {
    const p=r();
    const x=r()*W;
    box(x,B+p*h,3+r()**3*92,.62+r()*(1+p),i%6?L.low:L.glint,(.04+r()**2*.33)*(garden ? .5:1));
  }
  if(garden) {
    const dusk=fade(B,h,['rgba(7,41,60,0)','rgba(6,49,69,.41)','rgba(4,31,52,.85)']);
    box(0,B,W,h,dusk);
  }
}

function inkScene(width,height,day,hour,garden=false,travel=0) {
  const W=780, H=height*W/width;
  const B=Math.round(garden?H*.31:H*.611);
  const L=riverLight(day,hour),t=L.t;
  const K=inkClamp(B/335,.53,1.23);
  const moon=t<5.47||t>=18.55;
  const path=moon ? ((t<6?t+24:t)-18.55)/10.92 : (t-5.47)/13.08;
  const power=smoothInk(0,.09,path)*(1-smoothInk(.92,1,path));
  const X=W*(.14+.702*path);
  const Y=B*(.835-.545*Math.sin(path*Math.PI)+.15*(1-power));
  const R=Math.min(54,(moon?47:43)*Math.sqrt(K));
  return {W,H,B,K,L,X,Y,power,moon,R,garden,day,travel};
}
function tintPaper(g,scene) {
  const {W,H}=scene;
  g.save();
  g.globalAlpha=.49;
  g.globalCompositeOperation='soft-light';
  g.fillStyle=g.createPattern(inkPaper(),'repeat');
  g.fillRect(0,0,W,H);
  g.globalAlpha=.135;g.globalCompositeOperation='overlay';
  g.scale(2.36,2.36);g.fillRect(0,0,W,H);
  g.restore();
}
function paintRiver(canvas,scene) {
  const g=canvas.getContext('2d',{alpha:false,willReadFrequently:true});
  const pen=bankBrush(g);
  g.setTransform(canvas.width/scene.W,0,0,canvas.height/scene.H,0,0);
  skyOverBank(g,scene,pen);
  inkRanges(g,scene,pen);
  bankVillage(g,scene,pen);
  inkWater(g,scene,pen);
  inkPine(g,scene,pen);
  tintPaper(g,scene);
  g.globalAlpha=1;
  return canvas;
}

// A nearer slope of shattered stone with a wind-pruned pine. The right
// margin always leaves the moorings and the path to the bridge open.
function inkPine(g,scene,pen) {
  const {W,H,B,L,garden,K}=scene;
  const {box,oval,paint,line}=pen;
  const r=inkRandom('boughs');
  const {sin,cos}=Math;
  function needles(x,y,d) {
    const a=r()*.6-.25;
    for(let n=0;n<9;n++) {
      const t=(n-4)/4;
      const u=x+d*t, v=y+(.23*t*t-.1+a*t)*d;
      const size=d*(.22+r()*.26);
      oval(u,v,size,size*(.37+r()*.4),L.ink,.6+r()*.4,a);
      g.beginPath();
      for(let j=0;j<14;j++){
        const k=j/13*3.5-.2;
        const len=(.52+r()*.54)*size;
        g.moveTo(u,v);g.lineTo(u+cos(k)*len,v-sin(k)*len*.92);
      }
      line(r()<.19 ? L.mid : L.ink,(.76+r())*K,.5+r()*.44);
    }
    for(let i=0;i<27;i++) {
      const p=r()-.5,f=p*2;
      oval(x+f*d,y+d*(.24*f*f-.31+a*f)+r()*d*.11,
        .22+r()*d*.12,.22+r()*1.3,L.mid,.48,r()*.5);
    }
  }
  function twig(x,y,x2,y2,d,depth) {
    const off=(r()-.4)*(depth===2?24:15);
    const ux=y2-y, uy=x-x2, inv=1/Math.hypot(ux,uy);
    const dx=d*ux*inv, dy=d*uy*inv;
    g.beginPath();
    for(let j=0;j<=36;j++) {
      const f = j<=18 ? j/18 : 2-j/18;
      const side = j<=18 ? 1 : -1;
      const a = x+(x2-x)*f, b = y+(y2-y)*f+4*f*(1-f)*off;
      const k = side*(.55-.41*f) + (r()-.5)*.21;
      g.lineTo(a+dx*k,b+dy*k);
    }
    g.closePath();paint(L.ink,.98);
    if (d>3) {
      for (let n=0;n<5;n++) {
        const offset=(r()-.5)*.65;
        g.beginPath();
        const from=r()*.7;
        for (let j=0;j<=8;j++) {
          const f=from+j*.034;
          g.lineTo(x+(x2-x)*f+dx*offset,y+(y2-y)*f+4*f*(1-f)*off+dy*offset+r());
        }
        line(L.low,.77+r()*.4,.22);
      }
    }
    if (depth>0) {
      for(const f of [.39,.68,.98]) {
        const a=x+(x2-x)*f, b=y+(y2-y)*f+4*f*(1-f)*off;
        const rise=9+r()*21;
        twig(a,b,a-8-r()*34,b-rise,d*.54,depth-1);
      }
    } else needles(x2,y2,9+r()*14);
  }
  if(!garden) {
    g.save();g.translate(W,B*.39);g.scale(K,K);
    twig(25,-11,-152,47,12.5,2);
    twig(33,-42,-63,-22,9,1);
    twig(26,13,-92,30,7,1);
    twig(9,-39,-36,-54,7,1);
    g.restore();
    g.save(); g.translate(W,H*.805);g.scale(K,Math.min(K,(H-B)/205));
    g.beginPath();g.moveTo(3,-88);g.lineTo(-13,-84);g.lineTo(-38,-47);
    g.lineTo(-47,-44);g.lineTo(-81,-15);g.lineTo(-103,-8);g.lineTo(-119,0);g.lineTo(1,0);
    paint(L.ink,.9);
    for(let j=0;j<12;j++){
      const x=-r()*93, y=r()*5;
      const l=(96+x)*(.26+r()*.52);
      g.beginPath();g.moveTo(x-16,y);g.lineTo(x+6,y-l*.75);g.lineTo(x+14,y-l);
      g.lineTo(x+18,y-l*.6);g.lineTo(x+21,y-1);
      paint(j%2 ? L.mid:L.ink,.27+r()*.5);
      g.beginPath();g.moveTo(x-18,y-1);g.lineTo(x+1,y-l*.71);
      line(L.low,1,.19);
    }
    for(let j=0;j<26;j++) {
      const x=r()*-106;
      box(x,3+r()*34,Math.min(-x,r()*120),.6+r()*3,L.ink,r()*.46);
    }
    for(let j=0;j<72;j++) {
      const a=r(),x=-56*a;
      const l=14+r()**2*79*(1-a);
      g.beginPath();g.moveTo(x,-8);
      g.quadraticCurveTo(x-8,-11-l*.74,x-42*r(),-12-l);
      g.lineTo(x+2,-6);
      paint(j%3?L.ink:L.mid,.58+r()*.42);
    }
    g.restore();
  }
}
