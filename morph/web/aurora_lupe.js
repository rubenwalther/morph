// The magnifier of the marks (marken.js) as a glass made of Aurora's light, as long as she is
// chosen. Where it lies, how large it is and what is on it stays the same; this is only about its
// look.
// The image is exact and undistorted in the middle, the rim bends the last eleven points, and that
// is where the light lies. When it opens it is all light first and then clears up. After that the
// image rests and costs nothing.
// Instead of a stroke, light runs over the words in reading direction and stays on them. Around
// something without text, a button or an icon, the glass is round (rund, pointing.py). If Morph goes
// on to the next place in the same move, the glass stays open: it glides over, and the new image
// comes in with a sweep of light (transitionFrom).
// The reading bar (aurora_stab.js) is the same glass. Without WebGL the magnifier looks as it does
// with Morph.
const GLASS_MARGIN = 44,
  GLASS_BEVEL = 11,
  GLASS_RADIUS = 26,
  GLASS_OPEN_MS = 520,
  GLASS_COLORS = {
    perle: [
      [0.93, 0.985, 1],
      [0.55, 0.8, 1],
      [0.7, 1, 0.91],
    ],
    aurora: [
      [0.27, 0.91, 0.78],
      [0.12, 0.5, 1],
      [0.82, 1, 0.95],
    ],
  };
