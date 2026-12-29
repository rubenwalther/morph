// Skin "Aurora": Morph as a soft body of light, an alternative to dirigent-morph (morph.js) with
// the same members. One file, no network, no library, WebGL 2.
// <dirigent-aurora>: look auto (default: pearl, in dark mode aurora) | perle | aurora; isDark; size
// in pixels (120).
// state idle | listening | thinking | speaking | confirm | stopped | error; level 0..1; effort
// 0..5; tint mint | gelb | rot | grau | violett | gold | mond | tief; sign frage | mond | '';
// helperCount 0..4; isFlowing; isCalm; isAsleep; isPondering.
// flow(vx, vy); pointTo(x, y), pointTo(); gesture(haken | mappe | mond | unendlich | zwei);
// nudge(strength); press(); step(dt), draw(), wake(), halt(), resize(), prepare(); works; the event
// "weg" when the graphics card fails; dispose() gives its surface back, after which it is only a
// shell; offset in units (only for hiding).
// companion takes one step before every image (aurora_buehne.js: flight, home, edge) and says
// whether to go on. stow(isStowed): while she is in the edge she is calm, and every new state
// waits.
// Every shape says something: round = here, swaying = listening, three drops = thinking, ribbon =
// speaking, open ring = waiting for a yes, flat lens = stopped, two halves = an error.
// Everything inside is in units: 128 are one size, the middle is (0, 0), y points down.
(() => {
  const TAU = Math.PI * 2,
    CANVAS_WIDTH = 256,
    CANVAS_HEIGHT = 214,
    ROPE_POINTS = 30,
    RADIUS = 30.5;
  const clamp = (x, min = 0, max = 1) => Math.min(Math.max(x, min), max),
    mix = (from, to, t) => from + (to - from) * t,
    smooth = (from, to, x) => {
      const t = clamp((x - from) / (to - from));
      return t * t * (3 - 2 * t);
    };
  const COLORS = {
    // Three colours each that flow into one another. Every tint has a meaning, as in morph.js.
    perle: {
      mint: [
        [0.93, 0.985, 1],
        [0.55, 0.8, 1],
        [0.7, 1, 0.91],
      ],
      gelb: [
        [1, 0.93, 0.72],
        [1, 0.68, 0.2],
        [1, 1, 0.93],
      ],
      rot: [
        [1, 0.74, 0.72],
        [0.97, 0.25, 0.33],
        [1, 0.93, 0.91],
      ],
      grau: [
        [0.83, 0.85, 0.87],
        [0.58, 0.62, 0.67],
        [0.93, 0.94, 0.95],
      ],
      violett: [
        [0.95, 0.91, 1],
        [0.67, 0.5, 1],
        [0.72, 0.9, 1],
      ],
      gold: [
        [1, 0.95, 0.8],
        [0.9, 0.64, 0.2],
        [1, 1, 0.93],
      ],
      mond: [
        [0.92, 0.94, 1],
        [0.5, 0.58, 0.9],
        [0.8, 0.87, 1],
      ],
      tief: [
        [0.82, 0.93, 1],
        [0.16, 0.46, 1],
        [0.55, 0.88, 1],
      ],
    },
    aurora: {
      mint: [
        [0.27, 0.91, 0.78],
        [0.12, 0.5, 1],
        [0.82, 1, 0.95],
      ],
      gelb: [
        [1, 0.8, 0.34],
        [1, 0.56, 0.12],
        [1, 0.96, 0.8],
      ],
      rot: [
        [1, 0.47, 0.45],
        [0.93, 0.16, 0.3],
        [1, 0.85, 0.8],
      ],
      grau: [
        [0.68, 0.71, 0.74],
        [0.42, 0.46, 0.52],
        [0.88, 0.9, 0.92],
      ],
      violett: [
        [0.66, 0.52, 1],
        [0.36, 0.24, 0.95],
        [0.9, 0.85, 1],
      ],
      gold: [
        [1, 0.82, 0.4],
        [0.82, 0.52, 0.1],
        [1, 0.96, 0.78],
      ],
      mond: [
        [0.6, 0.69, 0.98],
        [0.3, 0.38, 0.8],
        [0.88, 0.92, 1],
      ],
      tief: [
        [0.16, 0.62, 1],
        [0.1, 0.26, 0.95],
        [0.7, 0.92, 1],
      ],
    },
  };
  // Line, frame and caret are thin: on white they need richer colours than the pearl.
  const FINE_COLORS = {
    mint: [
      [0.45, 0.76, 1],
      [0.13, 0.48, 0.97],
      [0.36, 0.82, 0.92],
    ],
    gelb: [
      [1, 0.76, 0.28],
      [0.95, 0.56, 0.05],
      [1, 0.86, 0.5],
    ],
  };
  const VERTEX_SHADER = `#version 300 es
in vec2 a;void main(){gl_Position=vec4(a,0.,1.);}`;
  const FRAGMENT_SHADER = `#version 300 es
precision highp float;out vec4 outColor;
uniform vec2 uSize,uSquash,uSpace;uniform vec3 uSweep;uniform float uPixel,uTime;uniform vec4 uBox;uniform vec2 uOffset,uPull;uniform vec3 uTip,uWave;uniform float uThinking,uTightness,uPhase,uRibbon,uHollow,uMoon,uDent,uLean;uniform float uLevels[16];
uniform vec3 uHelpers[6];uniform vec4 uHomeDrop;uniform float uRope;uniform vec3 uRopePoints[${ROPE_POINTS}];uniform vec3 uC1,uC2,uC3;uniform float uRainbow,uFlash,uMatte;uniform vec2 uRipple;uniform vec4 uRim,uRim2;uniform float uRimShift;
float ramp(float a,float b,float x){float u=clamp((x-a)/(b-a),0.,1.);return u*u*(3.-2.*u);}
float smin(float a,float b,float k){float h=max(k-abs(a-b),0.)/k;return min(a,b)-h*h*k*.25;}
float box(vec2 p,vec2 b,float r){r=min(r,min(b.x,b.y));vec2 q=abs(p)-b+r;return length(max(q,0.))+min(max(q.x,q.y),0.)-r;}
float teardrop(vec2 p,vec2 a,vec2 b,float ra,float rb){vec2 ba=b-a;float l2=max(dot(ba,ba),.01),rr=ra-rb,a2=l2-rr*rr;if(a2<=0.)return min(length(p-a)-ra,length(p-b)-rb);float il=1./l2;vec2 pa=p-a;float y=dot(pa,ba),z=y-l2;vec2 xx=pa*l2-ba*y;float x2=dot(xx,xx),y2=y*y*l2,z2=z*z*l2,k=sign(rr)*rr*rr*x2;
  if(sign(z)*a2*z2>k)return sqrt(x2+z2)*il-rb;if(sign(y)*a2*y2<k)return sqrt(x2+y2)*il-ra;return(sqrt(x2*a2*il)+y*rr)*il-ra;}
// middle of the pointer: close behind the tip, at most 24.6 units
vec2 pointerCenter(){float l=length(uTip.xy);return l<.01?vec2(0.):uTip.xy*(1.-min(l,24.6)/l);}
float bodyShape(vec2 p){
  vec2 q=p/uSquash;q.x+=uLean*q.y;
  if(uRibbon>.001){float e=min(abs(q.x/uBox.x),1.);q.y+=uRibbon*(2.+uLevels[8]*.5)*sin(q.x*.082-uTime*11.)*(1.-e*e);}
  float d=box(q,uBox.xy,uBox.z);
// listening: the voice swings inside her
  if(uWave.x>.001){float w=atan(q.y,q.x);d-=uWave.x*((1.+4.4*uWave.y)*sin(w*2.+uTime*1.7)+(.7+2.4*uWave.y)*sin(w*3.-uTime*2.3+1.)+(.4+1.2*uWave.y)*sin(w*4.+uTime*3.1+2.));}
// a nudge runs through her once
  if(uWave.z>.001){float w=atan(q.y,q.x);d-=uWave.z*2.6*sin(w*2.-uTime*17.);}
  if(uRibbon>.001){float x=clamp((q.x/uBox.x*.5+.5)*15.,0.,15.);int i=int(x+.5);float f=x-float(i),s=.5*(.5-f)*(.5-f)*uLevels[max(i-1,0)]+(.75-f*f)*uLevels[i]+.5*(.5+f)*(.5+f)*uLevels[min(i+1,15)],e=min(abs(q.x/uBox.x),1.);d-=uRibbon*s*(1.-e*e*e);}
  d=max(d,-(d+uHollow));
// she turns into a crescent: a pause
  if(uMoon>.001)d=max(d,-(length(q-vec2(mix(66.,13.,uMoon),mix(-30.,-7.,uMoon)))-uBox.x*.86));
// she is in two: it did not work
  if(uDent>.001){vec2 n=vec2(.5,.866),v=uDent*(n*1.6+vec2(-n.y,n.x)*4.6);float g=2.7*uDent,o=dot(q,n),k=6.*min(uDent,1.)+.01;d=min(-smin(-box(q-v,uBox.xy,uBox.z),o-g,k),-smin(-box(q+v,uBox.xy,uBox.z),-o-g,k));}
  if(uThinking>.001){float e=1e3;for(int i=0;i<3;i++){float a=float(i)*2.0944+uPhase,r=(16.5+4.2*sin(uPhase*.62+float(i)*2.1))*(1.-.36*uTightness);e=smin(e,length(q-r*vec2(cos(a),sin(a)))-(10.2+1.7*sin(uPhase*.79+float(i)*2.)),9.5);}d=mix(d,e,uThinking)-6.*uThinking*(1.-uThinking);}
// right now she is all line
  if(uBox.w>.5)d=90.;
  d*=min(uSquash.x,uSquash.y);
// she glides to the place and turns into the pointer on the way; the tip sits exactly on it
  if(uTip.z>.001){float e=uTip.z,r=mix(min(uBox.x,uBox.y),10.9,e);vec2 b=pointerCenter()*e;d=mix(d,teardrop(p,mix(b,uTip.xy,e),b,mix(r-.5,1.7,e),r),ramp(0.,.22,e));}
  for(int i=0;i<6;i++)if(uHelpers[i].z>.2)d=smin(d,length(p-uHelpers[i].xy)-uHelpers[i].z,7.);
// the drop that stays at home
  if(uHomeDrop.z>.2)d=smin(d,length(p-uHomeDrop.xy)-uHomeDrop.z,max(uHomeDrop.w,.01));
  if(uRope>.5){float e=1e3;for(int i=0;i<${ROPE_POINTS}-1;i++){vec2 a=uRopePoints[i].xy,b=uRopePoints[i+1].xy-a,c=p-a;float h=clamp(dot(c,b)/max(dot(b,b),.001),0.,1.);e=min(e,length(c-b*h)-mix(uRopePoints[i].z,uRopePoints[i+1].z,h));}d=smin(d,e,6.);}
  return d;}
// distance to herself, without the rim at the edge: only she glows and casts a shadow
float selfDistance;
// the same plus the edge of the screen, where she merges like a drop with a surface
float shape(vec2 p){
  if(uRim.w<.01)return selfDistance=bodyShape(p-uOffset);vec2 n=uRim.xy,t=vec2(-n.y,n.x),c=n*uRim2.x+t*uRimShift;float e=uRim.z-dot(p,n),d=bodyShape(p-c);
  if(uRim2.w>.01){vec2 a=n*(uRim.z+3.)+t*uRimShift*.25;d=smin(d,teardrop(p,a,c,mix(3.,11.,uRim2.w),mix(1.,7.,uRim2.w)),9.);}
  selfDistance=d;float s=dot(p,t)-uRimShift*.25,l=max(uRim2.y,.01);d=smin(d,e+1.6+22.*ramp(l*.45,l*1.05,abs(s)),uRim.w);return max(d,-e);}
void main(){
  vec2 p=vec2(gl_FragCoord.x-uSize.x*.5,uSize.y*.5-gl_FragCoord.y)*uPixel;float d=shape(p),px=uPixel,inside=ramp(px*.75,-px*.75,d);
// homeShare: here the light belongs to the drop at home
  vec2 center=uRim.w<.01?uOffset:uRim.xy*uRim2.x+vec2(-uRim.y,uRim.x)*uRimShift,k;if(uTip.z>.001)center+=pointerCenter()*uTip.z;k=p-center;float homeShare=0.;if(uHomeDrop.z>.2){vec2 fromHome=p-uHomeDrop.xy;homeShare=ramp(-9.,9.,(length(k)-min(uBox.x,uBox.y))-(length(fromHome)-uHomeDrop.z))*ramp(2.,24.,length(uHomeDrop.xy-center)-min(uBox.x,uBox.y)-uHomeDrop.z);}
  float g=mix(max(min(uBox.x,uBox.y)+uRibbon*16.,17.),13.,uTip.z);g=mix(g,54.,step(uHollow,30.));g=mix(g,86.,ramp(44.,90.,max(uBox.x,uBox.y)));vec2 q=k/g;if(homeShare>0.)q=mix(q,(p-uHomeDrop.xy)/max(uHomeDrop.z,17.),homeShare);float t=uTime*.55;vec2 w=q+.42*vec2(sin(q.y*1.7+t*1.3+1.),cos(q.x*1.5-t));w+=.22*vec2(sin(w.y*2.6-t*1.7),sin(w.x*2.4+t*1.1));
  float a=.5+.5*sin(w.x*1.25+w.y*1.6+t*.8),b=.5+.5*sin(w.y*1.9-w.x*1.3-t*1.2+2.);vec3 c1=uC1,c2=uC2,c3=uC3;
// a long task: colours move through her
  if(uRainbow>.003){vec3 z=.5+.5*cos(6.2832*(vec3(0.,.33,.67)+.35*w.x+.22*w.y+t*.22)),h=mix(vec3(dot(c1,vec3(.3333))),vec3(1.),.4);c1=mix(c1,mix(h,z,.42),uRainbow*.75);c2=mix(c2,mix(c2,z.gbr,.62),uRainbow);}
  vec3 c=mix(c1,c2,ramp(.08,.95,a));c=mix(c,c3,b*b*.62);
  float innerDepth=max(-d,0.),topLight=exp(-dot(q-vec2(-.34,-.44),q-vec2(-.34,-.44))*2.6)*(1.-uMatte);
// light at the top, richer towards the bottom and the rim, so that she stands out from white too
// the tip is richer, otherwise one loses it on white
  c=mix(c,vec3(1.),topLight*.4*(1.-.7*uTip.z));c=mix(c,c2*.94,uTip.z*.6*ramp(.55,1.7,length(q)));
  float seam=exp(-innerDepth/2.6)*ramp(-.9,.9,q.y+.25);c=mix(c,c2*.86,seam*.5);c*=mix(vec3(1.),uC2/max(uC2.r,max(uC2.g,uC2.b)),.34*ramp(-.2,1.1,q.y));c+=exp(-innerDepth/1.2)*ramp(.35,-.9,q.y)*.18*(1.-uMatte);c=mix(c,vec3(1.),uFlash*.36);
// outside: a glow that shows only on dark and a soft shadow that shows only on light
  float outer=max(max(selfDistance,d),0.),glow=(1.-inside)*(.28*exp(-outer/7.5)+.09*exp(-outer/22.))*(1.+uFlash),shadow=0.;
  if(inside<.99&&d<34.){float ds=max(max(shape(p-vec2(0.,4.6)),selfDistance),0.);shadow=(1.-inside)*(.2*exp(-ds/6.)+.03*exp(-ds/15.))*(uHollow<30.?.5:1.);}
  vec3 rgb=c*inside;float al=inside;
// the tail in flight: her own light that stays behind her for a moment
  float pull=length(uPull);if(pull>1.){vec2 r=-uPull/pull;float x=dot(k,r),h=clamp(x/pull,0.,1.),y=abs(dot(k,vec2(-r.y,r.x))),b2=y/(uBox.y*1.12*pow(1.-h,1.15)+.8),s=min(pow(1.-h,1.3)*1.35,.86)*exp(-b2*b2*b2*1.7)*(1.-inside)*ramp(24.,60.,pull)*ramp(0.,uBox.x*.85,x);vec2 zm=abs(p)/uSpace;s*=ramp(1.,.9,max(zm.x,zm.y));rgb+=mix(uC1,uC2,.55)*s;al+=s;shadow*=1.-s;glow*=1.-s;}
// light stays behind the line for a moment: she has read this far
  if(uSweep.z>.004){float x=dot(k,uSweep.xy),q1=abs(dot(k,vec2(-uSweep.y,uSweep.x))),l1=abs(uSweep.y)*uBox.x+abs(uSweep.x)*uBox.y,e1=ramp(l1+1.,l1-22.,q1);if(x>0.){float l=uSweep.z*e1*(.34*exp(-x/20.)+.13*exp(-x/62.))*(1.-inside);rgb+=mix(uC1,uC2,.4+.35*sin(dot(k,vec2(-uSweep.y,uSweep.x))*.019+uTime*1.6))*l;al+=l;glow*=1.-min(l*2.,1.);}}
  if(uRipple.y>.004){float o=abs(length(p-mix(center,uTip.xy,uTip.z))-(uRipple.x-25.*uTip.z))-.9,l=ramp(px,-px,o)*uRipple.y*(1.-inside);rgb+=mix(uC1,uC2,.45)*l;al+=l;}
  float withinScreen=uRim.w<.01?1.:ramp(-px,0.,uRim.z-dot(p,uRim.xy));vec2 m=abs(p)/uSpace;float soft=ramp(1.,.84,max(m.x,m.y));glow*=soft;shadow*=soft;
  rgb+=mix(uC1,uC2,.4)*glow*.8;al+=glow*.72;al+=shadow*(1.-al);outColor=vec4(min(rgb,vec3(1.)),clamp(al,0.,1.))*withinScreen;}`;
  class Spring {
    constructor(x, stiffness = 20, damping = 0.62) {
      this.x = this.target = x;
      this.speed = 0;
      this.stiffness = stiffness;
      this.damping = damping;
    }
    advance(dt) {
      this.speed +=
        (this.stiffness * this.stiffness * (this.target - this.x) -
          2 * this.damping * this.stiffness * this.speed) *
        dt;
      this.x += this.speed * dt;
    }
    get isResting() {
      return Math.abs(this.target - this.x) < 2e-3 && Math.abs(this.speed) < 2e-2;
    }
    snap() {
      this.x = this.target;
      this.speed = 0;
    }
  }
  const URGENT = new Set(['listening', 'confirm', 'error', 'stopped']),
    HELPER_AT = [
      [43, 21, 9],
      [-44, 22, 8.5],
      [52, -5, 6.8],
      [-53, -3, 6.3],
    ];
  const SHAPES = {
    // half width, half height, corner radius, thickness of the ring (80: full), lift above the
    // middle
    idle: [RADIUS, RADIUS, RADIUS, 80, 0],
    listening: [RADIUS, RADIUS, RADIUS, 80, 0],
    thinking: [22, 22, 22, 80, 0],
    speaking: [46, 3.6, 3.6, 80, 0],
    confirm: [28, 28, 28, 8.5, 0],
    stopped: [33, 7, 7, 80, 18],
    error: [RADIUS, RADIUS, RADIUS, 80, 0],
  };
  // Paths of the gestures, the same as in morph.js: she draws herself out into a line and flies
  // along it. holds: where the line rests for a moment (indices of the points).
  const GESTURES = {
    unendlich: {
      points: Array.from({ length: 97 }, (_, i) => {
        const w = (i / 96) * 2 * TAU;
        return [60 * Math.sin(w), -2 - 29 * Math.sin(2 * w)];
      }),
      length: 215,
      seconds: 3,
      thickness: t => 0.7 + 6.3 * t ** 0.7,
    },
    haken: {
      points: [
        [0, -2],
        [-14, -26, 16],
        [-38, -22, 14],
        [-33, 2, 6],
        [-10, 26, 3],
        [37, -28, 6],
        [40, -44, 9],
        [20, -46, 14],
        [0, -2],
      ],
      holds: [3, 5],
      seconds: 1.45,
      thickness: t => 5.4 + 1.8 * Math.sin(Math.PI * t),
    },
    mappe: {
      points: [
        [0, 0],
        [-18, 31, 3],
        [-41, 31, 5],
        [-41, -28, 5],
        [-17, -28, 5],
        [-8, -18, 5],
        [41, -18, 5],
        [41, 31, 5],
        [-18, 31, 3],
        [0, 0],
      ],
      holds: [1, 8],
      seconds: 1.8,
      thickness: () => 4.4,
    },
    mond: { seconds: 0.9 },
    zwei: { seconds: 1.9 },
  };
  for (const gesture of Object.values(GESTURES))
    if (gesture.points) {
      const points = gesture.points,
        dense = [],
        indexOf = [];
      points.forEach((point, i) => {
        const before = points[i - 1],
          after = points[i + 1];
        if (!before || !after || !point[2]) {
          indexOf.push(dense.length);
          dense.push(point);
          return;
        }
        const towards = other => {
            const distance = Math.hypot(other[0] - point[0], other[1] - point[1]),
              share = Math.min(point[2], distance / 2) / distance;
            return [
              point[0] + (other[0] - point[0]) * share,
              point[1] + (other[1] - point[1]) * share,
            ];
          },
          start = towards(before),
          end = towards(after);
        for (let step = 0; step <= 8; step++) {
          const t = step / 8;
          if (step === 4) indexOf.push(dense.length);
          dense.push(
            [0, 1].map(
              axis =>
                (1 - t) ** 2 * start[axis] + 2 * t * (1 - t) * point[axis] + t * t * end[axis],
            ),
          );
        }
      });
      const lengths = [0];
      for (let i = 1; i < dense.length; i++)
        lengths.push(
          lengths[i - 1] + Math.hypot(dense[i][0] - dense[i - 1][0], dense[i][1] - dense[i - 1][1]),
        );
      gesture.total = lengths[lengths.length - 1];
      gesture.at = x => {
        x = clamp(x, 0, gesture.total);
        let low = 0,
          high = lengths.length - 1;
        while (high - low > 1) {
          const middle = (low + high) >> 1;
          if (lengths[middle] <= x) low = middle;
          else high = middle;
        }
        const t = (x - lengths[low]) / (lengths[high] - lengths[low] || 1);
        return [mix(dense[low][0], dense[high][0], t), mix(dense[low][1], dense[high][1], t)];
      };
      if (gesture.holds) gesture.holds = gesture.holds.map(index => lengths[indexOf[index]]);
    }

  class DirigentAurora extends HTMLElement {
    static get observedAttributes() {
      return ['look'];
    }
    // Her outline at rest for the add-ons, in units around the middle:
    // FIG.umriss(DirigentAurora.outline).
    static get outline() {
      const radius = RADIUS,
        handle = radius * 0.5523;
      // prettier-ignore
      return [
        0, -radius,
        handle, -radius, radius, -handle, radius, 0,
        radius, handle, handle, radius, 0, radius,
        -handle, radius, -radius, handle, -radius, 0,
        -radius, -handle, -handle, -radius, 0, -radius,
      ];
    }
    attributeChangedCallback(name, before, value) {
      this.look = value;
    }
    constructor() {
      super();
      const shadow = this.attachShadow({ mode: 'open' }),
        canvas = (this.canvas = document.createElement('canvas'));
      shadow.innerHTML = `<style>:host{display:block;pointer-events:none}canvas{position:absolute;left:50%;top:50%;translate:-50% -50%;transform-origin:50% 63%}:host([atmet]) canvas{animation:atmen 4.8s ease-in-out infinite}@keyframes atmen{50%{transform:scale(1.022)}}@media (prefers-reduced-motion:reduce){canvas{animation:none!important}}</style>`;
      shadow.append(canvas);
      Object.assign(this, {
        time: 3,
        inState: 9,
        ponderingSince: -1,
        loudness: 0,
        targetLevel: 0,
        _effort: 0,
        isCalm: false,
        _isFlowing: false,
        _isAsleep: false,
        pullX: 0,
        pullY: 0,
        frame: 0,
        lastFrame: 0,
        isThrottled: false,
        target: 'idle',
        shapeName: 'idle',
        _look: 'auto',
        _isDark: false,
        tintName: 'mint',
        signName: '',
        _helperCount: 0,
        gestureRun: null,
        spin: 0,
        lastSpin: -9,
        phase: 0,
        rainbow: 0,
        sinceDone: 9,
        sinceRipple: 9,
        flash: 0,
        sweepX: 0,
        sweepY: -1,
        bodyShare: 1,
        isPointing: false,
        levels: new Float32Array(16),
        levelClock: 0,
        jolt: 0,
        stroke: new Float32Array(ROPE_POINTS * 3),
        pixelSize: 120,
        unitsPerPixel: 1,
        canvasUnits: [CANVAS_WIDTH, CANVAS_HEIGHT],
        workForm: null,
        offset: [0, 0],
        rim: null,
        isRimResting: false,
        homeDrop: null,
        scale: 1,
        companion: null,
        isStowed: false,
        stateAfter: '',
      });
      const springs = (this.springs = {
        width: new Spring(RADIUS),
        height: new Spring(RADIUS),
        radius: new Spring(RADIUS),
        hollow: new Spring(80, 18, 0.8),
        lift: new Spring(0, 20, 0.7),
        wave: new Spring(0, 13, 0.8),
        ribbon: new Spring(0, 16, 0.85),
        thinking: new Spring(0, 17, 0.85),
        moon: new Spring(0, 11, 0.85),
        sweep: new Spring(0, 12, 1),
        dent: new Spring(0, 22, 0.5),
        tip: new Spring(0, 24, 0.75),
        tipX: new Spring(0, 24, 0.75),
        tipY: new Spring(0, 24, 0.75),
        pullX: new Spring(0, 22, 0.75),
        pullY: new Spring(0, 22, 0.75),
        stretch: new Spring(1, 19, 0.36),
        lean: new Spring(0, 21, 0.22),
      });
      this.helperSprings = HELPER_AT.map(() => new Spring(0, 13, 0.6));
      this.colors = COLORS.perle.mint.map(x => [...x]);
      const gl = canvas.getContext('webgl2', {
        alpha: true,
        premultipliedAlpha: true,
        antialias: false,
        depth: false,
        stencil: false,
        powerPreference: 'low-power',
      });
      if (!gl) return;
      // As in morph.js.
      try {
        this.setUpGl(gl);
      } catch (error) {
        if (!gl.isContextLost()) console.warn('Figur ohne Grafikkarte: ' + error);
        return;
      }
      this.gl = gl;
      globalThis.grafik?.add('figur', canvas, gl);
      canvas.addEventListener('webglcontextlost', () => {
        if (!this.gl) return;
        this.gl = null;
        this.dispatchEvent(new Event('weg'));
      });
    }
    setUpGl(gl) {
      const compile = (type, source) => {
          const shader = gl.createShader(type);
          gl.shaderSource(shader, source);
          gl.compileShader(shader);
          if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS))
            throw new Error(gl.getShaderInfoLog(shader));
          return shader;
        },
        program = gl.createProgram();
      gl.attachShader(program, compile(gl.VERTEX_SHADER, VERTEX_SHADER));
      gl.attachShader(program, compile(gl.FRAGMENT_SHADER, FRAGMENT_SHADER));
      gl.linkProgram(program);
      if (!gl.getProgramParameter(program, gl.LINK_STATUS))
        throw new Error(gl.getProgramInfoLog(program));
      gl.useProgram(program);
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
      const position = gl.getAttribLocation(program, 'a');
      gl.enableVertexAttribArray(position);
      gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);
      this.uniforms = {};
      for (let i = 0, count = gl.getProgramParameter(program, gl.ACTIVE_UNIFORMS); i < count; i++) {
        const name = gl.getActiveUniform(program, i).name.replace('[0]', '');
        this.uniforms[name] = gl.getUniformLocation(program, name);
      }
    }
    get works() {
      return !!this.gl;
    }
    dispose() {
      const gl = this.gl;
      this.halt();
      this.gl = null;
      document.removeEventListener('visibilitychange', this.onVisibility);
      if (gl && !gl.isContextLost()) {
        globalThis.grafik?.remove(this.canvas);
        gl.getExtension('WEBGL_lose_context')?.loseContext();
      }
    }
    set size(pixels) {
      this.pixelSize = pixels;
      this.style.width = this.style.height = pixels + 'px';
      this.resize();
    }
    get size() {
      return this.pixelSize;
    }
    resize() {
      const canvas = this.canvas,
        dpr = Math.min(devicePixelRatio || 1, 4),
        [unitsWide, unitsHigh] = this.canvasUnits,
        width = Math.round(((unitsWide * this.pixelSize) / 128) * dpr),
        height = Math.round(((unitsHigh * this.pixelSize) / 128) * dpr);
      if (canvas.width === width && canvas.height === height) return;
      canvas.width = width;
      canvas.height = height;
      canvas.style.width = width / dpr + 'px';
      canvas.style.height = height / dpr + 'px';
      this.unitsPerPixel = 128 / this.pixelSize / dpr;
      this.wake();
    }
    // What she shows.
    get look() {
      return this._look;
    }
    set look(value) {
      value = COLORS[value] ? value : 'auto';
      if (value !== this._look) {
        this._look = value;
        this.wake();
      }
    }
    set isDark(isOn) {
      isOn = !!isOn;
      if (isOn !== this._isDark) {
        this._isDark = isOn;
        this.wake();
      }
    }
    get isDark() {
      return this._isDark;
    }
    get palette() {
      return this._look === 'auto' ? (this._isDark ? 'aurora' : 'perle') : this._look;
    }
    get state() {
      return this.stateAfter || this.target;
    }
    set state(next) {
      if (this.isStowed && SHAPES[next]) this.stateAfter = next;
      if (!SHAPES[next] || next === this.target || this.isStowed) return;
      const before = this.target;
      this.target = next;
      this.inState = 0;
      if (next === 'idle' && (before === 'thinking' || before === 'speaking') && !this.isCalm)
        this.sinceDone = 0; // done: she lights up once and a ring runs outwards
      this.become();
      if (!this.isCalm) {
        if (next === 'stopped') {
          this.jolt = 0;
          this.springs.stretch.speed = 0;
        } else {
          this.springs.stretch.speed -= 1.5;
          this.jolt = Math.min(1, this.jolt + 0.45);
        }
        if (next === 'error') {
          this.springs.lean.speed += 7;
          this.flash = 0.6;
        }
      }
      this.wake();
    }
    stow(isStowed) {
      // She always goes into the edge in her calm shape. What arrives meanwhile counts once she is
      // free again.
      if (isStowed === this.isStowed) return;
      const kept = isStowed ? this.target : this.stateAfter;
      if (isStowed) {
        this.state = 'idle';
        this.sinceDone = 9;
        this.gestureRun = null;
      }
      this.isStowed = isStowed;
      this.stateAfter = isStowed ? kept : '';
      if (!isStowed) this.state = kept;
      this.helperSprings.forEach((spring, i) => {
        spring.target = !isStowed && i < this._helperCount ? 1 : 0;
        if (this.isCalm) spring.snap();
      });
      this.wake();
    }
    become() {
      const shown =
          this.isPointing && ['speaking', 'thinking', 'listening'].includes(this.target)
            ? 'idle'
            : this.target,
        springs = this.springs,
        work = this.workForm,
        [width, height, radius, hollow, lift] = work ? work.shape : SHAPES[shown];
      this.shapeName = shown;
      Object.assign(springs.width, { target: width });
      springs.height.target = height;
      springs.radius.target = radius;
      springs.lift.target = lift;
      springs.hollow.target = hollow;
      if (hollow < 30 && springs.hollow.x > 40)
        springs.hollow.x = Math.min(springs.width.x, springs.height.x) + 4;
      if (hollow > 30) springs.hollow.stiffness = 34;
      else springs.hollow.stiffness = 17;
      for (const name of ['width', 'height', 'radius']) {
        springs[name].stiffness = work ? work.stiffness : shown === 'stopped' ? 26 : 21;
        springs[name].damping = work ? work.damping : shown === 'stopped' ? 0.95 : 0.6;
      }
      springs.thinking.target = !work && shown === 'thinking' ? 1 : 0;
      springs.wave.target = !work && shown === 'listening' ? 1 : 0;
      springs.ribbon.target = !work && shown === 'speaking' ? 1 : 0;
      springs.dent.target = !work && shown === 'error' ? 1 : 0;
      springs.moon.target =
        this.signName === 'mond' && shown === 'idle' && !this.isPointing ? 1 : 0;
      if (this.isCalm) for (const name in springs) springs[name].snap();
    }
    // At work she becomes what she does: linie (reads), marke (writes), rahmen (means exactly
    // this), karte (asks), '' (herself again).
    // width, height: full size in pixels; radius of the corners; moving: which way the line moves,
    // runter | hinauf | rechts | links. Light stays behind it.
    workAs(name = '', { width = 0, height = 0, radius = 12, moving = 'runter' } = {}) {
      const units = 128 / this.pixelSize,
        halfWidth = (width * units) / 2,
        halfHeight = (height * units) / 2,
        corner = radius * units;
      this.workForm = !name
        ? null
        : {
            name,
            ...{
              linie: {
                shape:
                  halfWidth > halfHeight
                    ? [halfWidth, 1.7, 1.7, 80, 0]
                    : [1.7, halfHeight, 1.7, 80, 0],
                stiffness: 19,
                damping: 0.86,
              },
              marke: {
                shape: [1.6, Math.max(halfHeight, 6), 1.6, 80, 0],
                stiffness: 24,
                damping: 0.8,
              },
              rahmen: {
                shape: [
                  halfWidth + 1.5,
                  halfHeight + 1.5,
                  Math.min(corner + 1.5, halfHeight + 1.5),
                  2.9,
                  0,
                ],
                stiffness: 19,
                damping: 0.74,
              },
              karte: {
                shape: [halfWidth + 1, halfHeight + 1, corner + 1, 2.4, 0],
                stiffness: 15,
                damping: 0.84,
              },
            }[name],
          };
      const [awayX, awayY] = { runter: [0, -1], hinauf: [0, 1], rechts: [-1, 0], links: [1, 0] }[
        moving
      ];
      this.sweepX = awayX;
      this.sweepY = awayY;
      if (name)
        this.growCanvas(
          name === 'linie'
            ? [
                Math.max(2 * halfWidth + 90, awayX ? 330 : 0),
                Math.max(2 * halfHeight + 90, awayY ? 300 : 0),
              ]
            : [2 * halfWidth + 96, 2 * halfHeight + 96],
        );
      this.become();
      this.wake();
    }
    growCanvas([width, height]) {
      this.canvasUnits = [
        Math.max(CANVAS_WIDTH, Math.ceil(width / 32) * 32),
        Math.max(CANVAS_HEIGHT, Math.ceil(height / 32) * 32),
      ];
      this.resize();
      this.draw();
    }
    set sweep(value) {
      this.springs.sweep.target = clamp(+value || 0);
      this.wake();
    }
    set level(value) {
      value = clamp(+value || 0);
      if (value === this.targetLevel) return;
      this.targetLevel = value;
      if (this.target === 'listening' || this.target === 'speaking') this.wake();
    }
    set effort(value) {
      this._effort = clamp(+value || 0, 0, 5);
    }
    get effort() {
      return this._effort;
    }
    set tint(name) {
      name = COLORS.perle[name] ? name : 'mint';
      if (name !== this.tintName) {
        this.tintName = name;
        this.wake();
      }
    }
    get tint() {
      return this.tintName;
    }
    // mond: she turns into a crescent. frage: the open ring says it already, and it pulses as well.
    set sign(name) {
      name = name || '';
      if (name !== this.signName) {
        this.signName = name;
        this.become();
        this.wake();
      }
    }
    get sign() {
      return this.signName;
    }
    set helperCount(count) {
      count = clamp(+count || 0, 0, 4);
      if (count === this._helperCount) return;
      this._helperCount = count;
      this.helperSprings.forEach((spring, i) => {
        spring.target = i < count && !this.isStowed ? 1 : 0;
        if (this.isCalm) spring.snap();
      });
      this.nudge(0.5);
    }
    get helperCount() {
      return this._helperCount;
    }
    set isFlowing(isOn) {
      isOn = !!isOn;
      if (isOn !== this._isFlowing) {
        this._isFlowing = isOn;
        this.wake();
      }
    }
    get isFlowing() {
      return this._isFlowing;
    }
    set isAsleep(isOn) {
      isOn = !!isOn;
      if (isOn !== this._isAsleep) {
        this._isAsleep = isOn;
        this.wake();
      }
    }
    get isAsleep() {
      return this._isAsleep;
    }
    set isPondering(isOn) {
      this.ponderingSince = isOn
        ? this.ponderingSince >= 0
          ? this.ponderingSince
          : this.time
        : -1;
    }
    flow(vx, vy) {
      if (this.isCalm) return;
      const speed = Math.hypot(vx, vy),
        scale = speed > 90 ? Math.tanh(speed / (this.pixelSize * 17)) / speed : 0;
      if (this.pullX === vx * scale && this.pullY === vy * scale) return;
      const arrives = !(vx * scale || vy * scale);
      if (arrives && Math.hypot(this.pullX, this.pullY) > 0.2) this.nudge(0.5);
      this.pullX = this.springs.pullX.target = vx * scale;
      this.pullY = this.springs.pullY.target = vy * scale;
      this.wake();
    }
    pointTo(x = 0, y = 0) {
      const units = 128 / this.pixelSize,
        springs = this.springs,
        wasPointing = this.isPointing;
      this.isPointing = !!(x || y);
      if (this.isPointing) {
        springs.tipX.target = x * units;
        springs.tipY.target = y * units;
        if (!wasPointing && springs.tip.x < 0.05) {
          springs.tipX.x = x * units;
          springs.tipY.x = y * units;
          springs.tipX.speed = springs.tipY.speed = 0;
        }
        this.gestureRun = null;
      }
      springs.tip.target = this.isPointing ? 1 : 0;
      this.become();
      if (this.isCalm) {
        springs.tipX.snap();
        springs.tipY.snap();
        springs.tip.snap();
      }
      this.wake();
    }
    gesture(name) {
      if (
        !Object.hasOwn(GESTURES, name) ||
        this.isCalm ||
        this.isPointing ||
        this.isStowed ||
        URGENT.has(this.target)
      )
        return;
      this.gestureRun = { ...GESTURES[name], name, time: 0 };
      this.wake();
    }
    // She has been thinking for a while: the three drops swing round once.
    spinOnce() {
      if (this.isCalm || this.gestureRun || this.isPointing || this.isStowed || this._helperCount)
        return;
      this.spin = 1;
      this.lastSpin = this.time;
      this.wake();
    }
    nudge(strength = 0.5) {
      if (this.isCalm) return;
      this.jolt = Math.min(1.3, this.jolt + strength);
      this.springs.stretch.speed -= 1.2 * strength;
      this.wake();
    }
    // She presses something (a click).
    press() {
      if (this.isCalm) return;
      this.springs.stretch.speed -= 3.4;
      this.sinceRipple = 0;
      this.wake();
    }
    // Image by image, as in morph.js.
    prepare() {}
    wake() {
      if (!this.frame && this.gl && this.isConnected) {
        this.lastFrame = performance.now();
        this.frame = requestAnimationFrame(now => this.onFrame(now));
      }
    }
    connectedCallback() {
      if (!this.onVisibility)
        document.addEventListener(
          'visibilitychange',
          (this.onVisibility = () => {
            if (!document.hidden) {
              this.halt();
              this.wake();
            }
          }),
        );
      if (!this.canvas.style.width) this.size = this.pixelSize;
      this.wake();
    }
    halt() {
      if (this.isThrottled) clearTimeout(this.frame);
      else cancelAnimationFrame(this.frame);
      this.frame = 0;
      this.isThrottled = false;
    }
    onFrame(now) {
      if (!this.gl) return void (this.frame = 0);
      const dt = clamp((now - this.lastFrame) / 1000, 0.001, 0.05);
      this.lastFrame = now;
      const companionMoves = this.companion && this.companion.step(dt);
      if (companionMoves === 'weg') return void (this.frame = 0);
      const ownMoves = this.step(dt),
        goesOn = companionMoves ? 'ja' : ownMoves;
      this.draw();
      this.frame = 0;
      this.toggleAttribute(
        'atmet',
        !goesOn &&
          this.target !== 'stopped' &&
          !this.isCalm &&
          !this.isPointing &&
          !this.rim &&
          !this.workForm,
      );
      if (!goesOn || document.hidden) return;
      const next = () => {
        this.isThrottled = false;
        this.frame = requestAnimationFrame(time => this.onFrame(time));
      };
      if (goesOn === 'ruhig') {
        this.isThrottled = true;
        this.frame = setTimeout(next, 33);
      } else next();
    }
    step(dt) {
      // Returns 'ja' to go on, 'ruhig' if 30 images a second are enough, '' if everything rests.
      const springs = this.springs,
        isCalm = this.isCalm,
        state = this.target,
        listens = state === 'listening',
        speaks = state === 'speaking',
        thinks = state === 'thinking',
        approach = (channel, y, rate) => channel + (y - channel) * (1 - Math.exp(-dt * rate));
      this.time += isCalm ? 0 : dt;
      this.inState += dt;
      const level = listens || speaks ? this.targetLevel : 0;
      this.loudness = approach(this.loudness, level, level > this.loudness ? 30 : 11);
      this.levelClock += dt * 30;
      while (this.levelClock >= 1) {
        this.levelClock--;
        const levels = this.levels;
        for (let i = 15; i > 0; i--) levels[i] = levels[i - 1];
        levels[0] = speaks ? (isCalm ? 0.45 : this.loudness) : 0;
      }
      if (
        thinks &&
        this.ponderingSince >= 0 &&
        this.time - this.ponderingSince > 5 &&
        this.inState > 2 &&
        this.time - this.lastSpin > 7.5
      )
        this.spinOnce(); // only when she is really pondering
      this.spin = Math.max(0, this.spin - dt / 1.1);
      if (thinks && !isCalm)
        this.phase += dt * (3.6 + 0.75 * this._effort + 13 * Math.sin(Math.PI * this.spin));
      this.jolt *= Math.exp(-dt * 6.5);
      this.flash *= Math.exp(-dt * 5);
      this.sinceDone += dt;
      this.sinceRipple += dt;
      this.rainbow = approach(this.rainbow, this.isFlowing ? 1 : 0, 5);
      springs.stretch.target = 1;
      springs.lean.target = 0;
      const steps = Math.max(1, Math.ceil(dt / 0.0045)),
        step = dt / steps;
      for (let i = 0; i < steps; i++) {
        for (const name in springs) springs[name].advance(step);
        for (const spring of this.helperSprings) spring.advance(step);
      }
      if (this.gestureRun) {
        this.gestureRun.time += dt * (URGENT.has(state) ? 3 : 1);
        if (this.gestureRun.time >= this.gestureRun.seconds) {
          this.gestureRun = null;
          this.nudge(0.6);
        }
      }
      const wanted =
        (this.workForm && this.palette === 'perle' && FINE_COLORS[this.tintName]) ||
        COLORS[this.palette][state === 'stopped' && !this.isAsleep ? 'rot' : this.tintName];
      let difference = 0;
      const share = isCalm ? 1 - Math.exp(-dt * 7) : 1 - Math.exp(-dt * 11);
      this.colors.forEach((color, i) =>
        color.forEach((channel, index) => {
          const error = wanted[i][index] - channel;
          color[index] += error * share;
          difference += Math.abs(error);
        }),
      );
      const rests =
        this.inState > 0.4 &&
        !this.gestureRun &&
        (!this.rim || this.isRimResting) &&
        difference < 0.01 &&
        this.jolt < 0.004 &&
        this.flash < 0.01 &&
        this.sinceDone > 0.9 &&
        this.sinceRipple > 0.6 &&
        this.loudness < 0.003 &&
        Math.abs((this.isFlowing ? 1 : 0) - this.rainbow) < 0.01 &&
        Object.values(springs).every(spring => spring.isResting) &&
        this.helperSprings.every(spring => spring.isResting);
      if (
        !this.workForm &&
        this.canvasUnits[0] + this.canvasUnits[1] > CANVAS_WIDTH + CANVAS_HEIGHT &&
        Math.max(springs.width.x, springs.height.x) < 50 &&
        springs.sweep.x < 0.01
      )
        this.growCanvas([0, 0]); // small again: the canvas shrinks back
      if (this.workForm && !isCalm && rests) return 'ruhig';
      if (
        !rests ||
        (!this.workForm && (listens || speaks || thinks || state === 'confirm') && !isCalm)
      )
        return 'ja';
      for (const name in springs) springs[name].snap();
      return this.isFlowing && !isCalm ? 'ruhig' : '';
    }
    drawDrop(surface, radius) {
      // Draws only the small drop on another canvas: the same shader, and then a still image.
      if (!this.gl) return;
      const springs = this.springs,
        kept = [this.homeDrop, this.gestureRun, this.bodyShare, this.rim, this.scale];
      this.scale = 1;
      const share = this.bodyShare,
        stroke = this.gestureStroke;
      this.gestureStroke = () => {
        this.bodyShare = 0.001;
        return 0;
      };
      const helpers = this.helperSprings.map(spring => spring.x),
        values = [springs.tip.x, springs.thinking.x, springs.pullX.x, springs.pullY.x];
      this.helperSprings.forEach(spring => {
        spring.x = 0;
      });
      springs.tip.x = springs.thinking.x = springs.pullX.x = springs.pullY.x = 0;
      this.gestureRun = this.rim = null;
      this.homeDrop = { x: 0, y: 0, radius, neck: 0 };
      const sinceDone = this.sinceDone,
        sinceRipple = this.sinceRipple;
      this.sinceDone = this.sinceRipple = 9;
      this.draw();
      const canvas = this.canvas,
        size = surface.width,
        ctx = surface.getContext('2d');
      ctx.clearRect(0, 0, size, size);
      ctx.drawImage(
        canvas,
        (canvas.width - size) / 2,
        (canvas.height - size) / 2,
        size,
        size,
        0,
        0,
        size,
        size,
      );
      const mask = ctx.createRadialGradient(
        size / 2,
        size / 2,
        size * 0.22,
        size / 2,
        size / 2,
        size * 0.5,
      );
      mask.addColorStop(0, '#000');
      mask.addColorStop(1, '#0000');
      ctx.globalCompositeOperation = 'destination-in';
      ctx.fillStyle = mask;
      ctx.fillRect(0, 0, size, size);
      ctx.globalCompositeOperation = 'source-over';
      this.gestureStroke = stroke;
      delete this.gestureStroke;
      this.bodyShare = share;
      [this.homeDrop, this.gestureRun, this.bodyShare, this.rim, this.scale] = kept;
      this.helperSprings.forEach((spring, i) => {
        spring.x = helpers[i];
      });
      [springs.tip.x, springs.thinking.x, springs.pullX.x, springs.pullY.x] = values;
      this.sinceDone = sinceDone;
      this.sinceRipple = sinceRipple;
      this.draw();
    }
    gestureStroke() {
      // The gesture in numbers: how much of the body is left and where the line lies.
      const gesture = this.gestureRun;
      this.bodyShare = 1;
      if (!gesture || gesture.name === 'mond') return 0;
      const t = Math.min(gesture.time / gesture.seconds, 1);
      if (!gesture.points) {
        this.bodyShare = Math.max(1 - smooth(0, 0.16, t), smooth(0.84, 1, t));
        return 0;
      }
      let from, to;
      this.bodyShare = Math.max(1 - smooth(0, 0.17, t), smooth(0.83, 1, t));
      if (gesture.holds) {
        const drawn = smooth(0, 0.36, t),
          leaving = smooth(0.62, 0.97, t);
        to = mix(gesture.holds[1] * drawn, gesture.total, leaving);
        from = mix(gesture.holds[0] * smooth(0.08, 0.4, t), gesture.total, smooth(0.6, 0.98, t));
      } else {
        const run = Math.min(t / 0.9, 1);
        to = gesture.total * (run - (Math.sin(TAU * run) / TAU) * 0.55);
        from = Math.max(0, to - gesture.length * smooth(0, 0.25, t));
        if (t > 0.82) from = mix(from, gesture.total, smooth(0.82, 0.98, t));
      }
      from = Math.min(from, to);
      const length = smooth(0, 22, to - from);
      for (let i = 0; i < ROPE_POINTS; i++) {
        const share = i / (ROPE_POINTS - 1),
          [x, y] = gesture.at(from + (to - from) * share);
        this.stroke[i * 3] = x;
        this.stroke[i * 3 + 1] = y;
        this.stroke[i * 3 + 2] =
          mix(7, gesture.thickness(share), length) *
          (0.35 + 0.65 * smooth(0, 0.12, t)) *
          (1 - 0.75 * smooth(0.9, 1, t));
      }
      return 1;
    }
    draw() {
      const gl = this.gl,
        uniforms = this.uniforms,
        springs = this.springs;
      if (!gl) return;
      const hasRope = this.gestureStroke(),
        share = Math.max(this.bodyShare * this.scale, 0.03),
        wide = clamp((Math.max(springs.width.x, springs.height.x) - 34) / 40),
        scaleY = mix(clamp(springs.stretch.x, 0.7, 1.3), 1, wide),
        scaleX = 1 / scaleY,
        pull = Math.hypot(springs.pullX.x, springs.pullY.x),
        narrow = 1 - 0.07 * Math.min(pull, 1),
        rim = this.rim;
      gl.viewport(0, 0, this.canvas.width, this.canvas.height);
      gl.uniform2f(uniforms.uSize, this.canvas.width, this.canvas.height);
      gl.uniform1f(uniforms.uPixel, this.unitsPerPixel);
      gl.uniform2f(uniforms.uSpace, this.canvasUnits[0] / 2, this.canvasUnits[1] / 2);
      gl.uniform3f(uniforms.uSweep, this.sweepX, this.sweepY, clamp(springs.sweep.x));
      gl.uniform1f(uniforms.uTime, this.time % 1000);
      const pulse =
          this.signName === 'frage' && this.target === 'confirm' && !this.workForm && !this.isCalm
            ? 1 + 0.035 * Math.sin(this.time * 3.6)
            : 1,
        scale = share * narrow * pulse;
      gl.uniform4f(
        uniforms.uBox,
        Math.max(springs.width.x * scale, 0.6),
        Math.max(springs.height.x * scale, 0.6),
        Math.max(springs.radius.x * scale, 0.6),
        share < 0.06 ? 1 : 0,
      );
      gl.uniform2f(uniforms.uSquash, scaleX, scaleY);
      gl.uniform1f(uniforms.uHollow, Math.max(springs.hollow.x, 2));
      gl.uniform2f(uniforms.uOffset, this.offset[0], this.offset[1] + springs.lift.x);
      const trailFactor = this.workForm
        ? 0
        : clamp(1 - (Math.max(springs.width.x, springs.height.x) - 34) / 20);
      gl.uniform2f(
        uniforms.uPull,
        springs.pullX.x * 128 * trailFactor,
        springs.pullY.x * 128 * trailFactor,
      );
      gl.uniform3f(
        uniforms.uWave,
        Math.max(0, springs.wave.x) * clamp((springs.width.x - 8) / 14),
        this.isCalm ? 0 : this.loudness,
        this.isCalm ? 0 : this.jolt * (1 - wide),
      );
      gl.uniform1f(uniforms.uThinking, clamp(springs.thinking.x));
      gl.uniform1f(uniforms.uTightness, clamp(this.helperSprings[0].x));
      gl.uniform1f(uniforms.uPhase, this.phase);
      gl.uniform1f(uniforms.uRibbon, Math.max(0, springs.ribbon.x));
      const levels = this.levels,
        smoothed = new Float32Array(16);
      for (let i = 0; i < 16; i++)
        smoothed[i] =
          (levels[Math.max(i - 1, 0)] * 0.27 +
            levels[i] * 0.46 +
            levels[Math.min(i + 1, 15)] * 0.27) *
          19;
      gl.uniform1fv(uniforms.uLevels, smoothed);
      gl.uniform1f(uniforms.uMoon, clamp(springs.moon.x, 0, 1.1));
      gl.uniform1f(uniforms.uDent, Math.max(0, springs.dent.x));
      gl.uniform1f(uniforms.uLean, springs.lean.x);
      gl.uniform3f(uniforms.uTip, springs.tipX.x, springs.tipY.x, clamp(springs.tip.x));
      const helpers = this.helperSprings.flatMap((spring, i) => {
        const [atX, atY, size] = HELPER_AT[i],
          weight = Math.max(0, spring.x) * this.bodyShare;
        return [atX * weight, mix(8, atY, weight), size * Math.min(1, weight * 1.6)];
      });
      if (this.gestureRun && this.gestureRun.name === 'zwei') {
        const t = this.gestureRun.time / this.gestureRun.seconds,
          angle = TAU * 1.25 * smooth(0.05, 0.95, t) + 0.3,
          orbit = 25 * Math.sin(Math.PI * smooth(0.02, 0.98, t)) ** 0.8,
          gone = 1 - this.bodyShare;
        for (const side of [0, 1])
          helpers.push(
            Math.cos(angle + side * Math.PI) * orbit,
            Math.sin(angle + side * Math.PI) * orbit * 0.8,
            (side ? 16 : 19) * gone ** 0.5,
          );
      } else helpers.push(0, 0, 0, 0, 0, 0);
      gl.uniform3fv(uniforms.uHelpers, helpers);
      gl.uniform1f(uniforms.uRope, hasRope);
      if (hasRope) gl.uniform3fv(uniforms.uRopePoints, this.stroke);
      gl.uniform3f(uniforms.uC1, ...this.colors[0]);
      gl.uniform3f(uniforms.uC2, ...this.colors[1]);
      gl.uniform3f(uniforms.uC3, ...this.colors[2]);
      gl.uniform1f(uniforms.uRainbow, this.rainbow);
      gl.uniform1f(
        uniforms.uMatte,
        this.tintName === 'grau' && this.target !== 'stopped' ? 0.6 : 0,
      );
      const doneT = this.sinceDone / 0.85,
        flash = doneT < 1 ? (doneT < 0.15 ? doneT / 0.15 : 1 - smooth(0.15, 1, doneT)) : 0;
      gl.uniform1f(uniforms.uFlash, flash * 0.8 + this.flash * 0.5);
      const rippleT = this.sinceRipple / 0.42;
      if (rippleT < 1)
        gl.uniform2f(
          uniforms.uRipple,
          RADIUS + 22 * (1 - (1 - rippleT) ** 2.4),
          0.8 * (1 - rippleT) ** 1.2,
        );
      else
        gl.uniform2f(
          uniforms.uRipple,
          RADIUS + 30 * (1 - (1 - Math.min(doneT, 1)) ** 2.2),
          doneT < 1 ? 0.85 * (1 - doneT) ** 1.2 : 0,
        );
      const drop = this.homeDrop;
      if (drop) gl.uniform4f(uniforms.uHomeDrop, drop.x, drop.y, drop.radius, drop.neck);
      else gl.uniform4f(uniforms.uHomeDrop, 0, 0, 0, 0);
      if (rim) {
        gl.uniform4f(uniforms.uRim, rim.dirX, rim.dirY, rim.distance, rim.blend);
        gl.uniform4f(uniforms.uRim2, rim.center, rim.line, 0, rim.neck);
        gl.uniform1f(uniforms.uRimShift, rim.shift);
      } else gl.uniform4f(uniforms.uRim, 1, 0, 0, 0);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    }
  }
  globalThis.DirigentAurora = DirigentAurora;
  if (!customElements.get('dirigent-aurora'))
    customElements.define('dirigent-aurora', DirigentAurora);

  // Hiding in the edge of the screen.
  // She merges with the edge like a drop with a surface and is gone after about three quarters of a
  // second. When the mouse reaches her edge, she rises there like a little moon. She draws
  // everything herself.
  // hide(edge): rechts | links | oben | unten, otherwise the nearest one. comeBack(): out at once,
  // even in the middle of disappearing. pointerAt(x, y) or pointerAt(null). canGrab(x, y): only
  // there may clicks be taken. grab(x, y), drag(x, y), release(). onDetached(): she comes loose and
  // hangs on the mouse. step(dt) once per image, before the figure's own step.
  // state: da | flug | hinein | schluss | weg | zug | heraus. isFree: only then set another state
  // of the figure. isVisible: does she have to be drawn right now? isCalm: only fade out and in.
  const DIRECTION = { rechts: [1, 0], links: [-1, 0], oben: [0, -1], unten: [0, 1] },
    NEAR = RADIUS + 13,
    DOME = 13,
    RELEASE = 88;
  const springStep = (time, duration = 0.4, damping = 0.6) => {
    if (time <= 0) return 0;
    const frequency = TAU / duration / 1.6,
      damped = frequency * Math.sqrt(1 - damping * damping);
    return (
      1 -
      Math.exp(-damping * frequency * time) *
        (Math.cos(damped * time) + ((damping * frequency) / damped) * Math.sin(damped * time))
    );
  };
  class AuroraHideout {
    constructor(options) {
      Object.assign(
        this,
        {
          size: 120,
          state: 'da',
          edge: 'rechts',
          time: 0,
          peek: 0,
          peekSpeed: 0,
          pointer: null,
          isCalm: false,
          depth: 0,
          pull: 0,
          pullTarget: 0,
          pullSpeed: 0,
          shift: 0,
          rest: 9,
          isVisible: true,
        },
        options,
      );
      this.moveTo(this.x, this.y);
    }
    get unit() {
      return this.size / 128;
    }
    moveTo(x, y) {
      this.x = x;
      this.y = y;
      if (this.onMove) return this.onMove(x, y);
      this.figure.style.transform = `translate(${x - this.size / 2}px,${y - this.size / 2}px)`;
    }
    enter(state) {
      this.state = state;
      this.time = 0;
    }
    nearestEdge() {
      const distances = {
        rechts: this.width - this.x,
        links: this.x,
        oben: this.y,
        unten: this.height - this.y,
      };
      return Object.keys(distances).reduce((best, side) =>
        distances[side] < distances[best] ? side : best,
      );
    }
    // Distance from the edge, position along the edge.
    toEdge(x, y) {
      const [dirX, dirY] = DIRECTION[this.edge];
      return dirX
        ? [dirX > 0 ? this.width - x : x, (y - this.y) * dirX]
        : [dirY > 0 ? this.height - y : y, (this.x - x) * dirY];
    }
    get distance() {
      return this.toEdge(this.x, this.y)[0] / this.unit;
    }
    hide(edge) {
      if (['flug', 'hinein', 'schluss', 'weg', 'zug'].includes(this.state)) return;
      const figure = this.figure;
      if (this.state === 'heraus' && this.time < 0.12) return this.enter('hinein');
      this.edge = DIRECTION[edge] ? edge : this.nearestEdge();
      const [dirX, dirY] = DIRECTION[this.edge],
        margin = (RADIUS + 18) * this.unit,
        gap = NEAR * this.unit,
        toX = dirX
          ? dirX > 0
            ? this.width - gap
            : gap
          : clamp(this.x, margin, this.width - margin),
        toY = dirY
          ? dirY > 0
            ? this.height - gap
            : gap
          : clamp(this.y, margin, this.height - margin);
      const wasBusy = figure.state !== 'idle';
      if (wasBusy) {
        figure.state = 'idle';
        figure.sinceDone = 9;
      }
      if (this.isCalm) {
        figure.style.transition = 'opacity .25s';
        figure.style.opacity = 0;
        this.to = [toX, toY];
        setTimeout(() => {
          if (this.state === 'weg') {
            this.moveTo(toX, toY);
            figure.style.transition = '';
            figure.style.opacity = 1;
          }
        }, 260);
        return this.enter('weg');
      }
      this.from = [this.x, this.y];
      this.to = [toX, toY];
      this.duration = clamp(
        0.16 + Math.hypot(toX - this.x, toY - this.y) / 2100,
        wasBusy ? 0.32 : 0.17,
        0.42,
      );
      this.enter('flug');
    }
    comeBack() {
      if (this.state === 'zug') {
        this.wasCalled = true;
        return;
      }
      if (this.state === 'da' || this.state === 'heraus') return;
      if (this.state === 'flug') {
        this.enter('da');
        this.figure.flow(0, 0);
        this.figure.nudge(0.6);
        return;
      }
      if (this.isCalm) {
        this.figure.style.opacity = 1;
        this.moveTo(...this.restingPlace());
        return this.enter('da');
      }
      this.startDepth = this.depth;
      this.start = [this.x, this.y];
      this.enter('heraus');
    }
    restingPlace() {
      const [dirX, dirY] = DIRECTION[this.edge],
        gap = (RADIUS + 34) * this.unit;
      return [
        dirX ? (dirX > 0 ? this.width - gap : gap) : this.x,
        dirY ? (dirY > 0 ? this.height - gap : gap) : this.y,
      ];
    }
    get isFree() {
      return this.state === 'da' || (this.state === 'heraus' && this.time > 0.2);
    }
    pointerAt(x, y) {
      this.pointer = x === null || x === undefined ? null : [x, y];
    }
    canGrab(x, y) {
      if (this.state !== 'weg') return false;
      const [distance, along] = this.toEdge(x, y);
      return distance > -20 && distance < 34 && Math.abs(along) < 58;
    }
    grab(x, y) {
      if (!this.canGrab(x, y)) return false;
      const [distance, along] = this.toEdge(x, y);
      this.pullOrigin = distance;
      this.shiftOrigin = along;
      this.pull = this.pullTarget = this.pullSpeed = this.shift = this.shiftTarget = 0;
      this.isHeld = true;
      this.wasCalled = false;
      this.startBulge = DOME * this.peek * this.lure();
      this.enter('zug');
      return true;
    }
    drag(x, y) {
      if (this.state !== 'zug') return false;
      const [distance, along] = this.toEdge(x, y);
      this.pullTarget = Math.max(0, distance - this.pullOrigin);
      this.shiftTarget = along - this.shiftOrigin;
      this.pointerAt(x, y);
      return true;
    }
    release() {
      if (this.state !== 'zug') return;
      this.isHeld = false;
      this.pullTarget = 0;
    }
    lure() {
      const pointer = this.pointer && this.toEdge(...this.pointer);
      return 1 + (pointer ? 0.4 * smooth(70, 8, Math.abs(pointer[1])) : 0);
    }
    step(dt) {
      this.time += dt;
      this.rest += dt;
      const figure = this.figure,
        unit = this.unit,
        [dirX, dirY] = DIRECTION[this.edge],
        time = this.time,
        state = this.state;
      let blend = 0,
        line = 0,
        neck = 0,
        shift = 0,
        isVisible = true; // depth: how far her middle is behind the place where she touches the edge
      if (state === 'flug') {
        const progress = clamp(time / this.duration),
          eased = progress ** 1.6 * (1 - 0.12 * (1 - progress)),
          beforeX = this.x,
          beforeY = this.y;
        this.moveTo(mix(this.from[0], this.to[0], eased), mix(this.from[1], this.to[1], eased));
        if (dt > 0) figure.flow((this.x - beforeX) / dt, (this.y - beforeY) / dt);
        if (progress >= 1) {
          figure.flow(0, 0);
          figure.jolt = 0;
          this.enter('hinein');
        }
        this.depth = 0;
      }
      const fullDepth = 2 * RADIUS + 13 + 5; // then even her furthest point is behind the edge
      if (this.state === 'hinein') {
        const progress = clamp(this.time / 0.36);
        this.depth = Math.max(
          this.depth,
          fullDepth * (0.35 * progress + 0.65 * progress * progress),
        );
        blend = 24 * smooth(0, 0.3, progress) * smooth(1.02, 0.8, progress);
        line = mix(20, 46, progress);
        if (progress >= 1) this.enter('schluss');
      } else if (state === 'schluss') {
        const progress = clamp(time / 0.16);
        this.depth = fullDepth + 45 * progress;
        blend = 5 * (1 - progress);
        line = 46 * (1 - progress);
        if (progress >= 1) this.enter('weg');
      } else if (state === 'heraus') {
        const progress = springStep(time, 0.3, 0.6),
          home = this.restingPlace();
        this.depth = this.startDepth * (1 - Math.min(1, progress * 1.25));
        blend = 24 * smooth(0.16, 0.02, time) * (this.startDepth > 1 ? 1 : 0);
        line = 40;
        const side = springStep(time - 0.05, 0.38, 0.55);
        if (dirX) this.moveTo(mix(this.start[0], home[0], side), this.y);
        else this.moveTo(this.x, mix(this.start[1], home[1], side));
        if (!this.hasSprung && time > 0.13) {
          this.hasSprung = true;
          figure.nudge(0.9);
        }
        if (time > 0.62) {
          this.hasSprung = false;
          this.enter('da');
        }
      }
      const pointer = this.pointer ? this.toEdge(...this.pointer) : null,
        isOpen =
          this.state === 'zug' || (this.state === 'weg' && pointer && pointer[0] < 34) ? 1 : 0;
      this.peekSpeed += (210 * (isOpen - this.peek) - 21 * this.peekSpeed) * Math.min(dt, 0.03);
      this.peek = Math.max(0, this.peek + this.peekSpeed * Math.min(dt, 0.03));
      if (!isOpen && this.peek < 0.004) this.peek = this.peekSpeed = 0;
      let bulge = 0;
      if (this.state === 'zug') {
        const steps = Math.max(1, Math.ceil(dt / 0.008));
        for (let i = 0; i < steps; i++) {
          const step = dt / steps;
          if (this.isHeld) {
            this.pull += (this.pullTarget - this.pull) * (1 - Math.exp(-step * 38));
            this.pullSpeed = 0;
          } else {
            this.pullSpeed += (-950 * this.pull - 48 * this.pullSpeed) * step;
            this.pull += this.pullSpeed * step;
          }
        }
        this.shift = mix(this.shift, this.isHeld ? this.shiftTarget : 0, 1 - Math.exp(-dt * 26));
        const share = clamp(this.pull / RELEASE);
        bulge =
          mix(this.startBulge, DOME, smooth(0, 10, this.pull)) +
          (Math.max(0, this.pull) / unit) * (1 + 0.1 * share);
        shift = clamp(this.shift / unit, -42, 42) * smooth(8, 60, this.pull);
        blend = mix(16, 20, share);
        line = mix(34, 24, share);
        neck = smooth(34, 54, this.pull) * (1 - 0.55 * smooth(0.7, 1, share));
        if (share >= 1 && this.isHeld) {
          const offset = this.distance - (bulge - RADIUS),
            tangent = [-dirY, dirX];
          this.isHeld = false;
          this.pull = 0;
          this.peek = this.peekSpeed = 0;
          this.moveTo(
            this.x + (dirX * offset + tangent[0] * shift) * unit,
            this.y + (dirY * offset + tangent[1] * shift) * unit,
          );
          figure.rim = null;
          this.depth = 0;
          this.enter('da');
          figure.nudge(1);
          if (this.onDetached) this.onDetached();
          return true;
        }
        if (!this.isHeld && this.pull < 0.5) {
          this.pull = 0;
          this.enter('weg');
          if (this.wasCalled) {
            this.wasCalled = false;
            this.comeBack();
            return this.step(0);
          }
        }
      }
      if (this.state === 'weg') {
        this.depth = fullDepth;
        if (this.peek > 0.01) {
          bulge = DOME * this.peek * this.lure();
          blend = 16 * Math.min(1, this.peek * 2);
          line = 34;
        } else isVisible = this.isCalm && time < 0.26;
      }
      if (['weg', 'zug'].includes(this.state))
        figure.rim =
          isVisible && bulge > 0
            ? {
                dirX,
                dirY,
                distance: this.distance,
                blend: Math.max(blend, 0.5),
                center: this.distance + RADIUS - bulge,
                line,
                neck,
                shift,
              }
            : null;
      else
        figure.rim =
          ['hinein', 'schluss', 'heraus'].includes(this.state) && (blend > 0.02 || this.depth > 0.5)
            ? {
                dirX,
                dirY,
                distance: this.distance,
                blend: Math.max(blend, 0.02),
                center: this.depth,
                line: Math.max(line, 0.5),
                neck: 0,
                shift: 0,
              }
            : null;
      this.isVisible = isVisible;
      figure.style.visibility = isVisible ? 'visible' : 'hidden';
      if (isVisible) figure.wake();
      return !(this.state === 'weg' && !isOpen && this.peek === 0);
    }
  }
  globalThis.AuroraHideout = AuroraHideout;

  // Home: at the bottom in the middle, just above the taskbar. There she rests, listens, thinks and
  // speaks. She only takes off to point, click and explain.
  // A small drop of her stays at home, so one always sees where she will return, and on her return
  // the two merge again.
  // Options: figure, hideout, width, height, floor (upper edge of the taskbar in pixels, otherwise
  // height), size, spot (what onNewSpot reported, null: bottom centre), onNewSpot(spot), onMove(x,
  // y) places the figure (otherwise a transform on the element does), layer (an element over the
  // whole screen for the small drop).
  // flyTo(x, y) flies there (middle of the figure). goHome(delay = .5) returns that many seconds
  // after the arrival; a new flyTo() cancels it, so she does not fly home between two clicks.
  // isFullscreen = true hides her in the lower edge. resize(width, height, floor); grab, drag,
  // release move her home; moveTo(x, y) without a flight; step(dt) once per image, before the
  // figure's own step, returns whether something moves.
  // state: daheim | ab | flug | dort | rueck | hand | rast | weg.
  const FLOOR_GAP = RADIUS + 11,
    MOVES = {};
  const curve = (from, over, to, t) => (1 - t) ** 2 * from + 2 * t * (1 - t) * over + t * t * to;
  // "tropfen": she takes a short breath, darts off and leaves a drop at home; the connection
  // stretches and breaks. She glides home from above, sinks onto the drop, and the two become one
  // again.
  MOVES.tropfen = {
    takeOff(flight) {
      const [fromX, fromY] = flight.from,
        [toX, toY] = flight.to,
        crouch = flight.isFresh ? 0.15 : 0,
        duration = clamp(0.2 + flight.distance / 2300, 0.26, 0.62),
        rise = Math.min(flight.distance * 0.16, 120),
        overX = mix(fromX, toX, 0.42),
        overY = Math.max(
          Math.min(mix(fromY, toY, 0.42) - rise, Math.max(fromY, toY)),
          Math.min(fromY, toY, 32 * flight.unit),
        );
      let hasLeft = false;
      return {
        duration: crouch + duration + 0.02,
        frame(time, dt, figure) {
          if (time < crouch) {
            const progress = time / crouch;
            figure.springs.stretch.target = 1;
            figure.springs.stretch.speed -= dt * 34 * (1 - progress);
            return {
              x: fromX,
              y: fromY + 5 * flight.unit * Math.sin((progress * Math.PI) / 2),
              homeDrop: 0,
              neck: 1,
              pull: [0, 0],
            };
          }
          if (!hasLeft) {
            hasLeft = true;
            if (flight.isFresh) {
              figure.springs.stretch.speed += 5.5;
              figure.jolt = 0.5;
            }
          }
          const progress = clamp((time - crouch) / duration),
            eased = flight.isFresh
              ? 1 - (1 - progress) ** 2.7 * (1 + 0.9 * progress)
              : 1 - (1 - progress) ** 3 * (1 + 3 * progress),
            momentum = flight.isFresh ? 0 : (time - crouch) * (1 - progress) ** 4,
            dip = flight.isFresh ? 5 * flight.unit * (1 - smooth(0, 0.2, progress)) : 0;
          return {
            x: clamp(
              curve(fromX, overX, toX, eased) + flight.vx * momentum,
              Math.min(30 * flight.unit, fromX, toX),
              Math.max(flight.width - 30 * flight.unit, fromX, toX),
            ),
            y: clamp(
              curve(fromY, overY, toY, eased) + dip + flight.vy * momentum,
              Math.min(30 * flight.unit, fromY, toY),
              Math.max(flight.height - 30 * flight.unit, fromY, toY),
            ),
            homeDrop: flight.isFresh ? smooth(0, 0.1, progress) : 1,
            neck: flight.isFresh ? 1 - smooth(0.12, 0.4, progress) : 0,
          };
        },
      };
    },
    goHome(flight) {
      const [fromX, fromY] = flight.from,
        [toX, toY] = flight.to,
        duration = clamp(0.34 + flight.distance / 1700, 0.42, 0.95),
        sinking = 0.36,
        above = Math.max(
          0,
          Math.min(70 * flight.unit, flight.distance * 0.5, (toY - 32 * flight.unit) / 0.55),
        ),
        overX = mix(fromX, toX, 0.62),
        overY = Math.max(
          Math.min(fromY, toY - above) - Math.min(flight.distance * 0.06, 40),
          Math.min(fromY, 32 * flight.unit),
        );
      let hasTouched = false;
      return {
        duration: duration + sinking + 0.02,
        frame(time, dt, figure) {
          if (time < duration) {
            const progress = time / duration,
              eased = progress * progress * (3 - 2 * progress),
              aboveHome = toY - above * 0.55;
            return {
              x: curve(fromX, overX, toX, eased),
              y: curve(fromY, overY, aboveHome, eased),
              homeDrop: 1,
              neck: smooth(0.86, 1, progress),
            };
          }
          const progress = clamp((time - duration) / sinking),
            eased = 1 - Math.exp(-6 * progress) * Math.cos(progress * 9.5);
          if (!hasTouched && progress > 0.16) {
            hasTouched = true;
            figure.springs.stretch.speed -= 4.4;
            figure.sinceRipple = 0;
          }
          return {
            x: toX,
            y: mix(toY - above * 0.55, toY, progress >= 1 ? 1 : eased),
            homeDrop: 1 - smooth(0.1, 0.4, progress),
            neck: 1,
            pull: [0, 0],
          };
        },
      };
    },
  };
  class AuroraHome {
    constructor(options) {
      Object.assign(
        this,
        {
          size: 120,
          state: 'daheim',
          spot: null,
          time: 0,
          isCalm: false,
          style: 'bogen',
          _isFullscreen: false,
          goHomeIn: -1,
          flight: null,
          homeDrop: 0,
          neck: 0,
          grip: null,
          floor: options.height,
        },
        options,
      );
      this.dropCanvas = document.createElement('canvas');
      this.dropCanvas.style.cssText =
        'position:absolute;left:0;top:0;pointer-events:none;visibility:hidden';
      if (this.layer) this.layer.append(this.dropCanvas);
      else this.figure.before(this.dropCanvas);
      if (this.hideout && this.onMove) this.hideout.onMove = this.onMove;
      const [x, y] = this.homeAt();
      this.moveTo(x, y);
    }
    get unit() {
      return this.size / 128;
    }
    homeAt() {
      // Where home is, in pixels. The distance to the edges is remembered, so that it is right on
      // every screen.
      const gap = FLOOR_GAP * this.unit,
        spot = this.spot,
        floor = this.floor;
      if (!spot) return [this.width / 2, floor - gap];
      const x = spot.x * this.width,
        y = spot.isLow ? floor - gap : spot.y * floor;
      return [clamp(x, gap, this.width - gap), clamp(y, gap, floor - gap)];
    }
    moveTo(x, y) {
      this.x = x;
      this.y = y;
      if (this.hideout) this.hideout.moveTo(x, y);
      else if (this.onMove) this.onMove(x, y);
      else this.figure.style.transform = `translate(${x - this.size / 2}px,${y - this.size / 2}px)`;
    }
    enter(state) {
      this.state = state;
      this.time = 0;
    }
    resize(width, height, floor = height) {
      Object.assign(this, { width, height, floor });
      if (this.hideout) Object.assign(this.hideout, { width, height, size: this.size });
      if (this.state === 'daheim') this.moveTo(...this.homeAt());
      this.draw();
      this.figure.wake();
    }
    flyTo(x, y) {
      this.goHomeIn = -1;
      if (this.state === 'hand') return;
      const margin = 32 * this.unit;
      x = clamp(x, margin, this.width - margin);
      y = clamp(y, margin, this.height - margin);
      if (this.state === 'weg') {
        this.next = [x, y];
        if (this.hideout.state !== 'heraus') this.hideout.comeBack();
        return;
      }
      if (Math.hypot(x - this.x, y - this.y) < 2) {
        if (this.state !== 'daheim') {
          this.flight = null;
          this.vx = this.vy = 0;
          this.figure.flow(0, 0);
          this.homeDrop = 1;
          this.neck = 0;
          this.moveTo(x, y);
          this.enter('dort');
        }
        return;
      }
      if (this.isCalm) {
        this.flight = this.crossfade(x, y, 1);
        return this.enter('flug');
      }
      const distance = Math.hypot(x - this.x, y - this.y),
        flight = {
          from: [this.x, this.y],
          to: [x, y],
          distance,
          home: this.homeAt(),
          size: this.size,
          unit: this.unit,
          isFresh: ['daheim', 'rast'].includes(this.state),
          vx: this.vx || 0,
          vy: this.vy || 0,
          width: this.width,
          height: this.height,
          floor: this.floor,
          scale: this.figure.scale,
          homeDrop: this.homeDrop,
        };
      this.flight = MOVES[this.style].takeOff(flight);
      this.enter(flight.isFresh ? 'ab' : 'flug');
    }
    goHome(delay = 0.5) {
      if (['ab', 'flug', 'dort'].includes(this.state)) this.goHomeIn = delay;
    }
    flyHome() {
      this.goHomeIn = -1;
      const home = this.homeAt();
      if (this.isCalm) {
        this.flight = this.crossfade(...home, 0);
        return this.enter('rueck');
      }
      this.flight = MOVES[this.style].goHome({
        from: [this.x, this.y],
        to: home,
        distance: Math.hypot(home[0] - this.x, home[1] - this.y),
        home,
        size: this.size,
        unit: this.unit,
        isFresh: false,
        vx: this.vx || 0,
        vy: this.vy || 0,
        width: this.width,
        height: this.height,
        floor: this.floor,
        scale: this.figure.scale,
        homeDrop: this.homeDrop,
      });
      this.enter('rueck');
    }
    // Without movement: out here, in there.
    crossfade(x, y, homeDrop) {
      const { x: fromX, y: fromY } = this;
      return {
        duration: 0.32,
        frame: (time, dt, figure) => {
          figure.style.opacity = time < 0.16 ? 1 - time / 0.16 : Math.min(1, (time - 0.16) / 0.15);
          const isThere = time >= 0.16;
          return {
            x: isThere ? x : fromX,
            y: isThere ? y : fromY,
            homeDrop,
            neck: 0,
            pull: [0, 0],
          };
        },
      };
    }
    get isFullscreen() {
      return this._isFullscreen;
    }
    set isFullscreen(isOn) {
      isOn = !!isOn;
      if (isOn === this._isFullscreen) return;
      this._isFullscreen = isOn;
      if (!isOn && this.state === 'weg') {
        this.next = null;
        this.hideout.pointerAt(null);
        this.hideout.comeBack();
      }
    }
    canGrab(x, y) {
      return (
        ['daheim', 'dort'].includes(this.state) &&
        Math.hypot(x - this.x, y - this.y) < 33 * this.unit
      );
    }
    grab(x, y) {
      if (!this.canGrab(x, y)) return false;
      this.grip = { dx: this.x - x, dy: this.y - y, x, y };
      this.homeDrop = this.neck = 0;
      this.goHomeIn = -1;
      this.enter('hand');
      this.figure.nudge(0.35);
      return true;
    }
    drag(x, y) {
      if (!this.grip) return false;
      this.grip.x = x;
      this.grip.y = y;
      return true;
    }
    release() {
      // This is her home now. Near the taskbar she snaps to the usual height, near the middle
      // exactly to the middle.
      if (!this.grip) return;
      this.grip = null;
      const gap = FLOOR_GAP * this.unit,
        x = clamp(this.x, gap, this.width - gap),
        y = clamp(this.y, gap, this.floor - gap),
        isLow = this.floor - gap - y < 46,
        isCentred = Math.abs(x - this.width / 2) < 26;
      this.spot =
        isLow && isCentred
          ? null
          : { x: isCentred ? 0.5 : x / this.width, y: y / this.floor, isLow };
      this.figure.flow(0, 0);
      this.restFrom = [this.x, this.y];
      this.enter('rast');
      if (this.onNewSpot) this.onNewSpot(this.spot);
    }
    step(dt) {
      this.time += dt;
      const figure = this.figure,
        state = this.state,
        beforeX = this.x,
        beforeY = this.y,
        hideout = this.hideout;
      if (state === 'dort' && this.goHomeIn >= 0 && (this.goHomeIn -= dt) < 0) {
        this.flyHome();
        return this.step(0);
      }
      if (state === 'weg') {
        hideout.step(dt);
        [this.x, this.y] = [hideout.x, hideout.y];
        if (hideout.state === 'da') {
          this.homeDrop = this.neck = 0;
          if (this.next) {
            const next = this.next;
            this.next = null;
            this.enter('rast');
            this.restFrom = [this.x, this.y];
            this.flyTo(...next);
          } else {
            this.restFrom = [this.x, this.y];
            this.enter('rast');
          }
        }
        return true;
      }
      if (state === 'daheim') {
        if (this._isFullscreen) {
          if (hideout) {
            hideout.moveTo(this.x, this.y);
            hideout.hide('unten');
            this.enter('weg');
            return true;
          }
        }
        return false;
      }
      if (this.flight && ['ab', 'flug', 'rueck'].includes(this.state)) {
        const flight = this.flight,
          frame = flight.frame(Math.min(this.time, flight.duration), dt, figure),
          isReturning = this.state === 'rueck';
        this.moveTo(frame.x, frame.y);
        this.homeDrop += clamp(
          (frame.homeDrop ?? this.homeDrop) - this.homeDrop,
          -30 * dt,
          30 * dt,
        );
        this.neck = frame.neck ?? this.neck;
        figure.scale += clamp((frame.scale ?? 1) - figure.scale, -14 * dt, 14 * dt);
        if (dt > 0) {
          this.vx = (this.x - beforeX) / dt;
          this.vy = (this.y - beforeY) / dt;
        }
        figure.flow(...(frame.pull || [this.vx, this.vy]));
        if (this.time >= flight.duration) {
          this.flight = null;
          figure.scale = 1;
          if (this.isCalm) figure.style.opacity = 1;
          this.vx = this.vy = 0;
          figure.flow(0, 0);
          if (isReturning) {
            this.homeDrop = this.neck = 0;
            this.moveTo(...this.homeAt());
            this.enter('daheim');
          } else {
            this.homeDrop = 1;
            this.neck = 0;
            this.enter('dort');
          }
        }
      } else if (state === 'hand') {
        const grip = this.grip,
          margin = 24 * this.unit,
          share = 1 - Math.exp(-dt * 28);
        this.moveTo(
          mix(this.x, clamp(grip.x + grip.dx, margin, this.width - margin), share),
          mix(this.y, clamp(grip.y + grip.dy, margin, this.height - margin), share),
        );
        if (dt > 0) figure.flow((this.x - beforeX) / dt, (this.y - beforeY) / dt);
      } else if (state === 'rast') {
        const homeSpot = this.homeAt(),
          progress = this.isCalm ? 1 : springStep(this.time, 0.34, 0.62),
          [fromX, fromY] = this.restFrom;
        this.moveTo(mix(fromX, homeSpot[0], progress), mix(fromY, homeSpot[1], progress));
        if (this.isCalm || this.time > 0.6) {
          this.moveTo(...homeSpot);
          this.enter('daheim');
        }
      }
      this.draw();
      return true;
    }
    draw() {
      // The drop at home: close to her she draws it herself, so that it can merge with her. Further
      // away it is a still image and costs nothing.
      const figure = this.figure,
        [homeX, homeY] = this.homeAt(),
        unit = this.unit,
        radius = 6.2 * this.homeDrop,
        x = (homeX - this.x) / unit,
        y = (homeY + 0 - this.y) / unit,
        isNear = Math.abs(x) < 104 && Math.abs(y) < 86,
        canvas = this.dropCanvas;
      figure.homeDrop = radius > 0.2 && isNear ? { x, y, radius, neck: 34 * this.neck } : null;
      const isVisible = radius > 0.2 && !isNear;
      if (!isVisible) {
        canvas.style.visibility = 'hidden';
        return;
      }
      const dpr = Math.min(devicePixelRatio || 1, 4),
        size = 88 * unit,
        pixels = Math.round(size * dpr),
        key = [
          pixels,
          ...figure.colors.flat().map(value => Math.round(value * 24)),
          radius.toFixed(1),
        ].join();
      if (this.dropKey !== key) {
        this.dropKey = key;
        canvas.width = canvas.height = pixels;
        canvas.style.width = canvas.style.height = pixels / dpr + 'px';
        figure.drawDrop(canvas, radius);
      }
      canvas.style.transform = `translate(${homeX - size / 2}px,${homeY - size / 2}px)`;
      canvas.style.visibility = 'visible';
    }
  }
  Object.assign(globalThis, { AuroraHome, AURORA_MOVES: MOVES });
  // Aurora at work: she becomes what she is doing. Every shape says it without words: a line of
  // light reads, a frame means exactly this, a caret writes, a card asks.
  // step(dt) once per image, after home.step(dt). All places in pixels: { x, y, width, height }
  // from the top left.
  // await read(box, { duration, until }): she flies there and moves over it as a line of light;
  // until: where she stops (y in pixels). await frame(box): the line or the pearl closes around
  // exactly this place. await carry(box, to, onMove): she takes it along in the frame; onMove(x, y)
  // moves the thing itself. await write(x, y, height): a caret; caretAt(x, y) makes it follow the
  // text. await ask(box, onOpen): at home the pearl unfolds into the card; onOpen(0..1) fades the
  // content in. await answer(isYes, onOpen): and closed again. await letGo(): she lets go and flies
  // home.
  class AuroraWork {
    constructor({ figure, home }) {
      Object.assign(this, {
        figure,
        home,
        queue: null,
        number: 0,
        activity: '',
        caretX: 0,
        caretY: 0,
        caretTime: 9,
      });
    }
    get unit() {
      return this.home.size / 128;
    }
    // One step after the other. When something new comes, the old one ends and its promise becomes
    // false.
    run(steps) {
      if (this.queue) this.queue.resolve(false);
      return new Promise(resolve => {
        this.queue = { steps, index: 0, time: -1, resolve };
        this.figure.wake();
      });
    }
    halt() {
      if (this.queue) this.queue.resolve(false);
      this.queue = null;
    }
    step(dt) {
      const queue = this.queue;
      if (this.activity === 'marke' && !queue) {
        const home = this.home;
        if (home.state === 'dort') {
          const share = 1 - Math.exp(-dt * 34);
          home.moveTo(
            home.x + (this.caretX - home.x) * share,
            home.y + (this.caretY - home.y) * share,
          );
        }
      }
      if (!queue) return false;
      let isNew = queue.time < 0;
      if (isNew) queue.time = 0;
      else queue.time += dt;
      const step = queue.steps[queue.index];
      if (isNew && step.start) step.start();
      const isDone = step.until ? step.until() : queue.time >= step.duration,
        t = step.duration ? Math.min(1, queue.time / step.duration) : 1;
      if (step.frame) step.frame(t, queue.time, dt);
      if (isDone && this.queue === queue) {
        if (step.end) step.end();
        queue.index++;
        queue.time = -1;
        if (queue.index >= queue.steps.length) {
          this.queue = null;
          queue.resolve(true);
        }
      }
      return true;
    }
    flyStep(x, y) {
      const home = this.home;
      return {
        start: () => {
          home.goHomeIn = -1;
          home.flyTo(x, y);
        },
        until: () => home.state === 'dort',
      };
    }
    read(
      box,
      { duration = clamp(box.height / 240, 0.7, 2.6), until = null, moving = 'runter' } = {},
    ) {
      const figure = this.figure,
        home = this.home,
        isAcross = moving === 'rechts',
        x = isAcross ? box.x : box.x + box.width / 2,
        y = isAcross ? box.y + box.height / 2 : box.y,
        share =
          until === null
            ? 1
            : clamp(isAcross ? (until - box.x) / box.width : (until - box.y) / box.height);
      this.activity = 'linie';
      return this.run([
        {
          ...this.flyStep(x, y),
          end: () =>
            figure.workAs(
              'linie',
              isAcross
                ? { width: 0, height: box.height, moving }
                : { width: box.width, height: 0, moving },
            ),
        },
        {
          duration: 0.24,
          end: () => {
            figure.sweep = 1;
          },
        },
        {
          duration: duration * share,
          frame: t => {
            const eased =
              (share *
                (t < 0.12
                  ? (t * t) / 0.24
                  : t > 0.88 && until !== null
                    ? 0.94 - (1 - t) ** 2 / 0.24 - 0.06 + 0.12 - 0.06
                    : t - 0.06)) /
              (until !== null ? 0.88 : 0.94);
            home.moveTo(
              isAcross ? x + box.width * Math.min(eased, share) : x,
              isAcross ? y : y + box.height * Math.min(eased, share),
            );
          },
          end: () => {
            figure.sweep = 0;
          },
        },
      ]);
    }
    frame(box, { gap = 7, radius = 11 } = {}) {
      const figure = this.figure,
        home = this.home,
        x = box.x + box.width / 2,
        y = box.y + box.height / 2,
        takeShape = () =>
          figure.workAs('rahmen', {
            width: box.width + 2 * gap,
            height: box.height + 2 * gap,
            radius,
          }),
        isClose = home.state === 'dort' && figure.workForm;
      this.activity = 'rahmen';
      let fromX, fromY;
      return this.run(
        isClose
          ? [
              {
                duration: 0.34,
                start: () => {
                  fromX = home.x;
                  fromY = home.y;
                  figure.sweep = 0;
                  takeShape();
                },
                frame: t => {
                  const eased = 1 - (1 - t) ** 3;
                  home.moveTo(fromX + (x - fromX) * eased, fromY + (y - fromY) * eased);
                },
              },
              { duration: 0.2 },
            ]
          : [{ ...this.flyStep(x, y), end: takeShape }, { duration: 0.42 }],
      );
    }
    carry(box, to, onMove) {
      // She lifts it, carries it over in a calm arc and puts it down.
      const home = this.home,
        figure = this.figure,
        fromX = box.x + box.width / 2,
        fromY = box.y + box.height / 2,
        toX = to.x,
        toY = to.y,
        distance = Math.hypot(toX - fromX, toY - fromY),
        rise = Math.min(distance * 0.16, 70);
      return this.run([
        {
          duration: clamp(0.35 + distance / 1300, 0.45, 1),
          frame: t => {
            const eased = t * t * (3 - 2 * t),
              x = fromX + (toX - fromX) * eased,
              y = fromY + (toY - fromY) * eased - rise * Math.sin(Math.PI * eased);
            home.moveTo(x, y);
            onMove(x - box.width / 2, y - box.height / 2, eased);
          },
        },
        { duration: 0.12, start: () => figure.nudge(0.6) },
      ]);
    }
    write(x, y, height = 18) {
      const figure = this.figure;
      this.caretX = x;
      this.caretY = y;
      this.activity = 'marke';
      return this.run([
        { ...this.flyStep(x, y), end: () => figure.workAs('marke', { height }) },
        { duration: 0.22 },
      ]);
    }
    caretAt(x, y) {
      this.caretX = x;
      this.caretY = y;
      this.figure.wake();
    }
    ask(box, onOpen = () => {}) {
      const home = this.home,
        figure = this.figure,
        x = box.x + box.width / 2,
        y = box.y + box.height / 2;
      let fromX, fromY;
      this.activity = 'karte';
      const unfold = {
        duration: 0.5,
        start: () => {
          fromX = home.x;
          fromY = home.y;
          if (home.state === 'daheim') {
            home.enter('dort');
            home.homeDrop = 0;
          }
          home.goHomeIn = -1;
          figure.workAs('karte', {
            width: box.width,
            height: box.height,
            radius: box.radius ?? 16,
          });
        },
        frame: t => {
          const eased = 1 - (1 - t) ** 3.2;
          home.homeDrop = Math.max(home.homeDrop, smooth(0.12, 0.5, t));
          home.neck = 1 - smooth(0.1, 0.5, t);
          home.moveTo(fromX + (x - fromX) * eased, fromY + (y - fromY) * eased);
          onOpen(smooth(0.5, 1, t));
        },
        end: () => {
          home.homeDrop = 1;
          home.neck = 0;
        },
      };
      return this.run([
        {
          duration: 0.26,
          start: () => {
            figure.tint = 'gelb';
            figure.state = 'confirm';
          },
        },
        unfold,
      ]);
    }
    answer(isYes, onOpen = () => {}) {
      const home = this.home,
        figure = this.figure,
        [x, y] = home.homeAt();
      let fromX, fromY;
      this.activity = '';
      return this.run([
        { duration: 0.13, frame: t => onOpen(1 - t) },
        {
          duration: 0.46,
          start: () => {
            fromX = home.x;
            fromY = home.y;
            figure.workAs('');
            figure.tint = 'mint';
            figure.state = 'idle';
            figure.sinceDone = 9;
          },
          frame: t => {
            const eased = t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2;
            home.homeDrop = 1 - smooth(0.55, 0.95, t);
            home.neck = smooth(0.4, 0.8, t);
            home.moveTo(fromX + (x - fromX) * eased, fromY + (y - fromY) * eased);
          },
          end: () => {
            home.homeDrop = home.neck = 0;
            home.moveTo(x, y);
            home.enter('daheim');
            home.draw();
            if (isYes) figure.sinceDone = 0;
            figure.nudge(0.7);
          },
        },
        { duration: 0.3 },
      ]);
    }
    letGo() {
      const home = this.home,
        figure = this.figure;
      this.activity = '';
      return this.run([
        {
          duration: 0.16,
          start: () => {
            figure.sweep = 0;
            figure.workAs('');
          },
        },
        {
          start: () => {
            if (home.state === 'dort') {
              home.goHomeIn = 0;
            }
          },
          until: () => home.state === 'daheim',
        },
      ]);
    }
  }
  globalThis.AuroraWork = AuroraWork;
})();

