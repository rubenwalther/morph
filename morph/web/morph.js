// Morph as a liquid: the same drop with the same states as in dirigent-blob.js, but with a liquid
// body.
// It nearly always stays a drop. Changes show as movement: it draws itself out into a line and
// flies a path (gesture), turns during long thinking, and becomes a streak in fast flight.
// state idle | listening | thinking | speaking | confirm | stopped | error; level 0..1 loudness;
// effort 0..5, how thoroughly it thinks.
// gesture(name): become a line and fly a path (GESTURES). spinOnce(): a somersault. tint: a name
// from TINTS. isFlowing: colours move slowly through it (persistent).
// sign: a sign of light in the glass, frage | mond | nothing. The event "weg" when the graphics
// card fails. dispose() gives its surface back, after which it is only a shell.
// flow(vx, vy): flight in pixels per second. pointTo(x, y): a tip in that direction.
const GRID = 200,
  FIELD = 144,
  ORIGIN = -8,
  CANVAS_WIDTH = 256,
  CANVAS_HEIGHT = 214,
  TAU = Math.PI * 2,
  GROUND = 93;
const TINTS = {
  // Light and highlight: one colour, one meaning, as before.
  mint: [
    [0.247, 0.89, 0.8],
    [0.81, 1, 0.97],
  ],
  gelb: [
    [1, 0.72, 0.25],
    [1, 0.93, 0.75],
  ],
  rot: [
    [1, 0.33, 0.35],
    [1, 0.82, 0.8],
  ],
  grau: [
    [0.36, 0.42, 0.5],
    [0.82, 0.87, 0.93],
  ],
  violett: [
    [0.62, 0.47, 1],
    [0.93, 0.89, 1],
  ],
  gold: [
    [0.98, 0.74, 0.24],
    [1, 0.93, 0.72],
  ],
  mond: [
    [0.5, 0.62, 0.88],
    [0.87, 0.91, 1],
  ],
  tief: [
    [0.1, 0.6, 0.96],
    [0.7, 0.92, 1],
  ], // it thinks more thoroughly than usual: the same light, only deeper
};
const smoothstep = (from, to, x) => {
    const t = Math.min(Math.max((x - from) / (to - from), 0), 1);
    return t * t * (3 - 2 * t);
  },
  mix = (from, to, t) => from + (to - from) * t;
// Paths for the short gestures: it draws itself out into a line and flies along it. holds: where
// the line rests for a moment (start and end as an index of the points).
const lyingEight = Array.from({ length: 97 }, (_, i) => {
  const angle = (i / 96) * 2 * TAU;
  return [64 + 60 * Math.sin(angle), 62 - 29 * Math.sin(2 * angle)];
});
const crescentArc = Array.from({ length: 21 }, (_, i) => {
  const angle = ((-62 - i * 11.8) * Math.PI) / 180;
  return [70 + 35 * Math.cos(angle), 63 + 35 * Math.sin(angle)];
});
const GESTURES = {
  unendlich: { points: lyingEight, length: 215, seconds: 3, thickness: t => 0.7 + 6.3 * t ** 0.7 },
  haken: {
    points: [
      [64, 62],
      [50, 38, 16],
      [26, 42, 14],
      [31, 66, 6],
      [54, 90, 3],
      [101, 36, 6],
      [104, 20, 9],
      [84, 18, 14],
      [64, 62],
    ],
    holds: [3, 5],
    seconds: 1.45,
    thickness: t => 5.4 + 1.8 * Math.sin(Math.PI * t),
  },
  mappe: {
    points: [
      [64, 64],
      [46, 95, 3],
      [23, 95, 5],
      [23, 36, 5],
      [47, 36, 5],
      [56, 46, 5],
      [105, 46, 5],
      [105, 95, 5],
      [46, 95, 3],
      [64, 64],
    ],
    holds: [1, 8],
    seconds: 1.8,
    thickness: () => 4.4,
  },
  mond: {
    points: [[64, 62], [76, 40], ...crescentArc, [80, 80], [64, 62]],
    holds: [2, 22],
    seconds: 1.6,
    thickness: t => 1.2 + 8.6 * Math.sin(Math.PI * t) ** 0.8,
  },
  zwei: { seconds: 1.9 }, // it splits, the two drops circle one another and find each other again
};
for (const gesture of Object.values(GESTURES))
  if (gesture.points) {
    // Round the corners (third number: how far), then in steps of equal length.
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
            axis => (1 - t) ** 2 * start[axis] + 2 * t * (1 - t) * point[axis] + t * t * end[axis],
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
      x = Math.min(Math.max(x, 0), gesture.total);
      let low = 0,
        high = lengths.length - 1;
      while (high - low > 1) {
        const middle = (low + high) >> 1;
        if (lengths[middle] <= x) low = middle;
        else high = middle;
      }
      const t = (x - lengths[low]) / (lengths[high] - lengths[low] || 1);
      return [
        dense[low][0] + (dense[high][0] - dense[low][0]) * t,
        dense[low][1] + (dense[high][1] - dense[low][1]) * t,
      ];
    };
    if (gesture.holds)
      gesture.holds = gesture.holds.map(index => {
        const i = Math.floor(index);
        return mix(
          lengths[indexOf[i]],
          lengths[indexOf[Math.min(i + 1, indexOf.length - 1)]],
          index - i,
        );
      });
  }
const ROPE_POINTS = 36; // the number of points that carry the line
// The signs of light in the glass, as in the drawn drop.
const SIGNS = {
  frage:
    'M57.6 62.2C57.6 57.9 60.4 55.6 64.1 55.6C67.9 55.6 70.6 58 70.6 61.3C70.6 66 64.2 66.2 64.2 71.4M64.2 77.2V77.3',
  mond: 'M68.4 50.2A10.4 10.4 0 1 0 76.2 62.6A8.6 8.6 0 0 1 68.4 50.2Z',
};
// the known shapes per state
const OUTLINES = (customElements.get('dirigent-blob') || {}).outlines || {};

function distanceTransform(field, width, height) {
  // Squared distance, by rows and columns (lower envelope of the parabolas).
  const size = Math.max(width, height),
    line = new Float64Array(size),
    vertices = new Int32Array(size),
    borders = new Float64Array(size + 1);
  const pass = (start, stride, count) => {
    for (let i = 0; i < count; i++) line[i] = field[start + i * stride];
    let top = 0;
    vertices[0] = 0;
    borders[0] = -1e20;
    borders[1] = 1e20;
    for (let i = 1; i < count; i++) {
      let crossing;
      do {
        const j = vertices[top];
        crossing = (line[i] - line[j] + i * i - j * j) / (i - j) / 2;
      } while (crossing <= borders[top] && --top > -1);
      top++;
      vertices[top] = i;
      borders[top] = crossing;
      borders[top + 1] = 1e20;
    }
    for (let i = 0, j = 0; i < count; i++) {
      while (borders[j + 1] < i) j++;
      const distance = i - vertices[j];
      field[start + i * stride] = line[vertices[j]] + distance * distance;
    }
  };
  for (let x = 0; x < width; x++) pass(x, width, height);
  for (let y = 0; y < height; y++) pass(y * width, 1, width);
}
const fieldCache = new Map();
function fitInto(box, common) {
  // From the common box into its own: [scale x, y, offset x, y].
  const scaleX = (box[2] - box[0]) / (common[2] - common[0]),
    scaleY = (box[3] - box[1]) / (common[3] - common[1]);
  return [scaleX, scaleY, box[0] - common[0] * scaleX, box[1] - common[1] * scaleY];
}
function sampleField(field, x, y, channel) {
  // Reads an image between the points, like the graphics card.
  const size = GRID;
  x = Math.min(Math.max(x * size - 0.5, 0), size - 1.001);
  y = Math.min(Math.max(y * size - 0.5, 0), size - 1.001);
  const i = x | 0,
    j = y | 0,
    shareX = x - i,
    shareY = y - j,
    index = (j * size + i) * 2 + channel;
  return (
    (field[index] * (1 - shareX) + field[index + 2] * shareX) * (1 - shareY) +
    (field[index + 2 * size] * (1 - shareX) + field[index + 2 * size + 2] * shareX) * shareY
  );
}
function shapeField(name) {
  // { field: distance to the rim and curved height per point, center: centre of mass }
  if (fieldCache.has(name)) return fieldCache.get(name);
  const canvas = document.createElement('canvas'),
    size = GRID,
    unitsPerCell = FIELD / size,
    count = size * size;
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  ctx.scale(1 / unitsPerCell, 1 / unitsPerCell);
  ctx.translate(-ORIGIN, -ORIGIN);
  ctx.lineJoin = ctx.lineCap = 'round';
  ctx.fillStyle = ctx.strokeStyle = '#fff';
  {
    const outline = OUTLINES[name],
      path = new Path2D();
    path.moveTo(outline[0], outline[1]);
    for (let i = 2; i < outline.length; i += 6)
      path.bezierCurveTo(
        outline[i],
        outline[i + 1],
        outline[i + 2],
        outline[i + 3],
        outline[(i + 4) % outline.length],
        outline[(i + 5) % outline.length],
      );
    ctx.fill(path);
  }
  const pixels = ctx.getImageData(0, 0, size, size).data,
    outside = new Float64Array(count),
    inside = new Float64Array(count),
    distance = new Float32Array(count),
    field = new Float32Array(count * 2);
  let height = new Float32Array(count),
    smoothed = new Float32Array(count),
    massX = 0,
    massY = 0,
    mass = 0,
    left = size,
    right = 0,
    top = size,
    bottom = 0;
  for (let i = 0; i < count; i++) {
    const alpha = pixels[i * 4 + 3] / 255;
    outside[i] = alpha >= 1 ? 0 : alpha <= 0 ? 1e9 : Math.max(0, 0.5 - alpha) ** 2;
    inside[i] = alpha >= 1 ? 1e9 : alpha <= 0 ? 0 : Math.max(0, alpha - 0.5) ** 2;
    massX += alpha * (i % size);
    massY += alpha * Math.floor(i / size);
    mass += alpha;
    if (alpha > 0.5) {
      const x = i % size,
        y = (i / size) | 0;
      left = Math.min(left, x);
      right = Math.max(right, x + 1);
      top = Math.min(top, y);
      bottom = Math.max(bottom, y + 1);
    }
  }
  distanceTransform(outside, size, size);
  distanceTransform(inside, size, size);
  for (let i = 0; i < count; i++) {
    distance[i] = (Math.sqrt(outside[i]) - Math.sqrt(inside[i])) * unitsPerCell;
    height[i] = distance[i] < 0 ? distance[i] * distance[i] : 0;
  }
  // Curved like a soap film.
  for (let round = 0; round < 130; round++)
    for (let y = 1; y < size - 1; y++)
      for (let x = 1 + ((y + round) & 1); x < size - 1; x += 2) {
        const i = y * size + x;
        if (distance[i] < 0)
          height[i] +=
            1.9 *
            ((height[i - 1] + height[i + 1] + height[i - size] + height[i + size]) / 4 +
              unitsPerCell * unitsPerCell -
              height[i]);
      }
  for (let i = 0; i < count; i++) height[i] = Math.sqrt(Math.max(0, height[i]));
  // Smoothed, so that the highlight has no jags.
  for (const stride of [1, size, 1, size]) {
    for (let i = stride; i < count - stride; i++)
      smoothed[i] = (height[i - stride] + 2 * height[i] + height[i + stride]) / 4;
    [height, smoothed] = [smoothed, height];
  }
  for (let i = 0; i < count; i++) {
    field[i * 2] = distance[i];
    field[i * 2 + 1] = height[i];
  }
  const shape = {
    field,
    center: [(massX / mass) * unitsPerCell + ORIGIN, (massY / mass) * unitsPerCell + ORIGIN],
    bounds: [left / size, top / size, right / size, bottom / size],
  };
  fieldCache.set(name, shape);
  return shape;
}