const GLASS_SHADER = `#version 300 es
precision highp float;out vec4 outColor;
uniform vec2 uCanvas,uCenter,uTex,uPreviousTex,uHalfSize;uniform float uPixel,uUnit,uBevel,uRadius,uClarity,uZoom,uTime,uLod,uRim,uEmphasis,uTextLength,uLightHead,uBrightness,uEdge;uniform vec4 uArea,uPreviousArea,uLines[12];uniform float uLineStarts[12];uniform int uLineCount;uniform vec3 uC1,uC2,uC3;uniform sampler2D uImage,uPreviousImage;
// uPixel page pixels per image point, uHalfSize half width and height, uCenter the place in its
// middle and uArea the section (page pixels), uClarity 0 light to 1 glass, uRim how wide the light
// still is at the edge, uUnit page pixels per unit of the figure
// uLines the lines in the light, uLineStarts where each begins in reading direction, uTextLength
// their whole length, uLightHead how far the light has run, uEmphasis how clear, uBrightness light
// background below, uEdge left of it is the new image, right of it still the old one
float ramp(float a,float b,float x){float u=clamp((x-a)/(b-a),0.,1.);return u*u*(3.-2.*u);}
float box(vec2 p,vec2 b,float r){r=min(r,min(b.x,b.y));vec2 q=abs(p)-b+r;return length(max(q,0.))+min(max(q.x,q.y),0.)-r;}
float luminance(vec3 c){return dot(c,vec3(.299,.587,.114));}
// Catmull-Rom, then steeper edges: small print does not get mushy when enlarged, and nothing
// overshoots
vec4 cubic(sampler2D uImage,vec2 uTex,vec2 uv){
  vec2 sp=uv*uTex,m=floor(sp-.5)+.5,f=sp-m,w0=f*(-.5+f*(1.-.5*f)),w1=1.+f*f*(-2.5+1.5*f),w2=f*(.5+f*(2.-1.5*f)),w3=f*f*(-.5+.5*f),w12=w1+w2,p0=(m-1.)/uTex,p3=(m+2.)/uTex,pm=(m+w2/w12)/uTex;
  vec4 s=textureLod(uImage,vec2(pm.x,p0.y),0.)*w12.x*w0.y+textureLod(uImage,vec2(p0.x,pm.y),0.)*w0.x*w12.y+textureLod(uImage,pm,0.)*w12.x*w12.y+textureLod(uImage,vec2(p3.x,pm.y),0.)*w3.x*w12.y+textureLod(uImage,vec2(pm.x,p3.y),0.)*w12.x*w3.y;
  s/=w12.x*w0.y+w0.x*w12.y+w12.x*w12.y+w3.x*w12.y+w12.x*w3.y;
  ivec2 i=ivec2(m),g=ivec2(uTex)-1;vec4 a=texelFetch(uImage,clamp(i,ivec2(0),g),0),b=texelFetch(uImage,clamp(i+ivec2(1,0),ivec2(0),g),0),c=texelFetch(uImage,clamp(i+ivec2(0,1),ivec2(0),g),0),d=texelFetch(uImage,clamp(i+ivec2(1),ivec2(0),g),0),lo=min(min(a,b),min(c,d)),ho=max(max(a,b),max(c,d));s=clamp(s,lo,ho);
  float l=luminance(s.rgb),u=luminance(lo.rgb),o=luminance(ho.rgb),k=o-u;if(k>.02){float t=clamp((l-u)/k,0.,1.);s.rgb=clamp(s.rgb+(mix(t,t*t*(3.-2.*t),.75)-t)*k,0.,1.);}return s;}
vec4 sampleArea(sampler2D uImage,vec4 uArea,vec2 uTex,vec2 s,vec2 dx,vec2 dy,float isSharp){
  vec2 uv=(s-uArea.xy)/uArea.zw,o2=max(uArea.xy-s,s-uArea.xy-uArea.zw);float o=max(o2.x,o2.y);vec2 v=clamp(uv,vec2(0.),vec2(1.));vec4 c;
  if(isSharp>.5)c=cubic(uImage,uTex,v);else c=textureGrad(uImage,v,dx/uArea.zw,dy/uArea.zw);
  if(uLod>.03)c=mix(c,textureLod(uImage,v,uLod),min(uLod*1.6,1.));
// nothing to read behind the section: the same colour, very soft
  if(o>-.5){float w=log2(max(uTex.x/uArea.z,1.)*48.);vec4 r=textureLod(uImage,v,w);c=mix(c,vec4(r.rgb*mix(vec3(1.),uC1,.5)*(.985-.05*ramp(0.,40.,o)),r.a),ramp(-.5,1.5,o));}
  return c;}
// the enlarged image; at the rim red and blue refract a hair apart
vec4 magnified(sampler2D b,vec4 area,vec2 tex,vec2 sp,vec2 dx,vec2 dy,vec2 n,float x){
  float isTight=step(tex.x/area.z*uPixel/uZoom,1.05),fine=isTight*(1.-ramp(.12,.38,x));vec4 g=vec4(0.);
  if(fine>0.||x<=0.)g=sampleArea(b,area,tex,sp,dx,dy,isTight);if(x>0.&&fine<1.){vec2 f=n*1.6*x;vec4 m=sampleArea(b,area,tex,sp,dx,dy,0.),w=vec4(sampleArea(b,area,tex,sp-f,dx,dy,0.).r,m.g,sampleArea(b,area,tex,sp+f,dx,dy,0.).b,m.a);g=mix(w,g,fine);}return g;}
void main(){
  vec2 k=vec2(gl_FragCoord.x-uCanvas.x*.5,uCanvas.y*.5-gl_FragCoord.y)*uPixel;float px=uPixel,smaller=min(uHalfSize.x,uHalfSize.y);vec2 core=max(abs(k)-uHalfSize+uRadius,0.)*sign(k);float l=length(core),d=box(k,uHalfSize,uRadius),rho=1.-max(-d,0.)/smaller,inside=ramp(px*.75,-px*.75,d);
// veil: how much light still lies over the image. It withdraws to the rim and stays longest on the
// side it comes from.
  vec2 n=core/max(l,.001),nl=normalize(mix(n,normalize(k/uHalfSize+1e-4),ramp(.3*uRadius,.9*uRadius,-d))+1e-5);float stretch=max(1.+.5*ramp(1.,2.,uHalfSize.x/uHalfSize.y),min(17./uBevel,1.7)),ip=max(-d,0.),iq=ip*mix(1.,stretch,uClarity),toLight=dot(nl,vec2(-.6,-.8)),light=ramp(-.35,1.,toLight),counterLight=ramp(.55,1.,-toLight),br=2.1+uRim*min(smaller,115.)*(.16+.44*light),ring=min(1.,mix(.5+.42*light+.2*counterLight,.96,uRim*.8)*exp(-pow(ip/br,2.))+(.1+.16*light+.06*counterLight)*exp(-iq/7.)),cleared=ramp(0.,1.,uClarity*1.4-.4*rho*rho),veil=1.-cleared*(1.-ring);
// her body: three colours flowing into each other, light from the top left
  vec4 body=vec4(0.);if(inside>0.&&veil>.003){
    vec2 q=k/uHalfSize;float t=uTime*.55;vec2 w=q+.42*vec2(sin(q.y*1.7+t*1.3+1.),cos(q.x*1.5-t));w+=.22*vec2(sin(w.y*2.6-t*1.7),sin(w.x*2.4+t*1.1));
    float a=.5+.5*sin(w.x*1.25+w.y*1.6+t*.8),b=.5+.5*sin(w.y*1.9-w.x*1.3-t*1.2+2.);vec3 c=mix(uC1,uC2,ramp(.08,.95,a));c=mix(c,uC3,b*b*.62);
    float innerDepth=max(-d,0.)/uUnit,topLight=exp(-dot(q-vec2(-.34,-.44),q-vec2(-.34,-.44))*2.6);c=mix(c,vec3(1.),topLight*.4);
    float seam=exp(-innerDepth/2.6)*ramp(-.9,.9,q.y+.25);c=mix(c,uC2*.86,seam*.5);c*=mix(vec3(1.),uC2/max(uC2.r,max(uC2.g,uC2.b)),.34*ramp(-.2,1.1,q.y));c+=exp(-innerDepth/1.2)*ramp(.35,-.9,q.y)*.18;body=vec4(min(c,vec3(1.)),1.);}
// the glass
  if(uClarity>.001&&inside>0.){
    float x=clamp(1.-ip/uBevel,0.,1.),bg=x*x*x,flatness=ramp(.05,.5,1.-uRadius/smaller);vec2 sp=uCenter+k/uZoom+core*max(1.-1./uZoom,.42*flatness)*bg/uZoom;vec4 g;
// a soft edge in front, behind it the light trails briefly. The image refracts a little at the
// edge, as under a drop.
    float bend=k.y/uHalfSize.y,beside=k.x-uEdge+16.*bend*bend,isChanging=step(-1e4,-abs(uEdge)),newShare=ramp(8.,-8.,beside),sweep=isChanging*(beside<0.?exp(beside/44.)*(1.-.35*ramp(0.,-30.,beside)):exp(-beside*beside/190.));sp.x-=isChanging*exp(-beside*beside/500.)*4.*sign(beside)*(1.-exp(-abs(beside)/7.))/uZoom;
    vec2 dx=dFdx(sp)*(1.+4.*x*x),dy=dFdy(sp)*(1.+4.*x*x);if(newShare>.999)g=magnified(uImage,uArea,uTex,sp,dx,dy,n,x);else if(newShare<.001)g=magnified(uPreviousImage,uPreviousArea,uPreviousTex,sp,dx,dy,n,x);else g=mix(magnified(uPreviousImage,uPreviousArea,uPreviousTex,sp,dx,dy,n,x),magnified(uImage,uArea,uTex,sp,dx,dy,n,x),newShare);
    if(sweep>.004){vec3 sweepColor=mix(uC3,uC2,.5+.5*clamp(k.y/uHalfSize.y,-1.,1.));g.rgb=mix(1.-(1.-g.rgb)*(1.-sweepColor*sweep*.34),g.rgb*mix(vec3(1.),sweepColor,sweep*.75),uBrightness);}
// the place that matters: the light lies on the screen, not on the glass, so it is enlarged and
// bent with it
    if(uEmphasis>.003){
      float a=0.,along=0.,height=.5,halo=0.,front=0.;
      for(int i=0;i<uLineCount;i++){vec4 r=uLines[i];vec2 h=r.zw*.5,m=sp-r.xy-h;float travelled=uLineStarts[i]+sp.x-r.x,shown=ramp(0.,-26.,(travelled-uLightHead)*uZoom),dm=box(m,h+vec2(.2*r.w,.04*r.w+.5),.4*r.w)*uZoom,q=ramp(.8,-.8,dm)*shown;
        halo=max(halo,exp(-max(dm,0.)/5.)*shown);if(q>a){a=q;along=clamp(travelled/uTextLength,0.,1.);height=clamp(.5+m.y/max(r.w,1.),0.,1.);front=exp(-pow((travelled-uLightHead+20./uZoom)*uZoom/24.,2.));}}
// on light it tints like a highlighter, on dark it glows softly
      vec3 textColor=mix(uC3,uC2,ramp(0.,1.,along*1.1-.05));float strength=a*uEmphasis*(.8+.2*height);vec3 h1=g.rgb*mix(vec3(1.),textColor*textColor,clamp(strength*(.44+.34*front),0.,1.)),d1=1.-(1.-g.rgb)*(1.-textColor*clamp(strength*(.27+.2*front)+halo*uEmphasis*.05,0.,1.));g.rgb=mix(d1,h1,uBrightness);}
    g.rgb*=1.-.1*ramp(1.2*uBevel,0.,ip)*(1.-light);float shine=ramp(.5,1.,toLight)*ramp(2.,5.5,iq)*ramp(15.,5.5,iq)*.34+counterLight*ramp(1.5,4.,iq)*ramp(12.,4.,iq)*.13;g=g*(1.-shine)+vec4(mix(uC1,vec3(1.),.5),1.)*shine;
    body=g*(1.-veil)+body*veil;}
// outside, a glow that shows only on dark and a soft shadow that shows only on light
  float outer=max(d,0.)/uUnit,glow=(1.-inside)*mix(.28*exp(-outer/7.5)+.09*exp(-outer/22.),.2*exp(-outer/5.5)+.07*exp(-outer/20.),uClarity),ds=max(box(k-vec2(0.,5.),uHalfSize,uRadius),0.),shadow=(1.-inside)*(.09*exp(-ds/8.)+.09*exp(-ds/27.));
  vec2 m=min(gl_FragCoord.xy,uCanvas-gl_FragCoord.xy)*uPixel;float soft=ramp(0.,22.,min(m.x,m.y));glow*=soft;shadow*=soft;
  vec3 rgb=body.rgb*inside+mix(uC1,uC2,.4)*glow*.8;float al=body.a*inside+glow*.72;al+=shadow*(1.-al);outColor=vec4(min(rgb,vec3(1.)),clamp(al,0.,1.));}`;
