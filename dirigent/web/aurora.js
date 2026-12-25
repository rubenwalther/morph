// Skin «Aurora»: Morph als weicher Körper aus Licht, eine Alternative zu dirigent-morph (morph.js) mit denselben Anschlüssen. Eine Datei, kein Netz, keine Bibliothek, WebGL 2.
//   <dirigent-aurora>     look  auto (voreingestellt: Perle, im dunklen Modus Aurora) | perle | aurora      dunkel  wahr im dunklen Modus      size  Pixel (120)
//   zustand  idle | listening | thinking | speaking | confirm | stopped | error      level 0..1      stufe 0..5      farbe  mint | gelb | rot | grau | violett | gold | mond | tief      licht  frage | mond | ''
//   helfer 0..4      fliesst      ruhig      schlaeft      ueberlegend      flow(vx, vy)      zeige(x, y), zeige()      geste(haken | mappe | mond | unendlich | zwei)      stoss(kraft)      druck()
//   rechne(dt), male(), wach(), halt(), masse(), vorbereiten()      geht      Ereignis «weg», wenn die Grafikkarte ausfällt      frei()  gibt ihre Fläche zurück, danach ist sie nur noch Hülle      ort  Versatz in Einheiten (nur fürs Verstecken)
//   begleiter  geht vor jedem Bild einen Schritt mit (aurora_buehne.js: Flug, Stammplatz, Kante) und sagt, ob es weitergeht      stecke(an)  solange sie in der Kante steckt, ist sie ruhig, und jeder neue Zustand wartet
//   AuroraVersteck  Verstecken in der Bildschirmkante, siehe unten
// Jede Form sagt etwas: rund = da, wogend = hört zu, drei Tropfen = denkt, Band = spricht, offener Ring = wartet auf ein Ja, flache Linse = angehalten, zwei Hälften = Fehler.
// Innen rechnet alles in Einheiten: 128 sind einmal size, die Mitte des Elements ist 0/0. Steht alles still, rechnet nichts.
(() => {
const TAU = Math.PI * 2, BREIT = 256, HOCH = 214, GLIEDER = 30, RUND = 30.5;
const klemm = (x, a = 0, b = 1) => Math.min(Math.max(x, a), b), misch = (a, b, u) => a + (b - a) * u, sanft = (a, b, x) => { const u = klemm((x - a) / (b - a)); return u * u * (3 - 2 * u); };
const FARBEN = {  // je drei Farben, die ineinander ziehen. Jede Farbe sagt etwas aus, wie in morph.js
  perle: { mint: [[.93, .985, 1], [.55, .8, 1], [.7, 1, .91]], gelb: [[1, .93, .72], [1, .68, .2], [1, 1, .93]], rot: [[1, .74, .72], [.97, .25, .33], [1, .93, .91]], grau: [[.83, .85, .87], [.58, .62, .67], [.93, .94, .95]], violett: [[.95, .91, 1], [.67, .5, 1], [.72, .9, 1]], gold: [[1, .95, .8], [.9, .64, .2], [1, 1, .93]], mond: [[.92, .94, 1], [.5, .58, .9], [.8, .87, 1]], tief: [[.82, .93, 1], [.16, .46, 1], [.55, .88, 1]] },
  aurora: { mint: [[.27, .91, .78], [.12, .5, 1], [.82, 1, .95]], gelb: [[1, .8, .34], [1, .56, .12], [1, .96, .8]], rot: [[1, .47, .45], [.93, .16, .3], [1, .85, .8]], grau: [[.68, .71, .74], [.42, .46, .52], [.88, .9, .92]], violett: [[.66, .52, 1], [.36, .24, .95], [.9, .85, 1]], gold: [[1, .82, .4], [.82, .52, .1], [1, .96, .78]], mond: [[.6, .69, .98], [.3, .38, .8], [.88, .92, 1]], tief: [[.16, .62, 1], [.1, .26, .95], [.7, .92, 1]] } };
const FEIN = { mint: [[.45, .76, 1], [.13, .48, .97], [.36, .82, .92]], gelb: [[1, .76, .28], [.95, .56, .05], [1, .86, .5]] };   // Linie, Rahmen und Textmarke sind dünn: Auf Weiss brauchen sie sattere Farben als die Perle
const VS = `#version 300 es
in vec2 a;void main(){gl_Position=vec4(a,0.,1.);}`;
const FS = `#version 300 es
precision highp float;out vec4 aus;
uniform vec2 uGroesse,uQuet,uRaum;uniform vec3 uFeg;uniform float uJe,uZeit;uniform vec4 uBox;uniform vec2 uOrt,uZug;uniform vec3 uSpitze,uWelle;uniform float uDenk,uEng,uTakt,uBand,uHohl,uMond,uDelle,uNeig;uniform float uSt[16];
uniform vec3 uHelf[6];uniform vec4 uNest;uniform float uSeil;uniform vec3 uS[${GLIEDER}];uniform vec3 uC1,uC2,uC3;uniform float uBunt,uHellig,uMatt;uniform vec2 uWoge;uniform vec4 uRand,uRand2;uniform float uRandQ;
float glatt(float a,float b,float x){float u=clamp((x-a)/(b-a),0.,1.);return u*u*(3.-2.*u);}
float smin(float a,float b,float k){float h=max(k-abs(a-b),0.)/k;return min(a,b)-h*h*k*.25;}
float box(vec2 p,vec2 b,float r){r=min(r,min(b.x,b.y));vec2 q=abs(p)-b+r;return length(max(q,0.))+min(max(q.x,q.y),0.)-r;}
float tropf(vec2 p,vec2 a,vec2 b,float ra,float rb){vec2 ba=b-a;float l2=max(dot(ba,ba),.01),rr=ra-rb,a2=l2-rr*rr;if(a2<=0.)return min(length(p-a)-ra,length(p-b)-rb);float il=1./l2;vec2 pa=p-a;float y=dot(pa,ba),z=y-l2;vec2 xx=pa*l2-ba*y;float x2=dot(xx,xx),y2=y*y*l2,z2=z*z*l2,k=sign(rr)*rr*rr*x2;
  if(sign(z)*a2*z2>k)return sqrt(x2+z2)*il-rb;if(sign(y)*a2*y2<k)return sqrt(x2+y2)*il-ra;return(sqrt(x2*a2*il)+y*rr)*il-ra;}
vec2 griff(){float l=length(uSpitze.xy);return l<.01?vec2(0.):uSpitze.xy*(1.-min(l,24.6)/l);}   // Mitte des Zeigers: dicht hinter der Spitze, höchstens 24.6 Einheiten
float koerper(vec2 p){
  vec2 q=p/uQuet;q.x+=uNeig*q.y;
  if(uBand>.001){float e=min(abs(q.x/uBox.x),1.);q.y+=uBand*(2.+uSt[8]*.5)*sin(q.x*.082-uZeit*11.)*(1.-e*e);}
  float d=box(q,uBox.xy,uBox.z);
  if(uWelle.x>.001){float w=atan(q.y,q.x);d-=uWelle.x*((1.+4.4*uWelle.y)*sin(w*2.+uZeit*1.7)+(.7+2.4*uWelle.y)*sin(w*3.-uZeit*2.3+1.)+(.4+1.2*uWelle.y)*sin(w*4.+uZeit*3.1+2.));}      // er hört zu: Ihre Stimme schwingt in ihm
  if(uWelle.z>.001){float w=atan(q.y,q.x);d-=uWelle.z*2.6*sin(w*2.-uZeit*17.);}   // ein Stoss läuft einmal durch ihn
  if(uBand>.001){float x=clamp((q.x/uBox.x*.5+.5)*15.,0.,15.);int i=int(x+.5);float f=x-float(i),s=.5*(.5-f)*(.5-f)*uSt[max(i-1,0)]+(.75-f*f)*uSt[i]+.5*(.5+f)*(.5+f)*uSt[min(i+1,15)],e=min(abs(q.x/uBox.x),1.);d-=uBand*s*(1.-e*e*e);}
  d=max(d,-(d+uHohl));
  if(uMond>.001)d=max(d,-(length(q-vec2(mix(66.,13.,uMond),mix(-30.,-7.,uMond)))-uBox.x*.86));   // er wird zur Sichel: Pause
  if(uDelle>.001){vec2 n=vec2(.5,.866),v=uDelle*(n*1.6+vec2(-n.y,n.x)*4.6);float g=2.7*uDelle,o=dot(q,n),k=6.*min(uDelle,1.)+.01;d=min(-smin(-box(q-v,uBox.xy,uBox.z),o-g,k),-smin(-box(q+v,uBox.xy,uBox.z),-o-g,k));}   // er ist entzwei: Es ging nicht
  if(uDenk>.001){float e=1e3;for(int i=0;i<3;i++){float a=float(i)*2.0944+uTakt,r=(16.5+4.2*sin(uTakt*.62+float(i)*2.1))*(1.-.36*uEng);e=smin(e,length(q-r*vec2(cos(a),sin(a)))-(10.2+1.7*sin(uTakt*.79+float(i)*2.)),9.5);}d=mix(d,e,uDenk)-6.*uDenk*(1.-uDenk);}
  if(uBox.w>.5)d=90.;   // er ist gerade ganz Linie
  d*=min(uQuet.x,uQuet.y);
  if(uSpitze.z>.001){float e=uSpitze.z,r=mix(min(uBox.x,uBox.y),10.9,e);vec2 b=griff()*e;d=mix(d,tropf(p,mix(b,uSpitze.xy,e),b,mix(r-.5,1.7,e),r),glatt(0.,.22,e));}   // sie gleitet zur Stelle und wird dabei zum Zeiger, die Spitze sitzt genau darauf
  for(int i=0;i<6;i++)if(uHelf[i].z>.2)d=smin(d,length(p-uHelf[i].xy)-uHelf[i].z,7.);
  if(uNest.z>.2)d=smin(d,length(p-uNest.xy)-uNest.z,max(uNest.w,.01));   // der Tropfen, der daheim bleibt
  if(uSeil>.5){float e=1e3;for(int i=0;i<${GLIEDER}-1;i++){vec2 a=uS[i].xy,b=uS[i+1].xy-a,c=p-a;float h=clamp(dot(c,b)/max(dot(b,b),.001),0.,1.);e=min(e,length(c-b*h)-mix(uS[i].z,uS[i+1].z,h));}d=smin(d,e,6.);}
  return d;}
float leib;            // Abstand zu ihm selbst, ohne den Saum an der Kante: Nur er leuchtet und wirft Schatten
float form(vec2 p){   // dasselbe, dazu die Bildschirmkante: Dort verschmilzt er wie ein Tropfen mit einer Oberfläche
  if(uRand.w<.01)return leib=koerper(p-uOrt);vec2 n=uRand.xy,t=vec2(-n.y,n.x),c=n*uRand2.x+t*uRandQ;float e=uRand.z-dot(p,n),d=koerper(p-c);
  if(uRand2.w>.01){vec2 a=n*(uRand.z+3.)+t*uRandQ*.25;d=smin(d,tropf(p,a,c,mix(3.,11.,uRand2.w),mix(1.,7.,uRand2.w)),9.);}
  leib=d;float s=dot(p,t)-uRandQ*.25,l=max(uRand2.y,.01);d=smin(d,e+1.6+22.*glatt(l*.45,l*1.05,abs(s)),uRand.w);return max(d,-e);}
void main(){
  vec2 p=vec2(gl_FragCoord.x-uGroesse.x*.5,uGroesse.y*.5-gl_FragCoord.y)*uJe;float d=form(p),px=uJe,rand=glatt(px*.75,-px*.75,d);
  vec2 mitte=uRand.w<.01?uOrt:uRand.xy*uRand2.x+vec2(-uRand.y,uRand.x)*uRandQ,k;if(uSpitze.z>.001)mitte+=griff()*uSpitze.z;k=p-mitte;float gn=0.;if(uNest.z>.2){vec2 kn=p-uNest.xy;gn=glatt(-9.,9.,(length(k)-min(uBox.x,uBox.y))-(length(kn)-uNest.z))*glatt(2.,24.,length(uNest.xy-mitte)-min(uBox.x,uBox.y)-uNest.z);}   // gn: hier gehört das Licht zum Tropfen daheim
  float g=mix(max(min(uBox.x,uBox.y)+uBand*16.,17.),13.,uSpitze.z);g=mix(g,54.,step(uHohl,30.));g=mix(g,86.,glatt(44.,90.,max(uBox.x,uBox.y)));vec2 q=k/g;if(gn>0.)q=mix(q,(p-uNest.xy)/max(uNest.z,17.),gn);float t=uZeit*.55;vec2 w=q+.42*vec2(sin(q.y*1.7+t*1.3+1.),cos(q.x*1.5-t));w+=.22*vec2(sin(w.y*2.6-t*1.7),sin(w.x*2.4+t*1.1));
  float a=.5+.5*sin(w.x*1.25+w.y*1.6+t*.8),b=.5+.5*sin(w.y*1.9-w.x*1.3-t*1.2+2.);vec3 c1=uC1,c2=uC2,c3=uC3;
  if(uBunt>.003){vec3 z=.5+.5*cos(6.2832*(vec3(0.,.33,.67)+.35*w.x+.22*w.y+t*.22)),h=mix(vec3(dot(c1,vec3(.3333))),vec3(1.),.4);c1=mix(c1,mix(h,z,.42),uBunt*.75);c2=mix(c2,mix(c2,z.gbr,.62),uBunt);}   // dauernder Auftrag: Farben ziehen durch ihn
  vec3 c=mix(c1,c2,glatt(.08,.95,a));c=mix(c,c3,b*b*.62);
  float innen=max(-d,0.),oben=exp(-dot(q-vec2(-.34,-.44),q-vec2(-.34,-.44))*2.6)*(1.-uMatt);
  // oben hell, nach unten und zum Rand hin satter: So hebt er sich auch von Weiss ab
  c=mix(c,vec3(1.),oben*.4*(1.-.7*uSpitze.z));c=mix(c,c2*.94,uSpitze.z*.6*glatt(.55,1.7,length(q)));   // die Spitze ist satter, sonst verliert man sie auf Weiss
  float saum=exp(-innen/2.6)*glatt(-.9,.9,q.y+.25);c=mix(c,c2*.86,saum*.5);c*=mix(vec3(1.),uC2/max(uC2.r,max(uC2.g,uC2.b)),.34*glatt(-.2,1.1,q.y));c+=exp(-innen/1.2)*glatt(.35,-.9,q.y)*.18*(1.-uMatt);c=mix(c,vec3(1.),uHellig*.36);
  // aussen: ein Schein, den man nur auf Dunkel sieht, und ein weicher Schatten, den man nur auf Hell sieht
  float aussen=max(max(leib,d),0.),schein=(1.-rand)*(.28*exp(-aussen/7.5)+.09*exp(-aussen/22.))*(1.+uHellig),sch=0.;
  if(rand<.99&&d<34.){float ds=max(max(form(p-vec2(0.,4.6)),leib),0.);sch=(1.-rand)*(.2*exp(-ds/6.)+.03*exp(-ds/15.))*(uHohl<30.?.5:1.);}
  vec3 rgb=c*rand;float al=rand;
  // der Schweif im Flug: sein eigenes Licht, das kurz hinter ihm liegen bleibt
  float zug=length(uZug);if(zug>1.){vec2 r=-uZug/zug;float x=dot(k,r),h=clamp(x/zug,0.,1.),y=abs(dot(k,vec2(-r.y,r.x))),b2=y/(uBox.y*1.12*pow(1.-h,1.15)+.8),s=min(pow(1.-h,1.3)*1.35,.86)*exp(-b2*b2*b2*1.7)*(1.-rand)*glatt(24.,60.,zug)*glatt(0.,uBox.x*.85,x);vec2 zm=abs(p)/uRaum;s*=glatt(1.,.9,max(zm.x,zm.y));rgb+=mix(uC1,uC2,.55)*s;al+=s;sch*=1.-s;schein*=1.-s;}
  if(uFeg.z>.004){float x=dot(k,uFeg.xy),q1=abs(dot(k,vec2(-uFeg.y,uFeg.x))),l1=abs(uFeg.y)*uBox.x+abs(uFeg.x)*uBox.y,e1=glatt(l1+1.,l1-22.,q1);if(x>0.){float l=uFeg.z*e1*(.34*exp(-x/20.)+.13*exp(-x/62.))*(1.-rand);rgb+=mix(uC1,uC2,.4+.35*sin(dot(k,vec2(-uFeg.y,uFeg.x))*.019+uZeit*1.6))*l;al+=l;schein*=1.-min(l*2.,1.);}}   // hinter der Linie bleibt kurz Licht liegen: So weit hat sie gelesen
  if(uWoge.y>.004){float o=abs(length(p-mix(mitte,uSpitze.xy,uSpitze.z))-(uWoge.x-25.*uSpitze.z))-.9,l=glatt(px,-px,o)*uWoge.y*(1.-rand);rgb+=mix(uC1,uC2,.45)*l;al+=l;}
  float drin=uRand.w<.01?1.:glatt(-px,0.,uRand.z-dot(p,uRand.xy));vec2 m=abs(p)/uRaum;float weich=glatt(1.,.84,max(m.x,m.y));schein*=weich;sch*=weich;
  rgb+=mix(uC1,uC2,.4)*schein*.8;al+=schein*.72;al+=sch*(1.-al);aus=vec4(min(rgb,vec3(1.)),clamp(al,0.,1.))*drin;}`;
class Feder {
  constructor(x, w = 20, d = .62) { this.x = this.t = x; this.v = 0; this.w = w; this.d = d; }
  geh(h) { this.v += (this.w * this.w * (this.t - this.x) - 2 * this.d * this.w * this.v) * h; this.x += this.v * h; }
  get still() { return Math.abs(this.t - this.x) < 2e-3 && Math.abs(this.v) < 2e-2; }
  steh() { this.x = this.t; this.v = 0; }
}
const EIL = new Set(['listening', 'confirm', 'error', 'stopped']), PLATZ = [[43, 21, 9], [-44, 22, 8.5], [52, -5, 6.8], [-53, -3, 6.3]];
const FORM = {   // halbe Breite, halbe Höhe, Eckradius, Dicke des Rings (80: voll), Höhe über der Mitte
  idle: [RUND, RUND, RUND, 80, 0], listening: [RUND, RUND, RUND, 80, 0], thinking: [22, 22, 22, 80, 0], speaking: [46, 3.6, 3.6, 80, 0], confirm: [28, 28, 28, 8.5, 0], stopped: [33, 7, 7, 80, 18], error: [RUND, RUND, RUND, 80, 0] };
// Bahnen der Gesten, dieselben wie in morph.js: Er zieht sich zur Linie und fliegt sie entlang. halt: dort bleibt die Linie kurz liegen (Nummern der Punkte)
const BAHN = {
  unendlich: { punkte: Array.from({ length: 97 }, (_, i) => { const w = i / 96 * 2 * TAU; return [60 * Math.sin(w), -2 - 29 * Math.sin(2 * w)]; }), lang: 215, s: 3, dick: u => .7 + 6.3 * u ** .7 },
  haken: { punkte: [[0, -2], [-14, -26, 16], [-38, -22, 14], [-33, 2, 6], [-10, 26, 3], [37, -28, 6], [40, -44, 9], [20, -46, 14], [0, -2]], halt: [3, 5], s: 1.45, dick: u => 5.4 + 1.8 * Math.sin(Math.PI * u) },
  mappe: { punkte: [[0, 0], [-18, 31, 3], [-41, 31, 5], [-41, -28, 5], [-17, -28, 5], [-8, -18, 5], [41, -18, 5], [41, 31, 5], [-18, 31, 3], [0, 0]], halt: [1, 8], s: 1.8, dick: () => 4.4 },
  mond: { s: .9 }, zwei: { s: 1.9 } };
for (const b of Object.values(BAHN)) if (b.punkte) {
  const P = b.punkte, dicht = [], nr = []; P.forEach((p, i) => { const vor = P[i - 1], nach = P[i + 1]; if (!vor || !nach || !p[2]) { nr.push(dicht.length); dicht.push(p); return; }
    const zu = q => { const l = Math.hypot(q[0] - p[0], q[1] - p[1]), r = Math.min(p[2], l / 2) / l; return [p[0] + (q[0] - p[0]) * r, p[1] + (q[1] - p[1]) * r]; }, a = zu(vor), c = zu(nach); for (let k = 0; k <= 8; k++) { const u = k / 8; if (k === 4) nr.push(dicht.length); dicht.push([0, 1].map(q => (1 - u) ** 2 * a[q] + 2 * u * (1 - u) * p[q] + u * u * c[q])); } });
  const s = [0]; for (let i = 1; i < dicht.length; i++) s.push(s[i - 1] + Math.hypot(dicht[i][0] - dicht[i - 1][0], dicht[i][1] - dicht[i - 1][1])); b.ganz = s[s.length - 1];
  b.bei = x => { x = klemm(x, 0, b.ganz); let l = 0, r = s.length - 1; while (r - l > 1) { const m = (l + r) >> 1; if (s[m] <= x) l = m; else r = m; } const u = (x - s[l]) / (s[r] - s[l] || 1); return [misch(dicht[l][0], dicht[r][0], u), misch(dicht[l][1], dicht[r][1], u)]; }; if (b.halt) b.halt = b.halt.map(n => s[nr[n]]);
}

class DirigentAurora extends HTMLElement {
  static get observedAttributes() { return ['look']; }
  static get umriss() { const r = RUND, k = r * .5523; return [0, -r, k, -r, r, -k, r, 0, r, k, k, r, 0, r, -k, r, -r, k, -r, 0, -r, -k, -k, -r, 0, -r]; }   // sein Umriss in Ruhe für die Add-ons, in Einheiten um die Mitte: FIG.umriss(DirigentAurora.umriss)
  attributeChangedCallback(n, alt, neu) { this.look = neu; }
  constructor() {
    super(); const s = this.attachShadow({ mode: 'open' }), c = this.leinwand = document.createElement('canvas');
    s.innerHTML = `<style>:host{display:block;pointer-events:none}canvas{position:absolute;left:50%;top:50%;translate:-50% -50%;transform-origin:50% 63%}:host([atmet]) canvas{animation:atmen 4.8s ease-in-out infinite}@keyframes atmen{50%{transform:scale(1.022)}}@media (prefers-reduced-motion:reduce){canvas{animation:none!important}}</style>`; s.append(c);
    Object.assign(this, { zeit: 3, seit: 9, ueberlegt: -1, laut: 0, pegel: 0, _stufe: 0, ruhig: false, _fliesst: false, _schlaeft: false, zx: 0, zy: 0, laeuft: 0, vorige: 0, wartend: false, soll: 'idle', name: 'idle', _look: 'auto', _dunkel: false, farbname: 'mint', zeichen: '', _helfer: 0, g: null, wirbel: 0, gedreht: -9, takt: 0, bunt: 0, fertig: 9, woge: 9, blitz: 0, fegx: 0, fegy: -1, gr: 1, spitz: false, S: new Float32Array(16), sh: 0, stark: 0, linie: new Float32Array(GLIEDER * 3), gr0: 120, je: 1, platz: [BREIT, HOCH], werk: null, ort: [0, 0], rand: null, randRuht: false, nest: null, gross: 1, begleiter: null, steckt: false, danach: '' });
    const f = this.f = { b: new Feder(RUND), h: new Feder(RUND), r: new Feder(RUND), hohl: new Feder(80, 18, .8), y: new Feder(0, 20, .7), wel: new Feder(0, 13, .8), band: new Feder(0, 16, .85), denk: new Feder(0, 17, .85), mond: new Feder(0, 11, .85), feg: new Feder(0, 12, 1), delle: new Feder(0, 22, .5), spitze: new Feder(0, 24, .75), sx: new Feder(0, 24, .75), sy: new Feder(0, 24, .75), mx: new Feder(0, 22, .75), my: new Feder(0, 22, .75), hoch: new Feder(1, 19, .36), neig: new Feder(0, 21, .22) }; this.H = PLATZ.map(() => new Feder(0, 13, .6)); this.farben = FARBEN.perle.mint.map(x => [...x]);
    const gl = c.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: false, depth: false, stencil: false, powerPreference: 'low-power' }); if (!gl) return;
    try { this.richte(gl); } catch (e) { if (!gl.isContextLost()) console.warn('Figur ohne Grafikkarte: ' + e); return; }   // wie in morph.js
    this.gl = gl; globalThis.grafik?.da('figur', c, gl); c.addEventListener('webglcontextlost', () => { if (!this.gl) return; this.gl = null; this.dispatchEvent(new Event('weg')); });
  }
  richte(gl) {
    const teil = (art, text) => { const x = gl.createShader(art); gl.shaderSource(x, text); gl.compileShader(x); if (!gl.getShaderParameter(x, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(x)); return x; }, pr = gl.createProgram();
    gl.attachShader(pr, teil(gl.VERTEX_SHADER, VS)); gl.attachShader(pr, teil(gl.FRAGMENT_SHADER, FS)); gl.linkProgram(pr); if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(pr)); gl.useProgram(pr); gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW); const a = gl.getAttribLocation(pr, 'a'); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 2, gl.FLOAT, false, 0, 0);
    this.u = {}; for (let i = 0, n = gl.getProgramParameter(pr, gl.ACTIVE_UNIFORMS); i < n; i++) { const k = gl.getActiveUniform(pr, i).name.replace('[0]', ''); this.u[k] = gl.getUniformLocation(pr, k); }
  }
  get geht() { return !!this.gl; }
  frei() { const gl = this.gl; this.halt(); this.gl = null; document.removeEventListener('visibilitychange', this.sieht); if (gl && !gl.isContextLost()) { globalThis.grafik?.frei(this.leinwand); gl.getExtension('WEBGL_lose_context')?.loseContext(); } }
  set size(v) { this.gr0 = v; this.style.width = this.style.height = v + 'px'; this.masse(); }
  get size() { return this.gr0; }
  masse() { const c = this.leinwand, dpr = Math.min(devicePixelRatio || 1, 4), [bu, hu] = this.platz, b = Math.round(bu * this.gr0 / 128 * dpr), h = Math.round(hu * this.gr0 / 128 * dpr); if (c.width === b && c.height === h) return; c.width = b; c.height = h; c.style.width = b / dpr + 'px'; c.style.height = h / dpr + 'px'; this.je = 128 / this.gr0 / dpr; this.wach(); }
  // -- Was er zeigt --------------------------------------------------------------------------------------------------------------
  get look() { return this._look; }
  set look(v) { v = FARBEN[v] ? v : 'auto'; if (v !== this._look) { this._look = v; this.wach(); } }
  set dunkel(an) { an = !!an; if (an !== this._dunkel) { this._dunkel = an; this.wach(); } }
  get dunkel() { return this._dunkel; }
  get toene() { return this._look === 'auto' ? this._dunkel ? 'aurora' : 'perle' : this._look; }
  get zustand() { return this.danach || this.soll; }
  set zustand(z) {
    if (this.steckt && FORM[z]) this.danach = z; if (!FORM[z] || z === this.soll || this.steckt) return; const alt = this.soll; this.soll = z; this.seit = 0; if (z === 'idle' && (alt === 'thinking' || alt === 'speaking') && !this.ruhig) this.fertig = 0;   // fertig: Er leuchtet einmal auf, ein Ring läuft hinaus
    this.werde(); if (!this.ruhig) { if (z === 'stopped') { this.stark = 0; this.f.hoch.v = 0; } else { this.f.hoch.v -= 1.5; this.stark = Math.min(1, this.stark + .45); } if (z === 'error') { this.f.neig.v += 7; this.blitz = .6; } } this.wach();
  }
  stecke(an) {  // in die Kante geht sie immer in ihrer ruhigen Form. Was derweil kommt, gilt, sobald sie wieder frei ist
    if (an === this.steckt) return; const z = an ? this.soll : this.danach; if (an) { this.zustand = 'idle'; this.fertig = 9; this.g = null; }
    this.steckt = an; this.danach = an ? z : ''; if (!an) this.zustand = z; this.H.forEach((h, i) => { h.t = !an && i < this._helfer ? 1 : 0; if (this.ruhig) h.steh(); }); this.wach();
  }
  werde() {
    const s = this.spitz && ['speaking', 'thinking', 'listening'].includes(this.soll) ? 'idle' : this.soll, f = this.f, W = this.werk, [b, h, r, hohl, y] = W ? W.mass : FORM[s]; this.name = s; Object.assign(f.b, { t: b }); f.h.t = h; f.r.t = r; f.y.t = y; f.hohl.t = hohl;
    if (hohl < 30 && f.hohl.x > 40) f.hohl.x = Math.min(f.b.x, f.h.x) + 4; if (hohl > 30) f.hohl.w = 34; else f.hohl.w = 17; for (const k of ['b', 'h', 'r']) { f[k].w = W ? W.w : s === 'stopped' ? 26 : 21; f[k].d = W ? W.d : s === 'stopped' ? .95 : .6; }
    f.denk.t = !W && s === 'thinking' ? 1 : 0; f.wel.t = !W && s === 'listening' ? 1 : 0; f.band.t = !W && s === 'speaking' ? 1 : 0; f.delle.t = !W && s === 'error' ? 1 : 0; f.mond.t = this.zeichen === 'mond' && s === 'idle' && !this.spitz ? 1 : 0; if (this.ruhig) for (const k in f) f[k].steh();
  }
  // Bei der Arbeit wird sie zu dem, was sie tut:  linie  sie liest      marke  sie schreibt      rahmen  sie meint genau das      karte  sie fragt      '' wieder sie selbst
  // b, h: ganze Breite und Höhe in Pixeln, r: Eckradius      zieht: in welche Richtung sich die Linie bewegt, runter | hinauf | rechts | links. Dahinter bleibt Licht liegen
  form(name = '', { b = 0, h = 0, r = 12, zieht = 'runter' } = {}) {
    const s = 128 / this.gr0, B = b * s / 2, H = h * s / 2, R = r * s; this.werk = !name ? null : { name, ...({
      linie: { mass: B > H ? [B, 1.7, 1.7, 80, 0] : [1.7, H, 1.7, 80, 0], w: 19, d: .86 }, marke: { mass: [1.6, Math.max(H, 6), 1.6, 80, 0], w: 24, d: .8 },
      rahmen: { mass: [B + 1.5, H + 1.5, Math.min(R + 1.5, H + 1.5), 2.9, 0], w: 19, d: .74 }, karte: { mass: [B + 1, H + 1, R + 1, 2.4, 0], w: 15, d: .84 } })[name] };
    const [zx, zy] = { runter: [0, -1], hinauf: [0, 1], rechts: [-1, 0], links: [1, 0] }[zieht]; this.fegx = zx; this.fegy = zy; if (name) this.dehne(name === 'linie' ? [Math.max(2 * B + 90, zx ? 330 : 0), Math.max(2 * H + 90, zy ? 300 : 0)] : [2 * B + 96, 2 * H + 96]); this.werde(); this.wach();
  }
  dehne([b, h]) { this.platz = [Math.max(BREIT, Math.ceil(b / 32) * 32), Math.max(HOCH, Math.ceil(h / 32) * 32)]; this.masse(); this.male(); }
  set feg(v) { this.f.feg.t = klemm(+v || 0); this.wach(); }
  set level(v) { v = klemm(+v || 0); if (v === this.pegel) return; this.pegel = v; if (this.soll === 'listening' || this.soll === 'speaking') this.wach(); }
  set stufe(v) { this._stufe = klemm(+v || 0, 0, 5); }
  get stufe() { return this._stufe; }
  set farbe(v) { v = FARBEN.perle[v] ? v : 'mint'; if (v !== this.farbname) { this.farbname = v; this.wach(); } }
  get farbe() { return this.farbname; }
  set licht(v) { v = v || ''; if (v !== this.zeichen) { this.zeichen = v; this.werde(); this.wach(); } }   // mond: Er wird zur Sichel. frage: Der offene Ring sagt es schon, er pulst dazu
  get licht() { return this.zeichen; }
  set helfer(n) { n = klemm(+n || 0, 0, 4); if (n === this._helfer) return; this._helfer = n; this.H.forEach((h, i) => { h.t = i < n && !this.steckt ? 1 : 0; if (this.ruhig) h.steh(); }); this.stoss(.5); }
  get helfer() { return this._helfer; }
  set fliesst(an) { an = !!an; if (an !== this._fliesst) { this._fliesst = an; this.wach(); } }
  get fliesst() { return this._fliesst; }
  set schlaeft(an) { an = !!an; if (an !== this._schlaeft) { this._schlaeft = an; this.wach(); } }
  get schlaeft() { return this._schlaeft; }
  set ueberlegend(an) { this.ueberlegt = an ? (this.ueberlegt >= 0 ? this.ueberlegt : this.zeit) : -1; }
  flow(vx, vy) { if (this.ruhig) return; const v = Math.hypot(vx, vy), m = v > 90 ? Math.tanh(v / (this.gr0 * 17)) / v : 0; if (this.zx === vx * m && this.zy === vy * m) return; const an = !(vx * m || vy * m); if (an && Math.hypot(this.zx, this.zy) > .2) this.stoss(.5); this.zx = this.f.mx.t = vx * m; this.zy = this.f.my.t = vy * m; this.wach(); }
  zeige(x = 0, y = 0) { const s = 128 / this.gr0, f = this.f, war = this.spitz; this.spitz = !!(x || y); if (this.spitz) { f.sx.t = x * s; f.sy.t = y * s; if (!war && f.spitze.x < .05) { f.sx.x = x * s; f.sy.x = y * s; f.sx.v = f.sy.v = 0; } this.g = null; } f.spitze.t = this.spitz ? 1 : 0; this.werde(); if (this.ruhig) { f.sx.steh(); f.sy.steh(); f.spitze.steh(); } this.wach(); }
  geste(name) { if (!Object.hasOwn(BAHN, name) || this.ruhig || this.spitz || this.steckt || EIL.has(this.soll)) return; this.g = { ...BAHN[name], name, t: 0 }; this.wach(); }
  dreheDich() { if (this.ruhig || this.g || this.spitz || this.steckt || this._helfer) return; this.wirbel = 1; this.gedreht = this.zeit; this.wach(); }   // er denkt länger: Die drei Tropfen holen einmal Schwung
  stoss(kraft = .5) { if (this.ruhig) return; this.stark = Math.min(1.3, this.stark + kraft); this.f.hoch.v -= 1.2 * kraft; this.wach(); }
  druck() { if (this.ruhig) return; this.f.hoch.v -= 3.4; this.woge = 0; this.wach(); }   // er drückt auf etwas (Klick)
  // -- Bild für Bild, wie in morph.js ---------------------------------------------------------------------------------------------
  vorbereiten() {}
  wach() { if (!this.laeuft && this.gl && this.isConnected) { this.vorige = performance.now(); this.laeuft = requestAnimationFrame(t => this.bild(t)); } }
  connectedCallback() { if (!this.sieht) document.addEventListener('visibilitychange', this.sieht = () => { if (!document.hidden) { this.halt(); this.wach(); } }); if (!this.leinwand.style.width) this.size = this.gr0; this.wach(); }
  halt() { if (this.wartend) clearTimeout(this.laeuft); else cancelAnimationFrame(this.laeuft); this.laeuft = 0; this.wartend = false; }
  bild(t) {
    if (!this.gl) return void (this.laeuft = 0); const dt = klemm((t - this.vorige) / 1000, .001, .05); this.vorige = t; const mit = this.begleiter && this.begleiter.schritt(dt); if (mit === 'weg') return void (this.laeuft = 0); const allein = this.rechne(dt), weiter = mit ? 'ja' : allein; this.male(); this.laeuft = 0; this.toggleAttribute('atmet', !weiter && this.soll !== 'stopped' && !this.ruhig && !this.spitz && !this.rand && !this.werk); if (!weiter || document.hidden) return;
    const naechstes = () => { this.wartend = false; this.laeuft = requestAnimationFrame(x => this.bild(x)); }; if (weiter === 'ruhig') { this.wartend = true; this.laeuft = setTimeout(naechstes, 33); } else naechstes();
  }
  rechne(dt) {   // gibt zurück: 'ja' weiter, 'ruhig' höchstens 30 Bilder je Sekunde reichen, '' alles steht
    const f = this.f, r = this.ruhig, z = this.soll, hoert = z === 'listening', spricht = z === 'speaking', denkt = z === 'thinking', nah = (x, y, k) => x + (y - x) * (1 - Math.exp(-dt * k)); this.zeit += r ? 0 : dt; this.seit += dt; const pegel = hoert || spricht ? this.pegel : 0; this.laut = nah(this.laut, pegel, pegel > this.laut ? 30 : 11);
    this.sh += dt * 30; while (this.sh >= 1) { this.sh--; const S = this.S; for (let i = 15; i > 0; i--) S[i] = S[i - 1]; S[0] = spricht ? (r ? .45 : this.laut) : 0; }
    if (denkt && this.ueberlegt >= 0 && this.zeit - this.ueberlegt > 5 && this.seit > 2 && this.zeit - this.gedreht > 7.5) this.dreheDich();   // nur, wenn er wirklich überlegt
    this.wirbel = Math.max(0, this.wirbel - dt / 1.1); if (denkt && !r) this.takt += dt * (3.6 + .75 * this._stufe + 13 * Math.sin(Math.PI * this.wirbel)); this.stark *= Math.exp(-dt * 6.5); this.blitz *= Math.exp(-dt * 5); this.fertig += dt; this.woge += dt; this.bunt = nah(this.bunt, this.fliesst ? 1 : 0, 5); f.hoch.t = 1; f.neig.t = 0;
    const n = Math.max(1, Math.ceil(dt / .0045)), h = dt / n; for (let i = 0; i < n; i++) { for (const k in f) f[k].geh(h); for (const q of this.H) q.geh(h); } if (this.g) { this.g.t += dt * (EIL.has(z) ? 3 : 1); if (this.g.t >= this.g.s) { this.g = null; this.stoss(.6); } }
    const ziel = this.werk && this.toene === 'perle' && FEIN[this.farbname] || FARBEN[this.toene][z === 'stopped' && !this.schlaeft ? 'rot' : this.farbname]; let anders = 0; const s = r ? 1 - Math.exp(-dt * 7) : 1 - Math.exp(-dt * 11); this.farben.forEach((c, i) => c.forEach((x, k) => { const e = ziel[i][k] - x; c[k] += e * s; anders += Math.abs(e); }));
    const ruht = this.seit > .4 && !this.g && (!this.rand || this.randRuht) && anders < .01 && this.stark < .004 && this.blitz < .01 && this.fertig > .9 && this.woge > .6 && this.laut < .003 && Math.abs((this.fliesst ? 1 : 0) - this.bunt) < .01 && Object.values(f).every(x => x.still) && this.H.every(x => x.still);
    if (!this.werk && this.platz[0] + this.platz[1] > BREIT + HOCH && Math.max(f.b.x, f.h.x) < 50 && f.feg.x < .01) this.dehne([0, 0]);   // wieder klein: Die Leinwand schrumpft zurück
    if (this.werk && !r && ruht) return 'ruhig'; if (!ruht || !this.werk && (hoert || spricht || denkt || z === 'confirm') && !r) return 'ja'; for (const k in f) f[k].steh(); return this.fliesst && !r ? 'ruhig' : '';
  }
  tropfen(ziel, r) {   // malt nur den kleinen Tropfen in eine fremde Leinwand: derselbe Shader, danach ein stehendes Bild
    if (!this.gl) return; const f = this.f, merk = [this.nest, this.g, this.gr, this.rand, this.gross]; this.gross = 1; const gr = this.gr, alt = this.strich; this.strich = () => { this.gr = .001; return 0; }; const H = this.H.map(h => h.x), z = [f.spitze.x, f.denk.x, f.mx.x, f.my.x]; this.H.forEach(h => { h.x = 0; }); f.spitze.x = f.denk.x = f.mx.x = f.my.x = 0; this.g = this.rand = null; this.nest = { x: 0, y: 0, r, hals: 0 }; const fertig = this.fertig, woge = this.woge; this.fertig = this.woge = 9; this.male();
    const c = this.leinwand, n = ziel.width, g = ziel.getContext('2d'); g.clearRect(0, 0, n, n); g.drawImage(c, (c.width - n) / 2, (c.height - n) / 2, n, n, 0, 0, n, n); const w = g.createRadialGradient(n / 2, n / 2, n * .22, n / 2, n / 2, n * .5); w.addColorStop(0, '#000'); w.addColorStop(1, '#0000'); g.globalCompositeOperation = 'destination-in'; g.fillStyle = w; g.fillRect(0, 0, n, n); g.globalCompositeOperation = 'source-over';
    this.strich = alt; delete this.strich; this.gr = gr; [this.nest, this.g, this.gr, this.rand, this.gross] = merk; this.H.forEach((h, i) => { h.x = H[i]; }); [f.spitze.x, f.denk.x, f.mx.x, f.my.x] = z; this.fertig = fertig; this.woge = woge; this.male();
  }
  strich() {   // die Geste in Zahlen: wie viel vom Körper noch da ist und wo die Linie liegt
    const g = this.g; this.gr = 1; if (!g || g.name === 'mond') return 0; const u = Math.min(g.t / g.s, 1); if (!g.punkte) { this.gr = Math.max(1 - sanft(0, .16, u), sanft(.84, 1, u)); return 0; } let a, b; this.gr = Math.max(1 - sanft(0, .17, u), sanft(.83, 1, u));
    if (g.halt) { const hin = sanft(0, .36, u), fort = sanft(.62, .97, u); b = misch(g.halt[1] * hin, g.ganz, fort); a = misch(g.halt[0] * sanft(.08, .4, u), g.ganz, sanft(.6, .98, u)); } else { const x = Math.min(u / .9, 1); b = g.ganz * (x - Math.sin(TAU * x) / TAU * .55); a = Math.max(0, b - g.lang * sanft(0, .25, u)); if (u > .82) a = misch(a, g.ganz, sanft(.82, .98, u)); }
    a = Math.min(a, b); const kurz = sanft(0, 22, b - a); for (let i = 0; i < GLIEDER; i++) { const w = i / (GLIEDER - 1), [x, y] = g.bei(a + (b - a) * w); this.linie[i * 3] = x; this.linie[i * 3 + 1] = y; this.linie[i * 3 + 2] = misch(7, g.dick(w), kurz) * (.35 + .65 * sanft(0, .12, u)) * (1 - .75 * sanft(.9, 1, u)); } return 1;
  }
  male() {
    const gl = this.gl, u = this.u, f = this.f; if (!gl) return; const seil = this.strich(), gr = Math.max(this.gr * this.gross, .03), weit = klemm((Math.max(f.b.x, f.h.x) - 34) / 40), hoch = misch(klemm(f.hoch.x, .7, 1.3), 1, weit), breit = 1 / hoch, zug = Math.hypot(f.mx.x, f.my.x), schmal = 1 - .07 * Math.min(zug, 1), R = this.rand; gl.viewport(0, 0, this.leinwand.width, this.leinwand.height);
    gl.uniform2f(u.uGroesse, this.leinwand.width, this.leinwand.height); gl.uniform1f(u.uJe, this.je); gl.uniform2f(u.uRaum, this.platz[0] / 2, this.platz[1] / 2); gl.uniform3f(u.uFeg, this.fegx, this.fegy, klemm(f.feg.x));  gl.uniform1f(u.uZeit, this.zeit % 1000); const puls = this.zeichen === 'frage' && this.soll === 'confirm' && !this.werk && !this.ruhig ? 1 + .035 * Math.sin(this.zeit * 3.6) : 1, m = gr * schmal * puls;
    gl.uniform4f(u.uBox, Math.max(f.b.x * m, .6), Math.max(f.h.x * m, .6), Math.max(f.r.x * m, .6), gr < .06 ? 1 : 0); gl.uniform2f(u.uQuet, breit, hoch); gl.uniform1f(u.uHohl, Math.max(f.hohl.x, 2)); gl.uniform2f(u.uOrt, this.ort[0], this.ort[1] + f.y.x); const zf = this.werk ? 0 : klemm(1 - (Math.max(f.b.x, f.h.x) - 34) / 20); gl.uniform2f(u.uZug, f.mx.x * 128 * zf, f.my.x * 128 * zf); gl.uniform3f(u.uWelle, Math.max(0, f.wel.x) * klemm((f.b.x - 8) / 14), this.ruhig ? 0 : this.laut, this.ruhig ? 0 : this.stark * (1 - weit));
    gl.uniform1f(u.uDenk, klemm(f.denk.x)); gl.uniform1f(u.uEng, klemm(this.H[0].x)); gl.uniform1f(u.uTakt, this.takt); gl.uniform1f(u.uBand, Math.max(0, f.band.x)); const S = this.S, G = new Float32Array(16); for (let i = 0; i < 16; i++) G[i] = (S[Math.max(i - 1, 0)] * .27 + S[i] * .46 + S[Math.min(i + 1, 15)] * .27) * 19; gl.uniform1fv(u.uSt, G); gl.uniform1f(u.uMond, klemm(f.mond.x, 0, 1.1)); gl.uniform1f(u.uDelle, Math.max(0, f.delle.x)); gl.uniform1f(u.uNeig, f.neig.x);
    gl.uniform3f(u.uSpitze, f.sx.x, f.sy.x, klemm(f.spitze.x)); const T = this.H.flatMap((x, i) => { const [a, b, c] = PLATZ[i], w = Math.max(0, x.x) * this.gr; return [a * w, misch(8, b, w), c * Math.min(1, w * 1.6)]; }); if (this.g && this.g.name === 'zwei') { const x = this.g.t / this.g.s, w = TAU * 1.25 * sanft(.05, .95, x) + .3, ab = 25 * Math.sin(Math.PI * sanft(.02, .98, x)) ** .8, q = 1 - this.gr; for (const k of [0, 1]) T.push(Math.cos(w + k * Math.PI) * ab, Math.sin(w + k * Math.PI) * ab * .8, (k ? 16 : 19) * q ** .5); } else T.push(0, 0, 0, 0, 0, 0); gl.uniform3fv(u.uHelf, T);
    gl.uniform1f(u.uSeil, seil); if (seil) gl.uniform3fv(u.uS, this.linie); gl.uniform3f(u.uC1, ...this.farben[0]); gl.uniform3f(u.uC2, ...this.farben[1]); gl.uniform3f(u.uC3, ...this.farben[2]); gl.uniform1f(u.uBunt, this.bunt); gl.uniform1f(u.uMatt, this.farbname === 'grau' && this.soll !== 'stopped' ? .6 : 0);
    const du = this.fertig / .85, auf = du < 1 ? (du < .15 ? du / .15 : 1 - sanft(.15, 1, du)) : 0; gl.uniform1f(u.uHellig, auf * .8 + this.blitz * .5); const wk = this.woge / .42; if (wk < 1) gl.uniform2f(u.uWoge, RUND + 22 * (1 - (1 - wk) ** 2.4), .8 * (1 - wk) ** 1.2); else gl.uniform2f(u.uWoge, RUND + 30 * (1 - (1 - Math.min(du, 1)) ** 2.2), du < 1 ? .85 * (1 - du) ** 1.2 : 0);
    const N = this.nest; if (N) gl.uniform4f(u.uNest, N.x, N.y, N.r, N.hals); else gl.uniform4f(u.uNest, 0, 0, 0, 0);
    if (R) { gl.uniform4f(u.uRand, R.nx, R.ny, R.weit, R.k); gl.uniform4f(u.uRand2, R.mitte, R.linie, 0, R.hals); gl.uniform1f(u.uRandQ, R.quer); } else gl.uniform4f(u.uRand, 1, 0, 0, 0);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
}
globalThis.DirigentAurora = DirigentAurora;
if (!customElements.get('dirigent-aurora')) customElements.define('dirigent-aurora', DirigentAurora);