const VERTEX_SHADER = `#version 300 es
void main(){vec2 p=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);gl_Position=vec4(p,0.,1.);}`;
const FRAGMENT_SHADER = `#version 300 es
precision highp float;precision highp sampler2D;
uniform vec2 uSize,uB,uCenter,uCore,uThreadY;uniform mat2 uA;uniform float uPixel,uBlend,uThickness,uBodyShare,uLoudness,uTime,uGround,uLight,uFlatness,uRainbow,uRainbowPhase,uFlash,uDone,uRope,uSignShare;uniform vec2 W[4],uKick[3];uniform vec3 uTint,uHighlight,uTip,uWavePhase,uStopSign;
uniform vec4 uRing,uRingShape,uThread,uEdge,uEdgeDirection;uniform float uEdgeGlow;uniform vec3 H[6],S[${ROPE_POINTS}];uniform vec4 uFromBounds,uToBounds;uniform sampler2D uFrom,uTo,uSign;out vec4 outColor;
float ramp(float a,float b,float x){float t=clamp((x-a)/(b-a),0.,1.);return t*t*(3.-2.*t);}
float softBox(vec2 p,vec2 m,vec2 h,float w){return 1.-ramp(0.,w*1.8,length(max(abs(p-m)-h,0.)));}
vec3 rainbowAt(float x){return mix(mix(vec3(.3,.56,1.),vec3(.62,.4,1.),.5+.5*cos(x)),vec3(1.,.42,.76),pow(.5+.5*cos(x-2.4),2.));}
// Both outlines are put into the same moving box: so the body grows and shrinks instead of one
// fading out.
vec2 readField(vec2 uv){return mix(texture(uFrom,uv*uFromBounds.xy+uFromBounds.zw).rg,texture(uTo,uv*uToBounds.xy+uToBounds.zw).rg,uBlend);}
void addShape(inout float d,inout vec2 g,float d2,vec2 g2,float k){float w=clamp(.5+.5*(d-d2)/k,0.,1.);d=mix(d,d2,w)-k*w*(1.-w);g=mix(g,g2,w);}
vec2 roundSlope(vec2 s,float b){float o=dot(s,s);return -s/max(sqrt(max(b*b-o,0.)),b*.35);}
// distance to a flat ellipse
float ringDistance(vec2 p,float s,float rx,float ry){vec2 r=vec2(rx,ry)*max(s,.02);float k=length(p/r),l=length(p/(r*r));return k*(k-1.)/max(l,1e-4);}
float waveAt(float x){float a=x-64.,y=uThread.y*(.62*sin(x*.11636+uWavePhase.x)+.3*sin(x*.1904+uWavePhase.y)+.15*uThread.w*sin(x*.31416+uWavePhase.z));for(int i=0;i<3;i++){float u=(a-uKick[i].x)/6.5,v=(a+uKick[i].x)/6.5;y+=uKick[i].y*(exp(-u*u*.5)+exp(-v*v*.5));}return y;}
void main(){
  vec2 p=vec2(gl_FragCoord.x-uSize.x*.5,uSize.y*.5-gl_FragCoord.y)*uPixel,q,b;float narrow=1.,slant=0.,nearEdge=1e3;bool isBeyond=false;
// In front of the edge of the screen it gets narrow and longer in return, with the same area.
// uEdge: distance from the middle to the edge, which part is in the edge right now, gap, length of
// the neck. uEdgeDirection: direction to the edge, middle across, pulled sideways.
  if(uEdge.w>.5){
    vec2 n=uEdgeDirection.xy,t=vec2(-n.y,n.x);float r=uEdge.x-dot(p,n),v=dot(p,t)-uEdgeDirection.z;isBeyond=r<0.;r=max(r,0.);nearEdge=r;v-=uEdgeDirection.w*ramp(0.,max(uEdge.w*1.15,18.),r);float S=.12*uEdge.w,L=.88*uEdge.w,z=uEdge.z,rr=max(r-S,0.),u=clamp(rr/L,0.,1.);
    narrow=mix(z,1.,u*u*(3.-2.*u));float travelled=z*(min(r,S)+min(rr,L))+(1.-z)*L*(u*u*u-.5*u*u*u*u)+max(rr-L,0.);slant=v*(1.-z)*6.*u*(1.-u)/(L*narrow*narrow);p=n*(uEdge.y-travelled)+t*(uEdgeDirection.z+v/(narrow*(1.+(1.-narrow)*exp(-r/4.5))));}
  q=uA*p+uB;b=p+64.;
  float d=1e3;vec2 g=vec2(0),dg=vec2(0);
  if(uBodyShare>.07){
// at the bottom it stands on the ground, where it hardly swings
    vec2 v=q-uCenter;float r=length(v)+1e-3;vec2 e=v/r,z=e;float topShare=mix(1.,.22+.78*ramp(-.75,.35,-e.y),uGround),f=0.;
    for(int n=0;n<4;n++){z=vec2(z.x*e.x-z.y*e.y,z.x*e.y+z.y*e.x);f+=dot(W[n],z);}
    f=1.+f*topShare;vec2 q2=uCenter+v/f;float a=q.x-64.;
// its surface ripples with the voice
    q2.y+=uLoudness*3.*(sin(a*.095-uTime*6.2)+.22*sin(a*.19-uTime*9.1+1.))*ramp(46.,14.,abs(a))*ramp(.35,-.7,v.y/max(r,8.));
    vec2 uv=(q2-(${ORIGIN.toFixed(1)}))/${FIELD.toFixed(1)},k=clamp(uv,.004,.996);float c=readField(k).r;const float i=1./144.,ea=.0085,eb=.024;
    d=(c+length(uv-k)*144.)*f*uBodyShare;
    g=vec2(readField(k+vec2(ea,0)).g-readField(k-vec2(ea,0)).g,readField(k+vec2(0,ea)).g-readField(k-vec2(0,ea)).g)*i/(2.*ea);g=(g*uA)*uThickness*uBodyShare;
    dg=vec2(readField(k+vec2(eb,0)).r-readField(k-vec2(eb,0)).r,readField(k+vec2(0,eb)).r-readField(k-vec2(0,eb)).r)*i/(2.*eb);dg=(dg*uA)*uBodyShare;
// a tip grows out of it
    if(uTip.z>.5){float l=clamp(dot(q-uCenter,uTip.xy)/uTip.z,0.,1.),w=mix(31.,1.,l);vec2 s=q-uCenter-uTip.xy*l*uTip.z;addShape(d,g,length(s)-w,roundSlope(s,w),9.);}
  }
  float bodyDistance=d;
// on its way as a line
  if(uRope>.5){
    float dm=1e3,w=1.;vec2 s=vec2(0);
    for(int n=0;n<${ROPE_POINTS - 1};n++){vec2 pa=b-S[n].xy,ba=S[n+1].xy-S[n].xy;float l=clamp(dot(pa,ba)/max(dot(ba,ba),1e-4),0.,1.),r=mix(S[n].z,S[n+1].z,l);vec2 o=pa-ba*l;float x=length(o)-r;if(x<dm){dm=x;s=o;w=r;}}
    addShape(d,g,dm,roundSlope(s,w),mix(1.5,10.,clamp(uBodyShare*2.,0.,1.)));if(dm<bodyDistance)dg=s/max(length(s),1e-3);}
  for(int n=0;n<6;n++)if(H[n].z>.3){vec2 s=b-H[n].xy;float o=length(s)-H[n].z;addShape(d,g,o,roundSlope(s,H[n].z),6.5);if(o<bodyDistance)dg=s/max(length(s),1e-3);}
  float fineness=length(vec2(dFdx(d),dFdy(d))),coverage=clamp(.5-d/clamp(fineness,uPixel*.3,uPixel*4.),0.,1.);
  if(uEdge.w>.5){vec2 n=uEdgeDirection.xy,t=vec2(-n.y,n.x);g=(n*(dot(g,n)*narrow+dot(g,t)*slant)+t*(dot(g,t)/narrow))*mix(narrow,1.,.35);d*=mix(narrow,1.,.25);if(isBeyond)coverage=0.;}
  vec3 n=normalize(vec3(-g.x,g.y,1.05));vec2 s=2.*n.z*n.xy;
// persistent: a colour moves slowly through it
  vec3 A=mix(uTint,rainbowAt(b.x*.045+sin(b.y*.05+uRainbowPhase*4.)*.8-uRainbowPhase*6.28318),uRainbow);
// dark, liquid glass
  vec3 t=mix(vec3(.018,.026,.035),vec3(.088,.112,.14),ramp(-.55,1.,s.y));
// light from the ground is reflected
  t+=A*.42*ramp(.1,-.95,s.y)*(.35+.65*ramp(1.,.1,abs(s.x)));
// the light inside it
  float da=clamp(uBodyShare*1.4-.3,0.,1.),insideShare=da*ramp(-.5,-4.,bodyDistance);vec2 o=(q-uCore)*vec2(1.,uFlatness);t+=A*uLight*da*(.44*exp(-dot(o,o)/210.)+.2*exp(-dot(o,o)/900.));
// as a line it shines through from below
  t+=A*(1.-da)*(.13+.62*ramp(.35,-.85,n.y));
// Signs of light in the glass: rings while listening and speaking, the wave of its voice, question
// mark and moon.
  vec2 rq=q-uRingShape.xy;float r1=ringDistance(rq,uRing.x,uRingShape.z,uRingShape.w),r2=ringDistance(rq,uRing.z,uRingShape.z,uRingShape.w);
  t+=mix(A,uHighlight,.75)*insideShare*(uRing.y*(.85*ramp(1.25,.25,abs(r1))+.22*exp(-abs(r1)*.8))+uRing.w*(.85*ramp(1.25,.25,abs(r2))+.22*exp(-abs(r2)*.8)));
  if(uThread.z>.004){float y=waveAt(q.x),st=(waveAt(q.x+.5)-waveAt(q.x-.5)),x=abs(q.y-uThread.x-y)/sqrt(1.+st*st),rd=ramp(-1.5,-9.,bodyDistance)*uThread.z*da;t+=(A*.55*exp(-x*x*.16)+mix(uHighlight,vec3(1),.55)*ramp(1.35,.45,x))*rd;}
  if(uSignShare>.004){vec2 z=texture(uSign,(q-40.)/48.).ra;t+=(A*.45*z.x+uHighlight*z.y)*uSignShare*insideShare;}
  t+=vec3(.93,.97,1.)*(.86*softBox(vec2(n.x*.94+n.y*.34,n.y*.94-n.x*.34),vec2(-.2,.68),vec2(.24,.045),.085)+.13*softBox(n.xy,vec2(.82,.1),vec2(.03,.3),.09));
  float rim=pow(1.-n.z,2.6);t+=mix(A,uHighlight,.35-.4*n.y)*rim*(.5-.25*n.y+.9*uDone);t+=A*(uFlash*.55+uDone*.16);
  t=mix(t,mix(uHighlight,vec3(.86,.92,.97),.45),(.55+.35*uDone)*ramp(-1.6*max(uPixel,.8),-.1,d)*step(d,.8));
// it shines more strongly at the edge
  if(uEdge.w>.5)t+=uTint*uEdgeGlow*(exp(-nearEdge/9.)+.35*ramp(uEdge.z*3.4,uEdge.z*1.25,narrow));
  float bottomShare=ramp(-.35,1.,dg.y),shadow=exp(-max(d,0.)/4.)*(.07+.3*bottomShare)*(1.-coverage);
  vec4 pixel=vec4(A*exp(-max(d,0.)/6.)*.08*uLight*(1.-coverage),shadow*(1.-coverage));
// the stop sign rises behind it
  if(uStopSign.z>.004){
    vec2 v=(b-vec2(64.,56.2+uStopSign.x))/uStopSign.y,w=abs(v);float o=max(max(w.x,w.y),(w.x+w.y)*.70711)-15.9,f=clamp(.5-(o+.6)/uPixel,0.,1.),r=clamp(.5-(o-.6)/uPixel,0.,1.);
    vec3 c=mix(vec3(1.,.42,.48),vec3(.86,.2,.27),ramp(-15.,16.,v.y))+vec3(.16)*ramp(.0,-14.,v.y-v.x*.4);pixel=mix(pixel,vec4(mix(vec3(.02,.03,.05),c,f),1.),r*uStopSign.z);}
  if(uEdge.w>.5)pixel*=ramp(-37.,-20.,uEdge.y);if(isBeyond)pixel=vec4(0.);outColor=vec4(t*coverage+pixel.rgb*(1.-coverage),coverage+pixel.a*(1.-coverage));
}`;

