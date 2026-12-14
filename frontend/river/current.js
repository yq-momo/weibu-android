// A covered skiff, distinct in shape and register from the folded paper
// vessels. Its wake, oar and lamp all move with the hull.
function riverFerry(g,scene,pen,time,touch) {
  const {W,H,B,K,L,garden}=scene;
  const {ink,glint,night}=L, {sin,cos}=Math;
  const {box,oval,glow,paint,line}=pen;
  const depth=garden ? .116 : .145;
  const scale=(garden ? .66:.76)*Math.min(K,(H-B)/168);
  const x=W*(.477+.134*sin(.046*time-1.37));
  const y=B+(H-B)*depth+1.6*sin(.53*time)+7*(touch?.ferry || 0);
  const lit=smoothInk(16,18,L.t)+1-smoothInk(5.2,6.9,L.t);
  const amber='rgb(255,164,55)';
  scene.ferry={x,y,scale};
  g.save();g.translate(x,y);g.scale(scale,scale);g.rotate((touch?.ferry || 0)*.16);
  for(let i=0;i<9;i++) {
    const d=5+i*2.8,f=6*sin(6.4*i+time);
    oval(-13+f,d,46-i*3,1.6-i*.092,ink,.35-i*.033);
    oval(-30-f,d+.9,18-i*1.9,.84,amber,(.8-i*.077)*lit);
  }
  oval(-7,4,72,1.8,L.glint,.52);
  oval(-44-12*cos(.6*time),7,40,1,L.glint,.44);
  g.beginPath();g.moveTo(-73,-13);
  g.quadraticCurveTo(-48,-4,44,-10);
  g.lineTo(57,-15);g.lineTo(48,-1);g.quadraticCurveTo(-7,4,-57,-2);
  paint(ink);
  g.beginPath();g.moveTo(-66,-10);g.quadraticCurveTo(-17,-4,52,-11);
  line('#c98542',2.1,.9);
  g.beginPath();g.moveTo(-17,-9);g.lineTo(-16,-26);
  g.quadraticCurveTo(8,-43,30,-31);
  g.quadraticCurveTo(38,-27,35,-9);g.closePath();paint(ink);
  for(let j=0;j<5;j++) {
    const x=-16+j*10.8;
    g.beginPath();g.moveTo(x-2,-28);g.quadraticCurveTo(x,-38,x+7,-36);line('#b89563',1.2,.62);
  }
  for(let j=0;j<4;j++) {
    const u=-14+12*j;
    g.beginPath();g.moveTo(u,-25);g.lineTo(u+9,-26);
    g.lineTo(u+9,-10);g.lineTo(u,-10);
    paint(j===1?amber:glint,(.4+.49*lit)*(j===1 ? .89:.57));
    box(u+4,-27,.9,17,ink,.89);box(u,-18,12,1.5,ink,.93);
  }
  g.beginPath();g.moveTo(-27,-23);
  g.quadraticCurveTo(-12,-44,18,-38);g.quadraticCurveTo(35,-38,42,-24);
  g.quadraticCurveTo(25,-29,-27,-23);paint(ink);
  g.beginPath();g.moveTo(-24,-24);g.quadraticCurveTo(-4,-46,27,-36);
  line(L.glint,1.5,.67);
  // Boatman, conical hat and scull.
  g.beginPath();g.moveTo(-28,-9);
  g.lineTo(-39,-28);g.lineTo(-43,-29);g.lineTo(-45,-18);
  g.lineTo(-54,-7);paint(ink);
  oval(-43,-31,4.6,6.5,ink);
  g.beginPath();g.moveTo(-56,-32);g.lineTo(-44,-40);g.lineTo(-33,-35);
  paint(ink);
  const reach=sin(.99*time);
  g.beginPath();g.moveTo(-30,-30);g.lineTo(-82+reach*12,11);line(ink,2.2);
  g.beginPath();g.moveTo(-32,-18);g.lineTo(-52,-20);line(ink,3);
  oval(-82+reach*12,11,12+reach*5,1.6,glint,.6);
  box(-30,-40,2,31,ink);
  box(-30,-41,13,2,ink);
  oval(-19,-34,4.2,6.3,'#c04e24');
  if(lit>0) {
    glow(-19,-32,28,32,amber,lit*(.81+.08*cos(time*2)));
    oval(-19,-34,3.2,5.3,'#fff3ac',lit);
    glow(-21,10,24,26,amber,lit*.41);
  }
  g.restore();
}

