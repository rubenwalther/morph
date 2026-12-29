// A reflex starts while the figure is Aurora: an arc of light sweeps around her in a good half
// second, out from behind her and back again. Looks the same as in the add-on reflex-aurora
// (angewendet), but is drawn here because it has to appear at once: before a process for it was up,
// the reflex would be over. With reduced motion it is a full ring that lights up briefly.
const ARC_COLORS = {
    perle: [
      [0.44, 0.78, 1],
      [0.08, 0.47, 1],
    ],
    aurora: [
      [0.62, 1, 0.94],
      [0.16, 0.66, 1],
    ],
  },
  ARC_SEGMENTS = 128;
function drawAuroraArc(ctx, time, x, y, halfSize, palette) {
  // time: seconds since the start; halfSize: half the edge of her box (60). Returns whether it is
  // still visible.
  const duration = reducedMotion ? 0.9 : 0.58;
  if (time >= duration) return false;
  const TAU = 2 * Math.PI,
    scale = halfSize / 60,
    bodyRadius = (31.4 * halfSize) / 64,
    major = bodyRadius + 11 * scale,
    minor = major * 0.3,
    cosTilt = Math.cos(-0.24),
    sinTilt = Math.sin(-0.24),
    depth = Math.sqrt(1 - 0.09),
    [light, deep] = ARC_COLORS[palette] || ARC_COLORS.aurora,
    smooth = (from, to, value) => {
      const ratio = clamp((value - from) / (to - from), 0, 1);
      return ratio * ratio * (3 - 2 * ratio);
    };
  const progress = time / duration,
    ease = value => {
      value = clamp(value, 0, 1);
      return value + (smooth(0, 1, value) - value) * 0.4;
    },
    start = -Math.PI / 2 + 0.5,
    span = TAU - 1,
    head = start + span * ease(progress / 0.72),
    tail = start + span * ease((progress - 0.3) / 0.7),
    opacity = reducedMotion ? smooth(0, 0.35, time) * (1 - smooth(0.5, 0.9, time)) : 1,
    lineWidth = (reducedMotion ? 1 : 1.1 + 0.1 * progress) * scale;
  const glowAt = angle => {
    if (reducedMotion) return [0.75, 0.1];
    let turned = angle;
    while (turned < start - 0.1) turned += TAU;
    const along = (turned - tail) / Math.max(head - tail, 1e-3),
      edge = smooth(-0.03, 0.03, turned - tail) * smooth(-0.03, 0.03, head - turned),
      position = clamp(along, 0, 1);
    return [edge * (0.3 + 0.85 * position ** 1.3), 0.95 * position ** 4];
  };
  ctx.save();
  ctx.translate(x, y - (0.35 * halfSize) / 64);
  ctx.lineCap = 'round';
  for (const inFront of [false, true]) {
    ctx.save();
    if (!inFront) {
      ctx.beginPath();
      ctx.rect(-999, -999, 1998, 1998);
      ctx.arc(0, 0, bodyRadius + 0.5, 0, TAU, true);
      ctx.clip('evenodd');
    }
    for (
      let i = inFront ? 0 : ARC_SEGMENTS / 2;
      i < (inFront ? ARC_SEGMENTS / 2 : ARC_SEGMENTS);
      i++
    ) {
      const from = (i / ARC_SEGMENTS) * TAU,
        to = ((i + 1) / ARC_SEGMENTS) * TAU,
        [glow, whiteness] = glowAt((from + to) / 2);
      if (glow < 0.02) continue;
      const shade = 1 - 0.4 * depth * (0.5 - 0.5 * Math.sin((from + to) / 2)),
        color = [0, 1, 2].map(channel => {
          const base = (light[channel] + deep[channel]) / 2;
          return Math.round(255 * (base + (1 - base) * whiteness * 0.7));
        });
      ctx.beginPath();
      ctx.moveTo(
        major * cosTilt * Math.cos(from) - minor * sinTilt * Math.sin(from),
        major * sinTilt * Math.cos(from) + minor * cosTilt * Math.sin(from),
      );
      ctx.lineTo(
        major * cosTilt * Math.cos(to) - minor * sinTilt * Math.sin(to),
        major * sinTilt * Math.cos(to) + minor * cosTilt * Math.sin(to),
      );
      for (const [width, alpha] of [
        [lineWidth * 5, 0.16 * Math.min(glow, 1.4)],
        [lineWidth * 2 * (0.7 + 0.3 * shade), Math.min(glow, 1)],
      ]) {
        ctx.lineWidth = width;
        ctx.strokeStyle = `rgba(${color},${clamp(alpha * opacity * shade, 0, 1)})`;
        ctx.stroke();
      }
    }
    ctx.restore();
  }
  ctx.restore();
  return true;
}