// Two more moves for AuroraHome.
// "bogen": a real jump with weight. She crouches, bounces off, flies a high round arc and dips
// softly into the goal like a ball into water. The way home is a calmer arc: she falls onto her
// drop from above, picks it up and bounces twice, smaller each time.
(() => {
  const clamp = (x, min = 0, max = 1) => Math.min(Math.max(x, min), max),
    mix = (from, to, t) => from + (to - from) * t,
    smooth = (from, to, x) => {
      const t = clamp((x - from) / (to - from));
      return t * t * (3 - 2 * t);
    };
  // The way covered while the speed rises softly from 0 to 1.
  const easeIn = t => t * t * t * (1 - t / 2);
  // Even across, softly gaining on the part inShare and softly rolling out on the part outShare.
  const rollOut = (progress, inShare, outShare) => {
    progress = clamp(progress);
    const norm = 1 - (inShare + outShare) / 2;
    return progress > 1 - outShare
      ? 1 - (outShare * easeIn((1 - progress) / outShare)) / norm
      : (progress < inShare ? inShare * easeIn(progress / inShare) : progress - inShare / 2) / norm;
  };
  // time on the path: the launch needs that many seconds to full speed
  const launchTime = (time, launch) =>
    time < launch ? launch * easeIn(time / launch) : time - launch / 2;
  // in with this speed, softly braked, exactly back after that many seconds
  const giveWay = (speed, time, duration) =>
    time < duration ? speed * time * (1 - time / duration) ** 3 : 0;
  // The throw: up pixels up, down pixels down, in duration seconds. At the top she almost stands
  // still, gravity is the same on both sides, and she lands with at most maxLanding.
  function throwArc(up, down, duration, maxLanding) {
    const landingShare = time => Math.min(2, (maxLanding * time) / down);
    let riseTime = up < 0.01 ? 0 : duration;
    if (up >= 0.01 && down >= 0.01) {
      let low = 0,
        high = duration;
      for (let i = 0; i < 30; i++) {
        riseTime = (low + high) / 2;
        const rest = duration - riseTime;
        if (up / riseTime ** 2 > ((3 - landingShare(rest)) * down) / rest ** 2) low = riseTime;
        else high = riseTime;
      }
    }
    const fallTime = duration - riseTime,
      landing = down < 0.01 ? 0 : landingShare(fallTime);
    return {
      riseShare: riseTime / duration,
      landingSpeed: down < 0.01 ? 0 : (landing * down) / fallTime,
      heightAt: time => {
        if (time < riseTime) return -up * (1 - (1 - time / riseTime) ** 2);
        const t = fallTime > 0 ? clamp((time - riseTime) / fallTime) : 1;
        return -up + down * ((3 - landing) * t * t + (landing - 2) * t ** 3);
      },
    };
  }
  // Where she may be: never off the screen, and at the bottom never lower than a little below home.
  // If the goal itself lies there, the goal counts.
  function boundsFor(flight) {
    const margin = 22 * flight.unit,
      [fromX, fromY] = flight.from,
      [toX, toY] = flight.to,
      width = flight.width ?? globalThis.innerWidth ?? 1e9,
      viewHeight = globalThis.innerHeight ?? 0,
      lowest = flight.floor
        ? flight.floor - 31 * flight.unit
        : viewHeight - flight.home[1] > 60 + 90 * flight.unit
          ? viewHeight - 48 - 31 * flight.unit
          : // without flight.floor: if she lives at the bottom, her place counts; if higher up, a
            // usual taskbar of 48 pixels
            flight.home[1] + 9 * flight.unit;
    return {
      left: Math.min(margin, fromX, toX),
      right: Math.max(width - margin, fromX, toX),
      top: Math.min(margin, fromY, toY),
      bottom: Math.max(lowest, fromY, toY),
      lowest,
    };
  }
  // If she is in flight already, her old speed runs out softly into the new path. How long that may
  // take is decided per direction by the room to the edge.
  function blendMomentum(flight, path, bounds, duration) {
    const axis = (index, speed, min, max) => {
      let blend = Math.min(0.3, duration);
      const fits = () => {
        for (let i = 1; i <= 40; i++) {
          const time = (blend * i) / 40,
            value = path(time)[index] + giveWay(speed, time, blend);
          if (value < min || value > max) return false;
        }
        return true;
      };
      for (let i = 0; i < 9 && !fits(); i++) blend *= 0.72;
      return time => clamp(path(time)[index] + giveWay(speed, time, blend), min, max);
    };
    const x = axis(0, flight.vx, bounds.left, bounds.right),
      y = axis(1, flight.vy, bounds.top, bounds.bottom);
    return time => [x(time), y(time)];
  }
  // Her shape softly follows a target, stable at any frame rate. scaleY: height to width; lean:
  // slant.
  function shapeTowards(figure, dt, scaleY, lean, stiffness = 38) {
    const pull = (spring, rest, target) => {
      const own = spring.stiffness * spring.stiffness,
        added = stiffness * stiffness - own,
        drag = 2 * stiffness - 2 * spring.damping * spring.stiffness;
      spring.speed =
        (spring.speed + dt * added * (target + (own / added) * (target - rest) - spring.x)) /
        (1 + dt * drag + dt * dt * added);
    };
    if (scaleY !== null) pull(figure.springs.stretch, 1, scaleY);
    pull(figure.springs.lean, 0, lean);
  }
  // On the way home the first image comes with t = 0. So that she does not stall there, frame()
  // already counts it (skipped).
  // In flight she stretches a little in the direction of flight and so turns with the path: factor
  // times as long, narrower by the same amount.
  function stretchAlong(speedX, speedY, factor) {
    const speed = Math.hypot(speedX, speedY);
    if (speed < 1) return [1, 0];
    const dirX = speedX / speed,
      dirY = speedY / speed,
      along = factor * factor,
      across = 1 / along;
    return [Math.sqrt(along * dirY * dirY + across * dirX * dirX), -(along - across) * dirX * dirY];
  }
  // A short soft glow behind her, never a point.
  const trail = (speedX, speedY, strength) => {
    const speed = Math.hypot(speedX, speedY),
      scale = speed > 1 ? (strength * 820 * Math.tanh(speed / 1300)) / speed : 0;
    return [speedX * scale, speedY * scale];
  };
  const distanceFromHome = (flight, x, y) =>
    Math.hypot(x - flight.home[0], y - flight.home[1]) / flight.unit;
  // How large the drop at home is right now.
  function homeDropState(figure, flight) {
    const drop = figure.homeDrop;
    return drop
      ? [drop.radius / 6.2, drop.neck / 34]
      : [distanceFromHome(flight, ...flight.from) < 80 ? 0 : 1, 0];
  }

  AURORA_MOVES.bogen = {
    takeOff(flight) {
      const unit = flight.unit,
        [fromX, fromY] = flight.from,
        [toX, toY] = flight.to,
        across = toX - fromX,
        bounds = boundsFor(flight),
        isResting = Math.hypot(flight.vx, flight.vy) < 40,
        reach = Math.sqrt(clamp((flight.distance - 60) / 1100));
      const crouch = isResting ? mix(0.075, 0.1, reach) : 0,
        launch = isResting ? 0.065 : 0.09,
        airtime = mix(0.18, 0.4, reach),
        settle = mix(0.13, 0.19, reach),
        duration = crouch + airtime + settle,
        pathTime = airtime - launch / 2;
      const top = Math.min(fromY, toY),
        height = Math.min(
          clamp(
            20 * unit + 0.23 * Math.abs(across) - 0.05 * Math.abs(toY - fromY),
            18 * unit,
            270,
          ) * (isResting ? 1 : 0.6),
          Math.max(0, top - 36 * unit),
        ),
        overshoot = clamp(bounds.lowest - toY, 0, 7 * unit),
        arc = throwArc(
          fromY - top + height,
          toY - top + height,
          pathTime,
          overshoot / (0.1055 * settle),
        );
      const dip = clamp(bounds.lowest - fromY, 0, 5.5 * unit),
        crossTime = pathTime + settle * 0.12,
        easeShare =
          0.45 * arc.riseShare * clamp((1.4 * (fromY - top + height)) / (Math.abs(across) + 1)),
        path = time => {
          const launched = launchTime(time, launch);
          return [
            fromX +
              across * rollOut(launched / crossTime, easeShare, mix(0.66, 0.44, arc.riseShare)),
            time < airtime
              ? fromY + arc.heightAt(launched)
              : toY + giveWay(arc.landingSpeed, time - airtime, settle),
          ];
        },
        placeAt = isResting ? path : blendMomentum(flight, path, bounds, airtime + settle);
      let dropAtStart = null,
        before = [fromX, fromY],
        hasLanded = false,
        skipped = 0;
      return {
        duration,
        frame(time, dt, figure) {
          if (!dropAtStart && time < dt / 2) skipped = dt;
          time += skipped;
          dropAtStart ||= flight.isFresh ? [0, 1] : homeDropState(figure, flight);
          const isOver = time >= duration,
            sinceLaunch = time - crouch;
          let x, y;
          if (isOver) [x, y] = flight.to;
          else {
            [x, y] = sinceLaunch > 0 ? placeAt(sinceLaunch) : [fromX, fromY];
            if (isResting) y += dip * (smooth(0, crouch, time) - smooth(0, 0.07, sinceLaunch));
          }
          const speedX = dt > 0 ? (x - before[0]) / dt : 0,
            speedY = dt > 0 ? (y - before[1]) / dt : 0,
            speed = Math.hypot(speedX, speedY);
          before = [x, y];
          if (sinceLaunch < 0) shapeTowards(figure, dt, 0.81, 0, 42);
          else if (sinceLaunch < airtime) {
            const [scaleY, lean] = stretchAlong(
              speedX,
              speedY,
              1 +
                0.1 * Math.tanh(speed / 1100) +
                (isResting ? 0.06 * (1 - smooth(0.04, 0.13, sinceLaunch)) : 0),
            );
            shapeTowards(figure, dt, scaleY, lean);
          } else {
            if (!hasLanded) {
              hasLanded = true;
              figure.springs.stretch.speed -= 3.4 * clamp(arc.landingSpeed / 400, 0.35, 1);
            }
            shapeTowards(figure, dt, null, 0);
          }
          const distance = distanceFromHome(flight, x, y),
            release = 1 - smooth(0.5, 0.92, time / duration),
            fade = 1 - smooth(airtime * 0.8, duration - crouch, sinceLaunch);
          return {
            x,
            y,
            homeDrop: flight.isFresh
              ? smooth(0, crouch, time)
              : mix(dropAtStart[0], 1, smooth(0, 0.12, time)),
            neck:
              (flight.isFresh
                ? 1 - smooth(48, 104, distance)
                : dropAtStart[1] * (1 - smooth(0, 0.12, time))) * release,
            pull: sinceLaunch > 0 ? trail(speedX, speedY, fade) : [0, 0],
          };
        },
      };
    },
    goHome(flight) {
      const unit = flight.unit,
        [fromX, fromY] = flight.from,
        [toX, toY] = flight.to,
        across = toX - fromX,
        bounds = boundsFor(flight),
        isResting = Math.hypot(flight.vx, flight.vy) < 40,
        reach = Math.sqrt(clamp(flight.distance / 1300)),
        launch = isResting ? 0.12 : 0.1,
        airtime = mix(0.46, 0.69, reach),
        pathTime = airtime - launch / 2;
      const top = Math.max(
          Math.min(fromY, toY - Math.min(34 * unit + 0.3 * flight.distance, 58 * unit)) -
            clamp(8 * unit + 0.1 * Math.abs(across), 8 * unit, 110),
          Math.min(36 * unit, fromY, toY),
        ),
        arc = throwArc(fromY - top, toY - top, pathTime, 620 * unit),
        path = time => {
          const launched = launchTime(time, launch);
          return [
            fromX + across * rollOut(launched / pathTime / 0.94, 0, 0.6),
            fromY + arc.heightAt(launched),
          ];
        },
        placeAt = isResting ? path : blendMomentum(flight, path, bounds, airtime);
      // After touching down: compress, hop, compress, a smaller hop, fade out. Every phase begins
      // with the speed at which the last one ends.
      const frequency = 50,
        damping = 0.26,
        halfWave = Math.PI / frequency,
        gravity = 2400 * unit,
        phases = [];
      let speed = arc.landingSpeed,
        clock = airtime;
      for (let i = 0; i < 2; i++) {
        const landing = speed,
          rebound = landing * Math.exp(-damping * Math.PI);
        phases.push(
          {
            from: clock,
            until: (clock += halfWave),
            heightAt: time =>
              (landing / frequency) *
              Math.exp(-damping * frequency * time) *
              Math.sin(frequency * time),
            squeeze: (0.22 * landing) / (620 * unit),
          },
          {
            from: clock,
            until: (clock += (2 * rebound) / gravity),
            heightAt: time => -rebound * time + (gravity / 2) * time * time,
          },
        );
        speed = rebound;
      }
      phases.push({
        from: clock,
        until: (clock += 0.13),
        heightAt: time => giveWay(speed, time, 0.13),
      });
      const duration = clock;
      let dropAtStart = null,
        before = [fromX, fromY],
        hasLanded = false,
        skipped = 0;
      return {
        duration,
        frame(time, dt, figure) {
          if (!dropAtStart && time < dt / 2) skipped = dt;
          time += skipped;
          dropAtStart ||= homeDropState(figure, flight);
          let x,
            y,
            phase = null;
          if (time >= duration) [x, y] = flight.to;
          else if (time < airtime) [x, y] = placeAt(time);
          else {
            phase = phases.find(phase => time < phase.until) || phases[4];
            x = toX;
            y = toY + phase.heightAt(time - phase.from);
          }
          const speedX = dt > 0 ? (x - before[0]) / dt : 0,
            speedY = dt > 0 ? (y - before[1]) / dt : 0,
            speed = Math.hypot(speedX, speedY);
          before = [x, y];
          // The ring runs outwards as soon as she is round again.
          if (time < airtime) {
            const [scaleY, lean] = stretchAlong(speedX, speedY, 1 + 0.08 * Math.tanh(speed / 900));
            shapeTowards(
              figure,
              dt,
              scaleY -
                (isResting ? 0.07 * smooth(0, 0.05, time) * (1 - smooth(0.05, 0.14, time)) : 0),
              lean,
              34,
            );
          } else {
            if (!hasLanded && time >= phases[1].from && figure.springs.stretch.x > 0.95) {
              hasLanded = true;
              figure.sinceRipple = 0;
            }
            shapeTowards(
              figure,
              dt,
              phase && phase.squeeze
                ? 1 - phase.squeeze * Math.sin((Math.PI * (time - phase.from)) / halfWave)
                : null,
              0,
              75,
            );
          }
          const distance = distanceFromHome(flight, x, y),
            fade = 1 - smooth(airtime * 0.8, airtime, time);
          return {
            x,
            y,
            homeDrop:
              mix(dropAtStart[0], 1, smooth(0, 0.12, time)) *
              (1 - smooth(airtime, airtime + 0.1, time)),
            neck: Math.max(
              dropAtStart[1] * (1 - smooth(0, 0.12, time)),
              smooth(108, 62, distance) * smooth(0, 0.2, time),
            ),
            pull: time < airtime ? trail(speedX, speedY, fade) : [0, 0],
          };
        },
      };
    },
  };
})();

