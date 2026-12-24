// Morph als Flüssigkeit: derselbe Tropfen mit denselben Zuständen wie in dirigent-blob.js, aber sein Körper ist flüssig.
// Er bleibt fast immer Tropfen. Er zeigt Veränderungen durch Bewegung: Er zieht sich zur Linie und fliegt eine Bahn (geste), dreht sich beim langen Denken, und im schnellen Flug wird er zum Strich.
//   zustand  idle | listening | thinking | speaking | confirm | stopped | error     level  0..1 Lautstärke     stufe  0..5, wie gründlich er denkt
//   geste(name)  zur Linie werden und eine Bahn fliegen (BAHN)     dreheDich()  ein Purzelbaum     farbe  Name aus FARBEN     fliesst  Farben ziehen langsam durch ihn (persistent)
//   licht  ein Zeichen aus Licht im Glas: frage | mond | nichts
//   flow(vx, vy)  Flug in Pixeln je Sekunde     zeige(x, y)  eine Spitze dorthin (Pixel ab der Mitte)            helfer  0..4 kleine Tropfen, die sich abschnüren
// So geht es: Jeder Umriss ist ein Bild aus Abstand und Wölbung. Zwischen zwei Bildern wird überblendet, das fliesst von selbst. Dazu schwingt der Körper wie
// ein echter Tropfen (vier Eigenschwingungen), staucht und streckt sich. Gezeichnet auf der Grafikkarte (WebGL 2). Steht alles still, rechnet nichts.
const RASTER = 200, FELD = 144, KANTE = -8, BREIT = 256, HOCH = 214, TAU = Math.PI * 2, BODEN = 93;
const FARBEN = {  // Licht, helles Licht: eine Farbe, eine Aussage, wie bisher
  mint: [[.247, .89, .8], [.81, 1, .97]], gelb: [[1, .72, .25], [1, .93, .75]], rot: [[1, .33, .35], [1, .82, .8]], grau: [[.36, .42, .5], [.82, .87, .93]],
  violett: [[.62, .47, 1], [.93, .89, 1]], gold: [[.98, .74, .24], [1, .93, .72]], mond: [[.5, .62, .88], [.87, .91, 1]],
  tief: [[.1, .6, .96], [.7, .92, 1]],  // er denkt gründlicher als sonst: dasselbe Licht, nur tiefer
};
const sanft1 = (a, b, x) => { const u = Math.min(Math.max((x - a) / (b - a), 0), 1); return u * u * (3 - 2 * u); }, misch = (a, b, u) => a + (b - a) * u;
// Bahnen für die kurzen Gesten: Er zieht sich zur Linie und fliegt sie entlang. halt: dort bleibt die Linie kurz liegen (Anfang und Ende als Punktnummer)
const acht = Array.from({ length: 97 }, (_, i) => { const w = i / 96 * 2 * TAU; return [64 + 60 * Math.sin(w), 62 - 29 * Math.sin(2 * w)]; });
const bogen = Array.from({ length: 21 }, (_, i) => { const w = (-62 - i * 11.8) * Math.PI / 180; return [70 + 35 * Math.cos(w), 63 + 35 * Math.sin(w)]; });
const BAHN = {
  unendlich: { punkte: acht, lang: 215, s: 3, dick: u => .7 + 6.3 * u ** .7 },
  haken: { punkte: [[64, 62], [50, 38, 16], [26, 42, 14], [31, 66, 6], [54, 90, 3], [101, 36, 6], [104, 20, 9], [84, 18, 14], [64, 62]], halt: [3, 5], s: 1.45, dick: u => 5.4 + 1.8 * Math.sin(Math.PI * u) },
  mappe: { punkte: [[64, 64], [46, 95, 3], [23, 95, 5], [23, 36, 5], [47, 36, 5], [56, 46, 5], [105, 46, 5], [105, 95, 5], [46, 95, 3], [64, 64]], halt: [1, 8], s: 1.8, dick: () => 4.4 },
  mond: { punkte: [[64, 62], [76, 40], ...bogen, [80, 80], [64, 62]], halt: [2, 22], s: 1.6, dick: u => 1.2 + 8.6 * Math.sin(Math.PI * u) ** .8 },
  zwei: { s: 1.9 },  // er teilt sich, die zwei Tropfen drehen sich umeinander und finden sich wieder
};
for (const b of Object.values(BAHN)) if (b.punkte) {  // Ecken abrunden (dritte Zahl: wie weit), danach in gleich langen Schritten
  const P = b.punkte, dicht = [], nr = []; P.forEach((p, i) => {
    const vor = P[i - 1], nach = P[i + 1]; if (!vor || !nach || !p[2]) { nr.push(dicht.length); dicht.push(p); return; }
    const zu = q => { const l = Math.hypot(q[0] - p[0], q[1] - p[1]), r = Math.min(p[2], l / 2) / l; return [p[0] + (q[0] - p[0]) * r, p[1] + (q[1] - p[1]) * r]; }, a = zu(vor), c = zu(nach);
    for (let k = 0; k <= 8; k++) { const u = k / 8; if (k === 4) nr.push(dicht.length); dicht.push([0, 1].map(q => (1 - u) ** 2 * a[q] + 2 * u * (1 - u) * p[q] + u * u * c[q])); }
  });
  const s = [0]; for (let i = 1; i < dicht.length; i++) s.push(s[i - 1] + Math.hypot(dicht[i][0] - dicht[i - 1][0], dicht[i][1] - dicht[i - 1][1]));
  b.ganz = s[s.length - 1]; b.bei = x => { x = Math.min(Math.max(x, 0), b.ganz); let l = 0, r = s.length - 1; while (r - l > 1) { const m = (l + r) >> 1; if (s[m] <= x) l = m; else r = m; } const u = (x - s[l]) / (s[r] - s[l] || 1); return [dicht[l][0] + (dicht[r][0] - dicht[l][0]) * u, dicht[l][1] + (dicht[r][1] - dicht[l][1]) * u]; };
  if (b.halt) b.halt = b.halt.map(n => { const i = Math.floor(n); return misch(s[nr[i]], s[nr[Math.min(i + 1, nr.length - 1)]], n - i); });
}
const GLIEDER = 36;  // so viele Stützen hat die Linie
// Die Lichtzeichen im Glas, wie im gezeichneten Tropfen
const ZEICHEN = { frage: 'M57.6 62.2C57.6 57.9 60.4 55.6 64.1 55.6C67.9 55.6 70.6 58 70.6 61.3C70.6 66 64.2 66.2 64.2 71.4M64.2 77.2V77.3', mond: 'M68.4 50.2A10.4 10.4 0 1 0 76.2 62.6A8.6 8.6 0 0 1 68.4 50.2Z' };
const UMRISS = (customElements.get('dirigent-blob') || {}).umriss || {};  // die bekannten Formen je Zustand

