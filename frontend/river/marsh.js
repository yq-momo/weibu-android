// At the other bank the wash dries into paper. Keep the silhouettes clear
// of the text. Every stroke lives in the last handbreadth, below the choices.
let marshPrint;
function mountMarsh() {
  const holder = $('.river-reeds');
  if (!holder) return;
  if (marshPrint) return holder.append(marshPrint);
  const paper = document.createElement('canvas');
  const g = paper.getContext('2d');
  if (!g) return;
  paper.width=1170;
  paper.height=351;
  g.scale(3,3);
  const r=inkRandom('reeds and a pale sky');
  const {paint,box,fade,oval,glow}=bankBrush(g);
  const tide = 77;
  // Three half-lost banks. The fine gaps catch the colour of unprinted paper.
  const {sin}=Math;
  for (let k=0;k<3;k++) {
    const tint=['#739b94','#497e76','#26535a'][k];
    let grain=0;
    g.beginPath();
    g.moveTo(0,tide);
    for (let x=0;x<=390;x+=.5) {
      const tail=x/390, high=(1+sin(x/41+k*3))*(.1+.42*tail);
      grain=grain*.94+r()-.49;
      const y=tide-1-(k===2 ? .25 : 1)*
        (2+8*k+13*high+sin(x/10+k)*2+2*sin(x/17-k)+sin(x/4)+grain*1.26)*
        (.3+(1-k*.29)*Math.pow(1-4*tail*(1-tail),2)*2);
      g.lineTo(x,y);
    }
    g.lineTo(390,tide);
    paint(fade(33,44,[tint+'81',tint+'59',tint+'08']),.74);
  }
  const pine='#245954',olive='#606f4c', straw='#ab651c';
  function spit(x,y,span,c) {
    for(let i=0;i<110;i++) {
      const a=r();
      const h=(1-a*a);
      oval(x+a*span,y-h*r()*4,1+r()*7,h*(.6+r()*1.75),c,.15+r()*.19);
    }
  }
  spit(385,73,-123,'#56867f');
  spit(4,77,104,'#487969');
  box(0,76,390,48,fade(76,38,['#a4c9bd','#8fbeb2','#76a7a2']),.63);
  glow(148,86,131,44,'rgb(255,245,193)',.92);
  for(let i=0;i<420;i++) {
    const x=r()*390, a=r(), len=(.92-a*.82)*(5+r()*34);
    oval(x,76+a*41,len*.67,.1+r()*.67,i%4?'#fffce0':pine,r()*.36,r()*.017-.01);
  }
  // Reed leaves taper to the wet tip. Seed heads retain points of ochre.
  function reed(x,lean,height,plume,c) {
    const toe=115;
    const top=toe-height;
    const drift=x+lean, bow=lean*.25, line=.46+r()*1.4;
    g.beginPath(); g.moveTo(x,toe);
    g.quadraticCurveTo(x+bow,top+height*.29,drift,top);
    g.quadraticCurveTo(x+bow+line,top+height*.27,x+line,toe);
    paint(c,.61+r()*.31);
    const leanSign=Math.sign(lean);
    for(let k=0;k<3;k++) {
      const dy=r()*height*.31, side=k%2 ? -leanSign : leanSign;
      const w=(r()*.34+.16)*height*side, h=(.24+r()*.33)*height;
      const eye=toe-dy, start=x+dy/height*lean*.59;
      g.beginPath();
      g.moveTo(start,eye);
      g.quadraticCurveTo(start+w*.44,eye-h,start+w,eye-h*.61);
      g.quadraticCurveTo(start+w*.48,eye-h*.81,start,eye);
      paint(c,.35+r()*.53);
    }
    if (plume) for(let i=0;i<92;i++) {
      const t=r(), a=.65*(1-t)+.16;
      const cx=drift+leanSign*(t*8+(r()-.5)*5*a);
      const y=top-t*11+(r()-.5)*6*a;
      oval(cx,y,.52,1.7,i%3 ? straw : '#ffe6a6',r()*.69,leanSign*(.3+r()*.85));
    }
  }
  for(let i=0;i<75;i++) {
    const right=i%3;
    const x=right ? 396-r()*32 : r()*20;
    const height=6+Math.pow(r(),2)*(right ? 55-1.1*(389-x):34);
    reed(x,(r()-.74)*height*(right ? 1.35 : -1.22),height,i%9===0,height>26 ? olive : pine);
  }
  reed(389,-24,73,true,pine);
  reed(376,-33,49,true,pine);
  reed(11,22,41,true,pine);
  spit(1,106,49,pine);
  spit(389,109,-72,pine);
  g.globalCompositeOperation='source-atop';
  box(0,0,390,117,g.createPattern(inkPaper(),'repeat'),.17);
  holder.append(paper);
  marshPrint=paper;
}