// == Verstecken in der Bildschirmkante ==========================================================================================
// Er verschmilzt mit der Kante, wie ein Tropfen mit einer Oberfläche, und ist nach rund einer Dreiviertelsekunde ganz weg. Kommt die Maus an seine Kante, geht er dort auf wie ein kleiner Mond.
// Dieselben Aufrufe wie versteck.js, nur ohne zweite Leinwand: Er malt alles selbst.
//   const v = new AuroraVersteck({ morph, breite, hoehe, gr, x, y, geloest })      v.weg(kante)  rechts | links | oben | unten, sonst die nächste      v.her()  sofort heraus, auch mitten im Verschwinden
//   v.maus(x, y) oder v.maus(null)      v.fassbar(x, y)  nur dort Klicks nehmen      v.pack(x, y), v.zieh(x, y), v.los()      geloest()  sobald er sich löst und an der Maus hängt      v.schritt(dt) je Bild vor morph.rechne(dt)
//   v.zustand  da | flug | hinein | schluss | weg | zug | heraus      v.frei  erst dann wieder einen anderen Zustand geben      v.figur  muss er gerade gezeichnet werden      v.ruhig  nur aus- und einblenden
const RICHTUNG = { rechts: [1, 0], links: [-1, 0], oben: [0, -1], unten: [0, 1] }, NAH = RUND + 13, KUPPE = 13, LOESE = 88;
const feder = (t, dauer = .4, d = .6) => { if (t <= 0) return 0; const w = TAU / dauer / 1.6, wd = w * Math.sqrt(1 - d * d); return 1 - Math.exp(-d * w * t) * (Math.cos(wd * t) + d * w / wd * Math.sin(wd * t)); };
class AuroraVersteck {
  constructor(o) { Object.assign(this, { gr: 120, zustand: 'da', kante: 'rechts', t: 0, licht: 0, lv: 0, zeiger: null, ruhig: false, tief: 0, zug: 0, zugZiel: 0, zv: 0, seit: 0, rest: 9, figur: true }, o); this.setze(this.x, this.y); }
  get u() { return this.gr / 128; }
  setze(x, y) { this.x = x; this.y = y; if (this.bewege) return this.bewege(x, y); this.morph.style.transform = `translate(${x - this.gr / 2}px,${y - this.gr / 2}px)`; }
  geh(z) { this.zustand = z; this.t = 0; }
  naechste() { const d = { rechts: this.breite - this.x, links: this.x, oben: this.y, unten: this.hoehe - this.y }; return Object.keys(d).reduce((a, b) => d[b] < d[a] ? b : a); }
  mass(x, y) { const [nx, ny] = RICHTUNG[this.kante]; return nx ? [nx > 0 ? this.breite - x : x, (y - this.y) * nx] : [ny > 0 ? this.hoehe - y : y, (this.x - x) * ny]; }   // Abstand zur Kante, Ort entlang der Kante
  get weit() { return this.mass(this.x, this.y)[0] / this.u; }
  weg(kante) {
    if (['flug', 'hinein', 'schluss', 'weg', 'zug'].includes(this.zustand)) return; const m = this.morph; if (this.zustand === 'heraus' && this.t < .12) return this.geh('hinein'); this.kante = RICHTUNG[kante] ? kante : this.naechste(); const [nx, ny] = RICHTUNG[this.kante], r = (RUND + 18) * this.u, h = NAH * this.u, zx = nx ? (nx > 0 ? this.breite - h : h) : klemm(this.x, r, this.breite - r), zy = ny ? (ny > 0 ? this.hoehe - h : h) : klemm(this.y, r, this.hoehe - r); const anders = m.zustand !== 'idle'; if (anders) { m.zustand = 'idle'; m.fertig = 9; }
    if (this.ruhig) { m.style.transition = 'opacity .25s'; m.style.opacity = 0; this.nach = [zx, zy]; setTimeout(() => { if (this.zustand === 'weg') { this.setze(zx, zy); m.style.transition = ''; m.style.opacity = 1; } }, 260); return this.geh('weg'); }
    this.von = [this.x, this.y]; this.nach = [zx, zy]; this.lang = klemm(.16 + Math.hypot(zx - this.x, zy - this.y) / 2100, anders ? .32 : .17, .42); this.geh('flug');
  }
  her() {
    if (this.zustand === 'zug') { this.gerufen = true; return; } if (this.zustand === 'da' || this.zustand === 'heraus') return; if (this.zustand === 'flug') { this.geh('da'); this.morph.flow(0, 0); this.morph.stoss(.6); return; }
    if (this.ruhig) { this.morph.style.opacity = 1; this.setze(...this.heim()); return this.geh('da'); } this.ab = this.tief; this.start = [this.x, this.y]; this.geh('heraus');
  }
  heim() { const [nx, ny] = RICHTUNG[this.kante], h = (RUND + 34) * this.u; return [nx ? (nx > 0 ? this.breite - h : h) : this.x, ny ? (ny > 0 ? this.hoehe - h : h) : this.y]; }
  get frei() { return this.zustand === 'da' || this.zustand === 'heraus' && this.t > .2; }
  maus(x, y) { this.zeiger = x === null || x === undefined ? null : [x, y]; }
  fassbar(x, y) { if (this.zustand !== 'weg') return false; const [d, s] = this.mass(x, y); return d > -20 && d < 34 && Math.abs(s) < 58; }
  pack(x, y) { if (!this.fassbar(x, y)) return false; const [d, s] = this.mass(x, y); this.zugAb = d; this.seitAb = s; this.zug = this.zugZiel = this.zv = this.seit = this.seitZiel = 0; this.gepackt = true; this.gerufen = false; this.vor = KUPPE * this.licht * this.lockt(); this.geh('zug'); return true; }
  zieh(x, y) { if (this.zustand !== 'zug') return false; const [d, s] = this.mass(x, y); this.zugZiel = Math.max(0, d - this.zugAb); this.seitZiel = s - this.seitAb; this.maus(x, y); return true; }
  los() { if (this.zustand !== 'zug') return; this.gepackt = false; this.zugZiel = 0; }
  lockt() { const p = this.zeiger && this.mass(...this.zeiger); return 1 + (p ? .4 * sanft(70, 8, Math.abs(p[1])) : 0); }
  schritt(dt) {
    this.t += dt; this.rest += dt; const m = this.morph, u = this.u, [nx, ny] = RICHTUNG[this.kante], t = this.t, z = this.zustand; let k = 0, linie = 0, hals = 0, quer = 0, da = true;   // tief: so weit sitzt seine Mitte hinter dem Ort, an dem er die Kante berührt
    if (z === 'flug') { const w = klemm(t / this.lang), s = w ** 1.6 * (1 - .12 * (1 - w)), ax = this.x, ay = this.y; this.setze(misch(this.von[0], this.nach[0], s), misch(this.von[1], this.nach[1], s)); if (dt > 0) m.flow((this.x - ax) / dt, (this.y - ay) / dt); if (w >= 1) { m.flow(0, 0); m.stark = 0; this.geh('hinein'); } this.tief = 0; }
    const ganz = 2 * RUND + 13 + 5;   // dann ist auch sein hinterster Punkt hinter der Kante
    if (this.zustand === 'hinein') { const w = klemm(this.t / .36); this.tief = Math.max(this.tief, ganz * (.35 * w + .65 * w * w)); k = 24 * sanft(0, .3, w) * sanft(1.02, .8, w); linie = misch(20, 46, w); if (w >= 1) this.geh('schluss'); }
    else if (z === 'schluss') { const w = klemm(t / .16); this.tief = ganz + 45 * w; k = 5 * (1 - w); linie = 46 * (1 - w); if (w >= 1) this.geh('weg'); }
    else if (z === 'heraus') { const w = feder(t, .3, .6), h = this.heim(); this.tief = this.ab * (1 - Math.min(1, w * 1.25)); k = 24 * sanft(.16, .02, t) * (this.ab > 1 ? 1 : 0); linie = 40; const s = feder(t - .05, .38, .55); if (nx) this.setze(misch(this.start[0], h[0], s), this.y); else this.setze(this.x, misch(this.start[1], h[1], s)); if (!this.gefedert && t > .13) { this.gefedert = true; m.stoss(.9); } if (t > .62) { this.gefedert = false; this.geh('da'); } }
    const p = this.zeiger ? this.mass(...this.zeiger) : null, an = this.zustand === 'zug' || this.zustand === 'weg' && p && p[0] < 34 ? 1 : 0; this.lv += (210 * (an - this.licht) - 21 * this.lv) * Math.min(dt, .03); this.licht = Math.max(0, this.licht + this.lv * Math.min(dt, .03)); if (!an && this.licht < .004) this.licht = this.lv = 0; let raus = 0;
    if (this.zustand === 'zug') {
      const n = Math.max(1, Math.ceil(dt / .008)); for (let i = 0; i < n; i++) { const h = dt / n; if (this.gepackt) { this.zug += (this.zugZiel - this.zug) * (1 - Math.exp(-h * 38)); this.zv = 0; } else { this.zv += (-950 * this.zug - 48 * this.zv) * h; this.zug += this.zv * h; } } this.seit = misch(this.seit, this.gepackt ? this.seitZiel : 0, 1 - Math.exp(-dt * 26)); const e = klemm(this.zug / LOESE);
      raus = misch(this.vor, KUPPE, sanft(0, 10, this.zug)) + Math.max(0, this.zug) / u * (1 + .1 * e); quer = klemm(this.seit / u, -42, 42) * sanft(8, 60, this.zug); k = misch(16, 20, e); linie = misch(34, 24, e); hals = sanft(34, 54, this.zug) * (1 - .55 * sanft(.7, 1, e));
      if (e >= 1 && this.gepackt) { const q = this.weit - (raus - RUND), t2 = [-ny, nx]; this.gepackt = false; this.zug = 0; this.licht = this.lv = 0; this.setze(this.x + (nx * q + t2[0] * quer) * u, this.y + (ny * q + t2[1] * quer) * u); m.rand = null; this.tief = 0; this.geh('da'); m.stoss(1); if (this.geloest) this.geloest(); return true; }
      if (!this.gepackt && this.zug < .5) { this.zug = 0; this.geh('weg'); if (this.gerufen) { this.gerufen = false; this.her(); return this.schritt(0); } }
    }
    if (this.zustand === 'weg') { this.tief = ganz; if (this.licht > .01) { raus = KUPPE * this.licht * this.lockt(); k = 16 * Math.min(1, this.licht * 2); linie = 34; } else da = this.ruhig && t < .26; }
    if (['weg', 'zug'].includes(this.zustand)) m.rand = da && raus > 0 ? { nx, ny, weit: this.weit, k: Math.max(k, .5), mitte: this.weit + RUND - raus, linie, hals, quer } : null; else m.rand = ['hinein', 'schluss', 'heraus'].includes(this.zustand) && (k > .02 || this.tief > .5) ? { nx, ny, weit: this.weit, k: Math.max(k, .02), mitte: this.tief, linie: Math.max(linie, .5), hals: 0, quer: 0 } : null;
    this.figur = da; m.style.visibility = da ? 'visible' : 'hidden'; if (da) m.wach(); return !(this.zustand === 'weg' && !an && this.licht === 0);
  }
}
globalThis.AuroraVersteck = AuroraVersteck;