let glassRenderer = null,
  // glassRenderer: {canvas, gl, uniforms, uploaded, maxSize}, one surface for all; uploaded: which
  // images the graphics card holds right now; false: it does not work here. glassLosses: how often
  // the card took it away in the last minute.
  glassLosses = 0;
const smoothstep = (from, to, x) => {
    const ratio = clamp((x - from) / (to - from), 0, 1);
    return ratio * ratio * (3 - 2 * ratio);
  },
  glassPixelRatio = () => Math.min(devicePixelRatio || 1, 4),
  glassColors = () =>
    GLASS_COLORS[flight ? flight.figure.palette : 'aurora'] || GLASS_COLORS.aurora;
function getGlassRenderer() {
  if (glassRenderer !== null) return glassRenderer;
  glassRenderer = false;
  try {
    const canvas = document.createElement('canvas'),
      gl = canvas.getContext('webgl2', {
        alpha: true,
        premultipliedAlpha: true,
        antialias: false,
        depth: false,
        powerPreference: 'low-power',
      });
    if (!gl) return false;
    // What is open gets its glass again; otherwise the plain image is there, as with Morph.
    canvas.addEventListener('webglcontextlost', () => {
      if (!glassRenderer || glassRenderer.canvas !== canvas) return;
      glassRenderer = ++glassLosses > 2 ? false : null;
      setTimeout(() => {
        glassLosses--;
      }, 60000);
      setTimeout(() => {
        for (const mark of marks.values())
          if (mark.magnifier && mark.magnifier.glass && !drawMagnifierGlass(mark, 1))
            removeGlass(mark);
      }, 400);
    });
    const compile = (type, source) => {
        const shader = gl.createShader(type);
        gl.shaderSource(shader, source);
        gl.compileShader(shader);
        if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS))
          throw new Error(gl.getShaderInfoLog(shader));
        return shader;
      },
      program = gl.createProgram();
    gl.attachShader(
      program,
      compile(
        gl.VERTEX_SHADER,
        '#version 300 es\nin vec2 a;void main(){gl_Position=vec4(a,0.,1.);}',
      ),
    );
    gl.attachShader(program, compile(gl.FRAGMENT_SHADER, GLASS_SHADER));
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return false;
    gl.useProgram(program);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const position = gl.getAttribLocation(program, 'a');
    gl.enableVertexAttribArray(position);
    gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);
    const uniforms = {};
    for (let i = 0, count = gl.getProgramParameter(program, gl.ACTIVE_UNIFORMS); i < count; i++) {
      const name = gl.getActiveUniform(program, i).name;
      uniforms[name.replace('[0]', '')] = gl.getUniformLocation(program, name);
    }
    for (const unit of [0, 1]) {
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
      gl.texImage2D(
        gl.TEXTURE_2D,
        0,
        gl.RGBA,
        1,
        1,
        0,
        gl.RGBA,
        gl.UNSIGNED_BYTE,
        new Uint8Array(4),
      );
      gl.generateMipmap(gl.TEXTURE_2D);
    }
    gl.uniform1i(uniforms.uImage, 0);
    gl.uniform1i(uniforms.uPreviousImage, 1);
    glassRenderer = {
      canvas,
      gl,
      uniforms,
      uploaded: [null, null],
      maxSize: gl.getParameter(gl.MAX_TEXTURE_SIZE),
    };
    globalThis.grafik?.add('lupe', canvas, gl);
  } catch (error) {
    console.warn('Lupe', error);
  }
  return glassRenderer;
}
function uploadGlassImage(renderer, unit, image) {
  // Uploads the image with all its reductions, so that nothing flickers at the bent rim.
  if (renderer.uploaded[unit] === image) return;
  const { gl } = renderer;
  renderer.uploaded[unit] = image;
  gl.activeTexture(gl.TEXTURE0 + unit);
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
  gl.generateMipmap(gl.TEXTURE_2D);
  for (const [name, value] of [
    [gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR],
    [gl.TEXTURE_MAG_FILTER, gl.LINEAR],
    [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE],
    [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE],
  ])
    gl.texParameteri(gl.TEXTURE_2D, name, value);
}
// Draws one image of the glass on a surface. glass: {width, height: size of the surface inside
// (page pixels, plus GLASS_MARGIN all around), halfSize, radius, bevel, image, area: [left, top,
// width, height], center: what is in the middle, zoom, clarity, lines: [[x, y, width, height]],
// emphasis, progress: 0 to 1, brightness, previousImage, previousArea, edge}.
function drawGlass(surface, glass) {
  const renderer = getGlassRenderer();
  if (!renderer) return false;
  const { canvas, gl, uniforms } = renderer,
    dpr = glassPixelRatio(),
    width = Math.round((glass.width + 2 * GLASS_MARGIN) * dpr),
    height = Math.round((glass.height + 2 * GLASS_MARGIN) * dpr);
  if (
    Math.max(width, height, glass.image.naturalWidth, glass.image.naturalHeight) > renderer.maxSize
  )
    return false;
  if (canvas.width !== width || canvas.height !== height) {
    canvas.width = width;
    canvas.height = height;
  }
  gl.viewport(0, 0, width, height);
  uploadGlassImage(renderer, 0, glass.image);
  if (glass.previousImage) uploadGlassImage(renderer, 1, glass.previousImage);
  let length = 0;
  const lines = (glass.lines || []).slice(0, 12).map(line => {
    const entry = [...line, length];
    length += line[2];
    return entry;
  });
  for (const [name, value] of [
    ['uCanvas', [width, height]],
    ['uCenter', glass.center],
    ['uTex', [glass.image.naturalWidth, glass.image.naturalHeight]],
    [
      'uPreviousTex',
      glass.previousImage
        ? [glass.previousImage.naturalWidth, glass.previousImage.naturalHeight]
        : [1, 1],
    ],
    ['uHalfSize', glass.halfSize],
  ])
    gl.uniform2f(uniforms[name], ...value);
  gl.uniform4f(uniforms.uArea, ...glass.area);
  gl.uniform4f(uniforms.uPreviousArea, ...(glass.previousArea || [0, 0, 1, 1]));
  for (const [name, value] of [
    ['uPixel', 1 / dpr],
    ['uUnit', (120 * figureScale) / 128],
    ['uBevel', glass.bevel ?? GLASS_BEVEL],
    ['uRadius', glass.radius],
    ['uClarity', glass.clarity],
    ['uZoom', glass.zoom],
    ['uTime', 3],
    ['uLod', 3 * (1 - smoothstep(0.3, 0.95, glass.clarity))],
    ['uRim', 1 - smoothstep(0.12, 0.96, glass.clarity)],
    ['uEmphasis', lines.length ? (glass.emphasis ?? 1) : 0],
    ['uTextLength', Math.max(length, 1)],
    ['uLightHead', -14 + (length + 28 + 44 / glass.zoom) * (glass.progress ?? 1)],
    ['uBrightness', glass.brightness ?? 1],
    ['uEdge', glass.edge ?? 1e6],
  ])
    gl.uniform1f(uniforms[name], value);
  gl.uniform1i(uniforms.uLineCount, lines.length);
  if (lines.length) {
    gl.uniform4fv(
      uniforms.uLines,
      lines.flatMap(line => line.slice(0, 4)),
    );
    gl.uniform1fv(
      uniforms.uLineStarts,
      lines.map(line => line[4]),
    );
  }
  glassColors().forEach((color, i) => gl.uniform3f(uniforms['uC' + (i + 1)], ...color));
  gl.clearColor(0, 0, 0, 0);
  gl.clear(gl.COLOR_BUFFER_BIT);
  gl.drawArrays(gl.TRIANGLES, 0, 3);
  if (surface.width !== width || surface.height !== height) {
    surface.width = width;
    surface.height = height;
    Object.assign(surface.style, {
      left: -GLASS_MARGIN + 'px',
      top: -GLASS_MARGIN + 'px',
      width: width / dpr + 'px',
      height: height / dpr + 'px',
    });
  }
  const ctx = surface.getContext('2d');
  ctx.clearRect(0, 0, width, height);
  ctx.drawImage(canvas, 0, 0);
  return true;
}
function brightnessOf(image) {
  // Average brightness there: on a light background the light tints, on a dark one it glows.
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 8;
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  ctx.imageSmoothingQuality = 'high';
  ctx.drawImage(image, 0, 0, 8, 8);
  const pixels = ctx.getImageData(0, 0, 8, 8).data;
  let sum = 0;
  for (let i = 0; i < 256; i += 4)
    sum += pixels[i] * 0.3 + pixels[i + 1] * 0.59 + pixels[i + 2] * 0.11;
  return smoothstep(0.4, 0.62, sum / 64 / 255);
}
const toPageBox = ([left, top, right, bottom]) => {
    const [pageLeft, pageTop] = toPage(left, top),
      [pageRight, pageBottom] = toPage(right, bottom);
    return [pageLeft, pageTop, pageRight - pageLeft, pageBottom - pageTop];
  },
  // the lines of the text, in page pixels
  textLines = mark => ((mark.spec.lupe && mark.spec.lupe.felder) || []).map(toPageBox);