function abstand2(f, b, h) {  // quadrierter Abstand, zeilen- und spaltenweise (untere Hülle der Parabeln)
  const n = Math.max(b, h), q = new Float64Array(n), v = new Int32Array(n), g = new Float64Array(n + 1);
  const lauf = (von, schritt, m) => {
    for (let i = 0; i < m; i++) q[i] = f[von + i * schritt];
    let k = 0; v[0] = 0; g[0] = -1e20; g[1] = 1e20;
    for (let i = 1; i < m; i++) {
      let s; do { const j = v[k]; s = (q[i] - q[j] + i * i - j * j) / (i - j) / 2; } while (s <= g[k] && --k > -1);
      k++; v[k] = i; g[k] = s; g[k + 1] = 1e20;
    }
    for (let i = 0, j = 0; i < m; i++) { while (g[j + 1] < i) j++; const d = i - v[j]; f[von + i * schritt] = q[v[j]] + d * d; }
  };
  for (let x = 0; x < b; x++) lauf(x, b, h);
  for (let y = 0; y < h; y++) lauf(y * b, 1, b);
}
const lager = new Map();
function einpassen(k, j) {  // vom gemeinsamen Kasten j in den eigenen k: [Massstab x, y, Versatz x, y]
  const sx = (k[2] - k[0]) / (j[2] - j[0]), sy = (k[3] - k[1]) / (j[3] - j[1]); return [sx, sy, k[0] - j[0] * sx, k[1] - j[1] * sy];
}
function lesen(b, x, y, q) {  // ein Bild zwischen den Punkten lesen, wie die Grafikkarte
  const R = RASTER; x = Math.min(Math.max(x * R - .5, 0), R - 1.001); y = Math.min(Math.max(y * R - .5, 0), R - 1.001); const i = x | 0, j = y | 0, u = x - i, v = y - j, k = (j * R + i) * 2 + q;
  return (b[k] * (1 - u) + b[k + 2] * u) * (1 - v) + (b[k + 2 * R] * (1 - u) + b[k + 2 * R + 2] * u) * v;
}
function form(name) {  // { bild: je Punkt Abstand zum Rand und gewölbte Höhe, mitte: Schwerpunkt }
  if (lager.has(name)) return lager.get(name);
  const c = document.createElement('canvas'), R = RASTER, je = FELD / R, n = R * R; c.width = c.height = R;
  const g = c.getContext('2d', { willReadFrequently: true }); g.scale(1 / je, 1 / je); g.translate(-KANTE, -KANTE); g.lineJoin = g.lineCap = 'round'; g.fillStyle = g.strokeStyle = '#fff';
  { const u = UMRISS[name], p = new Path2D(); p.moveTo(u[0], u[1]); for (let i = 2; i < u.length; i += 6) p.bezierCurveTo(u[i], u[i + 1], u[i + 2], u[i + 3], u[(i + 4) % u.length], u[(i + 5) % u.length]); g.fill(p); }
  const p = g.getImageData(0, 0, R, R).data, aus = new Float64Array(n), ein = new Float64Array(n), d = new Float32Array(n), bild = new Float32Array(n * 2); let u = new Float32Array(n), w = new Float32Array(n), mx = 0, my = 0, m = 0, l = R, re = 0, ob = R, un = 0;
  for (let i = 0; i < n; i++) { const a = p[i * 4 + 3] / 255; aus[i] = a >= 1 ? 0 : a <= 0 ? 1e9 : Math.max(0, .5 - a) ** 2; ein[i] = a >= 1 ? 1e9 : a <= 0 ? 0 : Math.max(0, a - .5) ** 2; mx += a * (i % R); my += a * Math.floor(i / R); m += a; if (a > .5) { const x = i % R, y = (i / R) | 0; l = Math.min(l, x); re = Math.max(re, x + 1); ob = Math.min(ob, y); un = Math.max(un, y + 1); } }
  abstand2(aus, R, R); abstand2(ein, R, R);
  for (let i = 0; i < n; i++) { d[i] = (Math.sqrt(aus[i]) - Math.sqrt(ein[i])) * je; u[i] = d[i] < 0 ? d[i] * d[i] : 0; }
  for (let k = 0; k < 130; k++) for (let y = 1; y < R - 1; y++) for (let x = 1 + ((y + k) & 1); x < R - 1; x += 2) { const i = y * R + x; if (d[i] < 0) u[i] += 1.9 * ((u[i - 1] + u[i + 1] + u[i - R] + u[i + R]) / 4 + je * je - u[i]); }  // gewölbt wie eine Seifenhaut
  for (let i = 0; i < n; i++) u[i] = Math.sqrt(Math.max(0, u[i]));
  for (const s of [1, R, 1, R]) { for (let i = s; i < n - s; i++) w[i] = (u[i - s] + 2 * u[i] + u[i + s]) / 4; [u, w] = [w, u]; }  // glätten, damit der Glanz nicht zackt
  for (let i = 0; i < n; i++) { bild[i * 2] = d[i]; bild[i * 2 + 1] = u[i]; }
  const f = { bild, mitte: [mx / m * je + KANTE, my / m * je + KANTE], kasten: [l / R, ob / R, re / R, un / R] }; lager.set(name, f); return f;
}