// == Der Stammplatz =============================================================================================================
// Unten in der Mitte, knapp über der Taskleiste, ist sie daheim. Dort ruht sie, hört zu, denkt und spricht. Nur zum Zeigen, Klicken und Erklären fliegt sie los.
// Daheim bleibt ein kleiner Tropfen von ihr liegen: Man sieht immer, wohin sie zurückkommt, und bei der Heimkehr verschmelzen die beiden wieder.
//   const h = new AuroraHeim({ morph, versteck, breite, hoehe, boden, gr, platz, neuerPlatz, bewege, ebene })
//     boden  Oberkante der Taskleiste in Pixeln (ohne Taskleiste: hoehe)      platz  gemerkter Ort aus neuerPlatz, sonst null: unten in der Mitte      neuerPlatz(platz)  sie wohnt jetzt woanders, bitte merken
//     bewege(x, y)  setzt die Figur an ihren Ort (Mitte), sonst tut es ein transform am Element      ebene  Element über den ganzen Bildschirm für den kleinen Tropfen, sonst neben der Figur
//   h.hin(x, y)  fliegt dorthin (Mitte der Figur)      h.heim(nach = .5)  kehrt so viele Sekunden nach der Ankunft heim, ein neues hin() hebt es auf: Zwischen zwei Klicks fliegt sie nicht jedes Mal zurück      h.vollbild = true  verschwindet unten in der Kante, false: ist wieder da
//   h.mass(breite, hoehe, boden)  Bildschirm geändert      h.pack(x, y), h.zieh(x, y), h.los()  der Platz wird verschoben      h.setze(x, y)  ohne Flug
//   h.schritt(dt)  je Bild, vor morph.rechne(dt); gibt zurück, ob sich etwas bewegt      h.zustand  daheim | ab | flug | dort | rueck | weg | hand      h.x, h.y      h.ruhig  nur überblenden      h.art  welche Bewegung: bogen (voreingestellt) | tropfen | strom
// Eine Bewegung ist { ab(f), rueck(f) }: Sie bekommt die Strecke und gibt { dauer, bild(t, dt, m) -> { x, y, nest, hals, gross, zug } } zurück. nest: Grösse des Tropfens daheim (1 üblich, 4.9 so gross wie sie), hals: wie stark er an ihr klebt, gross: ihre Grösse, zug: Schweif in Pixeln je Sekunde, sonst aus der Bewegung
const BODEN = RUND + 11, BEWEGUNG = {};
const kurve = (a, b, c, u) => (1 - u) ** 2 * a + 2 * u * (1 - u) * b + u * u * c;
// «tropfen»: Sie holt kurz Luft, schnellt los und lässt einen Tropfen daheim, die Verbindung zieht sich lang und reisst. Heim gleitet sie von oben, sinkt auf den Tropfen, und beide werden wieder eins
BEWEGUNG.tropfen = {
  ab(f) {
    const [x0, y0] = f.von, [x1, y1] = f.nach, an = f.neu ? .15 : 0, lang = klemm(.2 + f.weit / 2300, .26, .62), hoch = Math.min(f.weit * .16, 120), px = misch(x0, x1, .42), py = Math.max(Math.min(misch(y0, y1, .42) - hoch, Math.max(y0, y1)), Math.min(y0, y1, 32 * f.u)); let ab = false;
    return { dauer: an + lang + .02, bild(t, dt, m) {
      if (t < an) { const w = t / an; m.f.hoch.t = 1; m.f.hoch.v -= dt * 34 * (1 - w); return { x: x0, y: y0 + 5 * f.u * Math.sin(w * Math.PI / 2), nest: 0, hals: 1, zug: [0, 0] }; }
      if (!ab) { ab = true; if (f.neu) { m.f.hoch.v += 5.5; m.stark = .5; } } const w = klemm((t - an) / lang), s = f.neu ? 1 - (1 - w) ** 2.7 * (1 + .9 * w) : 1 - (1 - w) ** 3 * (1 + 3 * w), z = f.neu ? 0 : (t - an) * (1 - w) ** 4, tief = f.neu ? 5 * f.u * (1 - sanft(0, .2, w)) : 0; return { x: klemm(kurve(x0, px, x1, s) + f.vx * z, Math.min(30 * f.u, x0, x1), Math.max(f.breite - 30 * f.u, x0, x1)), y: klemm(kurve(y0, py, y1, s) + tief + f.vy * z, Math.min(30 * f.u, y0, y1), Math.max(f.hoehe - 30 * f.u, y0, y1)), nest: f.neu ? sanft(0, .1, w) : 1, hals: f.neu ? 1 - sanft(.12, .4, w) : 0 }; } };
  },
  rueck(f) {
    const [x0, y0] = f.von, [x1, y1] = f.nach, lang = klemm(.34 + f.weit / 1700, .42, .95), sink = .36, oben = Math.max(0, Math.min(70 * f.u, f.weit * .5, (y1 - 32 * f.u) / .55)), px = misch(x0, x1, .62), py = Math.max(Math.min(y0, y1 - oben) - Math.min(f.weit * .06, 40), Math.min(y0, 32 * f.u)); let auf = false;
    return { dauer: lang + sink + .02, bild(t, dt, m) {
      if (t < lang) { const w = t / lang, s = w * w * (3 - 2 * w), yz = y1 - oben * .55; return { x: kurve(x0, px, x1, s), y: kurve(y0, py, yz, s), nest: 1, hals: sanft(.86, 1, w) }; }
      const w = klemm((t - lang) / sink), s = 1 - Math.exp(-6 * w) * Math.cos(w * 9.5); if (!auf && w > .16) { auf = true; m.f.hoch.v -= 4.4; m.woge = 0; } return { x: x1, y: misch(y1 - oben * .55, y1, w >= 1 ? 1 : s), nest: 1 - sanft(.1, .4, w), hals: 1, zug: [0, 0] }; } };
  } };
