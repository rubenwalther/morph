// Morph als Flüssigkeit: derselbe Tropfen mit denselben Zuständen wie in dirigent-blob.js, aber sein Körper ist flüssig.
// Er bleibt fast immer Tropfen. Er zeigt Veränderungen durch Bewegung: Er zieht sich zur Linie und fliegt eine Bahn (geste), dreht sich beim langen Denken, und im schnellen Flug wird er zum Strich.
//   zustand  idle | listening | thinking | speaking | confirm | stopped | error     level  0..1 Lautstärke     stufe  0..5, wie gründlich er denkt
//   geste(name)  zur Linie werden und eine Bahn fliegen (BAHN)     dreheDich()  ein Purzelbaum     farbe  Name aus FARBEN     fliesst  Farben ziehen langsam durch ihn (persistent)
//   licht  ein Zeichen aus Licht im Glas: frage | mond | nichts     Ereignis «weg», wenn die Grafikkarte ausfällt     frei()  gibt seine Fläche zurück, danach ist er nur noch Hülle
//   flow(vx, vy)  Flug in Pixeln je Sekunde     zeige(x, y)  eine Spitze dorthin (Pixel ab der Mitte)            helfer  0..4 kleine Tropfen, die sich abschnüren
//   begleiter  geht vor jedem Bild einen Schritt mit (Versteck, ganz unten: wie er in der Bildschirmkante aufgeht)     stecke(an)  solange er dort steckt, ist er ruhig, und jeder neue Zustand wartet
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
uniform vec4 uRing,uRingArt,uFaden,uKante,uKanteR;uniform float uKanteL;uniform vec3 H[6],S[${GLIEDER}];uniform vec4 uVonK,uNachK;uniform sampler2D uVon,uNach,uZeichen;out vec4 aus;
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
  vec2 p=vec2(gl_FragCoord.x-uGroesse.x*.5,uGroesse.y*.5-gl_FragCoord.y)*uJe,q,b;float eng=1.,schraeg=0.,nah=1e3;bool drueben=false;
  if(uKante.w>.5){  // vor der Bildschirmkante wird er schmal und dafür lang, gleich viel Fläche. uKante: Abstand Mitte zur Kante, welcher Teil gerade in der Kante steckt, Spalt, Länge des Halses. uKanteR: Richtung zur Kante, Mitte quer, seitlich gezogen
    vec2 n=uKanteR.xy,t=vec2(-n.y,n.x);float r=uKante.x-dot(p,n),v=dot(p,t)-uKanteR.z;drueben=r<0.;r=max(r,0.);nah=r;v-=uKanteR.w*glatt(0.,max(uKante.w*1.15,18.),r);float S=.12*uKante.w,L=.88*uKante.w,z=uKante.z,rr=max(r-S,0.),u=clamp(rr/L,0.,1.);
    eng=mix(z,1.,u*u*(3.-2.*u));float weg=z*(min(r,S)+min(rr,L))+(1.-z)*L*(u*u*u-.5*u*u*u*u)+max(rr-L,0.);schraeg=v*(1.-z)*6.*u*(1.-u)/(L*eng*eng);p=n*(uKante.y-weg)+t*(uKanteR.z+v/(eng*(1.+(1.-eng)*exp(-r/4.5))));}
  q=uA*p+uB;b=p+64.;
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
  if(uKante.w>.5){vec2 n=uKanteR.xy,t=vec2(-n.y,n.x);g=(n*(dot(g,n)*eng+dot(g,t)*schraeg)+t*(dot(g,t)/eng))*mix(eng,1.,.35);d*=mix(eng,1.,.25);if(drueben)deckt=0.;}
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
  if(uKante.w>.5)t+=uFa*uKanteL*(exp(-nah/9.)+.35*glatt(uKante.z*3.4,uKante.z*1.25,eng));  // an der Kante leuchtet er stärker
  float unten=glatt(-.35,1.,dg.y),sch=exp(-max(d,0.)/4.)*(.07+.3*unten)*(1.-deckt);
  vec4 bild=vec4(A*exp(-max(d,0.)/6.)*.08*uLicht*(1.-deckt),sch*(1.-deckt));
  if(uSchild.z>.004){                                                                                                              // das Stoppschild steigt hinter ihm auf
    vec2 v=(b-vec2(64.,56.2+uSchild.x))/uSchild.y,w=abs(v);float o=max(max(w.x,w.y),(w.x+w.y)*.70711)-15.9,f=clamp(.5-(o+.6)/uJe,0.,1.),r=clamp(.5-(o-.6)/uJe,0.,1.);
    vec3 c=mix(vec3(1.,.42,.48),vec3(.86,.2,.27),glatt(-15.,16.,v.y))+vec3(.16)*glatt(.0,-14.,v.y-v.x*.4);bild=mix(bild,vec4(mix(vec3(.02,.03,.05),c,f),1.),r*uSchild.z);}
  if(uKante.w>.5)bild*=glatt(-37.,-20.,uKante.y);if(drueben)bild=vec4(0.);aus=vec4(t*deckt+bild.rgb*(1.-deckt),deckt+bild.a*(1.-deckt));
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
    Object.assign(this, { zeit: 0, seit: 9, ueberlegt: -1, laut: 0, huelle: 0, traeg: 0, pegel: 0, stufe: 0, ruhig: false, zx: 0, zy: 0, laeuft: 0, vorige: 0, name: '', soll: 'idle', wellen: 0, denkt: 0, bunt: 0, lauf: 0, blitz: 0, fliesst: false, _helfer: 0, rolle: null, gedreht: 0, g: null, gr: 1, ringe: 0, ringArt: '', faden: 0, schild: 0, zeichen: '', gemalt: '', zd: 0, fertig: 9, begleiter: null, steckt: false, danach: '', kante: null, kanteR: null, kanteL: 0 });
    this.a = [...FARBEN.mint[0]]; this.h = [...FARBEN.mint[1]]; this.az = FARBEN.mint; this.W = new Float32Array(8); this.WV = new Float32Array(8); this.wph = [0, 1.7, 4.1]; this.stoesse = []; this.S = new Float32Array(GLIEDER * 3);
    this.f = { m: new Feder(1, .82, .46), hoch: new Feder(1, .34, .4), neig: new Feder(0, .3, .42), mx: new Feder(0, .42, .36), my: new Feder(0, .42, .36), lx: new Feder(64, .8, .5), ly: new Feder(84, .8, .5), hell: new Feder(.8, .9, .35), flach: new Feder(1.55, .9, .4), cx: new Feder(64, .9, .4), cy: new Feder(70, .9, .4), sx: new Feder(0, .62, .34), sy: new Feder(0, .62, .34), boden: new Feder(1, 1, .3), sy2: new Feder(6, .6, .38) };
    this.H = PLATZ.map(() => new Feder(0, .55, .62));
    if (!UMRISS.idle) return; this.name = 'idle'; this.von = this.nach = form('idle'); this.f.cx.x = this.f.cx.t = this.nach.mitte[0]; this.f.cy.x = this.f.cy.t = this.nach.mitte[1];
    const gl = c.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: false, depth: false, stencil: false, powerPreference: 'low-power' }); if (!gl) return;
    try { this.richte(gl); } catch (e) { if (!gl.isContextLost()) console.warn('Figur ohne Grafikkarte: ' + e); this.gl = null; return; }  // die Fläche kann schon beim Bauen weg sein (die Grafikkarte startet eben neu): Dann geht es später nochmals (figuren.js)
    globalThis.grafik?.da('figur', c, gl); c.addEventListener('webglcontextlost', () => { if (!this.gl) return; this.gl = null; this.dispatchEvent(new Event('weg')); });
  }
  richte(gl) {
    const teil = (art, text) => { const x = gl.createShader(art); gl.shaderSource(x, text); gl.compileShader(x); if (!gl.getShaderParameter(x, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(x)); return x; };
    const pr = gl.createProgram(); gl.attachShader(pr, teil(gl.VERTEX_SHADER, VS)); gl.attachShader(pr, teil(gl.FRAGMENT_SHADER, FS)); gl.linkProgram(pr); if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(pr));
    gl.useProgram(pr); this.u = {}; for (const m of FS.matchAll(/uniform (?:\w+) ([^;]+);/g)) for (const k of m[1].split(',')) { const n = k.replace(/\[.*/, ''); this.u[n] = gl.getUniformLocation(pr, n); }
    gl.bindVertexArray(gl.createVertexArray()); gl.uniform1i(this.u.uVon, 0); gl.uniform1i(this.u.uNach, 1); gl.uniform1i(this.u.uZeichen, 2);
    for (const i of [0, 1, 2]) { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, gl.createTexture()); for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v); }
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4));
    this.gl = gl; this.lade(0, this.von.bild); this.lade(1, this.nach.bild);
  }
  get geht() { return !!this.gl; }
  frei() { const gl = this.gl; this.halt(); this.gl = null; document.removeEventListener('visibilitychange', this.sieht); if (gl && !gl.isContextLost()) { globalThis.grafik?.frei(this.leinwand); gl.getExtension('WEBGL_lose_context')?.loseContext(); } }  // er wird abgelegt: Seine Fläche auf der Grafikkarte geht gleich zurück, nicht erst, wenn der Browser aufräumt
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
  get zustand() { return this.danach || this.soll; }
  set zustand(z) {
    if (this.steckt && HOEHE[z]) this.danach = z; if (!HOEHE[z] || z === this.soll || this.steckt) return; const alt = this.soll; this.soll = z; if (z === 'idle' && (alt === 'thinking' || alt === 'speaking') && !this.ruhig) this.fertig = 0;  // fertig: Der Rand leuchtet einmal auf, ein Ring läuft hinaus
    if (z === 'stopped') { this.f.sy2.x = 8; this.f.sy2.v = 0; } this.werde(this.gestalt());
  }
  stecke(an) {  // in die Kante geht er immer in seiner ruhigen Form, sonst bliebe am Schluss ein Rest stehen. Was derweil kommt, gilt, sobald er wieder frei ist
    if (an === this.steckt) return; const z = an ? this.soll : this.danach; if (an) { this.zustand = 'idle'; this.fertig = 9; for (const b of [this.g, this.rolle]) if (b) b.eile = Math.max(1, (b.s - b.t) / .36); }
    this.steckt = an; this.danach = an ? z : ''; if (!an) this.zustand = z; this.H.forEach((h, i) => { h.t = !an && i < this._helfer ? 1 : 0; }); this.wach();
  }
  gestalt() { return this.spitz && ['speaking', 'thinking', 'listening'].includes(this.soll) ? 'idle' : this.soll; }  // mit einer Spitze bleibt er rund wie ein fallender Tropfen
  geste(name) { if (BAHN[name] && !this.ruhig && !this.spitz && !this.steckt && !EIL.has(this.soll)) { this.g = { ...BAHN[name], name, t: 0 }; this.rolle = null; this.wach(); } }
  dreheDich() { if (this.ruhig || this.g || this.rolle || this.spitz || this.steckt || this._helfer) return; this.rolle = { t: 0, s: 1.15, w: this.zeit % 2 < 1 ? 1 : -1 }; this.f.hoch.v -= 1.6; this.gedreht = this.zeit; this.wach(); }  // ein Purzelbaum: ducken, abheben, einmal herum, landen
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
  set helfer(n) { if (n === this._helfer) return; this._helfer = n; this.H.forEach((h, i) => { h.t = i < n && !this.steckt ? 1 : 0; if (this.ruhig) h.steh(); }); this.stoss(.5, n); this.wach(); }
  flow(vx, vy) { if (this.ruhig) return; const v = Math.hypot(vx, vy), m = v > 90 ? Math.tanh(v / (this.gr0 * 17)) / v : 0; if (this.zx === vx * m && this.zy === vy * m) return; this.zx = this.f.mx.t = vx * m; this.zy = this.f.my.t = vy * m; this.wach(); }
  zeige(x = 0, y = 0) { const s = 128 / this.gr0; this.f.sx.t = x * s; this.f.sy.t = y * s; this.spitz = !!(x || y); if (this.spitz) this.rolle = this.g = null; this.werde(this.gestalt()); if (this.ruhig) { this.f.sx.steh(); this.f.sy.steh(); } this.wach(); }
  // -- Bild für Bild ------------------------------------------------------------------------------------------------------------------------------------
  vorbereiten() { const alle = Object.keys(HOEHE), los = () => { const n = alle.find(x => !lager.has(x)); if (n && this.gl) { form(n); setTimeout(los, 120); } }; setTimeout(los, 900); }  // eine nach der anderen, damit später keine Verwandlung ruckelt
  wach() { if (!this.laeuft && this.gl && this.isConnected) { this.vorige = performance.now(); this.laeuft = requestAnimationFrame(t => this.bild(t)); } }
  connectedCallback() { if (!this.sieht) document.addEventListener('visibilitychange', this.sieht = () => { if (!document.hidden) { this.halt(); this.wach(); } }); this.wach(); }
  halt() { if (this.wartend) clearTimeout(this.laeuft); else cancelAnimationFrame(this.laeuft); this.laeuft = 0; this.wartend = false; }  // sonst liefen nach jedem Wiedersehen zwei Schleifen
  bild(t) {
    if (!this.gl) return void (this.laeuft = 0); const dt = Math.min(Math.max((t - this.vorige) / 1000, .001), .05); this.vorige = t;
    const mit = this.begleiter && this.begleiter.schritt(dt); if (mit === 'weg') return void (this.laeuft = 0);  // er steckt in der Kante, und nichts ist zu sehen: Dann rechnet nichts
    const allein = this.rechne(dt), weiter = mit ? 'ja' : allein; this.male(); this.laeuft = 0;  // erst jetzt: Ein wach() aus rechne() (Schwung nach einer Geste) finge sonst eine zweite Schleife an
    this.toggleAttribute('atmet', !weiter && this.name !== 'stopped' && !this.ruhig && !this.kante); if (!weiter || document.hidden) return;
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
    if (this.g) { this.g.t += dt * (this.g.eile || (EIL.has(da) ? 3 : 1)); if (this.g.t >= this.g.s) { this.g = null; this.f.hoch.v += 1.1; this.stoss(.7, t); } }
    if (this.rolle) { this.rolle.t += dt * (this.rolle.eile || (EIL.has(da) ? 2.5 : 1)); if (this.rolle.t >= this.rolle.s) { this.rolle = null; this.f.hoch.v -= 2; this.stoss(.5, t); } } else if (denkt && this.ueberlegt >= 0 && t - this.ueberlegt > 5 && this.seit > 2 && t - this.gedreht > 7.5) this.dreheDich();  // nur, wenn er wirklich überlegt: nicht beim Klicken, Zeichnen oder zwischen zwei Sätzen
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
    const j = this.kasten(); gl.uniform4f(u.uVonK, ...einpassen(this.von.kasten, j)); gl.uniform4f(u.uNachK, ...einpassen(this.nach.kasten, j)); gl.uniform2f(u.uMitte, ...mitte); gl.uniform1f(u.uM, f.m.x); gl.uniform4f(u.uKante, ...(this.kante || [0, 0, 1, 0])); gl.uniform4f(u.uKanteR, ...(this.kanteR || [1, 0, 2, 0])); gl.uniform1f(u.uKanteL, this.kanteL || 0); gl.uniform1f(u.uDicke, duenn * Math.min(1, hoch)); gl.uniform1f(u.uGr, this.gr); gl.uniform2fv(u.W, this.W); gl.uniform1f(u.uLaut, this.wellen); gl.uniform1f(u.uZeit, this.zeit % 1000); gl.uniform1f(u.uBoden, f.boden.x);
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

// == In der Bildschirmkante ==============================================================================================================================
// Er geht in ihr auf wie ein Tropfen in einer Oberfläche und ist dann ganz weg. Steht die Maus dort, wo er steckt, wölbt er sich ein kleines Stück heraus (die Kuppe). Daran lässt er sich
// herausziehen: Er dehnt sich, hängt noch an einem Hals und löst sich. Lässt man vorher los, schnellt er zurück. Gerufen quillt er sofort heraus, auch mitten im Verschwinden.
//   zustand  da | flug | hinein | schluss | weg | zug | heraus     fuehrt  gerade bestimmt er, wo die Figur ist     frei  erst dann gilt wieder jeder Zustand (hört zu, denkt, spricht), gerufen nach rund 0.2 s
//   weg(kante, x, y)  rechts, links, oben oder unten, an diesem Punkt der Kante     her(x, y)  heraus und dorthin     sitz(kante, x, y)  steckt schon dort, ohne Weg     ab()  sofort wieder wie sonst
//   maus(x, y)  die Maus steht an seiner Kante, ohne Angabe: nicht mehr      pack(x, y), zieh(x, y), los()  mit der Maus
// b, die Bühne: gr() wie gross er ist, setze(x, y) Ort der Figur, weg() ganz verschwunden, fertig(vx, vy) wieder draussen, mit diesem Schwung, geloest() hängt jetzt an der Maus, kuppe(an) ist sie zu sehen, ort() und ziel() der Figur, neu() ein anderer Zustand
const klemm = (x, a = 0, b = 1) => Math.min(Math.max(x, a), b), federt = (t, dauer = .4, d = .6) => { if (t <= 0) return 0; const w = TAU / dauer / 1.6, wd = w * Math.sqrt(1 - d * d); return 1 - Math.exp(-d * w * t) * (Math.cos(wd * t) + d * w / wd * Math.sin(wd * t)); };
const RICHTUNG = { rechts: [1, 0], links: [-1, 0], oben: [0, -1], unten: [0, 1] };
const NAH = { rechts: [38, -38, 2, 30.5], links: [38, -38, -2, 30.5], oben: [31, -30, 0, 38], unten: [30, -31, 0, 38] };  // sein Körper in Einheiten zur Kante hin: vorne, hinten, Mitte quer, halbe Breite quer
const ABSTAND = 56, HALS = 46, WEG = .56, KUPPE = 12, DAUERT = { hinein: .5, schluss: .1, heraus: .3 }, REST = .2;  // so weit vor der Kante hält er; Länge des Halses, und wie viel Weg er ausmacht; so weit wölbt er sich heraus. Einheiten und Sekunden
class Versteck {
  constructor(m, b) {
    Object.assign(this, { m, b, zustand: 'da', kante: 'rechts', x: 0, y: 0, t: 0, q: 0, licht: 0, lv: 0, lockt: 1, zeiger: null, zug: 0, zugZiel: 0, zv: 0, seit: 0, seitZiel: 0, kipp: 0, rest: 9, vx: 0, vy: 0, sieht: false }); m.begleiter = this;
    const c = this.tuch = document.createElement('canvas'); Object.assign(c.style, { position: 'fixed', width: '80px', height: '80px', margin: '-40px 0 0 -40px', zIndex: 3, pointerEvents: 'none', visibility: 'hidden' }); c.setAttribute('aria-hidden', 'true');  // nur für den letzten Rest des Fadens
  }
  get u() { return this.b.gr() / 128; }
  get fuehrt() { return ['flug', 'hinein', 'schluss', 'heraus'].includes(this.zustand); }
  get frei() { return !this.m.steckt; }
  get rand() { const [nx, ny] = RICHTUNG[this.kante]; return nx ? (nx > 0 ? innerWidth : 0) : ny > 0 ? innerHeight : 0; }
  setze(x, y) { this.x = x; this.y = y; this.b.setze(x, y); }
  geh(z) { this.zustand = z; this.t = 0; this.b.neu(); this.m.wach(); }
  halt() { const [nx, ny] = RICHTUNG[this.kante], d = ABSTAND * this.u; return nx ? [this.rand - nx * d, this.am] : [this.am, this.rand - ny * d]; }  // dort hält er, bevor er hineingeht
  ort(s, ein) { const [nx, ny] = RICHTUNG[this.kante]; return nx ? [this.rand - nx * ein, this.y + NAH[this.kante][2] * nx * this.u + s] : [this.x + s, this.rand - ny * ein]; }  // s Pixel an der Kante entlang ab seiner Stelle, ein Pixel in den Schirm hinein
  mass(x, y) { const [nx, ny] = RICHTUNG[this.kante], o = this.ort(0, 0); return nx ? [(this.rand - x) * nx, y - o[1]] : [(this.rand - y) * ny, x - o[0]]; }  // Abstand zu seiner Kante, Ort entlang der Kante
  // -- Was man ihm sagt --
  weg(kante, x, y) {
    if (!['da', 'heraus'].includes(this.zustand)) return; if (this.zustand === 'heraus' && this.q > .02 && this.kante === kante) { this.m.stecke(true); this.q0 = this.q; return this.geh('hinein'); }
    const m = this.m, [nx] = RICHTUNG[kante], anders = m.zustand !== 'idle' || m.spitz || !!m.g || !!m.rolle || m._helfer > 0, [ax, ay] = this.b.ort(); this.kante = kante; this.am = nx ? y : x; m.stecke(true); m.kante = null;
    this.x = ax; this.y = ay; this.von = [ax, ay]; this.nach = this.halt(); this.lang = klemm(.18 + Math.hypot(this.nach[0] - ax, this.nach[1] - ay) / 1700, anders ? .4 : .2, .52); this.q = this.q0 = 0; m.f.neig.v -= nx * 1.6; this.geh('flug');
  }
  her(x, y) {
    this.hin = [x, y]; if (this.zustand === 'da' || this.zustand === 'heraus') return; if (this.zustand === 'zug' && this.gepackt && this.R > 24) return void this.loese();  // er ist schon fast draussen: Dann hängt er eben an der Maus
    if (this.zustand === 'flug') { this.m.flow(0, 0); this.m.stecke(false); this.m.stoss(.5, this.m.zeit); this.geh('da'); return this.b.fertig(this.vx, this.vy); }
    const drin = ABSTAND - NAH[this.kante][1], vor = this.zustand === 'zug' ? this.R : this.vorn(); this.q0 = this.zustand === 'hinein' ? this.q : vor > .5 ? 1 - klemm(1 - (drin - vor) / (drin + 2)) ** .8 : 1;  // schaut schon seine Kuppe heraus, geht es von dort weiter
    if (this.zustand !== 'hinein') [this.x, this.y] = this.halt(); this.ab0 = [this.x, this.y]; this.gezupft = this.gepackt = false; this.licht = this.lv = 0; this.zeiger = null; this.sehen(false); this.geh('heraus');
  }
  sitz(kante, x, y) { this.kante = kante; this.am = RICHTUNG[kante][0] ? y : x; this.m.stecke(true); this.m.kante = null; this.licht = this.lv = 0; this.zeiger = null; this.gepackt = false; this.rest = 9; this.male(); this.sehen(false); this.geh('weg'); this.setze(...this.halt()); }
  ab() { if (this.zustand === 'da') return; this.m.kante = null; this.m.flow(0, 0); this.licht = this.lv = 0; this.zeiger = null; this.gepackt = false; this.rest = 9; this.male(); this.sehen(false); this.geh('da'); this.m.stecke(false); }
  maus(x, y) { this.zeiger = x === undefined ? null : [x, y]; if (this.zustand === 'weg') this.m.wach(); }
  sehen(an) { if (an !== this.sieht) this.b.kuppe(this.sieht = an); }
  vorn() { return KUPPE * this.licht * this.lockt; }  // so weit schaut die Kuppe heraus
  // -- Mit der Maus herausziehen: Zuerst wölbt er sich, dann hält ihn noch ein Hals, dann löst er sich --
  pack(x, y) { if (this.zustand !== 'weg') return; [this.zugAb, this.seitAb] = this.mass(x, y); this.zug = this.zugZiel = this.zv = this.seit = this.seitZiel = 0; this.gepackt = true; this.R = this.vor = this.vorn(); this.geh('zug'); }
  zieh(x, y) { if (this.zustand !== 'zug') return; const [d, s] = this.mass(x, y); this.zugZiel = Math.max(0, d - this.zugAb); this.seitZiel = s - this.seitAb; this.m.wach(); }
  los() { if (this.zustand === 'zug') { this.gepackt = false; this.zugZiel = 0; this.m.wach(); } }
  loese() {
    const [nx, ny] = RICHTUNG[this.kante], [, hinten, quer] = NAH[this.kante], u = this.u, o = this.ort(this.kipp * u, (this.R + hinten) * u), m = this.m; this.gepackt = false; this.zug = 0; this.licht = this.lv = 0; this.zeiger = null; this.reisst();
    this.q = 0; m.kante = null; this.sehen(false); this.setze(o[0] - (nx ? 0 : quer * u), o[1] - (nx ? quer * nx * u : 0)); this.geh('da'); m.stecke(false); m.stoss(.7, m.zeit); m.f.hoch.v += ny ? 1.6 : -1.3; m.f.neig.v += nx * 1.4; this.b.geloest(); return true;
  }
  reisst() { this.rest = 0; this.restOrt = this.ort(0, 0); }
  // -- Ein Bild weiter. 'weg': Es ist nichts zu sehen und nichts zu tun, true: Es geht weiter --
  schritt(dt) {
    if (this.zustand === 'da') { if (this.rest >= REST) return false; this.rest += dt; this.male(); return true; }
    this.t += dt; this.rest += dt; const m = this.m, u = this.u, [nx, ny] = RICHTUNG[this.kante], [vorn, hinten, quer, halb] = NAH[this.kante], t = this.t, z = this.zustand, enge = 6.4 / u / (2 * halb); this.kipp = 0;
    if (z === 'flug') {
      const w = klemm(t / this.lang), s = w ** 1.7 * (1 - .15 * (1 - w)), ax = this.x, ay = this.y; this.setze(misch(this.von[0], this.nach[0], s), misch(this.von[1], this.nach[1], s)); this.vx = (this.x - ax) / dt; this.vy = (this.y - ay) / dt; m.flow(this.vx * .3, this.vy * .3);
      if (w >= 1) { this.q0 = 0; this.geh('hinein'); m.flow(0, 0); }
    } else if (z === 'hinein') { const w = klemm(t / (DAUERT.hinein * (1 - this.q0 * .8))); this.q = misch(this.q0, 1, .45 * w + .55 * w * w); if (w >= 1) this.geh('schluss'); }
    else if (z === 'schluss') { if (t >= DAUERT.schluss) { m.kante = null; this.geh('weg'); this.b.weg(); } }
    else if (z === 'heraus') {
      const w = klemm(t / DAUERT.heraus), s = federt(t - .1, .36, .56), ax = this.x, ay = this.y, wohin = this.b.ziel(); this.q = this.q0 * (1 - w) ** 2.1; this.setze(misch(this.ab0[0], this.hin[0], s), misch(this.ab0[1], this.hin[1], s)); this.vx = (this.x - ax) / dt; this.vy = (this.y - ay) / dt;
      if (this.q < .16 && !this.gezupft) { this.gezupft = true; m.stecke(false); m.stoss(.62, m.zeit); m.f.hoch.v += ny ? 1.5 : -1.2; m.f.neig.v += nx * 1.3; this.reisst(); }
      if (w >= 1 && (t > .7 || Math.hypot(wohin[0] - this.hin[0], wohin[1] - this.hin[1]) > 2)) { m.kante = null; this.geh('da'); this.b.fertig(this.vx, this.vy); this.male(); return true; }  // will er schon weiter, dann ohne anzuhalten
    }
    // Wie viel von ihm schaut heraus. R: so weit reicht er in den Schirm, enge: Spalt, L: Länge des Halses, M: welcher Teil gerade in der Kante steckt
    const weit = (nx ? (this.rand - this.x) * nx : (this.rand - this.y) * ny) / u, q = this.q; let L = 0, spalt = enge, M = weit, drin = ['hinein', 'schluss', 'heraus'].includes(this.zustand) && q > .002;
    if (drin) { spalt = misch(.2, 1, sanft1(.16, .62, q)); L = HALS * sanft1(0, .24, q) * (1 - .55 * sanft1(.45, 1, q)); M = misch(weit - hinten, -2, 1 - (1 - q) ** 1.25) + hinten - WEG * (1 - spalt) * L; }
    // Die Kuppe: nur wenn er weg ist und die Maus an seiner Kante steht. Je näher sie ist, desto weiter schaut er heraus
    const an = this.zustand === 'zug' || this.zustand === 'weg' && this.zeiger ? 1 : 0, h = Math.min(dt, .03), lockt = this.zeiger ? 1 + .4 * sanft1(70, 8, Math.abs(this.mass(...this.zeiger)[1])) : this.lockt; this.lockt += (lockt - this.lockt) * (1 - Math.exp(-dt * 16));
    this.lv += (210 * (an - this.licht) - 19 * this.lv) * h; this.licht = Math.max(0, this.licht + this.lv * h); if (!an && this.licht < .004) this.licht = this.lv = 0; let still = Math.abs(an - this.licht) < .004 && Math.abs(this.lv) < .02 && Math.abs(lockt - this.lockt) < .004;
    if (this.zustand === 'zug') {
      const n = Math.max(1, Math.ceil(dt / .008)); for (let i = 0; i < n; i++) { const k = dt / n; if (this.gepackt) { this.zug += (this.zugZiel - this.zug) * (1 - Math.exp(-k * 38)); this.zv = 0; } else { this.zv += (-900 * this.zug - 46 * this.zv) * k; this.zug += this.zv * k; } }
      this.seit = misch(this.seit, this.gepackt ? this.seitZiel : 0, 1 - Math.exp(-dt * 26)); const d = this.zug / u, vor = misch(this.vor, KUPPE, sanft1(0, 12, d)), rein = vorn - hinten - vor, reicht = (vorn - hinten) * 1.18 / u, e = klemm(d / reicht);  // nach dieser Strecke löst er sich
      this.R = vor + d + 12 * sanft1(12, 74, d); spalt = misch(1, enge, sanft1(.12, .8, e)); M = hinten + vor + rein * (1 - (1 - e) ** Math.max(1, reicht / rein)); L = spalt > .97 ? 1 : klemm((this.R + hinten - M) / (WEG * (1 - spalt)), 1, 130); drin = this.R > .4;
      this.kipp = klemm(this.seit / u, -46, 46) * sanft1(10, 64, d); if (e >= 1 && this.gepackt) return this.loese(); still = this.gepackt && Math.abs(this.zugZiel - this.zug) < .1 && Math.abs(this.seitZiel - this.seit) < .1;
      if (!this.gepackt && this.zug < .5) { this.zug = 0; this.geh('weg'); }
    } else if (this.zustand === 'weg' && this.licht > .01) { drin = true; spalt = L = 1; M = hinten + this.vorn(); }
    m.kante = drin ? [weit, M, spalt, Math.max(L, 1)] : null; m.kanteR = [nx, ny, quer, this.kipp * (nx || -ny)]; m.kanteL = .5 * sanft1(0, .3, ['zug', 'weg'].includes(this.zustand) ? 1 : q); this.male();
    const weg = this.zustand === 'weg'; if (weg || this.zustand === 'zug') this.sehen(drin); return weg && !drin && !an ? 'weg' : !weg && this.zustand !== 'zug' || !still;
  }
  male() {  // eine kleine Linse aus Licht an der Kante: das Letzte vom Faden, wenn er sich gelöst hat
    const c = this.tuch, an = this.rest < REST && !!this.restOrt; if (!an) { if (c.style.visibility !== 'hidden') c.style.visibility = 'hidden'; return; }
    const f = Math.min(devicePixelRatio || 1, 4), v = sanft1(0, 1, this.rest / REST), a = 13 * (1 - v), hoch = 5 * (1 - v), [nx, ny] = RICHTUNG[this.kante], [ox, oy] = this.restOrt, g = c.getContext('2d'); if (!c.isConnected) document.body.append(c); if (c.width !== Math.round(80 * f)) c.width = c.height = Math.round(80 * f);
    c.style.left = ox + 'px'; c.style.top = oy + 'px'; c.style.visibility = ''; g.setTransform(f, 0, 0, f, 40 * f, 40 * f); g.clearRect(-40, -40, 80, 80); if (a < 1.5) return; g.globalAlpha = 1 - v ** 3;
    const ort = (s, ein) => nx ? [-nx * ein, s] : [s, -ny * ein], linse = (h, l, farbe) => { g.beginPath(); for (let i = 0; i <= 40; i++) { const w = i / 20 - 1; g.lineTo(...ort(w * a * l, h * (1 - w * w) ** 1.5)); } g.lineTo(...ort(a * l, -4)); g.lineTo(...ort(-a * l, -4)); g.closePath(); g.fillStyle = farbe; g.fill(); };
    g.save(); g.scale(nx ? 24 : a * 1.24, nx ? a * 1.24 : 24); const s = g.createRadialGradient(0, 0, 0, 0, 0, 1); for (const [o, k] of [[0, .34], [.45, .1], [1, 0]]) s.addColorStop(o, `rgba(95,217,198,${k})`); g.fillStyle = s; g.fillRect(-1, -1, 2, 2); g.restore();
    linse(hoch + 1.5, 1.06, 'rgba(8,46,42,.5)'); linse(hoch, 1, '#5fd9c6'); linse(hoch * .42, .6, '#b4f5ea');
  }
}
DirigentMorph.Versteck = Versteck;
if (!customElements.get('dirigent-morph')) customElements.define('dirigent-morph', DirigentMorph);