class Spring {
  constructor(x, damping, duration) {
    const frequency = TAU / duration;
    this.x = this.target = x;
    this.speed = 0;
    this.stiffness = frequency * frequency;
    this.damping = 2 * damping * frequency;
  }
  advance(dt) {
    this.speed += (this.stiffness * (this.target - this.x) - this.damping * this.speed) * dt;
    this.x += this.speed * dt;
  }
  get isResting() {
    return Math.abs(this.target - this.x) < 4e-4 && Math.abs(this.speed) < 4e-3;
  }
  snap() {
    this.x = this.target;
    this.speed = 0;
  }
}
// Two- to five-fold vibration: the finer, the quicker and shorter.
const MODES = [1.9, 2.9, 3.9, 4.8].map((frequency, i) => [
  (TAU * frequency) ** 2,
  2 * (0.15 + 0.025 * i) * TAU * frequency,
]);
const HELPER_AT = [
  [107, 84, 9],
  [20, 85, 8.5],
  [116, 60, 6.5],
  [11, 62, 6],
]; // where the helpers pinch off
const HEIGHT_OF = {
  idle: 61,
  listening: 32,
  thinking: 67,
  speaking: 52,
  confirm: 46,
  stopped: 17,
  error: 61,
};
const LIGHT_OF = {
  idle: [64, 84, 0.8, 1.55],
  listening: [64, 79, 0.9, 3],
  thinking: [64, 63, 0.9, 1.3],
  speaking: [64, 84, 0.8, 2.4],
  confirm: [64, 89, 0.95, 2.2],
  stopped: [64, 90, 0.12, 2],
  error: [64, 83, 1, 2],
};
// Rings as before: while listening they contract towards the middle, while speaking they run
// outwards. [scale, opacity] per turn t.
const RING_IN = t => [
    mix(1.04, 0.3, t ** 1.35),
    t < 0.25 ? 0.95 * smoothstep(0, 0.25, t) : mix(0.95, 0, smoothstep(0.25, 1, t)),
  ],
  RING_OUT = t => [
    mix(0.3, 1.02, 1 - (1 - t) ** 1.6),
    0.9 * smoothstep(0, 0.14, t) * (1 - smoothstep(0.45, 1, t)),
  ];
const URGENT = new Set(['listening', 'confirm', 'error', 'stopped']); // then no gesture waits any more