const VS = `#version 300 es
void main(){vec2 p=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);gl_Position=vec4(p,0.,1.);}`;
const FS = `#version 300 es
precision highp float;precision highp sampler2D;
uniform vec2 uGroesse,uB,uMitte,uKern,uFadenY;uniform mat2 uA;uniform float uJe,uM,uDicke,uGr,uLaut,uZeit,uBoden,uLicht,uFlach,uBunt,uLauf,uBlitz,uFertig,uSeil,uZ;uniform vec2 W[4],uKick[3];uniform vec3 uFa,uH,uSpitze,uWph,uSchild;
uniform vec4 uRing,uRingArt,uFaden;uniform vec3 H[6],S[${GLIEDER}];uniform vec4 uVonK,uNachK;uniform sampler2D uVon,uNach,uZeichen;out vec4 aus;
float glatt(float a,float b,float x){float t=clamp((x-a)/(b-a),0.,1.);return t*t*(3.-2.*t);}
float kasten(vec2 p,vec2 m,vec2 h,float w){return 1.-glatt(0.,w*1.8,length(max(abs(p-m)-h,0.)));}
vec3 bunt(float x){return mix(mix(vec3(.3,.56,1.),vec3(.62,.4,1.),.5+.5*cos(x)),vec3(1.,.42,.76),pow(.5+.5*cos(x-2.4),2.));}
// Beide Umrisse werden in denselben, mitwandernden Kasten gelegt: So wächst und schrumpft der Körper, statt dass einer verblasst
vec2 lies(vec2 uv){return mix(texture(uVon,uv*uVonK.xy+uVonK.zw).rg,texture(uNach,uv*uNachK.xy+uNachK.zw).rg,uM);}
void dazu(inout float d,inout vec2 g,float d2,vec2 g2,float k){float w=clamp(.5+.5*(d-d2)/k,0.,1.);d=mix(d,d2,w)-k*w*(1.-w);g=mix(g,g2,w);}
vec2 rund(vec2 s,float b){float o=dot(s,s);return -s/max(sqrt(max(b*b-o,0.)),b*.35);}
float reif(vec2 p,float s,float rx,float ry){vec2 r=vec2(rx,ry)*max(s,.02);float k=length(p/r),l=length(p/(r*r));return k*(k-1.)/max(l,1e-4);}                   // Abstand zu einer flachen Ellipse
float welle(float x){float a=x-64.,y=uFaden.y*(.62*sin(x*.11636+uWph.x)+.3*sin(x*.1904+uWph.y)+.15*uFaden.w*sin(x*.31416+uWph.z));for(int i=0;i<3;i++){float u=(a-uKick[i].x)/6.5,v=(a+uKick[i].x)/6.5;y+=uKick[i].y*(exp(-u*u*.5)+exp(-v*v*.5));}return y;}
void main(){
  vec2 p=vec2(gl_FragCoord.x-uGroesse.x*.5,uGroesse.y*.5-gl_FragCoord.y)*uJe,q=uA*p+uB,b=p+64.;
  float d=1e3;vec2 g=vec2(0),dg=vec2(0);
  if(uGr>.07){
    vec2 v=q-uMitte;float r=length(v)+1e-3;vec2 e=v/r,z=e;float oben=mix(1.,.22+.78*glatt(-.75,.35,-e.y),uBoden),f=0.;            // unten steht er auf dem Boden, dort schwingt er kaum
    for(int n=0;n<4;n++){z=vec2(z.x*e.x-z.y*e.y,z.x*e.y+z.y*e.x);f+=dot(W[n],z);}
    f=1.+f*oben;vec2 q2=uMitte+v/f;float a=q.x-64.;
    q2.y+=uLaut*3.*(sin(a*.095-uZeit*6.2)+.22*sin(a*.19-uZeit*9.1+1.))*glatt(46.,14.,abs(a))*glatt(.35,-.7,v.y/max(r,8.));         // seine Oberfläche wellt sich mit der Stimme
    vec2 uv=(q2-(${KANTE.toFixed(1)}))/${FELD.toFixed(1)},k=clamp(uv,.004,.996);float c=lies(k).r;const float i=1./144.,ea=.0085,eb=.024;
    d=(c+length(uv-k)*144.)*f*uGr;
    g=vec2(lies(k+vec2(ea,0)).g-lies(k-vec2(ea,0)).g,lies(k+vec2(0,ea)).g-lies(k-vec2(0,ea)).g)*i/(2.*ea);g=(g*uA)*uDicke*uGr;
    dg=vec2(lies(k+vec2(eb,0)).r-lies(k-vec2(eb,0)).r,lies(k+vec2(0,eb)).r-lies(k-vec2(0,eb)).r)*i/(2.*eb);dg=(dg*uA)*uGr;
    if(uSpitze.z>.5){float l=clamp(dot(q-uMitte,uSpitze.xy)/uSpitze.z,0.,1.),w=mix(31.,1.,l);vec2 s=q-uMitte-uSpitze.xy*l*uSpitze.z;dazu(d,g,length(s)-w,rund(s,w),9.);}  // eine Spitze wächst aus ihm heraus
  }
  float koerper=d;
  if(uSeil>.5){                                                                                                                  // als Linie unterwegs
    float dm=1e3,w=1.;vec2 s=vec2(0);
    for(int n=0;n<${GLIEDER - 1};n++){vec2 pa=b-S[n].xy,ba=S[n+1].xy-S[n].xy;float l=clamp(dot(pa,ba)/max(dot(ba,ba),1e-4),0.,1.),r=mix(S[n].z,S[n+1].z,l);vec2 o=pa-ba*l;float x=length(o)-r;if(x<dm){dm=x;s=o;w=r;}}
    dazu(d,g,dm,rund(s,w),mix(1.5,10.,clamp(uGr*2.,0.,1.)));if(dm<koerper)dg=s/max(length(s),1e-3);}
  for(int n=0;n<6;n++)if(H[n].z>.3){vec2 s=b-H[n].xy;float o=length(s)-H[n].z;dazu(d,g,o,rund(s,H[n].z),6.5);if(o<koerper)dg=s/max(length(s),1e-3);}
  float fein=length(vec2(dFdx(d),dFdy(d))),deckt=clamp(.5-d/clamp(fein,uJe*.3,uJe*4.),0.,1.);
  vec3 n=normalize(vec3(-g.x,g.y,1.05));vec2 s=2.*n.z*n.xy;
  vec3 A=mix(uFa,bunt(b.x*.045+sin(b.y*.05+uLauf*4.)*.8-uLauf*6.28318),uBunt);                                                     // persistent: Farbe zieht langsam durch ihn
  vec3 t=mix(vec3(.018,.026,.035),vec3(.088,.112,.14),glatt(-.55,1.,s.y));                                                          // dunkles, flüssiges Glas
  t+=A*.42*glatt(.1,-.95,s.y)*(.35+.65*glatt(1.,.1,abs(s.x)));                                                                      // Licht vom Boden spiegelt sich
  float da=clamp(uGr*1.4-.3,0.,1.),drin=da*glatt(-.5,-4.,koerper);vec2 o=(q-uKern)*vec2(1.,uFlach);t+=A*uLicht*da*(.44*exp(-dot(o,o)/210.)+.2*exp(-dot(o,o)/900.)); // das Licht in ihm
  t+=A*(1.-da)*(.13+.62*glatt(.35,-.85,n.y));                                                                                       // als Linie leuchtet er von unten durch
  // Zeichen aus Licht im Glas: Ringe beim Hören und Sprechen, die Welle seiner Stimme, Fragezeichen und Mond
  vec2 rq=q-uRingArt.xy;float r1=reif(rq,uRing.x,uRingArt.z,uRingArt.w),r2=reif(rq,uRing.z,uRingArt.z,uRingArt.w);
  t+=mix(A,uH,.75)*drin*(uRing.y*(.85*glatt(1.25,.25,abs(r1))+.22*exp(-abs(r1)*.8))+uRing.w*(.85*glatt(1.25,.25,abs(r2))+.22*exp(-abs(r2)*.8)));
  if(uFaden.z>.004){float y=welle(q.x),st=(welle(q.x+.5)-welle(q.x-.5)),x=abs(q.y-uFaden.x-y)/sqrt(1.+st*st),rd=glatt(-1.5,-9.,koerper)*uFaden.z*da;t+=(A*.55*exp(-x*x*.16)+mix(uH,vec3(1),.55)*glatt(1.35,.45,x))*rd;}
  if(uZ>.004){vec2 z=texture(uZeichen,(q-40.)/48.).ra;t+=(A*.45*z.x+uH*z.y)*uZ*drin;}
  t+=vec3(.93,.97,1.)*(.86*kasten(vec2(n.x*.94+n.y*.34,n.y*.94-n.x*.34),vec2(-.2,.68),vec2(.24,.045),.085)+.13*kasten(n.xy,vec2(.82,.1),vec2(.03,.3),.09));
  float rand=pow(1.-n.z,2.6);t+=mix(A,uH,.35-.4*n.y)*rand*(.5-.25*n.y+.9*uFertig);t+=A*(uBlitz*.55+uFertig*.16);
  t=mix(t,mix(uH,vec3(.86,.92,.97),.45),(.55+.35*uFertig)*glatt(-1.6*max(uJe,.8),-.1,d)*step(d,.8));
  float unten=glatt(-.35,1.,dg.y),sch=exp(-max(d,0.)/4.)*(.07+.3*unten)*(1.-deckt);
  vec4 bild=vec4(A*exp(-max(d,0.)/6.)*.08*uLicht*(1.-deckt),sch*(1.-deckt));
  if(uSchild.z>.004){                                                                                                              // das Stoppschild steigt hinter ihm auf
    vec2 v=(b-vec2(64.,56.2+uSchild.x))/uSchild.y,w=abs(v);float o=max(max(w.x,w.y),(w.x+w.y)*.70711)-15.9,f=clamp(.5-(o+.6)/uJe,0.,1.),r=clamp(.5-(o-.6)/uJe,0.,1.);
    vec3 c=mix(vec3(1.,.42,.48),vec3(.86,.2,.27),glatt(-15.,16.,v.y))+vec3(.16)*glatt(.0,-14.,v.y-v.x*.4);bild=mix(bild,vec4(mix(vec3(.02,.03,.05),c,f),1.),r*uSchild.z);}
  aus=vec4(t*deckt+bild.rgb*(1.-deckt),deckt+bild.a*(1.-deckt));
}`;