class AuroraHeim {
  constructor(o) {
    Object.assign(this, { gr: 120, zustand: 'daheim', platz: null, t: 0, ruhig: false, art: 'bogen', _voll: false, wart: -1, flug: null, nest: 0, hals: 0, griff: null, boden: o.hoehe }, o); this.licht = document.createElement('canvas'); this.licht.style.cssText = 'position:absolute;left:0;top:0;pointer-events:none;visibility:hidden'; if (this.ebene) this.ebene.append(this.licht); else this.morph.before(this.licht); if (this.versteck && this.bewege) this.versteck.bewege = this.bewege;
    const [x, y] = this.ort(); this.setze(x, y);
  }
  get u() { return this.gr / 128; }
  ort() {   // wo daheim ist, in Pixeln. Gemerkt wird der Abstand zu den Rändern, damit es auf jedem Bildschirm stimmt
    const r = BODEN * this.u, p = this.platz, b = this.boden; if (!p) return [this.breite / 2, b - r]; const x = p.x * this.breite, y = p.unten ? b - r : p.y * b; return [klemm(x, r, this.breite - r), klemm(y, r, b - r)];
  }
  setze(x, y) { this.x = x; this.y = y; if (this.versteck) this.versteck.setze(x, y); else if (this.bewege) this.bewege(x, y); else this.morph.style.transform = `translate(${x - this.gr / 2}px,${y - this.gr / 2}px)`; }
  geh(z) { this.zustand = z; this.t = 0; }
  mass(breite, hoehe, boden = hoehe) { Object.assign(this, { breite, hoehe, boden }); if (this.versteck) Object.assign(this.versteck, { breite, hoehe, gr: this.gr }); if (this.zustand === 'daheim') this.setze(...this.ort()); this.male(); this.morph.wach(); }
  hin(x, y) {
    this.wart = -1; if (this.zustand === 'hand') return; const r = 32 * this.u; x = klemm(x, r, this.breite - r); y = klemm(y, r, this.hoehe - r); if (this.zustand === 'weg') { this.danach = [x, y]; if (this.versteck.zustand !== 'heraus') this.versteck.her(); return; }
    if (Math.hypot(x - this.x, y - this.y) < 2) { if (this.zustand !== 'daheim') { this.flug = null; this.vx = this.vy = 0; this.morph.flow(0, 0); this.nest = 1; this.hals = 0; this.setze(x, y); this.geh('dort'); } return; } if (this.ruhig) { this.flug = this.blende(x, y, 1); return this.geh('flug'); }
    const weit = Math.hypot(x - this.x, y - this.y), f = { von: [this.x, this.y], nach: [x, y], weit, heim: this.ort(), gr: this.gr, u: this.u, neu: ['daheim', 'rast'].includes(this.zustand), vx: this.vx || 0, vy: this.vy || 0, breite: this.breite, hoehe: this.hoehe, boden: this.boden, gross: this.morph.gross, nest: this.nest }; this.flug = BEWEGUNG[this.art].ab(f); this.geh(f.neu ? 'ab' : 'flug');
  }
  heim(nach = .5) { if (['ab', 'flug', 'dort'].includes(this.zustand)) this.wart = nach; }
  zurueck() { this.wart = -1; const h = this.ort(); if (this.ruhig) { this.flug = this.blende(...h, 0); return this.geh('rueck'); } this.flug = BEWEGUNG[this.art].rueck({ von: [this.x, this.y], nach: h, weit: Math.hypot(h[0] - this.x, h[1] - this.y), heim: h, gr: this.gr, u: this.u, neu: false, vx: this.vx || 0, vy: this.vy || 0, breite: this.breite, hoehe: this.hoehe, boden: this.boden, gross: this.morph.gross, nest: this.nest }); this.geh('rueck'); }
  blende(x, y, nest) { const { x: a, y: b } = this; return { dauer: .32, bild: (t, dt, m) => { m.style.opacity = t < .16 ? 1 - t / .16 : Math.min(1, (t - .16) / .15); const dort = t >= .16; return { x: dort ? x : a, y: dort ? y : b, nest, hals: 0, zug: [0, 0] }; } }; }   // ohne Bewegung: hier aus, dort ein
  get vollbild() { return this._voll; }
  set vollbild(an) { an = !!an; if (an === this._voll) return; this._voll = an; if (!an && this.zustand === 'weg') { this.danach = null; this.versteck.maus(null); this.versteck.her(); } }
  fassbar(x, y) { return ['daheim', 'dort'].includes(this.zustand) && Math.hypot(x - this.x, y - this.y) < 33 * this.u; }
  pack(x, y) { if (!this.fassbar(x, y)) return false; this.griff = { dx: this.x - x, dy: this.y - y, x, y }; this.nest = this.hals = 0; this.wart = -1; this.geh('hand'); this.morph.stoss(.35); return true; }
  zieh(x, y) { if (!this.griff) return false; this.griff.x = x; this.griff.y = y; return true; }
  los() {   // hier wohnt sie jetzt. Nahe an der Taskleiste rastet sie auf derselben Höhe ein wie sonst, nahe der Mitte genau in der Mitte
    if (!this.griff) return; this.griff = null; const r = BODEN * this.u, x = klemm(this.x, r, this.breite - r), y = klemm(this.y, r, this.boden - r), unten = this.boden - r - y < 46, mitte = Math.abs(x - this.breite / 2) < 26; this.platz = unten && mitte ? null : { x: mitte ? .5 : x / this.breite, y: y / this.boden, unten }; this.morph.flow(0, 0); this.rast = [this.x, this.y]; this.geh('rast'); if (this.neuerPlatz) this.neuerPlatz(this.platz);
  }
  schritt(dt) {
    this.t += dt; const m = this.morph, z = this.zustand, ax = this.x, ay = this.y, v = this.versteck; if (z === 'dort' && this.wart >= 0 && (this.wart -= dt) < 0) { this.zurueck(); return this.schritt(0); }
    if (z === 'weg') { v.schritt(dt); [this.x, this.y] = [v.x, v.y]; if (v.zustand === 'da') { this.nest = this.hals = 0; if (this.danach) { const d = this.danach; this.danach = null; this.geh('rast'); this.rast = [this.x, this.y]; this.hin(...d); } else { this.rast = [this.x, this.y]; this.geh('rast'); } } return true; }
    if (z === 'daheim') { if (this._voll) { if (v) { v.setze(this.x, this.y); v.weg('unten'); this.geh('weg'); return true; } } return false; }
    if (this.flug && ['ab', 'flug', 'rueck'].includes(this.zustand)) {
      const f = this.flug, b = f.bild(Math.min(this.t, f.dauer), dt, m), rueck = this.zustand === 'rueck'; this.setze(b.x, b.y); this.nest += klemm((b.nest ?? this.nest) - this.nest, -30 * dt, 30 * dt); this.hals = b.hals ?? this.hals; m.gross += klemm((b.gross ?? 1) - m.gross, -14 * dt, 14 * dt); if (dt > 0) { this.vx = (this.x - ax) / dt; this.vy = (this.y - ay) / dt; } m.flow(...(b.zug || [this.vx, this.vy]));
      if (this.t >= f.dauer) { this.flug = null; m.gross = 1; if (this.ruhig) m.style.opacity = 1; this.vx = this.vy = 0; m.flow(0, 0); if (rueck) { this.nest = this.hals = 0; this.setze(...this.ort()); this.geh('daheim'); } else { this.nest = 1; this.hals = 0; this.geh('dort'); } }
    } else if (z === 'hand') { const g = this.griff, r = 24 * this.u, k = 1 - Math.exp(-dt * 28); this.setze(misch(this.x, klemm(g.x + g.dx, r, this.breite - r), k), misch(this.y, klemm(g.y + g.dy, r, this.hoehe - r), k)); if (dt > 0) m.flow((this.x - ax) / dt, (this.y - ay) / dt); }
    else if (z === 'rast') { const h = this.ort(), w = this.ruhig ? 1 : feder(this.t, .34, .62), [a, b] = this.rast; this.setze(misch(a, h[0], w), misch(b, h[1], w)); if (this.ruhig || this.t > .6) { this.setze(...h); this.geh('daheim'); } }
    this.male(); return true;
  }
  male() {   // der Tropfen daheim: In ihrer Nähe malt sie ihn selbst mit, dann kann er mit ihr verschmelzen. Weiter weg ist er ein stehendes Bild und kostet nichts
    const m = this.morph, [hx, hy] = this.ort(), u = this.u, r = 6.2 * this.nest, x = (hx - this.x) / u, y = (hy + 0 - this.y) / u, nah = Math.abs(x) < 104 && Math.abs(y) < 86, c = this.licht; m.nest = r > .2 && nah ? { x, y, r, hals: 34 * this.hals } : null; const da = r > .2 && !nah; if (!da) { c.style.visibility = 'hidden'; return; }
    const dpr = Math.min(devicePixelRatio || 1, 4), g = 88 * u, n = Math.round(g * dpr), kenn = [n, ...m.farben.flat().map(v => Math.round(v * 24)), r.toFixed(1)].join(); if (this.kenn !== kenn) { this.kenn = kenn; c.width = c.height = n; c.style.width = c.style.height = n / dpr + 'px'; m.tropfen(c, r); } c.style.transform = `translate(${hx - g / 2}px,${hy - g / 2}px)`; c.style.visibility = 'visible';
  }
}
Object.assign(globalThis, { AuroraHeim, BEWEGUNG_AURORA: BEWEGUNG });
// == Aurora bei der Arbeit ======================================================================================================
// Sie wird zu dem, was sie gerade tut. Jede Form sagt es ohne Worte: Lichtlinie = liest, Rahmen = genau das hier, Textmarke = schreibt, Karte = fragt.
//   const a = new AuroraArbeit({ morph, heim })      a.schritt(dt)  je Bild, nach heim.schritt(dt)      alle Orte in Pixeln: { x, y, w, h } links oben
//   await a.liest(feld, { dauer, bis })   sie fliegt hin und fährt als Lichtlinie darüber. bis: dort hält sie an (y in Pixeln)
//   await a.rahmt(feld)                   die Linie oder die Perle schliesst sich um genau diese Stelle
//   await a.traegt(feld, nach, bewege)    sie nimmt es im Rahmen mit: bewege(x, y) schiebt das Ding selbst
//   await a.schreibt(x, y, h)             Textmarke. a.marke(x, y) führt sie dem Text nach
//   await a.fragt(feld, offen)            zu Hause öffnet sich die Perle zur Karte: offen(0..1) blendet den Inhalt ein      await a.antwort(ja, offen)  und wieder zu
//   await a.los()                         sie lässt los und fliegt heim
class AuroraArbeit {
  constructor({ morph, heim }) { Object.assign(this, { morph, heim, schlange: null, nr: 0, was: '', mx: 0, my: 0, mt: 9 }); }
  get u() { return this.heim.gr / 128; }
  // Ein Schritt nach dem anderen. Kommt etwas Neues, hört das Alte auf und sein Versprechen wird false
  tu(schritte) { if (this.schlange) this.schlange.fertig(false); return new Promise(fertig => { this.schlange = { schritte, i: 0, t: -1, fertig }; this.morph.wach(); }); }
  halt() { if (this.schlange) this.schlange.fertig(false); this.schlange = null; }
  schritt(dt) {
    const s = this.schlange; if (this.was === 'marke' && !s) { const h = this.heim; if (h.zustand === 'dort') { const k = 1 - Math.exp(-dt * 34); h.setze(h.x + (this.mx - h.x) * k, h.y + (this.my - h.y) * k); } }
    if (!s) return false; let neu = s.t < 0; if (neu) s.t = 0; else s.t += dt; const a = s.schritte[s.i]; if (neu && a.los) a.los(); const ende = a.bis ? a.bis() : s.t >= a.dauer, u = a.dauer ? Math.min(1, s.t / a.dauer) : 1; if (a.bild) a.bild(u, s.t, dt);
    if (ende && this.schlange === s) { if (a.ende) a.ende(); s.i++; s.t = -1; if (s.i >= s.schritte.length) { this.schlange = null; s.fertig(true); } } return true;
  }
  flug(x, y) { const h = this.heim; return { los: () => { h.wart = -1; h.hin(x, y); }, bis: () => h.zustand === 'dort' }; }
  liest(f, { dauer = klemm(f.h / 240, .7, 2.6), bis = null, zieht = 'runter' } = {}) {
    const m = this.morph, h = this.heim, quer = zieht === 'rechts', x = quer ? f.x : f.x + f.w / 2, y = quer ? f.y + f.h / 2 : f.y, ziel = bis === null ? 1 : klemm(quer ? (bis - f.x) / f.w : (bis - f.y) / f.h); this.was = 'linie';
    return this.tu([{ ...this.flug(x, y), ende: () => m.form('linie', quer ? { b: 0, h: f.h, zieht } : { b: f.w, h: 0, zieht }) }, { dauer: .24, ende: () => { m.feg = 1; } },
      { dauer: dauer * ziel, bild: u => { const s = ziel * (u < .12 ? u * u / .24 : u > .88 && bis !== null ? .94 - (1 - u) ** 2 / .24 - .06 + .12 - .06 : u - .06) / (bis !== null ? .88 : .94); h.setze(quer ? x + f.w * Math.min(s, ziel) : x, quer ? y : y + f.h * Math.min(s, ziel)); }, ende: () => { m.feg = 0; } }]);
  }
  rahmt(f, { luft = 7, r = 11 } = {}) {
    const m = this.morph, h = this.heim, x = f.x + f.w / 2, y = f.y + f.h / 2, form = () => m.form('rahmen', { b: f.w + 2 * luft, h: f.h + 2 * luft, r }), nah = h.zustand === 'dort' && m.werk; this.was = 'rahmen'; let ax, ay;
    return this.tu(nah ? [{ dauer: .34, los: () => { ax = h.x; ay = h.y; m.feg = 0; form(); }, bild: u => { const s = 1 - (1 - u) ** 3; h.setze(ax + (x - ax) * s, ay + (y - ay) * s); } }, { dauer: .2 }] : [{ ...this.flug(x, y), ende: form }, { dauer: .42 }]);
  }
  traegt(f, nach, bewege) {   // sie hebt es an, trägt es in ruhigem Bogen hinüber und setzt es ab
    const h = this.heim, m = this.morph, x0 = f.x + f.w / 2, y0 = f.y + f.h / 2, x1 = nach.x, y1 = nach.y, weit = Math.hypot(x1 - x0, y1 - y0), hoch = Math.min(weit * .16, 70);
    return this.tu([{ dauer: klemm(.35 + weit / 1300, .45, 1), bild: u => { const s = u * u * (3 - 2 * u), x = x0 + (x1 - x0) * s, y = y0 + (y1 - y0) * s - hoch * Math.sin(Math.PI * s); h.setze(x, y); bewege(x - f.w / 2, y - f.h / 2, s); } }, { dauer: .12, los: () => m.stoss(.6) }]);
  }
  schreibt(x, y, hoch = 18) { const m = this.morph; this.mx = x; this.my = y; this.was = 'marke'; return this.tu([{ ...this.flug(x, y), ende: () => m.form('marke', { h: hoch }) }, { dauer: .22 }]); }
  marke(x, y) { this.mx = x; this.my = y; this.morph.wach(); }
  fragt(f, offen = () => {}) {
    const h = this.heim, m = this.morph, x = f.x + f.w / 2, y = f.y + f.h / 2; let ax, ay; this.was = 'karte'; const auf = { dauer: .5, los: () => { ax = h.x; ay = h.y; if (h.zustand === 'daheim') { h.geh('dort'); h.nest = 0; } h.wart = -1; m.form('karte', { b: f.w, h: f.h, r: f.r ?? 16 }); }, bild: u => { const s = 1 - (1 - u) ** 3.2; h.nest = Math.max(h.nest, sanft(.12, .5, u)); h.hals = 1 - sanft(.1, .5, u); h.setze(ax + (x - ax) * s, ay + (y - ay) * s); offen(sanft(.5, 1, u)); }, ende: () => { h.nest = 1; h.hals = 0; } };
    return this.tu([{ dauer: .26, los: () => { m.farbe = 'gelb'; m.zustand = 'confirm'; } }, auf]);
  }
  antwort(ja, offen = () => {}) {
    const h = this.heim, m = this.morph, [x, y] = h.ort(); let ax, ay; this.was = '';
    return this.tu([{ dauer: .13, bild: u => offen(1 - u) }, { dauer: .46, los: () => { ax = h.x; ay = h.y; m.form(''); m.farbe = 'mint'; m.zustand = 'idle'; m.fertig = 9; }, bild: u => { const s = u < .5 ? 4 * u ** 3 : 1 - (2 - 2 * u) ** 3 / 2; h.nest = 1 - sanft(.55, .95, u); h.hals = sanft(.4, .8, u); h.setze(ax + (x - ax) * s, ay + (y - ay) * s); }, ende: () => { h.nest = h.hals = 0; h.setze(x, y); h.geh('daheim'); h.male(); if (ja) m.fertig = 0; m.stoss(.7); } }, { dauer: .3 }]);
  }
  los() { const h = this.heim, m = this.morph; this.was = ''; return this.tu([{ dauer: .16, los: () => { m.feg = 0; m.form(''); } }, { los: () => { if (h.zustand === 'dort') { h.wart = 0; } }, bis: () => h.zustand === 'daheim' }]); }
}
globalThis.AuroraArbeit = AuroraArbeit;
})();