// Narrow, alternating leaves bend with a small delay down the length of
// each spray. A touch nearby gives it a single damped swing.
function riverWillow(g,scene,pen,time,touch) {
  const {B,K,W,L}=scene;
  const r=inkRandom('willow');
  const {line,paint}=pen;
  const bend=touch?.willow || 0;
  const {sin,cos}=Math;
  g.save();
  g.translate(0,-6);
  const width=Math.min(1.05, .69+K*.51);
  g.scale(width,inkClamp(B/235,.57,1.45));
  function arc(x) { return -34+.39*x-.0014*x*x; }
  for(let i=0;i<16;i++) {
    const x=27+r()*204;
    const a=arc(x);
    const len=33+(1-x/260)*96+r()*84;
    const sway=4.5+5*r(), phase=3*r();
    const light=r();
    const pigment=light>.26?L.ink:L.mid;
    const tilt=r()*.32-.31;
    const flutter=sin(time*.85+phase);
    function point(p) {
      const dx=tilt*len*p+sway*p*p*sin(.86*time+phase-3*p)+bend*23*p*p;
      return [x+dx,a+len*p-4*flutter*p+sin(4*p+phase)*3];
    }
    g.beginPath();g.moveTo(x,a);
    for(let m=1;m<=10;m++) g.lineTo(...point(m/10));
    line(pigment,.74+.54*light,.53+.2*light);
    for(let j=0;j<13;j++) {
      const p=.08+.069*j;
      const [u,v]=point(p);
      const side=(j%2===0?1:-1);
      const angle=side*(.22+r()*.67)+tilt+.14*flutter+bend*.26;
      const l=10+r()*27;
      const tip=u+sin(angle)*l, base=v+l*cos(angle)+7;
      g.beginPath();g.moveTo(u,v);
      g.quadraticCurveTo(u+(tip-u)*.71+side*5,v+7,tip,base);
      g.quadraticCurveTo(u+(tip-u)*.66-side*2,v+10,u,v);
      paint(pigment,.54+.36*light);
    }
  }
  g.beginPath();g.moveTo(-7,-38);
  g.bezierCurveTo(70,11,147,-13,263,-24);
  g.quadraticCurveTo(78,27,-11,-14);
  paint(L.ink,.97);
  g.restore();
}

function inkSwallows(g,scene,pen,time) {
  const {W,B,L,K}=scene;
  if (L.night>.94) return;
  const {sin,cos}=Math;
  const cycle=(time+8)%79;
  const lane=cycle/(scene.garden?56:67);
  if(lane>1) return;
  const x=W*(lane*1.45-.18), y=B*(.34+.06*sin(time*.12));
  const size=K*(scene.garden ? .81:1);
  g.save();g.translate(x,y);g.scale(size,size);
  for(let i=0;i<5;i++) {
    const u=[-66,-22,0,35,71][i], v=[-24,-27,6,-5,13][i];
    const a=sin(time*(4.4+.26*i)+i);
    const fly=cos(time*.67-i);
    g.save();g.translate(u+fly*9,v+7*sin(.79*time+2*i));
    const s=.68+.29*cos(i/1.65);
    g.scale(s,s);g.rotate(.11*fly);
    g.beginPath();g.moveTo(-16,-9-6*a);
    g.quadraticCurveTo(-8,-12-2*a,1,-2);
    g.quadraticCurveTo(8,-14+3*a,18,-9-5*a);
    g.quadraticCurveTo(7,-9+3*a,1,4);
    g.quadraticCurveTo(-7,-8-3*a,-16,-9-6*a);
    pen.paint(L.ink,.89*(1-L.night));
    g.beginPath();g.moveTo(-4,2);g.lineTo(-6,7);g.lineTo(2,0);g.lineTo(5,5);
    g.lineTo(3,1);pen.paint(L.ink,.85*(1-L.night));g.restore();
  }
  g.restore();
}

// Water never changes the meaning of a mark. Moving highlights are drawn
// only on this transparent plane; the paper and settlement remain still.
function riverAir(canvas,scene,time,touch=null) {
  const g=canvas.getContext('2d');
  const pen=bankBrush(g);
  const {W,H,B,L,X,power,garden}=scene;
  const {oval,glow,box}=pen;
  const {sin,cos}=Math;
  const h=H-B;
  g.setTransform(canvas.width/W,0,0,canvas.height/H,0,0);
  g.clearRect(0,0,W,H);
  inkSwallows(g,scene,pen,time);
  if(garden) riverWillow(g,scene,pen,time,touch);
  const r=inkRandom('sparkle');
  for(let j=0;j<106;j++){
    const p=r(), v=B+1+p*(h-2);
    const glimmer=j%3===0;
    const u=glimmer?X+(r()+r()-1)*(54+p*142):W*r();
    const alpha=glimmer ? .74*power:.33;
    const phase=time*(.93+1.2*r())+j*2;
    const length=(glimmer?4:13)+r()*28;
    const light=glimmer?'#fff0c2':j%2===0?L.glint:L.low;
    const z=.5+.5*sin(phase);
    const size=1+1.34*p+r();
    box(u+sin(phase*.68)*(4+8*p),v+sin(phase*.47)*p*3, length*(.4+z),size,
      light,alpha*(.08+.92*z*z)*(garden?1-p*.66:1));
  }
  riverFerry(g,scene,pen,time,touch);
  if(L.night>0){
    for(let i=0;i<12;i++) {
      const x=(i%2===0 ? .91 : .1)*W+49*sin(i*i+.4*time)+12*cos(time*.72+i);
      const y=B*(.81+.32*r())+22*sin(i*25+.43*time);
      const l=L.night*(.5+.49*sin(i*47+.89*time))**2;
      glow(x,y,11,11,'rgb(255,213,114)',l*.59);
      oval(x,y,1.8,1.8,'#ffea95',l*.96);
    }
  }
  g.globalAlpha=1;
}
