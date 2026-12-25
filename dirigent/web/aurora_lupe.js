// Die Lupe der Marken (marken.js) als Glas aus Auroras Licht, solange sie gewählt ist. Wo sie liegt, wie gross sie ist und was darauf steht, bleibt gleich: Hier geht es nur ums Aussehen.
// In der Mitte ist das Bild genau und unverzerrt, die letzten elf Punkte biegt der Rand, und dort liegt das Licht. Beim Aufgehen ist sie zuerst ganz Licht, dann wird es klar. Danach steht das Bild still
// und rechnet nichts. Statt eines Strichs läuft Licht in Leserichtung über den Wortlaut und bleibt darauf liegen (Lichtfeld). Um ein Ding ohne Text, einen Knopf oder ein Symbol, ist das Glas rund (rund,
// zeigen.py). Geht er im selben Zug zur nächsten Stelle, bleibt es offen: Es gleitet hinüber, und das neue Bild zieht mit einem Lichtlauf hinein (wandle). Der Shader kommt aus dem Entwurf (die Linse).
// Dasselbe Glas ist auch der Lesestab (aurora_stab.js). Geht WebGL nicht, bleibt die Lupe, wie sie bei Morph ist.
const GLAS_RAND = 44, GLAS_BAND = 11, GLAS_RUND = 26, GLAS_AUF_MS = 520, GLAS_TOENE = { perle: [[.93, .985, 1], [.55, .8, 1], [.7, 1, .91]], aurora: [[.27, .91, .78], [.12, .5, 1], [.82, 1, .95]] };
const GLAS_FS = `#version 300 es
precision highp float;out vec4 aus;
uniform vec2 uG,uP,uTex,uTexA,uB;uniform float uJe,uE,uBand,uRund,uKlar,uMehr,uZeit,uLod,uSaum,uMa,uGanz,uKopf,uMu,uKante;uniform vec4 uVon,uVonA,uMk[12];uniform float uMs[12];uniform int uMn;uniform vec3 uC1,uC2,uC3;uniform sampler2D uBild,uAlt;
// uJe Seitenpixel je Bildpunkt, uB halbe Breite und Höhe, uP die Stelle in ihrer Mitte und uVon der Ausschnitt (Seitenpixel), uKlar 0 Licht bis 1 Glas, uSaum wie breit das Licht noch am Rand steht, uE Seitenpixel je Einheit der Figur
// uMk die Zeilen im Licht, uMs wo jede in der Leserichtung beginnt, uGanz ihre ganze Länge, uKopf so weit ist das Licht gelaufen, uMa wie deutlich, uMu heller Grund darunter     uKante links davon steht schon das neue Bild, rechts noch das alte (uAlt, uVonA, uTexA)
float glatt(float a,float b,float x){float u=clamp((x-a)/(b-a),0.,1.);return u*u*(3.-2.*u);}
float box(vec2 p,vec2 b,float r){r=min(r,min(b.x,b.y));vec2 q=abs(p)-b+r;return length(max(q,0.))+min(max(q.x,q.y),0.)-r;}
float hell(vec3 c){return dot(c,vec3(.299,.587,.114));}
vec4 kub(sampler2D uBild,vec2 uTex,vec2 uv){   // Catmull-Rom, danach die Kanten steiler: Kleine Schrift wird beim Vergrössern nicht matschig, und nichts schwingt über
  vec2 sp=uv*uTex,m=floor(sp-.5)+.5,f=sp-m,w0=f*(-.5+f*(1.-.5*f)),w1=1.+f*f*(-2.5+1.5*f),w2=f*(.5+f*(2.-1.5*f)),w3=f*f*(-.5+.5*f),w12=w1+w2,p0=(m-1.)/uTex,p3=(m+2.)/uTex,pm=(m+w2/w12)/uTex;
  vec4 s=textureLod(uBild,vec2(pm.x,p0.y),0.)*w12.x*w0.y+textureLod(uBild,vec2(p0.x,pm.y),0.)*w0.x*w12.y+textureLod(uBild,pm,0.)*w12.x*w12.y+textureLod(uBild,vec2(p3.x,pm.y),0.)*w3.x*w12.y+textureLod(uBild,vec2(pm.x,p3.y),0.)*w12.x*w3.y;
  s/=w12.x*w0.y+w0.x*w12.y+w12.x*w12.y+w3.x*w12.y+w12.x*w3.y;
  ivec2 i=ivec2(m),g=ivec2(uTex)-1;vec4 a=texelFetch(uBild,clamp(i,ivec2(0),g),0),b=texelFetch(uBild,clamp(i+ivec2(1,0),ivec2(0),g),0),c=texelFetch(uBild,clamp(i+ivec2(0,1),ivec2(0),g),0),d=texelFetch(uBild,clamp(i+ivec2(1),ivec2(0),g),0),lo=min(min(a,b),min(c,d)),ho=max(max(a,b),max(c,d));s=clamp(s,lo,ho);
  float l=hell(s.rgb),u=hell(lo.rgb),o=hell(ho.rgb),k=o-u;if(k>.02){float t=clamp((l-u)/k,0.,1.);s.rgb=clamp(s.rgb+(mix(t,t*t*(3.-2.*t),.75)-t)*k,0.,1.);}return s;}
vec4 hol(sampler2D uBild,vec4 uVon,vec2 uTex,vec2 s,vec2 dx,vec2 dy,float scharf){
  vec2 uv=(s-uVon.xy)/uVon.zw,o2=max(uVon.xy-s,s-uVon.xy-uVon.zw);float o=max(o2.x,o2.y);vec2 v=clamp(uv,vec2(0.),vec2(1.));vec4 c;
  if(scharf>.5)c=kub(uBild,uTex,v);else c=textureGrad(uBild,v,dx/uVon.zw,dy/uVon.zw);
  if(uLod>.03)c=mix(c,textureLod(uBild,v,uLod),min(uLod*1.6,1.));
  if(o>-.5){float w=log2(max(uTex.x/uVon.z,1.)*48.);vec4 r=textureLod(uBild,v,w);c=mix(c,vec4(r.rgb*mix(vec3(1.),uC1,.5)*(.985-.05*glatt(0.,40.,o)),r.a),glatt(-.5,1.5,o));}   // hinter dem Ausschnitt gibt es nichts zu lesen: dieselbe Farbe, ganz weich
  return c;}
vec4 glasbild(sampler2D b,vec4 von,vec2 tex,vec2 sp,vec2 dx,vec2 dy,vec2 n,float x){   // das vergrösserte Bild, am Rand brechen Rot und Blau ein Haar verschieden
  float eng=step(tex.x/von.z*uJe/uMehr,1.05),fein=eng*(1.-glatt(.12,.38,x));vec4 g=vec4(0.);
  if(fein>0.||x<=0.)g=hol(b,von,tex,sp,dx,dy,eng);if(x>0.&&fein<1.){vec2 f=n*1.6*x;vec4 m=hol(b,von,tex,sp,dx,dy,0.),w=vec4(hol(b,von,tex,sp-f,dx,dy,0.).r,m.g,hol(b,von,tex,sp+f,dx,dy,0.).b,m.a);g=mix(w,g,fein);}return g;}
void main(){
  vec2 k=vec2(gl_FragCoord.x-uG.x*.5,uG.y*.5-gl_FragCoord.y)*uJe;float px=uJe,klein=min(uB.x,uB.y);vec2 kern=max(abs(k)-uB+uRund,0.)*sign(k);float l=length(kern),d=box(k,uB,uRund),rho=1.-max(-d,0.)/klein,rand=glatt(px*.75,-px*.75,d);
  vec2 n=kern/max(l,.001),nl=normalize(mix(n,normalize(k/uB+1e-4),glatt(.3*uRund,.9*uRund,-d))+1e-5);float fein2=max(1.+.5*glatt(1.,2.,uB.x/uB.y),min(17./uBand,1.7)),ip=max(-d,0.),iq=ip*mix(1.,fein2,uKlar),zu=dot(nl,vec2(-.6,-.8)),li=glatt(-.35,1.,zu),gegen=glatt(.55,1.,-zu),br=2.1+uSaum*min(klein,115.)*(.16+.44*li),ring=min(1.,mix(.5+.42*li+.2*gegen,.96,uSaum*.8)*exp(-pow(ip/br,2.))+(.1+.16*li+.06*gegen)*exp(-iq/7.)),frei=glatt(0.,1.,uKlar*1.4-.4*rho*rho),schleier=1.-frei*(1.-ring);   // schleier: so viel Licht liegt noch über dem Bild. Es zieht sich zum Rand zurück, auf der Seite, von der es kommt, bleibt es am längsten
  vec4 ich=vec4(0.);if(rand>0.&&schleier>.003){   // ihr Körper: drei Farben, die ineinander ziehen, Licht von oben links
    vec2 q=k/uB;float t=uZeit*.55;vec2 w=q+.42*vec2(sin(q.y*1.7+t*1.3+1.),cos(q.x*1.5-t));w+=.22*vec2(sin(w.y*2.6-t*1.7),sin(w.x*2.4+t*1.1));
    float a=.5+.5*sin(w.x*1.25+w.y*1.6+t*.8),b=.5+.5*sin(w.y*1.9-w.x*1.3-t*1.2+2.);vec3 c=mix(uC1,uC2,glatt(.08,.95,a));c=mix(c,uC3,b*b*.62);
    float innen=max(-d,0.)/uE,oben=exp(-dot(q-vec2(-.34,-.44),q-vec2(-.34,-.44))*2.6);c=mix(c,vec3(1.),oben*.4);
    float saum=exp(-innen/2.6)*glatt(-.9,.9,q.y+.25);c=mix(c,uC2*.86,saum*.5);c*=mix(vec3(1.),uC2/max(uC2.r,max(uC2.g,uC2.b)),.34*glatt(-.2,1.1,q.y));c+=exp(-innen/1.2)*glatt(.35,-.9,q.y)*.18;ich=vec4(min(c,vec3(1.)),1.);}
  if(uKlar>.001&&rand>0.){   // das Glas
    float x=clamp(1.-ip/uBand,0.,1.),bg=x*x*x,flach=glatt(.05,.5,1.-uRund/klein);vec2 sp=uP+k/uMehr+kern*max(1.-1./uMehr,.42*flach)*bg/uMehr;vec4 g;
    float biege=k.y/uB.y,neben=k.x-uKante+16.*biege*biege,an=step(-1e4,-abs(uKante)),neu=glatt(8.,-8.,neben),sl=an*(neben<0.?exp(neben/44.)*(1.-.35*glatt(0.,-30.,neben)):exp(-neben*neben/190.));sp.x-=an*exp(-neben*neben/500.)*4.*sign(neben)*(1.-exp(-abs(neben)/7.))/uMehr;   // vorn eine weiche Kante, dahinter zieht das Licht kurz nach. An der Kante bricht sich das Bild ein wenig, wie unter einem Tropfen
    vec2 dx=dFdx(sp)*(1.+4.*x*x),dy=dFdy(sp)*(1.+4.*x*x);if(neu>.999)g=glasbild(uBild,uVon,uTex,sp,dx,dy,n,x);else if(neu<.001)g=glasbild(uAlt,uVonA,uTexA,sp,dx,dy,n,x);else g=mix(glasbild(uAlt,uVonA,uTexA,sp,dx,dy,n,x),glasbild(uBild,uVon,uTex,sp,dx,dy,n,x),neu);
    if(sl>.004){vec3 lf=mix(uC3,uC2,.5+.5*clamp(k.y/uB.y,-1.,1.));g.rgb=mix(1.-(1.-g.rgb)*(1.-lf*sl*.34),g.rgb*mix(vec3(1.),lf,sl*.75),uMu);}
    if(uMa>.003){   // die Stelle, um die es geht: Das Licht liegt auf dem Bildschirm, nicht auf dem Glas, es wird mit vergrössert und mit gebogen
      float a=0.,pos=0.,hoehe=.5,hof=0.,front=0.;
      for(int i=0;i<uMn;i++){vec4 r=uMk[i];vec2 h=r.zw*.5,m=sp-r.xy-h;float lauf=uMs[i]+sp.x-r.x,da=glatt(0.,-26.,(lauf-uKopf)*uMehr),dm=box(m,h+vec2(.2*r.w,.04*r.w+.5),.4*r.w)*uMehr,q=glatt(.8,-.8,dm)*da;
        hof=max(hof,exp(-max(dm,0.)/5.)*da);if(q>a){a=q;pos=clamp(lauf/uGanz,0.,1.);hoehe=clamp(.5+m.y/max(r.w,1.),0.,1.);front=exp(-pow((lauf-uKopf+20./uMehr)*uMehr/24.,2.));}}
      vec3 mf=mix(uC3,uC2,glatt(0.,1.,pos*1.1-.05));float st=a*uMa*(.8+.2*hoehe);vec3 h1=g.rgb*mix(vec3(1.),mf*mf,clamp(st*(.44+.34*front),0.,1.)),d1=1.-(1.-g.rgb)*(1.-mf*clamp(st*(.27+.2*front)+hof*uMa*.05,0.,1.));g.rgb=mix(d1,h1,uMu);}   // auf Hell färbt es wie ein Leuchtstift, auf Dunkel leuchtet es leise
    g.rgb*=1.-.1*glatt(1.2*uBand,0.,ip)*(1.-li);float glanz=glatt(.5,1.,zu)*glatt(2.,5.5,iq)*glatt(15.,5.5,iq)*.34+gegen*glatt(1.5,4.,iq)*glatt(12.,4.,iq)*.13;g=g*(1.-glanz)+vec4(mix(uC1,vec3(1.),.5),1.)*glanz;
    ich=g*(1.-schleier)+ich*schleier;}
  float au=max(d,0.)/uE,schein=(1.-rand)*mix(.28*exp(-au/7.5)+.09*exp(-au/22.),.2*exp(-au/5.5)+.07*exp(-au/20.),uKlar),ds=max(box(k-vec2(0.,5.),uB,uRund),0.),sch=(1.-rand)*(.09*exp(-ds/8.)+.09*exp(-ds/27.));   // aussen ein Schein, den man nur auf Dunkel sieht, und ein weicher Schatten, den man nur auf Hell sieht
  vec2 m=min(gl_FragCoord.xy,uG-gl_FragCoord.xy)*uJe;float weich=glatt(0.,22.,min(m.x,m.y));schein*=weich;sch*=weich;
  vec3 rgb=ich.rgb*rand+mix(uC1,uC2,.4)*schein*.8;float al=ich.a*rand+schein*.72;al+=sch*(1.-al);aus=vec4(min(rgb,vec3(1.)),clamp(al,0.,1.));}`;