// == Zwei weitere Bewegungen für AuroraHeim ==
// «bogen»: ein echter Sprung mit Gewicht. Sie duckt sich, federt ab, fliegt einen hohen, runden Bogen und taucht am Ziel weich ein wie ein Ball ins Wasser.
// Heim geht es in einem ruhigeren Bogen: Sie fällt von oben auf ihren Tropfen, nimmt ihn auf und federt zweimal immer kleiner nach.
(() => {
const klemm = (x, a = 0, b = 1) => Math.min(Math.max(x, a), b), misch = (a, b, u) => a + (b - a) * u, sanft = (a, b, x) => { const u = klemm((x - a) / (b - a)); return u * u * (3 - 2 * u); };
const anlauf = u => u * u * u * (1 - u / 2);   // Weg, während das Tempo weich von 0 auf 1 steigt
const rollen = (w, a, b) => { w = klemm(w); const n = 1 - (a + b) / 2; return w > 1 - b ? 1 - b * anlauf((1 - w) / b) / n : (w < a ? a * anlauf(w / a) : w - a / 2) / n; };   // gleichmässig quer, auf dem Stück a weich anziehend, auf dem Stück b weich ausrollend
const schub = (t, r) => t < r ? r * anlauf(t / r) : t - r / 2;   // die Zeit auf der Bahn: Der Absprung braucht r Sekunden bis zum vollen Tempo
const nachgeben = (v, t, e) => t < e ? v * t * (1 - t / e) ** 3 : 0;   // mit Tempo v hinein, weich gebremst, nach e Sekunden genau zurück
// Der Wurf: auf Pixel hoch, ab Pixel hinunter, in T Sekunden. Oben steht sie fast still, die Schwere ist auf beiden Seiten gleich, unten kommt sie höchstens mit Tempo ve an
function wurf(auf, ab, T, ve) {
  const q = d => Math.min(2, ve * d / ab); let tu = auf < .01 ? 0 : T; if (auf >= .01 && ab >= .01) { let a = 0, b = T; for (let i = 0; i < 30; i++) { tu = (a + b) / 2; const d = T - tu; if (auf / tu ** 2 > (3 - q(d)) * ab / d ** 2) a = tu; else b = tu; } }
  const td = T - tu, k = ab < .01 ? 0 : q(td); return { hin: tu / T, ende: ab < .01 ? 0 : k * ab / td, y: t => { if (t < tu) return -auf * (1 - (1 - t / tu) ** 2); const s = td > 0 ? klemm((t - tu) / td) : 1; return -auf + ab * ((3 - k) * s * s + (k - 2) * s ** 3); } };
}
// Wo sie sein darf: nie aus dem Bild, unten nie tiefer als ein kleines Stück unter daheim. Liegt das Ziel selbst dort, gilt das Ziel
function raum(f) {
  const r = 22 * f.u, [x0, y0] = f.von, [x1, y1] = f.nach, b = f.breite ?? globalThis.innerWidth ?? 1e9, hoch = globalThis.innerHeight ?? 0, u = f.boden ? f.boden - 31 * f.u : hoch - f.heim[1] > 60 + 90 * f.u ? hoch - 48 - 31 * f.u : f.heim[1] + 9 * f.u;   // ohne f.boden: Wohnt sie unten, zählt ihr Platz, wohnt sie weiter oben, eine übliche Taskleiste von 48 Pixeln
  return { l: Math.min(r, x0, x1), r: Math.max(b - r, x0, x1), o: Math.min(r, y0, y1), u: Math.max(u, y0, y1), unten: u };
}
// Kommt sie schon im Flug, läuft ihr altes Tempo weich in die neue Bahn aus. Wie lange das dauern darf, sagt für jede Richtung einzeln der Platz bis zum Rand
function auslauf(f, bahn, R, lang) {
  const achse = (k, v, von, bis) => { let e = Math.min(.3, lang); const passt = () => { for (let i = 1; i <= 40; i++) { const t = e * i / 40, w = bahn(t)[k] + nachgeben(v, t, e); if (w < von || w > bis) return false; } return true; }; for (let i = 0; i < 9 && !passt(); i++) e *= .72; return t => klemm(bahn(t)[k] + nachgeben(v, t, e), von, bis); };
  const x = achse(0, f.vx, R.l, R.r), y = achse(1, f.vy, R.o, R.u); return t => [x(t), y(t)];
}
// Ihre Form folgt weich einem Ziel, bei jeder Bildrate stabil. hoch: Höhe zu Breite, neig: Neigung
function forme(m, dt, hoch, neig, w = 38) {
  const zu = (f, ruhe, ziel) => { const k0 = f.w * f.w, K = w * w - k0, D = 2 * w - 2 * f.d * f.w; f.v = (f.v + dt * K * (ziel + k0 / K * (ziel - ruhe) - f.x)) / (1 + dt * D + dt * dt * K); }; if (hoch !== null) zu(m.f.hoch, 1, hoch); zu(m.f.neig, 0, neig);
}
// Der Kern zeigt bei der Heimkehr zuerst ein Bild mit t = 0. Damit sie da nicht stockt, zählt bild() dieses Bild schon mit (plus)
// Im Flug streckt sie sich ein wenig in Flugrichtung und dreht sich so mit der Bahn: s mal so lang, um dasselbe schmaler
function strecke(vx, vy, s) { const v = Math.hypot(vx, vy); if (v < 1) return [1, 0]; const x = vx / v, y = vy / v, a = s * s, b = 1 / a; return [Math.sqrt(a * y * y + b * x * x), -(a - b) * x * y]; }
const schweif = (vx, vy, k) => { const v = Math.hypot(vx, vy), z = v > 1 ? k * 820 * Math.tanh(v / 1300) / v : 0; return [vx * z, vy * z]; };   // ein kurzer, weicher Schein hinter ihr, nie eine Spitze
const nahe = (f, x, y) => Math.hypot(x - f.heim[0], y - f.heim[1]) / f.u;
function tropfen(m, f) { const n = m.nest; return n ? [n.r / 6.2, n.hals / 34] : [nahe(f, ...f.von) < 80 ? 0 : 1, 0]; }   // so gross ist der Tropfen daheim gerade

BEWEGUNG_AURORA.bogen = {
  ab(f) {
    const u = f.u, [x0, y0] = f.von, [x1, y1] = f.nach, dx = x1 - x0, R = raum(f), ruht = Math.hypot(f.vx, f.vy) < 40, k = Math.sqrt(klemm((f.weit - 60) / 1100));
    const duck = ruht ? misch(.075, .1, k) : 0, r = ruht ? .065 : .09, T = misch(.18, .4, k), aus = misch(.13, .19, k), dauer = duck + T + aus, bahnT = T - r / 2;
    const top = Math.min(y0, y1), h = Math.min(klemm(20 * u + .23 * Math.abs(dx) - .05 * Math.abs(y1 - y0), 18 * u, 270) * (ruht ? 1 : .6), Math.max(0, top - 36 * u)), sink = klemm(R.unten - y1, 0, 7 * u), w = wurf(y0 - top + h, y1 - top + h, bahnT, sink / (.1055 * aus));
    const tief = klemm(R.unten - y0, 0, 5.5 * u), quer = bahnT + aus * .12, an = .45 * w.hin * klemm(1.4 * (y0 - top + h) / (Math.abs(dx) + 1)), bahn = t => { const s = schub(t, r); return [x0 + dx * rollen(s / quer, an, misch(.66, .44, w.hin)), t < T ? y0 + w.y(s) : y1 + nachgeben(w.ende, t - T, aus)]; }, ort = ruht ? bahn : auslauf(f, bahn, R, T + aus);
    let start = null, vor = [x0, y0], auf = false, plus = 0;
    return { dauer, bild(t, dt, m) {
      if (!start && t < dt / 2) plus = dt; t += plus; start ||= f.neu ? [0, 1] : tropfen(m, f); const ende = t >= dauer, s = t - duck; let x, y; if (ende) [x, y] = f.nach; else { [x, y] = s > 0 ? ort(s) : [x0, y0]; if (ruht) y += tief * (sanft(0, duck, t) - sanft(0, .07, s)); }
      const vx = dt > 0 ? (x - vor[0]) / dt : 0, vy = dt > 0 ? (y - vor[1]) / dt : 0, v = Math.hypot(vx, vy); vor = [x, y];
      if (s < 0) forme(m, dt, .81, 0, 42); else if (s < T) { const [a, b] = strecke(vx, vy, 1 + .1 * Math.tanh(v / 1100) + (ruht ? .06 * (1 - sanft(.04, .13, s)) : 0)); forme(m, dt, a, b); } else { if (!auf) { auf = true; m.f.hoch.v -= 3.4 * klemm(w.ende / 400, .35, 1); } forme(m, dt, null, 0); }
      const d = nahe(f, x, y), los = 1 - sanft(.5, .92, t / dauer), z = 1 - sanft(T * .8, dauer - duck, s);
      return { x, y, nest: f.neu ? sanft(0, duck, t) : misch(start[0], 1, sanft(0, .12, t)), hals: (f.neu ? 1 - sanft(48, 104, d) : start[1] * (1 - sanft(0, .12, t))) * los, zug: s > 0 ? schweif(vx, vy, z) : [0, 0] }; } };
  },
  rueck(f) {
    const u = f.u, [x0, y0] = f.von, [x1, y1] = f.nach, dx = x1 - x0, R = raum(f), ruht = Math.hypot(f.vx, f.vy) < 40, k = Math.sqrt(klemm(f.weit / 1300)), r = ruht ? .12 : .1, T = misch(.46, .69, k), bahnT = T - r / 2;
    const top = Math.max(Math.min(y0, y1 - Math.min(34 * u + .3 * f.weit, 58 * u)) - klemm(8 * u + .1 * Math.abs(dx), 8 * u, 110), Math.min(36 * u, y0, y1)), w = wurf(y0 - top, y1 - top, bahnT, 620 * u), bahn = t => { const s = schub(t, r); return [x0 + dx * rollen(s / bahnT / .94, 0, .6), y0 + w.y(s)]; }, ort = ruht ? bahn : auslauf(f, bahn, R, T);
    // Nach dem Aufsetzen: einfedern, hüpfen, einfedern, kleiner hüpfen, ausklingen. Jede Phase beginnt mit dem Tempo, mit dem die letzte endet
    const O = 50, D = .26, c = Math.PI / O, g = 2400 * u, P = []; let v = w.ende, t0 = T; for (let i = 0; i < 2; i++) { const a = v, b = a * Math.exp(-D * Math.PI); P.push({ von: t0, bis: t0 += c, y: s => a / O * Math.exp(-D * O * s) * Math.sin(O * s), druck: .22 * a / (620 * u) }, { von: t0, bis: t0 += 2 * b / g, y: s => -b * s + g / 2 * s * s }); v = b; }
    P.push({ von: t0, bis: t0 += .13, y: s => nachgeben(v, s, .13) }); const dauer = t0;
    let start = null, vor = [x0, y0], auf = false, plus = 0;
    return { dauer, bild(t, dt, m) {
      if (!start && t < dt / 2) plus = dt; t += plus; start ||= tropfen(m, f); let x, y, p = null; if (t >= dauer) [x, y] = f.nach; else if (t < T) [x, y] = ort(t); else { p = P.find(p => t < p.bis) || P[4]; x = x1; y = y1 + p.y(t - p.von); }
      const vx = dt > 0 ? (x - vor[0]) / dt : 0, vy = dt > 0 ? (y - vor[1]) / dt : 0, tempo = Math.hypot(vx, vy); vor = [x, y];
      if (t < T) { const [a, b] = strecke(vx, vy, 1 + .08 * Math.tanh(tempo / 900)); forme(m, dt, a - (ruht ? .07 * sanft(0, .05, t) * (1 - sanft(.05, .14, t)) : 0), b, 34); }
      else { if (!auf && t >= P[1].von && m.f.hoch.x > .95) { auf = true; m.woge = 0; } forme(m, dt, p && p.druck ? 1 - p.druck * Math.sin(Math.PI * (t - p.von) / c) : null, 0, 75); }   // der Ring läuft hinaus, sobald sie wieder rund ist
      const d = nahe(f, x, y), z = 1 - sanft(T * .8, T, t); return { x, y, nest: misch(start[0], 1, sanft(0, .12, t)) * (1 - sanft(T, T + .1, t)), hals: Math.max(start[1] * (1 - sanft(0, .12, t)), sanft(108, 62, d) * sanft(0, .2, t)), zug: t < T ? schweif(vx, vy, z) : [0, 0] }; } };
  } };
})();