class Feder {
  constructor(x, z, dauer) { const w = TAU / dauer; this.x = this.t = x; this.v = 0; this.k = w * w; this.c = 2 * z * w; }
  geh(h) { this.v += (this.k * (this.t - this.x) - this.c * this.v) * h; this.x += this.v * h; }
  get still() { return Math.abs(this.t - this.x) < 4e-4 && Math.abs(this.v) < 4e-3; }
  steh() { this.x = this.t; this.v = 0; }
}
const EIGEN = [1.9, 2.9, 3.9, 4.8].map((hz, i) => [(TAU * hz) ** 2, 2 * (.15 + .025 * i) * TAU * hz]);  // zwei- bis fünfzählige Schwingung: je feiner, desto schneller und kürzer
const PLATZ = [[107, 84, 9], [20, 85, 8.5], [116, 60, 6.5], [11, 62, 6]];  // wohin sich die Helfer abschnüren
const HOEHE = { idle: 61, listening: 32, thinking: 67, speaking: 52, confirm: 46, stopped: 17, error: 61 };
const LICHT = { idle: [64, 84, .8, 1.55], listening: [64, 79, .9, 3], thinking: [64, 63, .9, 1.3], speaking: [64, 84, .8, 2.4], confirm: [64, 89, .95, 2.2], stopped: [64, 90, .12, 2], error: [64, 83, 1, 2] };
// Ringe wie bisher: beim Hören ziehen sie sich zur Mitte zusammen, beim Sprechen laufen sie nach aussen. [Massstab, Deckkraft] je Umlauf u
const HINEIN = u => [misch(1.04, .3, u ** 1.35), u < .25 ? .95 * sanft1(0, .25, u) : misch(.95, 0, sanft1(.25, 1, u))], HINAUS = u => [misch(.3, 1.02, 1 - (1 - u) ** 1.6), .9 * sanft1(0, .14, u) * (1 - sanft1(.45, 1, u))];
const EIL = new Set(['listening', 'confirm', 'error', 'stopped']);  // dann wartet keine Geste mehr