class DirigentMorph extends HTMLElement {
  constructor() {
    super();
    const shadow = this.attachShadow({ mode: 'open' }),
      canvas = (this.canvas = document.createElement('canvas'));
    shadow.innerHTML = `<style>:host{display:block;pointer-events:none}canvas{position:absolute;left:50%;top:50%;translate:-50% -50%;transform-origin:50% 63%}
      :host([atmet]) canvas{animation:atmen 4.8s ease-in-out infinite}@keyframes atmen{50%{transform:scale(.989,1.017)}}@media (prefers-reduced-motion:reduce){canvas{animation:none!important}}</style>`;
    shadow.append(canvas);
    Object.assign(this, {
      time: 0,
      inState: 9,
      ponderingSince: -1,
      loudness: 0,
      envelope: 0,
      slowLevel: 0,
      targetLevel: 0,
      effort: 0,
      isCalm: false,
      pullX: 0,
      pullY: 0,
      frame: 0,
      lastFrame: 0,
      shapeName: '',
      target: 'idle',
      ripples: 0,
      thinkingShare: 0,
      rainbow: 0,
      rainbowPhase: 0,
      flash: 0,
      isFlowing: false,
      _helperCount: 0,
      tumble: null,
      lastSpin: 0,
      gestureRun: null,
      bodyShare: 1,
      ringShare: 0,
      ringKind: '',
      thread: 0,
      stopSign: 0,
      signName: '',
      drawnSign: '',
      signShare: 0,
      sinceDone: 9,
      companion: null,
      isStowed: false,
      stateAfter: '',
      edgeShape: null,
      edgeDirection: null,
      edgeGlow: 0,
    });
    this.tintNow = [...TINTS.mint[0]];
    this.lightNow = [...TINTS.mint[1]];
    this.tintTarget = TINTS.mint;
    this.wobble = new Float32Array(8);
    this.wobbleSpeed = new Float32Array(8);
    this.wavePhases = [0, 1.7, 4.1];
    this.kicks = [];
    this.ropePoints = new Float32Array(ROPE_POINTS * 3);
    this.springs = {
      blend: new Spring(1, 0.82, 0.46),
      stretch: new Spring(1, 0.34, 0.4),
      lean: new Spring(0, 0.3, 0.42),
      pullX: new Spring(0, 0.42, 0.36),
      pullY: new Spring(0, 0.42, 0.36),
      lightX: new Spring(64, 0.8, 0.5),
      lightY: new Spring(84, 0.8, 0.5),
      brightness: new Spring(0.8, 0.9, 0.35),
      flatness: new Spring(1.55, 0.9, 0.4),
      centerX: new Spring(64, 0.9, 0.4),
      centerY: new Spring(70, 0.9, 0.4),
      tipX: new Spring(0, 0.62, 0.34),
      tipY: new Spring(0, 0.62, 0.34),
      ground: new Spring(1, 1, 0.3),
      signY: new Spring(6, 0.6, 0.38),
    };
    this.helperSprings = HELPER_AT.map(() => new Spring(0, 0.55, 0.62));
    if (!OUTLINES.idle) return;
    this.shapeName = 'idle';
    this.fromShape = this.toShape = shapeField('idle');
    this.springs.centerX.x = this.springs.centerX.target = this.toShape.center[0];
    this.springs.centerY.x = this.springs.centerY.target = this.toShape.center[1];
    const gl = canvas.getContext('webgl2', {
      alpha: true,
      premultipliedAlpha: true,
      antialias: false,
      depth: false,
      stencil: false,
      powerPreference: 'low-power',
    });
    if (!gl) return;
    // The surface can be gone while it is still being built (the graphics card is just restarting):
    // then it works later (figuren.js).
    try {
      this.setUpGl(gl);
    } catch (error) {
      if (!gl.isContextLost()) console.warn('Figur ohne Grafikkarte: ' + error);
      this.gl = null;
      return;
    }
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
    };
    const program = gl.createProgram();
    gl.attachShader(program, compile(gl.VERTEX_SHADER, VERTEX_SHADER));
    gl.attachShader(program, compile(gl.FRAGMENT_SHADER, FRAGMENT_SHADER));
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS))
      throw new Error(gl.getProgramInfoLog(program));
    gl.useProgram(program);
    this.uniforms = {};
    for (const declaration of FRAGMENT_SHADER.matchAll(/uniform (?:\w+) ([^;]+);/g))
      for (const entry of declaration[1].split(',')) {
        const name = entry.replace(/\[.*/, '');
        this.uniforms[name] = gl.getUniformLocation(program, name);
      }
    gl.bindVertexArray(gl.createVertexArray());
    gl.uniform1i(this.uniforms.uFrom, 0);
    gl.uniform1i(this.uniforms.uTo, 1);
    gl.uniform1i(this.uniforms.uSign, 2);
    for (const unit of [0, 1, 2]) {
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
      for (const [parameter, value] of [
        [gl.TEXTURE_MIN_FILTER, gl.LINEAR],
        [gl.TEXTURE_MAG_FILTER, gl.LINEAR],
        [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE],
        [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE],
      ])
        gl.texParameteri(gl.TEXTURE_2D, parameter, value);
    }
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4));
    this.gl = gl;
    this.uploadField(0, this.fromShape.field);
    this.uploadField(1, this.toShape.field);
  }
  get works() {
    return !!this.gl;
  }
  // It is put away: its surface on the graphics card goes back at once, not only when the browser
  // tidies up.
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
  uploadField(unit, field) {
    const gl = this.gl;
    if (!gl) return;
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RG16F, GRID, GRID, 0, gl.RG, gl.FLOAT, field);
  }
  drawSign(name) {
    // Red: a soft glow, alpha: a bright thread. Both from the same path.
    const gl = this.gl;
    if (!gl || this.drawnSign === name) return;
    this.drawnSign = name;
    const size = 192,
      pixels = new Uint8Array(size * size * 4),
      canvas = document.createElement('canvas'),
      ctx = canvas.getContext('2d', { willReadFrequently: true });
    canvas.width = canvas.height = size;
    [
      [7, 0],
      [2.7, 3],
    ].forEach(([width, channel]) => {
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.clearRect(0, 0, size, size);
      ctx.setTransform(size / 48, 0, 0, size / 48, (-40 * size) / 48, (-40 * size) / 48);
      ctx.lineCap = ctx.lineJoin = 'round';
      ctx.lineWidth = width;
      ctx.stroke(new Path2D(SIGNS[name]));
      const data = ctx.getImageData(0, 0, size, size).data;
      for (let i = 0; i < size * size; i++) pixels[i * 4 + channel] = data[i * 4 + 3];
    });
    gl.activeTexture(gl.TEXTURE2);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, size, size, 0, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
  }
  set size(pixels) {
    this.pixelSize = pixels;
    this.style.width = this.style.height = pixels + 'px';
    this.resize();
  }
  resize() {
    const canvas = this.canvas,
      dpr = Math.min(devicePixelRatio || 1, 4),
      width = Math.round(((CANVAS_WIDTH * this.pixelSize) / 128) * dpr),
      height = Math.round(((CANVAS_HEIGHT * this.pixelSize) / 128) * dpr);
    if (canvas.width === width && canvas.height === height) return;
    canvas.width = width;
    canvas.height = height;
    canvas.style.width = width / dpr + 'px';
    canvas.style.height = height / dpr + 'px';
    this.unitsPerPixel = 128 / this.pixelSize / dpr;
    this.wake();
  }
  // What it shows.
  // From the main program (activity.py).
  set isPondering(isOn) {
    this.ponderingSince = isOn ? (this.ponderingSince >= 0 ? this.ponderingSince : this.time) : -1;
  }
  get state() {
    return this.stateAfter || this.target;
  }
  set state(next) {
    if (this.isStowed && HEIGHT_OF[next]) this.stateAfter = next;
    if (!HEIGHT_OF[next] || next === this.target || this.isStowed) return;
    const before = this.target;
    this.target = next;
    // done: the rim lights up once and a ring runs outwards
    if (next === 'idle' && (before === 'thinking' || before === 'speaking') && !this.isCalm)
      this.sinceDone = 0;
    if (next === 'stopped') {
      this.springs.signY.x = 8;
      this.springs.signY.speed = 0;
    }
    this.become(this.shapeFor());
  }
  stow(isStowed) {
    // It always goes into the edge in its calm shape, otherwise a remainder would stay at the end.
    // What arrives meanwhile counts once it is free again.
    if (isStowed === this.isStowed) return;
    const kept = isStowed ? this.target : this.stateAfter;
    if (isStowed) {
      this.state = 'idle';
      this.sinceDone = 9;
      for (const run of [this.gestureRun, this.tumble])
        if (run) run.hurry = Math.max(1, (run.seconds - run.time) / 0.36);
    }
    this.isStowed = isStowed;
    this.stateAfter = isStowed ? kept : '';
    if (!isStowed) this.state = kept;
    this.helperSprings.forEach((spring, i) => {
      spring.target = !isStowed && i < this._helperCount ? 1 : 0;
    });
    this.wake();
  }
  // With a tip it stays round like a falling drop.
  shapeFor() {
    return this.isPointing && ['speaking', 'thinking', 'listening'].includes(this.target)
      ? 'idle'
      : this.target;
  }
  gesture(name) {
    if (
      GESTURES[name] &&
      !this.isCalm &&
      !this.isPointing &&
      !this.isStowed &&
      !URGENT.has(this.target)
    ) {
      this.gestureRun = { ...GESTURES[name], name, time: 0 };
      this.tumble = null;
      this.wake();
    }
  }
  // A somersault: crouch, take off, once around, land.
  spinOnce() {
    if (
      this.isCalm ||
      this.gestureRun ||
      this.tumble ||
      this.isPointing ||
      this.isStowed ||
      this._helperCount
    )
      return;
    this.tumble = { time: 0, seconds: 1.15, direction: this.time % 2 < 1 ? 1 : -1 };
    this.springs.stretch.speed -= 1.6;
    this.lastSpin = this.time;
    this.wake();
  }
  become(name) {
    if (name === this.shapeName) return;
    const blend = Math.min(Math.max(this.springs.blend.x, 0), 1.1),
      next = shapeField(name);
    if (Math.abs(blend - 1) > 0.02) {
      // In the middle of a change: go on from exactly here.
      const common = this.bounds(),
        fromFit = fitInto(this.fromShape.bounds, common),
        toFit = fitInto(this.toShape.bounds, common),
        mixed = new Float32Array(GRID * GRID * 2);
      for (let i = 0; i < mixed.length; i++) {
        const gridX = (((i >> 1) % GRID) + 0.5) / GRID,
          gridY = (Math.floor((i >> 1) / GRID) + 0.5) / GRID,
          channel = i & 1,
          value = sampleField(
            this.fromShape.field,
            gridX * fromFit[0] + fromFit[2],
            gridY * fromFit[1] + fromFit[3],
            channel,
          );
        mixed[i] =
          value +
          (sampleField(
            this.toShape.field,
            gridX * toFit[0] + toFit[2],
            gridY * toFit[1] + toFit[3],
            channel,
          ) -
            value) *
            blend;
      }
      this.fromShape = { field: mixed, bounds: common };
    } else this.fromShape = this.toShape;
    this.toShape = next;
    this.uploadField(0, this.fromShape.field);
    this.uploadField(1, next.field);
    const speed = this.springs.blend.speed;
    this.springs.blend.x = 0;
    this.springs.blend.speed = Math.max(0, Math.min(speed, 3));
    this.springs.blend.target = 1;
    if (this.isCalm) this.springs.blend.snap();
    this.springs.centerX.target = next.center[0];
    this.springs.centerY.target = next.center[1];
    const rise = HEIGHT_OF[name] - HEIGHT_OF[this.shapeName];
    this.shapeName = name;
    this.inState = 0;
    if (!this.isCalm) {
      // A drop answers every change: it swings back briefly and then swings on.
      this.springs.stretch.speed -= Math.max(-2.2, Math.min(2.2, rise / 14 + 0.35));
      this.nudge(0.62, this.time * 2.4);
      if (name === 'error') {
        this.springs.lean.speed += 4.6;
        this.flash = 0.8;
        this.tintNow = [...TINTS.rot[0]];
        this.lightNow = [...TINTS.rot[1]];
      }
    }
    this.wake();
  }
  bounds() {
    const blend = Math.min(Math.max(this.springs.blend.x, 0), 1.1);
    return this.fromShape.bounds.map((x, i) => x + (this.toShape.bounds[i] - x) * blend);
  }
  nudge(strength, angle = 0) {
    if (this.isCalm) return;
    for (let mode = 0; mode < 4; mode++) {
      const amount = strength * [0.5, 0.42, 0.3, 0.22][mode];
      this.wobbleSpeed[mode * 2] += amount * Math.cos(angle * (mode + 1) + mode);
      this.wobbleSpeed[mode * 2 + 1] += amount * Math.sin(angle * (mode + 1) + mode);
    }
    this.wake();
  }
  // It presses something (a click).
  press() {
    if (this.isCalm) return;
    this.springs.stretch.speed -= 1.7;
    this.nudge(0.3, 1);
  }
  set level(value) {
    value = Math.min(Math.max(+value || 0, 0), 1);
    if (value === this.targetLevel) return;
    this.targetLevel = value;
    if (this.target === 'listening' || this.target === 'speaking') this.wake();
  }
  set tint(name) {
    const tint = TINTS[name] || TINTS.mint;
    if (tint !== this.tintTarget) {
      this.tintTarget = tint;
      this.wake();
    }
  }
  // A sign of light in the glass: frage, mond or nothing.
  set sign(name) {
    if (name !== this.signName) {
      this.signName = name;
      if (name) this.drawSign(name);
      this.wake();
    }
  }
  set helperCount(count) {
    if (count === this._helperCount) return;
    this._helperCount = count;
    this.helperSprings.forEach((spring, i) => {
      spring.target = i < count && !this.isStowed ? 1 : 0;
      if (this.isCalm) spring.snap();
    });
    this.nudge(0.5, count);
    this.wake();
  }
  flow(vx, vy) {
    if (this.isCalm) return;
    const speed = Math.hypot(vx, vy),
      scale = speed > 90 ? Math.tanh(speed / (this.pixelSize * 17)) / speed : 0;
    if (this.pullX === vx * scale && this.pullY === vy * scale) return;
    this.pullX = this.springs.pullX.target = vx * scale;
    this.pullY = this.springs.pullY.target = vy * scale;
    this.wake();
  }
  pointTo(x = 0, y = 0) {
    const units = 128 / this.pixelSize;
    this.springs.tipX.target = x * units;
    this.springs.tipY.target = y * units;
    this.isPointing = !!(x || y);
    if (this.isPointing) this.tumble = this.gestureRun = null;
    this.become(this.shapeFor());
    if (this.isCalm) {
      this.springs.tipX.snap();
      this.springs.tipY.snap();
    }
    this.wake();
  }
  // Image by image.
  // One after the other, so that no later change stutters.
  prepare() {
    const all = Object.keys(HEIGHT_OF),
      prepareNext = () => {
        const name = all.find(candidate => !fieldCache.has(candidate));
        if (name && this.gl) {
          shapeField(name);
          setTimeout(prepareNext, 120);
        }
      };
    setTimeout(prepareNext, 900);
  }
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
    this.wake();
  }
  // Otherwise two loops would run after every return.
  halt() {
    if (this.isThrottled) clearTimeout(this.frame);
    else cancelAnimationFrame(this.frame);
    this.frame = 0;
    this.isThrottled = false;
  }
  onFrame(now) {
    if (!this.gl) return void (this.frame = 0);
    const dt = Math.min(Math.max((now - this.lastFrame) / 1000, 0.001), 0.05);
    this.lastFrame = now;
    const companionMoves = this.companion && this.companion.step(dt);
    // it is in the edge and nothing can be seen: then nothing is computed
    if (companionMoves === 'weg') return void (this.frame = 0);
    const ownMoves = this.step(dt),
      goesOn = companionMoves ? 'ja' : ownMoves;
    this.draw();
    // only now: a wake() from step() (the swing after a gesture) would start a second loop
    this.frame = 0;
    this.toggleAttribute(
      'atmet',
      !goesOn && this.shapeName !== 'stopped' && !this.isCalm && !this.edgeShape,
    );
    if (!goesOn || document.hidden) return;
    const next = () => {
      this.isThrottled = false;
      this.frame = requestAnimationFrame(time => this.onFrame(time));
    };
    // If only a colour still moves through it, 25 images a second are enough.
    if (goesOn === 'ruhig') {
      this.isThrottled = true;
      this.frame = setTimeout(next, 24);
    } else next();
  }
  step(dt) {
    const springs = this.springs,
      isCalm = this.isCalm,
      steps = Math.max(1, Math.ceil(dt * 240)),
      step = dt / steps,
      state = this.target,
      listens = state === 'listening',
      speaks = state === 'speaking',
      thinks = state === 'thinking' && !isCalm,
      approach = (spring, target, rate) => spring + (target - spring) * (1 - Math.exp(-dt * rate));
    this.time += dt;
    this.inState += dt;
    const time = this.time,
      level = listens || speaks ? this.targetLevel : 0;
    this.loudness = approach(this.loudness, level, level > this.loudness ? 28 : 10);
    this.envelope = approach(this.envelope, speaks ? level : 0, 20);
    this.ripples = approach(
      this.ripples,
      listens && !isCalm ? 0.06 + this.loudness : speaks && !isCalm ? 0.2 * this.loudness : 0,
      9,
    );
    this.thinkingShare = approach(this.thinkingShare, thinks ? 1 : 0, 4);
    // The wave of its voice: every syllable sends a bump out to both sides.
    const envelope = this.envelope,
      rise = level - this.slowLevel;
    this.slowLevel = approach(this.slowLevel, level, 8.3);
    if (speaks && !isCalm && rise > 0.12 && !(this.kicks[0] && time - this.kicks[0][0] < 0.09))
      this.kicks = [[time, Math.min(1, Math.max(0.35, rise / 0.45))], ...this.kicks].slice(0, 3);
    [
      [1.1, 5.2],
      [-1.5, -6.8],
      [2, 9],
    ].forEach(([base, gain], i) => {
      this.wavePhases[i] =
        (this.wavePhases[i] + dt * (isCalm ? 0.3 : 1) * (base + gain * envelope)) % TAU;
    });
    this.thread = approach(
      this.thread,
      speaks && this.shapeFor() === 'speaking' && this.inState > 0.06 ? 1 : 0,
      speaks ? 9 : 22,
    );
    this.stopSign = approach(
      this.stopSign,
      state === 'stopped' && !this.isAsleep && this.inState > 0.05 ? 1 : 0,
      state === 'stopped' ? 12 : 24,
    );
    springs.signY.target = this.stopSign > 0.02 || state === 'stopped' ? 0 : 8;
    const ringKind = this.sinceDone < 0.9 ? 'fertig' : listens ? 'hinein' : speaks ? 'hinaus' : '';
    if (this.ringShare < 0.02) this.ringKind = ringKind;
    this.ringShare = approach(
      this.ringShare,
      ringKind && ringKind === this.ringKind ? 1 : 0,
      ringKind === this.ringKind ? 11 : 26,
    );
    this.sinceDone += dt;
    this.signShare = approach(
      this.signShare,
      this.signName && this.inState > 0.16 ? 1 : 0,
      this.signName ? 7 : 20,
    );
    const [lightX, lightY, brightness, flatness] = LIGHT_OF[this.shapeName],
      depth = 1 + 0.2 * this.effort,
      phase = (time / 3.2) % 1;
    springs.stretch.target =
      speaks && !isCalm
        ? 0.95 + 0.16 * envelope
        : listens && !isCalm
          ? 1.05 - 0.1 * this.loudness
          : 1;
    springs.brightness.target =
      brightness * (listens ? 0.6 + 0.7 * this.loudness : speaks ? 0.55 + 0.75 * envelope : 1);
    springs.flatness.target = flatness;
    springs.lightX.target = lightX + (thinks ? 13 * Math.sin(phase * TAU) : 0);
    springs.lightY.target = lightY + (thinks ? -12 * Math.cos(phase * TAU) : 0);
    springs.lean.target = thinks ? 0.075 * Math.sin(phase * TAU) : 0;
    springs.ground.target = Math.hypot(this.pullX, this.pullY) > 0.05 || this.tumble ? 0 : 1;
    for (let round = 0; round < steps; round++) {
      for (const name in springs) springs[name].advance(step);
      for (const spring of this.helperSprings) spring.advance(step);
      for (let index = 0; index < 8; index++) {
        // Its own vibrations; while thinking they are slowly driven in a circle, and it wobbles.
        const mode = index >> 1,
          drive = this.thinkingShare * depth * [0.034, 0.024, 0.012, 0][mode],
          angle = time * [0.9, -1.25, 1.7, 0][mode],
          [modeStiffness, modeDamping] = MODES[mode];
        this.wobbleSpeed[index] +=
          (modeStiffness *
            (drive * (index & 1 ? Math.sin(angle) : Math.cos(angle)) - this.wobble[index]) -
            modeDamping * this.wobbleSpeed[index]) *
          step;
        this.wobble[index] += this.wobbleSpeed[index] * step;
      }
    }
    if (this.gestureRun) {
      this.gestureRun.time += dt * (this.gestureRun.hurry || (URGENT.has(state) ? 3 : 1));
      if (this.gestureRun.time >= this.gestureRun.seconds) {
        this.gestureRun = null;
        this.springs.stretch.speed += 1.1;
        this.nudge(0.7, time);
      }
    }
    if (this.tumble) {
      this.tumble.time += dt * (this.tumble.hurry || (URGENT.has(state) ? 2.5 : 1));
      if (this.tumble.time >= this.tumble.seconds) {
        this.tumble = null;
        this.springs.stretch.speed -= 2;
        this.nudge(0.5, time);
      }
    } else if (
      thinks &&
      this.ponderingSince >= 0 &&
      time - this.ponderingSince > 5 &&
      this.inState > 2 &&
      time - this.lastSpin > 7.5
    )
      // only when it is really pondering: not while clicking, drawing or between two sentences
      this.spinOnce();
    const rainbowTarget = this.isFlowing ? 1 : 0;
    this.rainbow = approach(this.rainbow, rainbowTarget, 5);
    if (this.rainbow > 0.003)
      this.rainbowPhase +=
        dt * (isCalm ? 0 : this.gestureRun ? 0.4 : state === 'thinking' ? 0.16 : 0.06);
    this.flash *= Math.exp(-dt * 6);
    let tintDifference = 0;
    for (let channel = 0; channel < 3; channel++) {
      const toTint = this.tintTarget[0][channel] - this.tintNow[channel],
        toLight = this.tintTarget[1][channel] - this.lightNow[channel],
        share = 1 - Math.exp(-dt * 8);
      this.tintNow[channel] += toTint * share;
      this.lightNow[channel] += toLight * share;
      tintDifference += Math.abs(toTint) + Math.abs(toLight);
    }
    let wobbling = 0;
    for (let index = 0; index < 8; index++)
      wobbling += Math.abs(this.wobble[index]) + Math.abs(this.wobbleSpeed[index]) * 0.05;
    const rests =
      this.inState > 0.5 &&
      !this.gestureRun &&
      !this.tumble &&
      wobbling < 0.0015 &&
      tintDifference < 0.01 &&
      this.flash < 0.01 &&
      this.ripples < 0.002 &&
      this.loudness < 0.002 &&
      this.sinceDone > 1 &&
      this.ringShare < 0.003 &&
      this.thread < 0.003 &&
      Math.abs(rainbowTarget - this.rainbow) < 0.01 &&
      this.thinkingShare < 0.003 &&
      Math.abs(this.stopSign - (this.stopSign > 0.5 ? 1 : 0)) < 0.004 &&
      Math.abs(this.signShare - (this.signName ? 1 : 0)) < 0.01 &&
      Object.values(springs).every(spring => spring.isResting) &&
      this.helperSprings.every(spring => spring.isResting);
    if (!rests || listens || speaks || thinks) return 'ja';
    for (const name in springs) springs[name].snap();
    this.wobble.fill(0);
    this.wobbleSpeed.fill(0);
    return this.isFlowing && !isCalm ? 'ruhig' : '';
  }
  gestureStroke() {
    // The gesture in numbers: how much of the drop is left (bodyShare) and where the line lies.
    const gesture = this.gestureRun;
    this.bodyShare = 1;
    if (!gesture) return 0;
    const t = Math.min(gesture.time / gesture.seconds, 1);
    if (!gesture.points) {
      this.bodyShare = Math.max(1 - smoothstep(0, 0.16, t), smoothstep(0.84, 1, t));
      return 0;
    }
    let from, to;
    this.bodyShare = Math.max(1 - smoothstep(0, 0.17, t), smoothstep(0.83, 1, t));
    if (gesture.holds) {
      const drawn = smoothstep(0, 0.36, t),
        leaving = smoothstep(0.62, 0.97, t);
      to = mix(gesture.holds[1] * drawn, gesture.total, leaving);
      from = mix(
        gesture.holds[0] * smoothstep(0.08, 0.4, t),
        gesture.total,
        smoothstep(0.6, 0.98, t),
      );
    } else {
      const run = Math.min(t / 0.9, 1);
      to = gesture.total * (run - (Math.sin(TAU * run) / TAU) * 0.55);
      from = Math.max(0, to - gesture.length * smoothstep(0, 0.25, t));
      if (t > 0.82) from = mix(from, gesture.total, smoothstep(0.82, 0.98, t));
    }
    from = Math.min(from, to);
    const length = smoothstep(0, 22, to - from);
    for (let i = 0; i < ROPE_POINTS; i++) {
      const share = i / (ROPE_POINTS - 1),
        [x, y] = gesture.at(from + (to - from) * share);
      this.ropePoints[i * 3] = x;
      this.ropePoints[i * 3 + 1] = y;
      this.ropePoints[i * 3 + 2] =
        mix(7, gesture.thickness(share), length) *
        (0.35 + 0.65 * smoothstep(0, 0.12, t)) *
        (1 - 0.75 * smoothstep(0.9, 1, t));
    }
    return 1;
  }
  draw() {
    const gl = this.gl,
      uniforms = this.uniforms,
      springs = this.springs,
      pullX = springs.pullX.x,
      pullY = springs.pullY.x,
      pull = Math.min(Math.hypot(pullX, pullY), 1.15),
      cos = pull > 0.001 ? pullX / Math.hypot(pullX, pullY) : 1,
      sin = pull > 0.001 ? pullY / Math.hypot(pullX, pullY) : 0,
      hasRope = this.gestureStroke();
    const stretch = 1 + 1.7 * pull ** 1.3,
      thinness = 1 / (1 + 2.1 * pull ** 1.3),
      alongScale = 1 / stretch,
      acrossScale = 1 / thinness,
      scaleY = Math.max(0.35, Math.min(1.7, springs.stretch.x)),
      scaleX = 1 / Math.sqrt(scaleY),
      center = [springs.centerX.x, springs.centerY.x],
      share = Math.max(this.bodyShare, 0.02);
    // The way of a pixel back to the resting outline, step by step: somersault, flight (drawn out
    // into a line), shrinking, squashing and leaning above the ground.
    let matrix = [1, 0, 0, 1, 64, 64];
    const then = (step, progress, y) => {
      matrix = [
        step[0] * matrix[0] + step[2] * matrix[1],
        step[1] * matrix[0] + step[3] * matrix[1],
        step[0] * matrix[2] + step[2] * matrix[3],
        step[1] * matrix[2] + step[3] * matrix[3],
        step[0] * (matrix[4] - progress) + step[2] * (matrix[5] - y) + progress,
        step[1] * (matrix[4] - progress) + step[3] * (matrix[5] - y) + y,
      ];
    };
    if (this.tumble) {
      const progress = Math.min(this.tumble.time / this.tumble.seconds, 1),
        angle = this.tumble.direction * TAU * smoothstep(0.14, 0.86, progress),
        jump = 17 * Math.sin(Math.PI * smoothstep(0.08, 0.92, progress));
      matrix[5] += jump;
      then(
        [Math.cos(angle), -Math.sin(angle), Math.sin(angle), Math.cos(angle)],
        center[0],
        center[1],
      );
    }
    if (pull > 0.001)
      then(
        [
          alongScale * cos * cos + acrossScale * sin * sin,
          (alongScale - acrossScale) * cos * sin,
          (alongScale - acrossScale) * cos * sin,
          alongScale * sin * sin + acrossScale * cos * cos,
        ],
        ...center,
      );
    if (share < 1) then([1 / share, 0, 0, 1 / share], 64, mix(center[1], 63, 0.7));
    then([1 / scaleX, 0, -springs.lean.x / scaleX, 1 / scaleY], 64, GROUND);
    gl.viewport(0, 0, this.canvas.width, this.canvas.height);
    gl.uniform2f(uniforms.uSize, this.canvas.width, this.canvas.height);
    gl.uniform1f(uniforms.uPixel, this.unitsPerPixel);
    gl.uniformMatrix2fv(uniforms.uA, false, matrix.slice(0, 4));
    gl.uniform2f(uniforms.uB, matrix[4], matrix[5]);
    const common = this.bounds();
    gl.uniform4f(uniforms.uFromBounds, ...fitInto(this.fromShape.bounds, common));
    gl.uniform4f(uniforms.uToBounds, ...fitInto(this.toShape.bounds, common));
    gl.uniform2f(uniforms.uCenter, ...center);
    gl.uniform1f(uniforms.uBlend, springs.blend.x);
    gl.uniform4f(uniforms.uEdge, ...(this.edgeShape || [0, 0, 1, 0]));
    gl.uniform4f(uniforms.uEdgeDirection, ...(this.edgeDirection || [1, 0, 2, 0]));
    gl.uniform1f(uniforms.uEdgeGlow, this.edgeGlow || 0);
    gl.uniform1f(uniforms.uThickness, thinness * Math.min(1, scaleY));
    gl.uniform1f(uniforms.uBodyShare, this.bodyShare);
    gl.uniform2fv(uniforms.W, this.wobble);
    gl.uniform1f(uniforms.uLoudness, this.ripples);
    gl.uniform1f(uniforms.uTime, this.time % 1000);
    gl.uniform1f(uniforms.uGround, springs.ground.x);
    gl.uniform2f(uniforms.uCore, springs.lightX.x, springs.lightY.x);
    gl.uniform1f(uniforms.uLight, springs.brightness.x);
    gl.uniform1f(uniforms.uFlatness, springs.flatness.x);
    gl.uniform1f(uniforms.uRainbow, this.rainbow);
    gl.uniform1f(uniforms.uRainbowPhase, this.rainbowPhase % 1000);
    gl.uniform1f(uniforms.uFlash, this.flash);
    gl.uniform3fv(uniforms.uTint, this.tintNow);
    gl.uniform3fv(uniforms.uHighlight, this.lightNow);
    const doneT = this.sinceDone / 0.9,
      flash = doneT < 1 ? (doneT < 0.13 ? doneT / 0.13 : 1 - smoothstep(0.13, 1, doneT)) : 0;
    gl.uniform1f(uniforms.uDone, flash);
    // Rings.
    const time = this.time,
      ringShare = this.ringShare,
      loudness = this.loudness,
      envelope = this.envelope;
    let rings = [1, 0, 1, 0],
      ringAt = [64, 82, 40, 8.5];
    if (this.ringKind === 'hinein') {
      const strength = (0.35 + 0.65 * loudness) * ringShare,
        outer = this.isCalm ? [0.78, 0.75] : RING_IN((time / 1.4) % 1),
        inner = this.isCalm ? [0.44, 0.5] : RING_IN((time / 1.4 + 0.5) % 1);
      rings = [outer[0], outer[1] * strength, inner[0], inner[1] * strength];
      ringAt = [64, 78, 36, 7.2];
    } else if (this.ringKind === 'hinaus') {
      const strength = (0.25 + 0.75 * envelope) * ringShare,
        reach = 0.85 + 0.15 * envelope,
        outer = this.isCalm ? [0.5, 0.9] : RING_OUT((time / 1.6) % 1),
        inner = this.isCalm ? [0.86, 0.45] : RING_OUT((time / 1.6 + 0.5) % 1);
      rings = [outer[0] * reach, outer[1] * strength, inner[0] * reach, inner[1] * strength];
    } else if (this.ringKind === 'fertig')
      rings = [0.3 + 0.75 * (1 - (1 - Math.min(doneT, 1)) ** 2), flash * ringShare, 1, 0];
    gl.uniform4f(uniforms.uRing, ...rings);
    gl.uniform4f(uniforms.uRingShape, ...ringAt);
    const top = common[1] * FIELD + ORIGIN,
      bottom = common[3] * FIELD + ORIGIN,
      waveShare = this.thread ** 1.5;
    gl.uniform4f(
      uniforms.uThread,
      top + (bottom - top) * 0.4,
      waveShare * (1.2 + 6 * envelope ** 1.15) * (this.isCalm ? 0.45 : 1),
      this.thread,
      envelope,
    );
    gl.uniform3f(uniforms.uWavePhase, ...this.wavePhases);
    gl.uniform2fv(
      uniforms.uKick,
      [0, 1, 2].flatMap(i => {
        const kick = this.kicks[i],
          age = kick ? time - kick[0] : 9;
        return age < 0.55
          ? [
              10 + 95 * age,
              -4.2 *
                kick[1] *
                (0.25 + 0.75 * smoothstep(0, 0.045, age)) *
                (1 - age / 0.55) ** 1.5 *
                waveShare,
            ]
          : [0, 0];
      }),
    );
    gl.uniform1f(uniforms.uSignShare, this.signShare);
    gl.uniform3f(uniforms.uStopSign, springs.signY.x, mix(0.8, 1, this.stopSign), this.stopSign);
    const tipLength = Math.hypot(springs.tipX.x, springs.tipY.x),
      tipDx = 64 + springs.tipX.x - center[0],
      tipDy = 64 + springs.tipY.x - center[1],
      tipDistance = Math.hypot(tipDx, tipDy) || 1;
    gl.uniform3f(
      uniforms.uTip,
      tipDx / tipDistance,
      tipDy / tipDistance,
      tipLength > 1 ? tipDistance * Math.min(1, tipLength / 20) : 0,
    );
    const helpers = this.helperSprings.flatMap((spring, i) => {
      const [atX, atY, size] = HELPER_AT[i],
        weight = Math.max(0, spring.x);
      return [mix(64, atX, weight), mix(76, atY, weight), size * Math.min(1, weight * 1.6)];
    });
    if (this.gestureRun && !this.gestureRun.points) {
      const progress = this.gestureRun.time / this.gestureRun.seconds,
        angle = TAU * 1.25 * smoothstep(0.05, 0.95, progress) + 0.3,
        orbit = 25 * Math.sin(Math.PI * smoothstep(0.02, 0.98, progress)) ** 0.8,
        gone = 1 - this.bodyShare;
      for (const side of [0, 1])
        helpers.push(
          64 + Math.cos(angle + side * Math.PI) * orbit,
          64 + Math.sin(angle + side * Math.PI) * orbit * 0.8,
          (side ? 17 : 20) * gone ** 0.5,
        );
    } else helpers.push(0, 0, 0, 0, 0, 0);
    gl.uniform3fv(uniforms.H, helpers);
    gl.uniform1f(uniforms.uRope, hasRope);
    if (hasRope) gl.uniform3fv(uniforms.S, this.ropePoints);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
}