let glas = null, glasWeg = 0;  // {c, gl, u, liegt}: eine Zeichenfläche für alle; liegt: welche Bilder die Grafikkarte gerade hat; false: Es geht hier nicht. glasWeg: so oft nahm die Karte sie in der letzten Minute weg
const glasSanft = (a, b, x) => { const u = klemme((x - a) / (b - a), 0, 1); return u * u * (3 - 2 * u); }, glasDicht = () => Math.min(devicePixelRatio || 1, 4), glasTon = () => GLAS_TOENE[flug ? flug.m.toene : 'aurora'] || GLAS_TOENE.aurora;
function glasDa() {
  if (glas !== null) return glas; glas = false;
  try {
    const c = document.createElement('canvas'), gl = c.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: false, depth: false, powerPreference: 'low-power' }); if (!gl) return false;
    c.addEventListener('webglcontextlost', () => { if (!glas || glas.c !== c) return; glas = ++glasWeg > 2 ? false : null; setTimeout(() => { glasWeg--; }, 60000); setTimeout(() => { for (const m of marken.values()) if (m.lupe && m.lupe.glas && !maleGlas(m, 1)) glasAb(m); }, 400); });  // was offen ist, bekommt sein Glas neu, sonst liegt wieder das Bild da wie bei Morph
    const teil = (art, q) => { const s = gl.createShader(art); gl.shaderSource(s, q); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; }, p = gl.createProgram(); gl.attachShader(p, teil(gl.VERTEX_SHADER, '#version 300 es\nin vec2 a;void main(){gl_Position=vec4(a,0.,1.);}')); gl.attachShader(p, teil(gl.FRAGMENT_SHADER, GLAS_FS)); gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) return false; gl.useProgram(p); gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW); const a = gl.getAttribLocation(p, 'a'); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 2, gl.FLOAT, false, 0, 0);
    const u = {}; for (let i = 0, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i < n; i++) { const k = gl.getActiveUniform(p, i).name; u[k.replace('[0]', '')] = gl.getUniformLocation(p, k); }
    for (const i of [0, 1]) { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, gl.createTexture()); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4)); gl.generateMipmap(gl.TEXTURE_2D); } gl.uniform1i(u.uBild, 0); gl.uniform1i(u.uAlt, 1); glas = { c, gl, u, liegt: [null, null], max: gl.getParameter(gl.MAX_TEXTURE_SIZE) }; globalThis.grafik?.da('lupe', c, gl);
  } catch (e) { console.warn('Lupe', e); }
  return glas;
}
function glasBild(G, i, bild) {  // das Bild mit allen Verkleinerungen, damit am gebogenen Rand nichts flimmert
  if (G.liegt[i] === bild) return; const { gl } = G; G.liegt[i] = bild; gl.activeTexture(gl.TEXTURE0 + i); gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, bild); gl.generateMipmap(gl.TEXTURE_2D);
  for (const [n, w] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, n, w);
}
// Ein Bild des Glases auf die Fläche f. g: {b, h: so gross ist die Fläche innen (Seitenpixel, dazu ringsum GLAS_RAND), B: halbe Breite und Höhe des Glases, rund, band, bild, von: [links, oben, breit, hoch], p: was in der Mitte steht,
// mehr, klar, felder: [[x, y, b, h]], ma, lauf: 0 bis 1, mu, alt, vonAlt, kante}
function glasMal(f, g) {
  const G = glasDa(); if (!G) return false; const { c, gl, u } = G, dpr = glasDicht(), b = Math.round((g.b + 2 * GLAS_RAND) * dpr), h = Math.round((g.h + 2 * GLAS_RAND) * dpr); if (Math.max(b, h, g.bild.naturalWidth, g.bild.naturalHeight) > G.max) return false;
  if (c.width !== b || c.height !== h) { c.width = b; c.height = h; } gl.viewport(0, 0, b, h); glasBild(G, 0, g.bild); if (g.alt) glasBild(G, 1, g.alt); let lang = 0; const M = (g.felder || []).slice(0, 12).map(q => { const e = [...q, lang]; lang += q[2]; return e; });
  for (const [n, w] of [['uG', [b, h]], ['uP', g.p], ['uTex', [g.bild.naturalWidth, g.bild.naturalHeight]], ['uTexA', g.alt ? [g.alt.naturalWidth, g.alt.naturalHeight] : [1, 1]], ['uB', g.B]]) gl.uniform2f(u[n], ...w); gl.uniform4f(u.uVon, ...g.von); gl.uniform4f(u.uVonA, ...g.vonAlt || [0, 0, 1, 1]);
  for (const [n, w] of [['uJe', 1 / dpr], ['uE', 120 * mass / 128], ['uBand', g.band ?? GLAS_BAND], ['uRund', g.rund], ['uKlar', g.klar], ['uMehr', g.mehr], ['uZeit', 3], ['uLod', 3 * (1 - glasSanft(.3, .95, g.klar))], ['uSaum', 1 - glasSanft(.12, .96, g.klar)], ['uMa', M.length ? g.ma ?? 1 : 0], ['uGanz', Math.max(lang, 1)], ['uKopf', -14 + (lang + 28 + 44 / g.mehr) * (g.lauf ?? 1)], ['uMu', g.mu ?? 1], ['uKante', g.kante ?? 1e6]]) gl.uniform1f(u[n], w);
  gl.uniform1i(u.uMn, M.length); if (M.length) { gl.uniform4fv(u.uMk, M.flatMap(m => m.slice(0, 4))); gl.uniform1fv(u.uMs, M.map(m => m[4])); } glasTon().forEach((t, i) => gl.uniform3f(u['uC' + (i + 1)], ...t));
  gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); gl.drawArrays(gl.TRIANGLES, 0, 3); if (f.width !== b || f.height !== h) { f.width = b; f.height = h; Object.assign(f.style, { left: -GLAS_RAND + 'px', top: -GLAS_RAND + 'px', width: b / dpr + 'px', height: h / dpr + 'px' }); }
  const z = f.getContext('2d'); z.clearRect(0, 0, b, h); z.drawImage(c, 0, 0); return true;
}
function glasHell(bild) {  // wie hell es dort im Mittel ist: Auf Hell färbt das Licht, auf Dunkel leuchtet es
  const c = document.createElement('canvas'); c.width = c.height = 8; const g = c.getContext('2d', { willReadFrequently: true }); g.imageSmoothingQuality = 'high'; g.drawImage(bild, 0, 0, 8, 8); const d = g.getImageData(0, 0, 8, 8).data; let n = 0; for (let i = 0; i < 256; i += 4) n += d[i] * .3 + d[i + 1] * .59 + d[i + 2] * .11; return glasSanft(.4, .62, n / 64 / 255);
}
const glasFeld = ([l, o, r, u]) => { const [a, b] = seite(l, o), [c, d] = seite(r, u); return [a, b, c - a, d - b]; }, glasStreifen = m => (m.form.lupe && m.form.lupe.felder || []).map(glasFeld);  // die Zeilen des Wortlauts, in Seitenpixeln
function maleGlas(m, klar, lauf = 1, w = null) {  // ein Bild davon auf ihre Fläche. w: Es kommt eben von einer anderen Stelle (wandle)
  const L = m.lupe, bild = L.e.querySelector('img'), r = w ? w.r : L.r, q = m.form.lupe; if (!r || !q || !bild.naturalWidth) return false; L.mu ??= glasHell(bild); const von = glasFeld([q.x, q.y, q.x2, q.y2]), p = [von[0] + von[2] / 2, von[1] + von[3] / 2], mehr = L.r.width / Math.max(von[2], 1), B = [r.width / 2, r.height / 2]; let mit = {};
  if (w) { const k = w.mehr / mehr; mit = { alt: w.bild, vonAlt: [p[0] - w.von[2] * k / 2, p[1] - w.von[3] * k / 2, w.von[2] * k, w.von[3] * k], kante: -B[0] - 30 + (2 * B[0] + 220) * w.lauf }; }
  const gut = glasMal(L.glas, { b: r.width, h: r.height, B, rund: Math.min(q.rund ? 1e4 : GLAS_RUND, ...B), bild, von, p, mehr, klar, felder: glasStreifen(m), lauf, mu: L.mu, ...mit }); if (gut) L.glasIst = [L.glas.width, L.glas.height, klar].join(); return gut;
}
function glasAn(m, auf, von = null) {  // auf: Sie geht eben auf. von: die Lupe von eben, aus der sie wird
  if (!m.lupe || m.lupe.glas) return; const L = m.lupe; L.glas = document.createElement('canvas'); L.glas.setAttribute('aria-hidden', 'true'); if (!maleGlas(m, auf && !ruhig && !von ? 0 : 1, auf && !ruhig ? 0 : 1)) { L.glas = null; return; } L.e.append(L.glas); L.e.classList.add('glas'); glasStriche(m); if (!auf || ruhig) return;
  const ab = performance.now(), lang = glasStreifen(m).reduce((n, q) => n + q[2], 0) * m.form.lupe.mal, liest = klemme(lang, 420, 1300), spaet = von ? 500 : 420, wandel = von ? 850 : 0, bild = jetzt => {
    if (m.lupe !== L || !L.glas) return; const t = jetzt - ab, w = klemme(t / GLAS_AUF_MS, 0, 1), l = klemme((t - spaet) / liest, 0, 1), g = klemme(t / wandel, 0, 1), s = g * g * (3 - 2 * g), da = wandel ? t >= wandel : w >= 1; let W = null;
    if (wandel && g < 1) { const s2 = glasSanft(0, .72, g); W = { ...von, lauf: s * .7 + g * .3, r: { width: von.r.width + (L.r.width - von.r.width) * s2, height: von.r.height + (L.r.height - von.r.height) * s2 } }; Object.assign(L.e.style, { left: von.r.left + (L.r.left - von.r.left) * s2 + 'px', top: von.r.top + (L.r.top - von.r.top) * s2 + 'px', width: W.r.width + 'px', height: W.r.height + 'px' }); } else if (wandel) lupeRechteck(m);
    if (maleGlas(m, wandel || da ? 1 : 1 - (1 - w) ** 2, l * l * (3 - 2 * l) * .6 + l * .4, W) && (!da || l < 1 && lang)) requestAnimationFrame(bild);
  }; requestAnimationFrame(bild);
}
const lupeRechteck = m => { const { e, r } = m.lupe; Object.assign(e.style, { left: r.left + 'px', top: r.top + 'px', width: r.width + 'px', height: r.height + 'px' }); };
function glasStriche(m) { const L = m.lupe; if (L) L.g.style.display = L.glas && (glasStreifen(m).length || m.form.lupe && m.form.lupe.rund) ? 'none' : ''; }  // wo das Licht liegt, braucht es keinen Strich mehr
function glasNeu(m) { const L = m.lupe; if (!L || !L.glas) return; const dpr = glasDicht(); if (L.glasIst && !L.glasIst.startsWith([Math.round((L.r.width + 2 * GLAS_RAND) * dpr), Math.round((L.r.height + 2 * GLAS_RAND) * dpr)].join())) maleGlas(m, 1); }  // die Bühne liegt jetzt auf einem Bildschirm mit anderer Skalierung
function glasAb(m) { m.lupe.glas.remove(); m.lupe.glas = null; m.lupe.e.classList.remove('glas'); glasStriche(m); }
function lupenGlas(an) { if (an && !glas && glasWeg < 3) glas = null; for (const m of marken.values()) if (m.lupe) { if (an) glasAn(m); else if (m.lupe.glas) glasAb(m); } if (!an && glas) { const { c, gl } = glas; glas = null; if (!gl.isContextLost()) { globalThis.grafik?.frei(c); gl.getExtension('WEBGL_lose_context')?.loseContext(); } } }  // die Figur wechselt, während eine offen ist
// Er geht im selben Zug zur nächsten Stelle: Was die Lupe eben zeigte und wo sie lag. Damit beginnt die nächste (marken.js), und die alte ist sofort weg
function wandle(m) { const L = m.lupe, q = m.form.lupe, bild = L && L.e.querySelector('img'); if (!flug || ruhig || !L || !L.glas || !L.steht || !q) return null; const von = glasFeld([q.x, q.y, q.x2, q.y2]); return { bild, von, r: L.r, mehr: L.r.width / Math.max(von[2], 1), e: L.e, g: L.g }; }