// Bewegung «strom»: Sie giesst sich aus und wieder zusammen. Nach aurora.js laden, dann h.art = 'strom'.
// Abflug: Ihr Licht tritt als Tropfen aus der Perle, die Perle daheim läuft dabei leer, bis nur ihr kleiner Tropfen bleibt. Unterwegs ist sie Kopf und Schweif, am Ziel fliesst der Schweif in sie zurück und sie ist wieder ganz.
// Heimkehr: Sie wird schmal, strömt von oben in ihren Tropfen, er füllt sich zur Perle und federt einmal leise nach.
// Die Menge bleibt erhalten: Perle daheim + Kopf + Schweif zielen immer auf 1 (Fläche, 1 ist die ganze Perle). Die Grössen folgen dem Ort und dem Schweif, leicht gedämpft. Darum springt nichts, auch nicht bei einem neuen Ziel. Bei schnellen Wechseln weicht die Summe für wenige Bilder ab.
// Neues Ziel im Flug: Die alte Bahn läuft weiter und geht weich in die neue über. Beide liegen im Bild, also auch jede Mischung davon.
(() => {
const RUND = 30.5, REST = (6.2 / RUND) ** 2, klemm = (x, a = 0, b = 1) => Math.min(Math.max(x, a), b), misch = (a, b, u) => a + (b - a) * u, sanft = (a, b, x) => { const u = klemm((x - a) / (b - a)); return u * u * (3 - 2 * u); }, weich = u => { u = klemm(u); return u * u * u * (u * (6 * u - 15) + 10); };
const MERK = new WeakMap();   // je Figur die letzte Bahn und wo sie zuletzt war

// Bahn aus vier Punkten, nach Weglänge abgefahren: So stimmt das Tempo überall. Sie bleibt immer innerhalb der vier Punkte
function bahn(P) {
  const N = 40, ort = u => { const v = 1 - u, a = v * v * v, b = 3 * v * v * u, c = 3 * v * u * u, d = u * u * u; return [0, 1].map(k => a * P[0][k] + b * P[1][k] + c * P[2][k] + d * P[3][k]); }, L = [0]; let q = P[0]; for (let i = 1; i <= N; i++) { const p = ort(i / N); L.push(L[i - 1] + Math.hypot(p[0] - q[0], p[1] - q[1])); q = p; }
  return s => { const z = klemm(s) * L[N]; let i = 1; while (i < N && L[i] < z) i++; const l = L[i] - L[i - 1]; return ort((i - 1 + (l > 1e-6 ? klemm((z - L[i - 1]) / l) : 1)) / N); };
}
// Fläche von Kreis 1 (Radius a) und Kreis 2 (Radius b) zusammen, Abstand d, in Perlen
function beide(a, b, d) {
  if (d >= a + b) return a * a + b * b; if (d <= Math.abs(a - b)) return Math.max(a, b) ** 2; const x = (d * d + a * a - b * b) / (2 * d), y = d - x, h = Math.sqrt(Math.max(a * a - x * x, 0));
  return a * a + b * b - (a * a * Math.acos(klemm(x / a, -1)) + b * b * Math.acos(klemm(y / b, -1)) - d * h) / Math.PI;
}
const SCHWEIF = l => sanft(24, 60, l), breite = .01086, kern = .445;   // Fläche des Schweifs bei Kopf g und Länge l (Einheiten): SCHWEIF * (breite * g * l - kern * g * g)
// d Abstand von daheim, l Länge des Schweifs, weit bis wo daheim alles ausgelaufen ist (Einheiten), voll: 0 Daheim spielt nicht mit, 1 ganz
const leer = (d, weit) => sanft(.06, 1, d / weit);
function kopf(d, l, weit, voll) {   // so gross ist der Kopf, damit er mit dem Schweif zusammen die ganze Perle ist. Nahe daheim ist er kleiner, der Rest liegt noch dort
  const s = SCHWEIF(l), a = 1 - kern * s, b = breite * l * s, frei = Math.min((Math.sqrt(b * b + 4 * a) - b) / (2 * a), 1), innen = 1 - d / RUND, e = leer(d, weit), aus = Math.sqrt(misch(.34, frei * frei, e * e)), q = innen - aus;
  return misch(frei, Math.min(1, q > .12 ? innen : q < -.12 ? aus : aus + (q + .12) ** 2 / .48), voll);   // in der Perle drin sieht man ihn nicht, dort ist er so gross, wie er hineinpasst
}
function daheim(d, l, weit, voll, g) {   // was dann noch daheim liegt: Alles zusammen gibt immer eine ganze Perle
  if (voll < .001) return { n: REST, k: 0 }; const s = SCHWEIF(l), e = leer(d, weit), soll = 1 + REST * e - Math.max(0, s * (breite * g * l - kern * g * g)) * sanft(12, 48, d); let u = 0, o = 1; for (let i = 0; i < 16; i++) { const r = (u + o) / 2; if (beide(r, g, d / RUND) < soll) u = r; else o = r; }
  return { n: misch(REST, Math.max(REST, misch(((u + o) / 2) ** 2, REST, sanft(.75, 1, e))), voll), k: voll * .62 * sanft(8, 24, d) * (1 - sanft(.55, .95, e)) };
}
function flug(f, heim) {
  const [x0, y0] = f.von, [x1, y1] = f.nach, u = f.u, dx = x1 - x0, dy = y1 - y0, quer = Math.abs(dx), rand = 22 * u, oben = y => Math.max(y, Math.min(rand, y0, y1)), hebt = Math.min(quer * .2, 130), fern = (f.weit / 1800) ** .6;
  const ort = bahn(heim ? [f.von, [x0 + dx * .4, oben(y0 + dy * .06 - hebt * .75)], [x1, oben(y1 - Math.max(0, dy) * .5 - hebt)], f.nach] : [f.von, [x0 + dx * .06, oben(y0 + Math.min(dy, 0) * .55 - hebt)], [x0 + dx * .62, oben(y1 - hebt * .45)], f.nach]);
  const lang = heim ? Math.min(.42 + .34 * fern, .8) : Math.min(.31 + .33 * fern, .64), nah = Math.hypot(x0 - f.heim[0], y0 - f.heim[1]) / u, ziel = Math.hypot(x1 - f.heim[0], y1 - f.heim[1]) / u;
  const lauf = w => { const q = w * w; return misch(q * (6 - 8 * w + 3 * q), q * w * (20 - 45 * w + 36 * q - 10 * q * w), heim ? 1 : Math.min(.35 + fern, 1)); };   // rasch los, weich an. Weite Wege beginnen ruhiger, damit man das Ausfliessen sieht
  return { lang, nah, ziel, lage(t) { const w = klemm(t / lang), [x, y] = ort(lauf(w)); return { x, y, weit: this.weit, voll: this.voll, eng: heim ? .1 * sanft(0, .11, t) * (1 - sanft(.16, .34, t)) * sanft(20, 60, nah) : 0, ganz: Math.max(heim ? 0 : sanft(.8, 1, w), nah < 40 ? 0 : 1 - sanft(0, .12, t)), fahne: 1 - (heim ? 0 : sanft(.5, .84, w)) }; } };   // eng: vor der Heimkehr zieht sie sich kurz zusammen
}
function strom(f, heim) {
  const F = flug(f, heim), nach = heim ? .24 : 0; let alt = null, von = 0, frisch = true, stiess = -1, vor = 0, gg = -1, nn = -1, alt0 = null, zx = 0, zy = 0; const ueber = Math.min(.26, F.lang * .7);
  F.weit = klemm(.94 * (heim ? F.nah : F.ziel), 4, 112); F.voll = +heim;
  const lage = t => { const n = F.lage(t); if (!alt || t >= ueber) { alt = null; return n; } const a = alt(von + t), b = weich(t / ueber), z = {}; for (const k in n) z[k] = misch(a[k], n[k], b); return z; };
  return { dauer: F.lang + nach, bild(t, dt, m) {
    if (frisch) {
      frisch = false; if (!t) vor = dt;   // aus heim() mitten im Flug kommt das erste Bild mit t = 0: Ohne das stünde sie ein Bild lang still
      const v = MERK.get(m), passt = !!v && Math.hypot(v.x - f.von[0], v.y - f.von[1]) < .5, tempo = Math.hypot(f.vx, f.vy); if (!heim) F.voll = +(F.nah < 3 || passt && F.nah < 112 && v.n > REST * 1.6);
      alt0 = passt ? v : { gg: m.gross, n: REST }; if (passt) ({ zx, zy } = v); if (passt && v.t < v.lang) { alt = v.lage; von = v.t; } else if (tempo > 90) { const r = 22 * f.u; alt = t => { const s = .045 * (1 - Math.exp(-t / .045)); return { x: Math.max(f.von[0] + f.vx * s, r), y: klemm(f.von[1] + f.vy * s, r, Math.max(f.heim[1], f.von[1], f.nach[1])), weit: F.weit, voll: F.voll, eng: 0, ganz: 0, fahne: 1 }; }; }
    }
    t += vor; const l = Math.hypot(m.f.mx.x, m.f.my.x) * 128; const { x, y, weit, voll, eng, ganz, fahne } = lage(t), d = Math.hypot(x - f.heim[0], y - f.heim[1]) / f.u; const ziel = kopf(d, l, weit, voll); gg = gg < 0 ? (alt ? alt0.gg : ziel) : gg + (ziel - gg) * (1 - Math.exp(-dt * 45)); let g = misch(gg, 1, ganz), { n, k } = daheim(d, l, weit, voll, g); g *= 1 - eng; nn = nn < 0 ? (alt ? Math.sqrt(alt0.n) : Math.sqrt(n)) : nn + (Math.sqrt(n) - nn) * (1 - Math.exp(-dt * 60)); n = nn * nn; if (!heim) n = misch(n, REST, ganz * +(t > F.lang * .5));
    if (heim && stiess < 0 && !alt && d < 1.6 && t > F.lang * .5) { stiess = t; m.f.hoch.v -= 1.6; }
    if (heim && stiess >= 0) { const w = sanft(0, .07, t - stiess); g = misch(g, 1, w); n *= 1 - w; }
    MERK.set(m, { x, y, t, n, gg, zx, zy, lang: F.lang + nach, lage }); const vx = dt > 0 && this.x !== undefined ? (x - this.x) / dt : f.vx, vy = dt > 0 && this.y !== undefined ? (y - this.y) / dt : f.vy; this.x = x; this.y = y;
    const v = Math.hypot(vx, vy), s = 2.2 * sanft(heim ? 250 : 120, heim ? 1000 : 750, v) * misch(1, sanft(56, 160, d), heim ? 1 : 0) * fahne;   // langsam: gar kein Schweif, sonst wäre er nur ein Zacken
    zx += (vx * s - zx) * (1 - Math.exp(-dt * 34)); zy += (vy * s - zy) * (1 - Math.exp(-dt * 34));
    return { x, y, nest: Math.sqrt(n / REST), hals: k, gross: g, zug: [zx, zy] };
  } };
}
BEWEGUNG_AURORA.strom = { ab: f => strom(f, false), rueck: f => strom(f, true) };
})();