// In the edge of the screen: it dissolves in it like a drop in a surface and is then gone
// completely. When the mouse is where it hides, it bulges out a little (the dome). By that it can
// be pulled out: it stretches, hangs on a neck and comes loose. Released earlier, it snaps back.
// Called, it wells out at once, even in the middle of disappearing.
// state: da | flug | hinein | schluss | weg | zug | heraus. leads: right now it decides where the
// figure is. isFree: only then does every state count again, about 0.2 s after being called.
// hide(edge, x, y): rechts, links, oben or unten, at this point of the edge. comeBack(x, y): out
// and to that place. settle(edge, x, y): it is there already, without the way. detach(): free at
// once.
const clamp = (x, min = 0, max = 1) => Math.min(Math.max(x, min), max),
  springStep = (time, duration = 0.4, damping = 0.6) => {
    if (time <= 0) return 0;
    const frequency = TAU / duration / 1.6,
      damped = frequency * Math.sqrt(1 - damping * damping);
    return (
      1 -
      Math.exp(-damping * frequency * time) *
        (Math.cos(damped * time) + ((damping * frequency) / damped) * Math.sin(damped * time))
    );
  };
const DIRECTION = { rechts: [1, 0], links: [-1, 0], oben: [0, -1], unten: [0, 1] };
// Its body in units towards the edge: front, back, middle across, half width across.
const BODY_TOWARDS = {
  rechts: [38, -38, 2, 30.5],
  links: [38, -38, -2, 30.5],
  oben: [31, -30, 0, 38],
  unten: [30, -31, 0, 38],
};
// STOP_DISTANCE: how far before the edge it stops. NECK_LENGTH, NECK_SHARE: length of the neck and
// how much of the way it makes up. DOME: how far it bulges out. Units and seconds.
const STOP_DISTANCE = 56,
  NECK_LENGTH = 46,
  NECK_SHARE = 0.56,
  DOME = 12,
  SECONDS = { into: 0.5, closing: 0.1, out: 0.3 },
  TEAR_SECONDS = 0.2;