class DirigentMorph extends HTMLElement {
  constructor() {
    super(); const s = this.attachShadow({ mode: 'open' }), c = this.leinwand = document.createElement('canvas');
    s.innerHTML = `<style>:host{display:block;pointer-events:none}canvas{position:absolute;left:50%;top:50%;translate:-50% -50%;transform-origin:50% 63%}
      :host([atmet]) canvas{animation:atmen 4.8s ease-in-out infinite}@keyframes atmen{50%{transform:scale(.989,1.017)}}@media (prefers-reduced-motion:reduce){canvas{animation:none!important}}</style>`; s.append(c);
    Object.assign(this, { zeit: 0, seit: 9, ueberlegt: -1, laut: 0, huelle: 0, traeg: 0, pegel: 0, stufe: 0, ruhig: false, zx: 0, zy: 0, laeuft: 0, vorige: 0, name: '', soll: 'idle', wellen: 0, denkt: 0, bunt: 0, lauf: 0, blitz: 0, fliesst: false, _helfer: 0, rolle: null, gedreht: 0, g: null, gr: 1, ringe: 0, ringArt: '', faden: 0, schild: 0, zeichen: '', gemalt: '', zd: 0, fertig: 9 });
    this.a = [...FARBEN.mint[0]]; this.h = [...FARBEN.mint[1]]; this.az = FARBEN.mint; this.W = new Float32Array(8); this.WV = new Float32Array(8); this.wph = [0, 1.7, 4.1]; this.stoesse = []; this.S = new Float32Array(GLIEDER * 3);
    this.f = { m: new Feder(1, .82, .46), hoch: new Feder(1, .34, .4), neig: new Feder(0, .3, .42), mx: new Feder(0, .42, .36), my: new Feder(0, .42, .36), lx: new Feder(64, .8, .5), ly: new Feder(84, .8, .5), hell: new Feder(.8, .9, .35), flach: new Feder(1.55, .9, .4), cx: new Feder(64, .9, .4), cy: new Feder(70, .9, .4), sx: new Feder(0, .62, .34), sy: new Feder(0, .62, .34), boden: new Feder(1, 1, .3), sy2: new Feder(6, .6, .38) };
    this.H = PLATZ.map(() => new Feder(0, .55, .62));
    const gl = this.gl = UMRISS.idle && c.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: false, depth: false, stencil: false, powerPreference: 'low-power' }); if (!gl) return;
    const teil = (art, text) => { const x = gl.createShader(art); gl.shaderSource(x, text); gl.compileShader(x); if (!gl.getShaderParameter(x, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(x)); return x; };
    const pr = gl.createProgram(); gl.attachShader(pr, teil(gl.VERTEX_SHADER, VS)); gl.attachShader(pr, teil(gl.FRAGMENT_SHADER, FS)); gl.linkProgram(pr); if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(pr));
    gl.useProgram(pr); this.u = {}; for (const m of FS.matchAll(/uniform (?:\w+) ([^;]+);/g)) for (const k of m[1].split(',')) { const n = k.replace(/\[.*/, ''); this.u[n] = gl.getUniformLocation(pr, n); }
    gl.bindVertexArray(gl.createVertexArray()); gl.uniform1i(this.u.uVon, 0); gl.uniform1i(this.u.uNach, 1); gl.uniform1i(this.u.uZeichen, 2);
    for (const i of [0, 1, 2]) { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, gl.createTexture()); for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v); }
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4));
    c.addEventListener('webglcontextlost', () => { globalThis.ausfall && ausfall.weg++; this.gl = null; this.dispatchEvent(new Event('weg')); });
    this.name = 'idle'; this.von = this.nach = form('idle'); this.lade(0, this.von.bild); this.lade(1, this.nach.bild); this.f.cx.x = this.f.cx.t = this.nach.mitte[0]; this.f.cy.x = this.f.cy.t = this.nach.mitte[1];
  }
  get geht() { return !!this.gl; }
  lade(i, bild) { const gl = this.gl; if (!gl) return; gl.activeTexture(gl.TEXTURE0 + i); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RG16F, RASTER, RASTER, 0, gl.RG, gl.FLOAT, bild); }
  maleZeichen(name) {  // rot: weicher Schein, Deckkraft: heller Faden. Beides aus demselben Pfad
    const gl = this.gl; if (!gl || this.gemalt === name) return; this.gemalt = name; const n = 192, bild = new Uint8Array(n * n * 4), c = document.createElement('canvas'), g = c.getContext('2d', { willReadFrequently: true }); c.width = c.height = n;
    [[7, 0], [2.7, 3]].forEach(([b, kanal]) => { g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, n, n); g.setTransform(n / 48, 0, 0, n / 48, -40 * n / 48, -40 * n / 48); g.lineCap = g.lineJoin = 'round'; g.lineWidth = b; g.stroke(new Path2D(ZEICHEN[name])); const p = g.getImageData(0, 0, n, n).data; for (let i = 0; i < n * n; i++) bild[i * 4 + kanal] = p[i * 4 + 3]; });
    gl.activeTexture(gl.TEXTURE2); gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, n, n, 0, gl.RGBA, gl.UNSIGNED_BYTE, bild);
  }
  set size(v) { this.gr0 = v; this.style.width = this.style.height = v + 'px'; this.masse(); }
  masse() {
    const c = this.leinwand, dpr = Math.min(devicePixelRatio || 1, 4), b = Math.round(BREIT * this.gr0 / 128 * dpr), h = Math.round(HOCH * this.gr0 / 128 * dpr);
    if (c.width === b && c.height === h) return; c.width = b; c.height = h; c.style.width = b / dpr + 'px'; c.style.height = h / dpr + 'px'; this.je = 128 / this.gr0 / dpr; this.wach();
  }
  // -- Was er zeigt ----------------------------------------------------------------------------------------------------------------------------------
  set ueberlegend(an) { this.ueberlegt = an ? (this.ueberlegt >= 0 ? this.ueberlegt : this.zeit) : -1; }  // vom Hauptprogramm (gerade.py)
  get zustand() { return this.soll; }
  set zustand(z) {
    if (!HOEHE[z] || z === this.soll) return; const alt = this.soll; this.soll = z; if (z === 'idle' && (alt === 'thinking' || alt === 'speaking') && !this.ruhig) this.fertig = 0;  // fertig: Der Rand leuchtet einmal auf, ein Ring läuft hinaus
    if (z === 'stopped') { this.f.sy2.x = 8; this.f.sy2.v = 0; } this.werde(this.gestalt());
  }
  gestalt() { return this.spitz && ['speaking', 'thinking', 'listening'].includes(this.soll) ? 'idle' : this.soll; }  // mit einer Spitze bleibt er rund wie ein fallender Tropfen
  geste(name) { if (BAHN[name] && !this.ruhig && !this.spitz && !EIL.has(this.soll)) { this.g = { ...BAHN[name], name, t: 0 }; this.rolle = null; this.wach(); } }
  dreheDich() { if (this.ruhig || this.g || this.rolle || this.spitz || this._helfer) return; this.rolle = { t: 0, s: 1.15, w: this.zeit % 2 < 1 ? 1 : -1 }; this.f.hoch.v -= 1.6; this.gedreht = this.zeit; this.wach(); }  // ein Purzelbaum: ducken, abheben, einmal herum, landen
  werde(name) {
    if (name === this.name) return; const m = Math.min(Math.max(this.f.m.x, 0), 1.1), neu = form(name);
    if (Math.abs(m - 1) > .02) {  // mitten in der Verwandlung: von genau hier aus weiter
      const j = this.kasten(), a = einpassen(this.von.kasten, j), b = einpassen(this.nach.kasten, j), x = new Float32Array(RASTER * RASTER * 2);
      for (let i = 0; i < x.length; i++) { const px = (((i >> 1) % RASTER) + .5) / RASTER, py = (Math.floor((i >> 1) / RASTER) + .5) / RASTER, q = i & 1, va = lesen(this.von.bild, px * a[0] + a[2], py * a[1] + a[3], q); x[i] = va + (lesen(this.nach.bild, px * b[0] + b[2], py * b[1] + b[3], q) - va) * m; }
      this.von = { bild: x, kasten: j };
    } else this.von = this.nach;
    this.nach = neu; this.lade(0, this.von.bild); this.lade(1, neu.bild); const v = this.f.m.v; this.f.m.x = 0; this.f.m.v = Math.max(0, Math.min(v, 3)); this.f.m.t = 1; if (this.ruhig) this.f.m.steh();
    this.f.cx.t = neu.mitte[0]; this.f.cy.t = neu.mitte[1]; const hoeher = HOEHE[name] - HOEHE[this.name]; this.name = name; this.seit = 0;
    if (!this.ruhig) {  // ein Tropfen antwortet auf jede Veränderung: holt kurz Schwung in die Gegenrichtung und schwingt nach
      this.f.hoch.v -= Math.max(-2.2, Math.min(2.2, hoeher / 14 + .35)); this.stoss(.62, this.zeit * 2.4);
      if (name === 'error') { this.f.neig.v += 4.6; this.blitz = .8; this.a = [...FARBEN.rot[0]]; this.h = [...FARBEN.rot[1]]; }
    }
    this.wach();
  }
  kasten() { const m = Math.min(Math.max(this.f.m.x, 0), 1.1); return this.von.kasten.map((x, i) => x + (this.nach.kasten[i] - x) * m); }
  stoss(kraft, w = 0) { if (this.ruhig) return; for (let n = 0; n < 4; n++) { const s = kraft * [.5, .42, .3, .22][n]; this.WV[n * 2] += s * Math.cos(w * (n + 1) + n); this.WV[n * 2 + 1] += s * Math.sin(w * (n + 1) + n); } this.wach(); }
  druck() { if (this.ruhig) return; this.f.hoch.v -= 1.7; this.stoss(.3, 1); }  // er drückt auf etwas (Klick)
  set level(v) { v = Math.min(Math.max(+v || 0, 0), 1); if (v === this.pegel) return; this.pegel = v; if (this.soll === 'listening' || this.soll === 'speaking') this.wach(); }
  set farbe(v) { const f = FARBEN[v] || FARBEN.mint; if (f !== this.az) { this.az = f; this.wach(); } }
  set licht(v) { if (v !== this.zeichen) { this.zeichen = v; if (v) this.maleZeichen(v); this.wach(); } }  // ein Zeichen aus Licht im Glas: frage, mond oder nichts
  set helfer(n) { if (n === this._helfer) return; this._helfer = n; this.H.forEach((h, i) => { h.t = i < n ? 1 : 0; if (this.ruhig) h.steh(); }); this.stoss(.5, n); this.wach(); }
  flow(vx, vy) { if (this.ruhig) return; const v = Math.hypot(vx, vy), m = v > 90 ? Math.tanh(v / (this.gr0 * 17)) / v : 0; if (this.zx === vx * m && this.zy === vy * m) return; this.zx = this.f.mx.t = vx * m; this.zy = this.f.my.t = vy * m; this.wach(); }
  zeige(x = 0, y = 0) { const s = 128 / this.gr0; this.f.sx.t = x * s; this.f.sy.t = y * s; this.spitz = !!(x || y); if (this.spitz) this.rolle = this.g = null; this.werde(this.gestalt()); if (this.ruhig) { this.f.sx.steh(); this.f.sy.steh(); } this.wach(); }
  // -- Bild für Bild ------------------------------------------------------------------------------------------------------------------------------------
  vorbereiten() { const alle = Object.keys(HOEHE), los = () => { const n = alle.find(x => !lager.has(x)); if (n && this.gl) { form(n); setTimeout(los, 120); } }; setTimeout(los, 900); }  // eine nach der anderen, damit später keine Verwandlung ruckelt
  wach() { if (!this.laeuft && this.gl && this.isConnected) { this.vorige = performance.now(); this.laeuft = requestAnimationFrame(t => this.bild(t)); } }
  connectedCallback() { document.addEventListener('visibilitychange', () => { if (!document.hidden) { this.halt(); this.wach(); } }); this.wach(); }
  halt() { if (this.wartend) clearTimeout(this.laeuft); else cancelAnimationFrame(this.laeuft); this.laeuft = 0; this.wartend = false; }  // sonst liefen nach jedem Wiedersehen zwei Schleifen
  bild(t) {
    if (!this.gl) return void (this.laeuft = 0); const dt = Math.min(Math.max((t - this.vorige) / 1000, .001), .05); this.vorige = t;
    const weiter = this.rechne(dt); this.male(); this.laeuft = 0;  // erst jetzt: Ein wach() aus rechne() (Schwung nach einer Geste) finge sonst eine zweite Schleife an
    this.toggleAttribute('atmet', !weiter && this.name !== 'stopped' && !this.ruhig); if (!weiter || document.hidden) return;
    const naechstes = () => { this.wartend = false; this.laeuft = requestAnimationFrame(x => this.bild(x)); };
    if (weiter === 'ruhig') { this.wartend = true; this.laeuft = setTimeout(naechstes, 24); } else naechstes();  // zieht nur noch Farbe durch ihn, reichen 25 Bilder je Sekunde
  }
  rechne(dt) {
    const f = this.f, r = this.ruhig, n = Math.max(1, Math.ceil(dt * 240)), h = dt / n, da = this.soll, hoert = da === 'listening', spricht = da === 'speaking', denkt = da === 'thinking' && !r, nah = (x, z, k) => x + (z - x) * (1 - Math.exp(-dt * k)); this.zeit += dt; this.seit += dt;
    const t = this.zeit, pegel = hoert || spricht ? this.pegel : 0; this.laut = nah(this.laut, pegel, pegel > this.laut ? 28 : 10); this.huelle = nah(this.huelle, spricht ? pegel : 0, 20); this.wellen = nah(this.wellen, hoert && !r ? .06 + this.laut : spricht && !r ? .2 * this.laut : 0, 9); this.denkt = nah(this.denkt, denkt ? 1 : 0, 4);
    // Die Welle seiner Stimme: Jede Silbe schickt einen Buckel nach beiden Seiten hinaus
    const e = this.huelle, rauf = pegel - this.traeg; this.traeg = nah(this.traeg, pegel, 8.3); if (spricht && !r && rauf > .12 && !(this.stoesse[0] && t - this.stoesse[0][0] < .09)) this.stoesse = [[t, Math.min(1, Math.max(.35, rauf / .45))], ...this.stoesse].slice(0, 3);
    [[1.1, 5.2], [-1.5, -6.8], [2, 9]].forEach(([a, b], i) => { this.wph[i] = (this.wph[i] + dt * (r ? .3 : 1) * (a + b * e)) % TAU; });
    this.faden = nah(this.faden, spricht && this.gestalt() === 'speaking' && this.seit > .06 ? 1 : 0, spricht ? 9 : 22); this.schild = nah(this.schild, da === 'stopped' && !this.schlaeft && this.seit > .05 ? 1 : 0, da === 'stopped' ? 12 : 24); f.sy2.t = this.schild > .02 || da === 'stopped' ? 0 : 8;
    const art = this.fertig < .9 ? 'fertig' : hoert ? 'hinein' : spricht ? 'hinaus' : ''; if (this.ringe < .02) this.ringArt = art; this.ringe = nah(this.ringe, art && art === this.ringArt ? 1 : 0, art === this.ringArt ? 11 : 26); this.fertig += dt;
    this.zd = nah(this.zd, this.zeichen && this.seit > .16 ? 1 : 0, this.zeichen ? 7 : 20);
    const [lx, ly, hell, flach] = LICHT[this.name], tief = 1 + .2 * this.stufe, takt = t / 3.2 % 1;
    f.hoch.t = spricht && !r ? .95 + .16 * e : hoert && !r ? 1.05 - .1 * this.laut : 1; f.hell.t = hell * (hoert ? .6 + .7 * this.laut : spricht ? .55 + .75 * e : 1); f.flach.t = flach;
    f.lx.t = lx + (denkt ? 13 * Math.sin(takt * TAU) : 0); f.ly.t = ly + (denkt ? -12 * Math.cos(takt * TAU) : 0); f.neig.t = denkt ? .075 * Math.sin(takt * TAU) : 0; f.boden.t = Math.hypot(this.zx, this.zy) > .05 || this.rolle ? 0 : 1;
    for (let k = 0; k < n; k++) {
      for (const q in f) f[q].geh(h); for (const q of this.H) q.geh(h);
      for (let q = 0; q < 8; q++) {  // Eigenschwingungen; beim Denken werden sie langsam im Kreis getrieben, dann wabert er
        const m = q >> 1, z = this.denkt * tief * [.034, .024, .012, 0][m], w = t * [.9, -1.25, 1.7, 0][m], [ke, ce] = EIGEN[m]; this.WV[q] += (ke * (z * (q & 1 ? Math.sin(w) : Math.cos(w)) - this.W[q]) - ce * this.WV[q]) * h; this.W[q] += this.WV[q] * h;
      }
    }
    if (this.g) { this.g.t += dt * (EIL.has(da) ? 3 : 1); if (this.g.t >= this.g.s) { this.g = null; this.f.hoch.v += 1.1; this.stoss(.7, t); } }
    if (this.rolle) { this.rolle.t += dt * (EIL.has(da) ? 2.5 : 1); if (this.rolle.t >= this.rolle.s) { this.rolle = null; this.f.hoch.v -= 2; this.stoss(.5, t); } } else if (denkt && this.ueberlegt >= 0 && t - this.ueberlegt > 5 && this.seit > 2 && t - this.gedreht > 7.5) this.dreheDich();  // nur, wenn er wirklich überlegt: nicht beim Klicken, Zeichnen oder zwischen zwei Sätzen
    const zb = this.fliesst ? 1 : 0; this.bunt = nah(this.bunt, zb, 5); if (this.bunt > .003) this.lauf += dt * (r ? 0 : this.g ? .4 : da === 'thinking' ? .16 : .06); this.blitz *= Math.exp(-dt * 6);
    let farbe = 0; for (let q = 0; q < 3; q++) { const a = this.az[0][q] - this.a[q], b = this.az[1][q] - this.h[q], s = 1 - Math.exp(-dt * 8); this.a[q] += a * s; this.h[q] += b * s; farbe += Math.abs(a) + Math.abs(b); }
    let schwingt = 0; for (let q = 0; q < 8; q++) schwingt += Math.abs(this.W[q]) + Math.abs(this.WV[q]) * .05;
    const ruht = this.seit > .5 && !this.g && !this.rolle && schwingt < .0015 && farbe < .01 && this.blitz < .01 && this.wellen < .002 && this.laut < .002 && this.fertig > 1 && this.ringe < .003 && this.faden < .003 && Math.abs(zb - this.bunt) < .01 && this.denkt < .003 && Math.abs(this.schild - (this.schild > .5 ? 1 : 0)) < .004 && Math.abs(this.zd - (this.zeichen ? 1 : 0)) < .01 && Object.values(f).every(x => x.still) && this.H.every(x => x.still);
    if (!ruht || hoert || spricht || denkt) return 'ja'; for (const q in f) f[q].steh(); this.W.fill(0); this.WV.fill(0); return this.fliesst && !r ? 'ruhig' : '';
  }
  linie() {  // die Geste in Zahlen: wie viel Tropfen noch da ist (gr) und wo die Linie liegt
    const g = this.g; this.gr = 1; if (!g) return 0; const u = Math.min(g.t / g.s, 1); if (!g.punkte) { this.gr = Math.max(1 - sanft1(0, .16, u), sanft1(.84, 1, u)); return 0; }
    let a, b; this.gr = Math.max(1 - sanft1(0, .17, u), sanft1(.83, 1, u));
    if (g.halt) { const hin = sanft1(0, .36, u), fort = sanft1(.62, .97, u); b = misch(g.halt[1] * hin, g.ganz, fort); a = misch(g.halt[0] * sanft1(.08, .4, u), g.ganz, sanft1(.6, .98, u)); }
    else { const x = Math.min(u / .9, 1); b = g.ganz * (x - Math.sin(TAU * x) / TAU * .55); a = Math.max(0, b - g.lang * sanft1(0, .25, u)); if (u > .82) a = misch(a, g.ganz, sanft1(.82, .98, u)); }
    a = Math.min(a, b); const kurz = sanft1(0, 22, b - a);
    for (let i = 0; i < GLIEDER; i++) { const w = i / (GLIEDER - 1), [x, y] = g.bei(a + (b - a) * w); this.S[i * 3] = x; this.S[i * 3 + 1] = y; this.S[i * 3 + 2] = misch(7, g.dick(w), kurz) * (.35 + .65 * sanft1(0, .12, u)) * (1 - .75 * sanft1(.9, 1, u)); }
    return 1;
  }
  male() {
    const gl = this.gl, u = this.u, f = this.f, mx = f.mx.x, my = f.my.x, zug = Math.min(Math.hypot(mx, my), 1.15), c = zug > .001 ? mx / Math.hypot(mx, my) : 1, s = zug > .001 ? my / Math.hypot(mx, my) : 0, seil = this.linie();
    const lang = 1 + 1.7 * zug ** 1.3, duenn = 1 / (1 + 2.1 * zug ** 1.3), a = 1 / lang, b = 1 / duenn, hoch = Math.max(.35, Math.min(1.7, f.hoch.x)), breit = 1 / Math.sqrt(hoch), mitte = [f.cx.x, f.cy.x], gr = Math.max(this.gr, .02);
    // Der Weg eines Bildpunkts zurück zum ruhenden Umriss, Schritt für Schritt: Purzelbaum, Flug (zur Linie gezogen), Schrumpfen, Stauchen und Neigen über dem Boden
    let M = [1, 0, 0, 1, 64, 64]; const dann = (q, x, y) => { M = [q[0] * M[0] + q[2] * M[1], q[1] * M[0] + q[3] * M[1], q[0] * M[2] + q[2] * M[3], q[1] * M[2] + q[3] * M[3], q[0] * (M[4] - x) + q[2] * (M[5] - y) + x, q[1] * (M[4] - x) + q[3] * (M[5] - y) + y]; };
    if (this.rolle) { const x = Math.min(this.rolle.t / this.rolle.s, 1), w = this.rolle.w * TAU * sanft1(.14, .86, x), luft = 17 * Math.sin(Math.PI * sanft1(.08, .92, x)); M[5] += luft; dann([Math.cos(w), -Math.sin(w), Math.sin(w), Math.cos(w)], mitte[0], mitte[1]); }
    if (zug > .001) dann([a * c * c + b * s * s, (a - b) * c * s, (a - b) * c * s, a * s * s + b * c * c], ...mitte);
    if (gr < 1) dann([1 / gr, 0, 0, 1 / gr], 64, misch(mitte[1], 63, .7));
    dann([1 / breit, 0, -f.neig.x / breit, 1 / hoch], 64, BODEN);
    gl.viewport(0, 0, this.leinwand.width, this.leinwand.height); gl.uniform2f(u.uGroesse, this.leinwand.width, this.leinwand.height); gl.uniform1f(u.uJe, this.je); gl.uniformMatrix2fv(u.uA, false, M.slice(0, 4)); gl.uniform2f(u.uB, M[4], M[5]);
    const j = this.kasten(); gl.uniform4f(u.uVonK, ...einpassen(this.von.kasten, j)); gl.uniform4f(u.uNachK, ...einpassen(this.nach.kasten, j)); gl.uniform2f(u.uMitte, ...mitte); gl.uniform1f(u.uM, f.m.x); gl.uniform1f(u.uDicke, duenn * Math.min(1, hoch)); gl.uniform1f(u.uGr, this.gr); gl.uniform2fv(u.W, this.W); gl.uniform1f(u.uLaut, this.wellen); gl.uniform1f(u.uZeit, this.zeit % 1000); gl.uniform1f(u.uBoden, f.boden.x);
    gl.uniform2f(u.uKern, f.lx.x, f.ly.x); gl.uniform1f(u.uLicht, f.hell.x); gl.uniform1f(u.uFlach, f.flach.x); gl.uniform1f(u.uBunt, this.bunt); gl.uniform1f(u.uLauf, this.lauf % 1000); gl.uniform1f(u.uBlitz, this.blitz); gl.uniform3fv(u.uFa, this.a); gl.uniform3fv(u.uH, this.h);
    const du = this.fertig / .9, auf = du < 1 ? (du < .13 ? du / .13 : 1 - sanft1(.13, 1, du)) : 0; gl.uniform1f(u.uFertig, auf);
    // Ringe
    const t = this.zeit, r = this.ringe, L = this.laut, e = this.huelle; let R = [1, 0, 1, 0], ort = [64, 82, 40, 8.5];
    if (this.ringArt === 'hinein') { const k = (.35 + .65 * L) * r, x = this.ruhig ? [.78, .75] : HINEIN(t / 1.4 % 1), y = this.ruhig ? [.44, .5] : HINEIN((t / 1.4 + .5) % 1); R = [x[0], x[1] * k, y[0], y[1] * k]; ort = [64, 78, 36, 7.2]; }
    else if (this.ringArt === 'hinaus') { const k = (.25 + .75 * e) * r, m = .85 + .15 * e, x = this.ruhig ? [.5, .9] : HINAUS(t / 1.6 % 1), y = this.ruhig ? [.86, .45] : HINAUS((t / 1.6 + .5) % 1); R = [x[0] * m, x[1] * k, y[0] * m, y[1] * k]; }
    else if (this.ringArt === 'fertig') R = [.3 + .75 * (1 - (1 - Math.min(du, 1)) ** 2), auf * r, 1, 0];
    gl.uniform4f(u.uRing, ...R); gl.uniform4f(u.uRingArt, ...ort);
    const oben = j[1] * FELD + KANTE, tief = j[3] * FELD + KANTE, wk = this.faden ** 1.5; gl.uniform4f(u.uFaden, oben + (tief - oben) * .4, wk * (1.2 + 6 * e ** 1.15) * (this.ruhig ? .45 : 1), this.faden, e); gl.uniform3f(u.uWph, ...this.wph);
    gl.uniform2fv(u.uKick, [0, 1, 2].flatMap(i => { const q = this.stoesse[i], alt = q ? t - q[0] : 9; return alt < .55 ? [10 + 95 * alt, -4.2 * q[1] * (.25 + .75 * sanft1(0, .045, alt)) * (1 - alt / .55) ** 1.5 * wk] : [0, 0]; }));
    gl.uniform1f(u.uZ, this.zd); gl.uniform3f(u.uSchild, f.sy2.x, misch(.8, 1, this.schild), this.schild);
    const l = Math.hypot(f.sx.x, f.sy.x), dx = 64 + f.sx.x - mitte[0], dy = 64 + f.sy.x - mitte[1], ld = Math.hypot(dx, dy) || 1; gl.uniform3f(u.uSpitze, dx / ld, dy / ld, l > 1 ? ld * Math.min(1, l / 20) : 0);
    const T = this.H.flatMap((x, i) => { const [px, py, pr] = PLATZ[i], w = Math.max(0, x.x); return [misch(64, px, w), misch(76, py, w), pr * Math.min(1, w * 1.6)]; });
    if (this.g && !this.g.punkte) { const x = this.g.t / this.g.s, w = TAU * 1.25 * sanft1(.05, .95, x) + .3, ab = 25 * Math.sin(Math.PI * sanft1(.02, .98, x)) ** .8, q = 1 - this.gr; for (const k of [0, 1]) T.push(64 + Math.cos(w + k * Math.PI) * ab, 64 + Math.sin(w + k * Math.PI) * ab * .8, (k ? 17 : 20) * q ** .5); } else T.push(0, 0, 0, 0, 0, 0);
    gl.uniform3fv(u.H, T); gl.uniform1f(u.uSeil, seil); if (seil) gl.uniform3fv(u.S, this.S);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
}
if (!customElements.get('dirigent-morph')) customElements.define('dirigent-morph', DirigentMorph);