function drawMagnifierGlass(mark, clarity, progress = 1, transition = null) {
  // Draws one image of it on its surface. transition: it is just coming from another place.
  const magnifier = mark.magnifier,
    image = magnifier.element.querySelector('img'),
    box = transition ? transition.box : magnifier.box,
    source = mark.spec.lupe;
  if (!box || !source || !image.naturalWidth) return false;
  magnifier.brightness ??= brightnessOf(image);
  const area = toPageBox([source.x, source.y, source.x2, source.y2]),
    center = [area[0] + area[2] / 2, area[1] + area[3] / 2],
    zoom = magnifier.box.width / Math.max(area[2], 1),
    halfSize = [box.width / 2, box.height / 2];
  let extra = {};
  if (transition) {
    const ratio = transition.zoom / zoom;
    extra = {
      previousImage: transition.image,
      previousArea: [
        center[0] - (transition.area[2] * ratio) / 2,
        center[1] - (transition.area[3] * ratio) / 2,
        transition.area[2] * ratio,
        transition.area[3] * ratio,
      ],
      edge: -halfSize[0] - 30 + (2 * halfSize[0] + 220) * transition.progress,
    };
  }
  const drawn = drawGlass(magnifier.glass, {
    width: box.width,
    height: box.height,
    halfSize,
    radius: Math.min(source.rund ? 1e4 : GLASS_RADIUS, ...halfSize),
    image,
    area,
    center,
    zoom,
    clarity,
    lines: textLines(mark),
    progress,
    brightness: magnifier.brightness,
    ...extra,
  });
  if (drawn) magnifier.glassState = [magnifier.glass.width, magnifier.glass.height, clarity].join();
  return drawn;
}
function addGlass(mark, isOpening, previous = null) {
  // isOpening: it is just being opened. previous: the magnifier this one grows out of.
  if (!mark.magnifier || mark.magnifier.glass) return;
  const magnifier = mark.magnifier;
  magnifier.glass = document.createElement('canvas');
  magnifier.glass.setAttribute('aria-hidden', 'true');
  if (
    !drawMagnifierGlass(
      mark,
      isOpening && !reducedMotion && !previous ? 0 : 1,
      isOpening && !reducedMotion ? 0 : 1,
    )
  ) {
    magnifier.glass = null;
    return;
  }
  magnifier.element.append(magnifier.glass);
  magnifier.element.classList.add('glas');
  toggleGlassStrokes(mark);
  if (!isOpening || reducedMotion) return;
  const startedAt = performance.now(),
    length = textLines(mark).reduce((sum, line) => sum + line[2], 0) * mark.spec.lupe.mal,
    readingMs = clamp(length, 420, 1300),
    readingDelay = previous ? 500 : 420,
    changeMs = previous ? 850 : 0,
    onFrame = now => {
      if (mark.magnifier !== magnifier || !magnifier.glass) return;
      const elapsed = now - startedAt,
        opening = clamp(elapsed / GLASS_OPEN_MS, 0, 1),
        reading = clamp((elapsed - readingDelay) / readingMs, 0, 1),
        change = clamp(elapsed / changeMs, 0, 1),
        eased = change * change * (3 - 2 * change),
        isDone = changeMs ? elapsed >= changeMs : opening >= 1;
      let transition = null;
      if (changeMs && change < 1) {
        const movement = smoothstep(0, 0.72, change);
        transition = {
          ...previous,
          progress: eased * 0.7 + change * 0.3,
          box: {
            width: previous.box.width + (magnifier.box.width - previous.box.width) * movement,
            height: previous.box.height + (magnifier.box.height - previous.box.height) * movement,
          },
        };
        Object.assign(magnifier.element.style, {
          left: previous.box.left + (magnifier.box.left - previous.box.left) * movement + 'px',
          top: previous.box.top + (magnifier.box.top - previous.box.top) * movement + 'px',
          width: transition.box.width + 'px',
          height: transition.box.height + 'px',
        });
      } else if (changeMs) applyMagnifierBox(mark);
      if (
        drawMagnifierGlass(
          mark,
          changeMs || isDone ? 1 : 1 - (1 - opening) ** 2,
          reading * reading * (3 - 2 * reading) * 0.6 + reading * 0.4,
          transition,
        ) &&
        (!isDone || (reading < 1 && length))
      )
        requestAnimationFrame(onFrame);
    };
  requestAnimationFrame(onFrame);
}
const applyMagnifierBox = mark => {
  const { element, box } = mark.magnifier;
  Object.assign(element.style, {
    left: box.left + 'px',
    top: box.top + 'px',
    width: box.width + 'px',
    height: box.height + 'px',
  });
};
// Where the light lies, no stroke is needed.
function toggleGlassStrokes(mark) {
  const magnifier = mark.magnifier;
  if (magnifier)
    magnifier.strokes.style.display =
      magnifier.glass && (textLines(mark).length || (mark.spec.lupe && mark.spec.lupe.rund))
        ? 'none'
        : '';
}
// The stage is now on a screen with another scaling.
function redrawGlassIfRescaled(mark) {
  const magnifier = mark.magnifier;
  if (!magnifier || !magnifier.glass) return;
  const dpr = glassPixelRatio();
  if (
    magnifier.glassState &&
    !magnifier.glassState.startsWith(
      [
        Math.round((magnifier.box.width + 2 * GLASS_MARGIN) * dpr),
        Math.round((magnifier.box.height + 2 * GLASS_MARGIN) * dpr),
      ].join(),
    )
  )
    drawMagnifierGlass(mark, 1);
}
function removeGlass(mark) {
  mark.magnifier.glass.remove();
  mark.magnifier.glass = null;
  mark.magnifier.element.classList.remove('glas');
  toggleGlassStrokes(mark);
}
// The figure changes while one is open.
function setGlassStyle(isOn) {
  if (isOn && !glassRenderer && glassLosses < 3) glassRenderer = null;
  for (const mark of marks.values())
    if (mark.magnifier) {
      if (isOn) addGlass(mark);
      else if (mark.magnifier.glass) removeGlass(mark);
    }
  if (!isOn && glassRenderer) {
    const { canvas, gl } = glassRenderer;
    glassRenderer = null;
    if (!gl.isContextLost()) {
      globalThis.grafik?.remove(canvas);
      gl.getExtension('WEBGL_lose_context')?.loseContext();
    }
  }
}
// Morph goes on to the next place in the same move: what the magnifier has just shown and where it
// was. The next one starts from that (marken.js), and the old one is gone at once.
function transitionFrom(mark) {
  const magnifier = mark.magnifier,
    source = mark.spec.lupe,
    image = magnifier && magnifier.element.querySelector('img');
  if (!flight || reducedMotion || !magnifier || !magnifier.glass || !magnifier.isSettled || !source)
    return null;
  const area = toPageBox([source.x, source.y, source.x2, source.y2]);
  return {
    image,
    area,
    box: magnifier.box,
    zoom: magnifier.box.width / Math.max(area[2], 1),
    element: magnifier.element,
    strokes: magnifier.strokes,
  };
}