class MorphHideout {
  constructor(figure, host) {
    Object.assign(this, {
      figure,
      host,
      state: 'da',
      edge: 'rechts',
      x: 0,
      y: 0,
      time: 0,
      stuckShare: 0,
      peek: 0,
      peekSpeed: 0,
      lure: 1,
      pointer: null,
      pull: 0,
      pullTarget: 0,
      pullSpeed: 0,
      shift: 0,
      shiftTarget: 0,
      tilt: 0,
      sinceTear: 9,
      vx: 0,
      vy: 0,
      isWatching: false,
    });
    figure.companion = this;
    const canvas = (this.threadCanvas = document.createElement('canvas'));
    Object.assign(canvas.style, {
      position: 'fixed',
      width: '80px',
      height: '80px',
      margin: '-40px 0 0 -40px',
      zIndex: 3,
      pointerEvents: 'none',
      visibility: 'hidden',
    });
    canvas.setAttribute('aria-hidden', 'true'); // only for the last remainder of the thread
  }
  get unit() {
    return this.host.visibleSize() / 128;
  }
  get leads() {
    return ['flug', 'hinein', 'schluss', 'heraus'].includes(this.state);
  }
  get isFree() {
    return !this.figure.isStowed;
  }
  get edgeAt() {
    const [dirX, dirY] = DIRECTION[this.edge];
    return dirX ? (dirX > 0 ? innerWidth : 0) : dirY > 0 ? innerHeight : 0;
  }
  moveTo(x, y) {
    this.x = x;
    this.y = y;
    this.host.moveTo(x, y);
  }
  enter(state) {
    this.state = state;
    this.time = 0;
    this.host.onChange();
    this.figure.wake();
  }
  // There it stops before it goes in.
  stopPoint() {
    const [dirX, dirY] = DIRECTION[this.edge],
      distance = STOP_DISTANCE * this.unit;
    return dirX
      ? [this.edgeAt - dirX * distance, this.position]
      : [this.position, this.edgeAt - dirY * distance];
  }
  // This many pixels along the edge from its place, and inwards into the screen.
  alongEdge(along, inwards) {
    const [dirX, dirY] = DIRECTION[this.edge];
    return dirX
      ? [
          this.edgeAt - dirX * inwards,
          this.y + BODY_TOWARDS[this.edge][2] * dirX * this.unit + along,
        ]
      : [this.x + along, this.edgeAt - dirY * inwards];
  }
  // Distance to its edge, position along the edge.
  toEdge(x, y) {
    const [dirX, dirY] = DIRECTION[this.edge],
      origin = this.alongEdge(0, 0);
    return dirX
      ? [(this.edgeAt - x) * dirX, y - origin[1]]
      : [(this.edgeAt - y) * dirY, x - origin[0]];
  }
  // What it is told.
  hide(edge, x, y) {
    if (!['da', 'heraus'].includes(this.state)) return;
    if (this.state === 'heraus' && this.stuckShare > 0.02 && this.edge === edge) {
      this.figure.stow(true);
      this.shareBefore = this.stuckShare;
      return this.enter('hinein');
    }
    const figure = this.figure,
      [dirX] = DIRECTION[edge],
      wasBusy =
        figure.state !== 'idle' ||
        figure.isPointing ||
        !!figure.gestureRun ||
        !!figure.tumble ||
        figure._helperCount > 0,
      [fromX, fromY] = this.host.place();
    this.edge = edge;
    this.position = dirX ? y : x;
    figure.stow(true);
    figure.edgeShape = null;
    this.x = fromX;
    this.y = fromY;
    this.from = [fromX, fromY];
    this.to = this.stopPoint();
    this.duration = clamp(
      0.18 + Math.hypot(this.to[0] - fromX, this.to[1] - fromY) / 1700,
      wasBusy ? 0.4 : 0.2,
      0.52,
    );
    this.stuckShare = this.shareBefore = 0;
    figure.springs.lean.speed -= dirX * 1.6;
    this.enter('flug');
  }
  comeBack(x, y) {
    this.goal = [x, y];
    if (this.state === 'da' || this.state === 'heraus') return;
    // it is nearly out already: then it simply hangs on the mouse
    if (this.state === 'zug' && this.isHeld && this.reach > 24) return void this.tearOff();
    if (this.state === 'flug') {
      this.figure.flow(0, 0);
      this.figure.stow(false);
      this.figure.nudge(0.5, this.figure.time);
      this.enter('da');
      return this.host.onFree(this.vx, this.vy);
    }
    const inside = STOP_DISTANCE - BODY_TOWARDS[this.edge][1],
      bulge = this.state === 'zug' ? this.reach : this.bulge();
    // If its dome looks out already, it goes on from there.
    this.shareBefore =
      this.state === 'hinein'
        ? this.stuckShare
        : bulge > 0.5
          ? 1 - clamp(1 - (inside - bulge) / (inside + 2)) ** 0.8
          : 1;
    if (this.state !== 'hinein') [this.x, this.y] = this.stopPoint();
    this.startedFrom = [this.x, this.y];
    this.hasTorn = this.isHeld = false;
    this.peek = this.peekSpeed = 0;
    this.pointer = null;
    this.watch(false);
    this.enter('heraus');
  }
  settle(edge, x, y) {
    this.edge = edge;
    this.position = DIRECTION[edge][0] ? y : x;
    this.figure.stow(true);
    this.figure.edgeShape = null;
    this.peek = this.peekSpeed = 0;
    this.pointer = null;
    this.isHeld = false;
    this.sinceTear = 9;
    this.draw();
    this.watch(false);
    this.enter('weg');
    this.moveTo(...this.stopPoint());
  }
  detach() {
    if (this.state === 'da') return;
    this.figure.edgeShape = null;
    this.figure.flow(0, 0);
    this.peek = this.peekSpeed = 0;
    this.pointer = null;
    this.isHeld = false;
    this.sinceTear = 9;
    this.draw();
    this.watch(false);
    this.enter('da');
    this.figure.stow(false);
  }
  pointerAt(x, y) {
    this.pointer = x === undefined ? null : [x, y];
    if (this.state === 'weg') this.figure.wake();
  }
  watch(isOn) {
    if (isOn !== this.isWatching) this.host.onWatch((this.isWatching = isOn));
  }
  // This far the dome looks out.
  bulge() {
    return DOME * this.peek * this.lure;
  }
  // Pulling it out with the mouse: first it bulges, then a neck still holds it, then it comes
  // loose.
  grab(x, y) {
    if (this.state !== 'weg') return;
    [this.pullOrigin, this.shiftOrigin] = this.toEdge(x, y);
    this.pull = this.pullTarget = this.pullSpeed = this.shift = this.shiftTarget = 0;
    this.isHeld = true;
    this.reach = this.startBulge = this.bulge();
    this.enter('zug');
  }
  drag(x, y) {
    if (this.state !== 'zug') return;
    const [distance, along] = this.toEdge(x, y);
    this.pullTarget = Math.max(0, distance - this.pullOrigin);
    this.shiftTarget = along - this.shiftOrigin;
    this.figure.wake();
  }
  release() {
    if (this.state === 'zug') {
      this.isHeld = false;
      this.pullTarget = 0;
      this.figure.wake();
    }
  }
  tearOff() {
    const [dirX, dirY] = DIRECTION[this.edge],
      [, back, middle] = BODY_TOWARDS[this.edge],
      unit = this.unit,
      place = this.alongEdge(this.tilt * unit, (this.reach + back) * unit),
      figure = this.figure;
    this.isHeld = false;
    this.pull = 0;
    this.peek = this.peekSpeed = 0;
    this.pointer = null;
    this.tear();
    this.stuckShare = 0;
    figure.edgeShape = null;
    this.watch(false);
    this.moveTo(
      place[0] - (dirX ? 0 : middle * unit),
      place[1] - (dirX ? middle * dirX * unit : 0),
    );
    this.enter('da');
    figure.stow(false);
    figure.nudge(0.7, figure.time);
    figure.springs.stretch.speed += dirY ? 1.6 : -1.3;
    figure.springs.lean.speed += dirX * 1.4;
    this.host.onDetached();
    return true;
  }
  tear() {
    this.sinceTear = 0;
    this.tearAt = this.alongEdge(0, 0);
  }
  // One image further. 'weg': nothing to see and nothing to do; true: it goes on.
  step(dt) {
    if (this.state === 'da') {
      if (this.sinceTear >= TEAR_SECONDS) return false;
      this.sinceTear += dt;
      this.draw();
      return true;
    }
    this.time += dt;
    this.sinceTear += dt;
    const figure = this.figure,
      unit = this.unit,
      [dirX, dirY] = DIRECTION[this.edge],
      [front, back, middle, halfWidth] = BODY_TOWARDS[this.edge],
      time = this.time,
      state = this.state,
      narrowest = 6.4 / unit / (2 * halfWidth);
    this.tilt = 0;
    if (state === 'flug') {
      const progress = clamp(time / this.duration),
        eased = progress ** 1.7 * (1 - 0.15 * (1 - progress)),
        beforeX = this.x,
        beforeY = this.y;
      this.moveTo(mix(this.from[0], this.to[0], eased), mix(this.from[1], this.to[1], eased));
      this.vx = (this.x - beforeX) / dt;
      this.vy = (this.y - beforeY) / dt;
      figure.flow(this.vx * 0.3, this.vy * 0.3);
      if (progress >= 1) {
        this.shareBefore = 0;
        this.enter('hinein');
        figure.flow(0, 0);
      }
    } else if (state === 'hinein') {
      const progress = clamp(time / (SECONDS.into * (1 - this.shareBefore * 0.8)));
      this.stuckShare = mix(this.shareBefore, 1, 0.45 * progress + 0.55 * progress * progress);
      if (progress >= 1) this.enter('schluss');
    } else if (state === 'schluss') {
      if (time >= SECONDS.closing) {
        figure.edgeShape = null;
        this.enter('weg');
        this.host.onHidden();
      }
    } else if (state === 'heraus') {
      const progress = clamp(time / SECONDS.out),
        eased = springStep(time - 0.1, 0.36, 0.56),
        beforeX = this.x,
        beforeY = this.y,
        goal = this.host.goal();
      this.stuckShare = this.shareBefore * (1 - progress) ** 2.1;
      this.moveTo(
        mix(this.startedFrom[0], this.goal[0], eased),
        mix(this.startedFrom[1], this.goal[1], eased),
      );
      this.vx = (this.x - beforeX) / dt;
      this.vy = (this.y - beforeY) / dt;
      if (this.stuckShare < 0.16 && !this.hasTorn) {
        this.hasTorn = true;
        figure.stow(false);
        figure.nudge(0.62, figure.time);
        figure.springs.stretch.speed += dirY ? 1.5 : -1.2;
        figure.springs.lean.speed += dirX * 1.3;
        this.tear();
      }
      // If it already wants to go further, then without stopping.
      if (
        progress >= 1 &&
        (time > 0.7 || Math.hypot(goal[0] - this.goal[0], goal[1] - this.goal[1]) > 2)
      ) {
        figure.edgeShape = null;
        this.enter('da');
        this.host.onFree(this.vx, this.vy);
        this.draw();
        return true;
      }
    }
    // How much of it looks out. reach: how far it extends into the screen, gap, neckLength,
    // partInEdge: which part is in the edge right now.
    const distance = (dirX ? (this.edgeAt - this.x) * dirX : (this.edgeAt - this.y) * dirY) / unit,
      stuckShare = this.stuckShare;
    let neckLength = 0,
      gap = narrowest,
      partInEdge = distance,
      isInEdge = ['hinein', 'schluss', 'heraus'].includes(this.state) && stuckShare > 0.002;
    if (isInEdge) {
      gap = mix(0.2, 1, smoothstep(0.16, 0.62, stuckShare));
      neckLength =
        NECK_LENGTH *
        smoothstep(0, 0.24, stuckShare) *
        (1 - 0.55 * smoothstep(0.45, 1, stuckShare));
      partInEdge =
        mix(distance - back, -2, 1 - (1 - stuckShare) ** 1.25) +
        back -
        NECK_SHARE * (1 - gap) * neckLength;
    }
    // The dome: only while it is gone and the mouse is at its edge. The closer the mouse, the
    // further it looks out.
    const isOpen = this.state === 'zug' || (this.state === 'weg' && this.pointer) ? 1 : 0,
      step = Math.min(dt, 0.03),
      lure = this.pointer
        ? 1 + 0.4 * smoothstep(70, 8, Math.abs(this.toEdge(...this.pointer)[1]))
        : this.lure;
    this.lure += (lure - this.lure) * (1 - Math.exp(-dt * 16));
    this.peekSpeed += (210 * (isOpen - this.peek) - 19 * this.peekSpeed) * step;
    this.peek = Math.max(0, this.peek + this.peekSpeed * step);
    if (!isOpen && this.peek < 0.004) this.peek = this.peekSpeed = 0;
    let isStill =
      Math.abs(isOpen - this.peek) < 0.004 &&
      Math.abs(this.peekSpeed) < 0.02 &&
      Math.abs(lure - this.lure) < 0.004;
    if (this.state === 'zug') {
      const steps = Math.max(1, Math.ceil(dt / 0.008));
      for (let i = 0; i < steps; i++) {
        const step = dt / steps;
        if (this.isHeld) {
          this.pull += (this.pullTarget - this.pull) * (1 - Math.exp(-step * 38));
          this.pullSpeed = 0;
        } else {
          this.pullSpeed += (-900 * this.pull - 46 * this.pullSpeed) * step;
          this.pull += this.pullSpeed * step;
        }
      }
      this.shift = mix(this.shift, this.isHeld ? this.shiftTarget : 0, 1 - Math.exp(-dt * 26));
      const pulled = this.pull / unit,
        bulge = mix(this.startBulge, DOME, smoothstep(0, 12, pulled)),
        remaining = front - back - bulge,
        reachNeeded = ((front - back) * 1.18) / unit,
        share = clamp(pulled / reachNeeded); // after this distance it comes loose
      this.reach = bulge + pulled + 12 * smoothstep(12, 74, pulled);
      gap = mix(1, narrowest, smoothstep(0.12, 0.8, share));
      partInEdge =
        back + bulge + remaining * (1 - (1 - share) ** Math.max(1, reachNeeded / remaining));
      neckLength =
        gap > 0.97 ? 1 : clamp((this.reach + back - partInEdge) / (NECK_SHARE * (1 - gap)), 1, 130);
      isInEdge = this.reach > 0.4;
      this.tilt = clamp(this.shift / unit, -46, 46) * smoothstep(10, 64, pulled);
      if (share >= 1 && this.isHeld) return this.tearOff();
      isStill =
        this.isHeld &&
        Math.abs(this.pullTarget - this.pull) < 0.1 &&
        Math.abs(this.shiftTarget - this.shift) < 0.1;
      if (!this.isHeld && this.pull < 0.5) {
        this.pull = 0;
        this.enter('weg');
      }
    } else if (this.state === 'weg' && this.peek > 0.01) {
      isInEdge = true;
      gap = neckLength = 1;
      partInEdge = back + this.bulge();
    }
    figure.edgeShape = isInEdge ? [distance, partInEdge, gap, Math.max(neckLength, 1)] : null;
    figure.edgeDirection = [dirX, dirY, middle, this.tilt * (dirX || -dirY)];
    figure.edgeGlow =
      0.5 * smoothstep(0, 0.3, ['zug', 'weg'].includes(this.state) ? 1 : stuckShare);
    this.draw();
    const isGone = this.state === 'weg';
    if (isGone || this.state === 'zug') this.watch(isInEdge);
    return isGone && !isInEdge && !isOpen ? 'weg' : (!isGone && this.state !== 'zug') || !isStill;
  }
  draw() {
    // A small lens of light at the edge: the last of the thread after it has come loose.
    const canvas = this.threadCanvas,
      isOn = this.sinceTear < TEAR_SECONDS && !!this.tearAt;
    if (!isOn) {
      if (canvas.style.visibility !== 'hidden') canvas.style.visibility = 'hidden';
      return;
    }
    const ratio = Math.min(devicePixelRatio || 1, 4),
      progress = smoothstep(0, 1, this.sinceTear / TEAR_SECONDS),
      halfLength = 13 * (1 - progress),
      height = 5 * (1 - progress),
      [dirX, dirY] = DIRECTION[this.edge],
      [atX, atY] = this.tearAt,
      ctx = canvas.getContext('2d');
    if (!canvas.isConnected) document.body.append(canvas);
    if (canvas.width !== Math.round(80 * ratio))
      canvas.width = canvas.height = Math.round(80 * ratio);
    canvas.style.left = atX + 'px';
    canvas.style.top = atY + 'px';
    canvas.style.visibility = '';
    ctx.setTransform(ratio, 0, 0, ratio, 40 * ratio, 40 * ratio);
    ctx.clearRect(-40, -40, 80, 80);
    if (halfLength < 1.5) return;
    ctx.globalAlpha = 1 - progress ** 3;
    const toCanvas = (along, inwards) =>
        dirX ? [-dirX * inwards, along] : [along, -dirY * inwards],
      lens = (height, length, color) => {
        ctx.beginPath();
        for (let i = 0; i <= 40; i++) {
          const x = i / 20 - 1;
          ctx.lineTo(...toCanvas(x * halfLength * length, height * (1 - x * x) ** 1.5));
        }
        ctx.lineTo(...toCanvas(halfLength * length, -4));
        ctx.lineTo(...toCanvas(-halfLength * length, -4));
        ctx.closePath();
        ctx.fillStyle = color;
        ctx.fill();
      };
    ctx.save();
    ctx.scale(dirX ? 24 : halfLength * 1.24, dirX ? halfLength * 1.24 : 24);
    const glow = ctx.createRadialGradient(0, 0, 0, 0, 0, 1);
    for (const [stop, alpha] of [
      [0, 0.34],
      [0.45, 0.1],
      [1, 0],
    ])
      glow.addColorStop(stop, `rgba(95,217,198,${alpha})`);
    ctx.fillStyle = glow;
    ctx.fillRect(-1, -1, 2, 2);
    ctx.restore();
    lens(height + 1.5, 1.06, 'rgba(8,46,42,.5)');
    lens(height, 1, '#5fd9c6');
    lens(height * 0.42, 0.6, '#b4f5ea');
  }
}
DirigentMorph.Hideout = MorphHideout;
if (!customElements.get('dirigent-morph')) customElements.define('dirigent-morph', DirigentMorph);