// The move "strom": she pours herself out and together again. Set style = 'strom' on AuroraHome.
// Leaving: her light comes out of the pearl as a drop, and the pearl at home runs empty until only
// the small drop is left. On the way she is head and tail; at the goal the tail flows back into her
// and she is whole again. Coming home: she gets narrow, flows into her drop from above, it fills up
// to the pearl and bounces once, gently.
// The amount is kept: pearl at home + head + tail always aim at 1 (area, 1 is the whole pearl). The
// sizes follow the place and the tail, slightly damped, so nothing jumps, not even with a new goal.
// During quick changes the sum is off for a few images.
// A new goal in flight: the old path goes on and blends softly into the new one. Both lie on the
// screen, and so does every mixture of them.
(() => {
  const RADIUS = 30.5,
    DROP_SHARE = (6.2 / RADIUS) ** 2,
    clamp = (x, min = 0, max = 1) => Math.min(Math.max(x, min), max),
    mix = (from, to, t) => from + (to - from) * t,
    smooth = (from, to, x) => {
      const t = clamp((x - from) / (to - from));
      return t * t * (3 - 2 * t);
    },
    smoother = t => {
      t = clamp(t);
      return t * t * t * (t * (6 * t - 15) + 10);
    };
  const LAST_FLIGHT = new WeakMap(); // per figure: the last path and where she was last

  // A path of four points, travelled by length, so that the speed is right everywhere. It always
  // stays within the four points.
  function pathThrough(points) {
    const SAMPLES = 40,
      at = t => {
        const rest = 1 - t,
          w0 = rest * rest * rest,
          w1 = 3 * rest * rest * t,
          w2 = 3 * rest * t * t,
          w3 = t * t * t;
        return [0, 1].map(
          axis =>
            w0 * points[0][axis] +
            w1 * points[1][axis] +
            w2 * points[2][axis] +
            w3 * points[3][axis],
        );
      },
      lengths = [0];
    let before = points[0];
    for (let i = 1; i <= SAMPLES; i++) {
      const point = at(i / SAMPLES);
      lengths.push(lengths[i - 1] + Math.hypot(point[0] - before[0], point[1] - before[1]));
      before = point;
    }
    return share => {
      const wanted = clamp(share) * lengths[SAMPLES];
      let i = 1;
      while (i < SAMPLES && lengths[i] < wanted) i++;
      const segment = lengths[i] - lengths[i - 1];
      return at(
        (i - 1 + (segment > 1e-6 ? clamp((wanted - lengths[i - 1]) / segment) : 1)) / SAMPLES,
      );
    };
  }
  // The united area of circle 1 (radiusA) and circle 2 (radiusB) at this distance, in pearls.
  function unionArea(radiusA, radiusB, distance) {
    if (distance >= radiusA + radiusB) return radiusA * radiusA + radiusB * radiusB;
    if (distance <= Math.abs(radiusA - radiusB)) return Math.max(radiusA, radiusB) ** 2;
    const fromA = (distance * distance + radiusA * radiusA - radiusB * radiusB) / (2 * distance),
      fromB = distance - fromA,
      halfChord = Math.sqrt(Math.max(radiusA * radiusA - fromA * fromA, 0));
    return (
      radiusA * radiusA +
      radiusB * radiusB -
      (radiusA * radiusA * Math.acos(clamp(fromA / radiusA, -1)) +
        radiusB * radiusB * Math.acos(clamp(fromB / radiusB, -1)) -
        distance * halfChord) /
        Math.PI
    );
  }
  // Area of the tail for a head g and a length l (units): trailShare * (TRAIL_WIDTH * g * l -
  // HEAD_OVERLAP * g * g).
  const trailShare = length => smooth(24, 60, length),
    TRAIL_WIDTH = 0.01086,
    HEAD_OVERLAP = 0.445;
  // distance from home, length of the tail, reach: where everything has run out of home (units),
  // homeShare: 0 home does not take part, 1 fully.
  const emptied = (distance, reach) => smooth(0.06, 1, distance / reach);
  function headSize(distance, length, reach, homeShare) {
    // The size of the head that makes the whole pearl together with the tail. Near home it is
    // smaller, because the rest still lies there.
    const trail = trailShare(length),
      quadratic = 1 - HEAD_OVERLAP * trail,
      linear = TRAIL_WIDTH * length * trail,
      free = Math.min((Math.sqrt(linear * linear + 4 * quadratic) - linear) / (2 * quadratic), 1),
      inside = 1 - distance / RADIUS,
      progress = emptied(distance, reach),
      outside = Math.sqrt(mix(0.34, free * free, progress * progress)),
      gap = inside - outside;
    // Inside the pearl one does not see it; there it is as large as fits.
    return mix(
      free,
      Math.min(1, gap > 0.12 ? inside : gap < -0.12 ? outside : outside + (gap + 0.12) ** 2 / 0.48),
      homeShare,
    );
  }
  function remainsAtHome(distance, length, reach, homeShare, head) {
    // What is still at home then: together it is always one whole pearl.
    if (homeShare < 0.001) return { drop: DROP_SHARE, neck: 0 };
    const trail = trailShare(length),
      progress = emptied(distance, reach),
      wanted =
        1 +
        DROP_SHARE * progress -
        Math.max(0, trail * (TRAIL_WIDTH * head * length - HEAD_OVERLAP * head * head)) *
          smooth(12, 48, distance);
    let low = 0,
      high = 1;
    for (let i = 0; i < 16; i++) {
      const middle = (low + high) / 2;
      if (unionArea(middle, head, distance / RADIUS) < wanted) low = middle;
      else high = middle;
    }
    return {
      drop: mix(
        DROP_SHARE,
        Math.max(DROP_SHARE, mix(((low + high) / 2) ** 2, DROP_SHARE, smooth(0.75, 1, progress))),
        homeShare,
      ),
      neck: homeShare * 0.62 * smooth(8, 24, distance) * (1 - smooth(0.55, 0.95, progress)),
    };
  }
  function planFlight(flight, isReturning) {
    const [fromX, fromY] = flight.from,
      [toX, toY] = flight.to,
      unit = flight.unit,
      across = toX - fromX,
      down = toY - fromY,
      width = Math.abs(across),
      margin = 22 * unit,
      notAbove = y => Math.max(y, Math.min(margin, fromY, toY)),
      lift = Math.min(width * 0.2, 130),
      farness = (flight.distance / 1800) ** 0.6;
    const placeAt = pathThrough(
      isReturning
        ? [
            flight.from,
            [fromX + across * 0.4, notAbove(fromY + down * 0.06 - lift * 0.75)],
            [toX, notAbove(toY - Math.max(0, down) * 0.5 - lift)],
            flight.to,
          ]
        : [
            flight.from,
            [fromX + across * 0.06, notAbove(fromY + Math.min(down, 0) * 0.55 - lift)],
            [fromX + across * 0.62, notAbove(toY - lift * 0.45)],
            flight.to,
          ],
    );
    const duration = isReturning
        ? Math.min(0.42 + 0.34 * farness, 0.8)
        : Math.min(0.31 + 0.33 * farness, 0.64),
      startsAt = Math.hypot(fromX - flight.home[0], fromY - flight.home[1]) / unit,
      endsAt = Math.hypot(toX - flight.home[0], toY - flight.home[1]) / unit;
    // Off quickly, in softly. Long ways begin more calmly, so that one sees her pour out.
    const ease = progress => {
      const squared = progress * progress;
      return mix(
        squared * (6 - 8 * progress + 3 * squared),
        squared * progress * (20 - 45 * progress + 36 * squared - 10 * squared * progress),
        isReturning ? 1 : Math.min(0.35 + farness, 1),
      );
    };
    // tightness: before coming home she contracts briefly.
    return {
      duration,
      startsAt,
      endsAt,
      stateAt(time) {
        const progress = clamp(time / duration),
          [x, y] = placeAt(ease(progress));
        return {
          x,
          y,
          reach: this.reach,
          homeShare: this.homeShare,
          tightness: isReturning
            ? 0.1 *
              smooth(0, 0.11, time) *
              (1 - smooth(0.16, 0.34, time)) *
              smooth(20, 60, startsAt)
            : 0,
          wholeness: Math.max(
            isReturning ? 0 : smooth(0.8, 1, progress),
            startsAt < 40 ? 0 : 1 - smooth(0, 0.12, time),
          ),
          trailFactor: 1 - (isReturning ? 0 : smooth(0.5, 0.84, progress)),
        };
      },
    };
  }
  function streamMove(flight, isReturning) {
    const plan = planFlight(flight, isReturning),
      settle = isReturning ? 0.24 : 0;
    let oldState = null,
      oldTime = 0,
      isFirst = true,
      touchedAt = -1,
      skipped = 0,
      head = -1,
      dropRadius = -1,
      stateBefore = null,
      pullX = 0,
      pullY = 0;
    const blendTime = Math.min(0.26, plan.duration * 0.7);
    plan.reach = clamp(0.94 * (isReturning ? plan.startsAt : plan.endsAt), 4, 112);
    plan.homeShare = +isReturning;
    const stateAt = time => {
      const now = plan.stateAt(time);
      if (!oldState || time >= blendTime) {
        oldState = null;
        return now;
      }
      const old = oldState(oldTime + time),
        share = smoother(time / blendTime),
        mixed = {};
      for (const name in now) mixed[name] = mix(old[name], now[name], share);
      return mixed;
    };
    return {
      duration: plan.duration + settle,
      frame(time, dt, figure) {
        if (isFirst) {
          isFirst = false;
          // coming from goHome() in mid-flight, the first image has t = 0: without this she would
          // stand still for one image
          if (!time) skipped = dt;
          const memory = LAST_FLIGHT.get(figure),
            isContinuing =
              !!memory && Math.hypot(memory.x - flight.from[0], memory.y - flight.from[1]) < 0.5,
            speed = Math.hypot(flight.vx, flight.vy);
          if (!isReturning)
            plan.homeShare = +(
              plan.startsAt < 3 ||
              (isContinuing && plan.startsAt < 112 && memory.drop > DROP_SHARE * 1.6)
            );
          stateBefore = isContinuing ? memory : { head: figure.scale, drop: DROP_SHARE };
          if (isContinuing) ({ pullX, pullY } = memory);
          if (isContinuing && memory.time < memory.duration) {
            oldState = memory.stateAt;
            oldTime = memory.time;
          } else if (speed > 90) {
            const margin = 22 * flight.unit;
            oldState = time => {
              const travelled = 0.045 * (1 - Math.exp(-time / 0.045));
              return {
                x: Math.max(flight.from[0] + flight.vx * travelled, margin),
                y: clamp(
                  flight.from[1] + flight.vy * travelled,
                  margin,
                  Math.max(flight.home[1], flight.from[1], flight.to[1]),
                ),
                reach: plan.reach,
                homeShare: plan.homeShare,
                tightness: 0,
                wholeness: 0,
                trailFactor: 1,
              };
            };
          }
        }
        time += skipped;
        const trailLength = Math.hypot(figure.springs.pullX.x, figure.springs.pullY.x) * 128;
        const { x, y, reach, homeShare, tightness, wholeness, trailFactor } = stateAt(time),
          distance = Math.hypot(x - flight.home[0], y - flight.home[1]) / flight.unit;
        const wantedHead = headSize(distance, trailLength, reach, homeShare);
        head =
          head < 0
            ? oldState
              ? stateBefore.head
              : wantedHead
            : head + (wantedHead - head) * (1 - Math.exp(-dt * 45));
        let scale = mix(head, 1, wholeness),
          { drop, k: neck } = remainsAtHome(distance, trailLength, reach, homeShare, scale);
        scale *= 1 - tightness;
        dropRadius =
          dropRadius < 0
            ? oldState
              ? Math.sqrt(stateBefore.drop)
              : Math.sqrt(drop)
            : dropRadius + (Math.sqrt(drop) - dropRadius) * (1 - Math.exp(-dt * 60));
        drop = dropRadius * dropRadius;
        if (!isReturning) drop = mix(drop, DROP_SHARE, wholeness * +(time > plan.duration * 0.5));
        if (
          isReturning &&
          touchedAt < 0 &&
          !oldState &&
          distance < 1.6 &&
          time > plan.duration * 0.5
        ) {
          touchedAt = time;
          figure.springs.stretch.speed -= 1.6;
        }
        if (isReturning && touchedAt >= 0) {
          const merge = smooth(0, 0.07, time - touchedAt);
          scale = mix(scale, 1, merge);
          drop *= 1 - merge;
        }
        LAST_FLIGHT.set(figure, {
          x,
          y,
          time,
          drop,
          head,
          pullX,
          pullY,
          duration: plan.duration + settle,
          stateAt,
        });
        const speedX = dt > 0 && this.x !== undefined ? (x - this.x) / dt : flight.vx,
          speedY = dt > 0 && this.y !== undefined ? (y - this.y) / dt : flight.vy;
        this.x = x;
        this.y = y;
        const speed = Math.hypot(speedX, speedY),
          trail =
            2.2 *
            smooth(isReturning ? 250 : 120, isReturning ? 1000 : 750, speed) *
            mix(1, smooth(56, 160, distance), isReturning ? 1 : 0) *
            trailFactor; // slow: no tail at all, it would only be a spike
        pullX += (speedX * trail - pullX) * (1 - Math.exp(-dt * 34));
        pullY += (speedY * trail - pullY) * (1 - Math.exp(-dt * 34));
        return { x, y, homeDrop: Math.sqrt(drop / DROP_SHARE), neck, scale, pull: [pullX, pullY] };
      },
    };
  }
  AURORA_MOVES.strom = { takeOff: f => streamMove(f, false), goHome: f => streamMove(f, true) };
})();
