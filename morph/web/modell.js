// Three-dimensional models on the board: a few solids become an engine, a cell or a molecule. They
// are drawn like a technical drawing, with clear edges and soft light. Cut open, one sees the
// inside; taken apart, every part lies by itself. Which solids there are is checked by
// dirigent/board.py. Own meshes and own shaders, no library.
// After it is built the model swings back and forth for a while and then stands still: then nothing
// is computed here any more. If it is meant to run, dirigent/motion.py says for every part how it
// moves; the meshes stay as they are, only their pose changes.
// This file comes after tafel.js in the same module.
const Vec = {
  add: (a, b, factor = 1) => [a[0] + b[0] * factor, a[1] + b[1] * factor, a[2] + b[2] * factor],
  subtract: (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]],
  scale: (a, factor) => [a[0] * factor, a[1] * factor, a[2] * factor],
  dot: (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2],
  cross: (a, b) => [
    a[1] * b[2] - a[2] * b[1],
    a[2] * b[0] - a[0] * b[2],
    a[0] * b[1] - a[1] * b[0],
  ],
  length: a => Math.hypot(...a),
  unit: a => {
    const length = Math.hypot(...a) || 1;
    return [a[0] / length, a[1] / length, a[2] / length];
  },
  perpendiculars: a => {
    const helper = Math.abs(a[1]) < 0.9 ? [0, 1, 0] : [1, 0, 0],
      x = Vec.unit(Vec.cross(helper, a));
    return [x, Vec.cross(a, x)];
  },
  rotate: (point, axis, angle) => {
    const cos = Math.cos(angle),
      sin = Math.sin(angle),
      side = Vec.cross(axis, point),
      along = Vec.dot(axis, point) * (1 - cos);
    return [
      point[0] * cos + side[0] * sin + axis[0] * along,
      point[1] * cos + side[1] * sin + axis[1] * along,
      point[2] * cos + side[2] * sin + axis[2] * along,
    ];
  },
};
// A pose: first turned (R, rows), then shifted (v). null: as drawn.
const IDENTITY = [
    [1, 0, 0],
    [0, 1, 0],
    [0, 0, 1],
  ],
  applyPose = (pose, point) =>
    pose
      ? [
          Vec.dot(pose.rotation[0], point) + pose.shift[0],
          Vec.dot(pose.rotation[1], point) + pose.shift[1],
          Vec.dot(pose.rotation[2], point) + pose.shift[2],
        ]
      : point;
const rotationMatrix = ([x, y, z], angle) => {
  const cos = Math.cos(angle),
    sin = Math.sin(angle),
    rest = 1 - cos;
  return [
    [cos + x * x * rest, x * y * rest - z * sin, x * z * rest + y * sin],
    [y * x * rest + z * sin, cos + y * y * rest, y * z * rest - x * sin],
    [z * x * rest - y * sin, z * y * rest + x * sin, cos + z * z * rest],
  ];
};
const turnAbout = ([pivot, axis], angle) => {
  const rotation = rotationMatrix(axis, angle);
  return {
    rotation,
    shift: Vec.subtract(pivot, [
      Vec.dot(rotation[0], pivot),
      Vec.dot(rotation[1], pivot),
      Vec.dot(rotation[2], pivot),
    ]),
  };
};
// First the first, then the second.
const composePoses = (first, second) =>
  !first
    ? second
    : !second
      ? first
      : {
          rotation: second.rotation.map(row =>
            [0, 1, 2].map(
              column =>
                row[0] * first.rotation[0][column] +
                row[1] * first.rotation[1][column] +
                row[2] * first.rotation[2][column],
            ),
          ),
          shift: applyPose(second, first.shift),
        };
class Mesh {
  // Corners with normals to the outside; the triangles follow them (the cut counts front and back
  // sides).
  constructor() {
    this.points = [];
    this.normals = [];
    this.indices = [];
  }
  addCorner(point, normal) {
    this.points.push(point);
    this.normals.push(normal);
    return this.points.length - 1;
  }
  addTriangle(a, b, c) {
    const [p, q, r] = [this.points[a], this.points[b], this.points[c]],
      cross = Vec.cross(Vec.subtract(q, p), Vec.subtract(r, p));
    if (Vec.length(cross) < 1e-12) return;
    this.indices.push(
      ...(Vec.dot(cross, Vec.add(Vec.add(this.normals[a], this.normals[b]), this.normals[c])) < 0
        ? [a, c, b]
        : [a, b, c]),
    );
  }
  addQuad(a, b, c, d) {
    this.addTriangle(a, b, c);
    this.addTriangle(a, c, d);
  }
  addFace(points, normal) {
    const corners = points.map(point => this.addCorner(point, normal));
    for (let i = 1; i < corners.length - 1; i++)
      this.addTriangle(corners[0], corners[i], corners[i + 1]);
  }
}
const SOLIDS = {
  lathe(mesh, from, to, profile, segments = 56) {
    // A solid of revolution: profile is a line of [way on the axis, radius], along the outside and
    // back on the inside.
    const axis = Vec.unit(Vec.subtract(to, from)),
      [sideX, sideY] = Vec.perpendiculars(axis),
      outline = profile.filter(
        (point, i) =>
          !i || Math.hypot(point[0] - profile[i - 1][0], point[1] - profile[i - 1][1]) > 1e-9,
      );
    const normals = outline.slice(1).map((point, i) => {
        const stepAlong = point[0] - outline[i][0],
          stepRadius = point[1] - outline[i][1],
          length = Math.hypot(stepAlong, stepRadius);
        return [-stepRadius / length, stepAlong / length];
      }),
      isSmooth = (p, point) => point && p[0] * point[0] + p[1] * point[1] > 0.78,
      isClosed =
        Math.hypot(outline[0][0] - outline.at(-1)[0], outline[0][1] - outline.at(-1)[1]) < 1e-9;
    const blend = (p, point) => {
      if (!isSmooth(p, point)) return p;
      const sum = [p[0] + point[0], p[1] + point[1]],
        length = Math.hypot(...sum);
      return [sum[0] / length, sum[1] / length];
    };
    normals.forEach((normal, i) => {
      const ends = [
        [outline[i], blend(normal, normals[i - 1] || (isClosed && normals.at(-1)))],
        [outline[i + 1], blend(normal, normals[i + 1] || (isClosed && normals[0]))],
      ];
      const rings = ends.map(([[along, radius], [normalAlong, normalRadial]]) =>
        Array.from({ length: segments + 1 }, (_, j) => {
          const angle = (j / segments) * Math.PI * 2,
            radial = Vec.add(Vec.scale(sideX, Math.cos(angle)), sideY, Math.sin(angle));
          return mesh.addCorner(
            Vec.add(Vec.add(from, axis, along), radial, radius),
            Vec.add(Vec.scale(axis, normalAlong), radial, normalRadial),
          );
        }),
      );
      for (let j = 0; j < segments; j++)
        mesh.addQuad(rings[0][j], rings[0][j + 1], rings[1][j + 1], rings[1][j]);
    });
  },
  quader(mesh, spec) {
    const [a, b] = spec.punkte,
      low = a.map((value, i) => Math.min(value, b[i])),
      high = a.map((value, i) => Math.max(value, b[i]));
    for (let axis = 0; axis < 3; axis++)
      for (const side of [0, 1]) {
        const normal = [0, 0, 0],
          axisU = (axis + 1) % 3,
          axisV = (axis + 2) % 3;
        normal[axis] = side ? 1 : -1;
        mesh.addFace(
          [
            [0, 0],
            [1, 0],
            [1, 1],
            [0, 1],
          ].map(([p, q]) => {
            const corner = [];
            corner[axis] = side ? high[axis] : low[axis];
            corner[axisU] = p ? high[axisU] : low[axisU];
            corner[axisV] = q ? high[axisV] : low[axisV];
            return corner;
          }),
          normal,
        );
      }
  },
  kugel(mesh, spec) {
    // With one point on the axis and r2 (half the length there) an ellipsoid, for example a lens.
    const [a, b] = spec.punkte,
      axis = b && Vec.length(Vec.subtract(b, a)) > 1e-9 ? Vec.unit(Vec.subtract(b, a)) : [0, 1, 0],
      radius = spec.r,
      half = (b && spec.r2) || radius;
    SOLIDS.lathe(
      mesh,
      Vec.add(a, axis, -half),
      Vec.add(a, axis, half),
      Array.from({ length: 29 }, (_, i) => [
        half - half * Math.cos((i / 28) * Math.PI),
        radius * Math.sin((i / 28) * Math.PI),
      ]),
      48,
    );
  },
  zylinder(mesh, spec) {
    const [a, b] = spec.punkte,
      length = Vec.length(Vec.subtract(b, a)),
      endRadius = spec.r2 ?? spec.r,
      inner = Math.min(spec.innen || 0, spec.r * 0.98),
      endInner = Math.min(spec.innen || 0, endRadius * 0.98);
    SOLIDS.lathe(mesh, a, b, [
      [0, inner],
      [0, spec.r],
      [length, endRadius],
      [length, endInner],
      ...(inner ? [[0, inner]] : []),
    ]);
  },
  drehkoerper(mesh, spec) {
    // profil in shares of the axis; innen: a wall of the same thickness everywhere.
    const [a, b] = spec.punkte,
      length = Vec.length(Vec.subtract(b, a)),
      outer = spec.profil.map(([share, radius]) => [share * length, radius]),
      thickness = spec.dicke;
    SOLIDS.lathe(
      mesh,
      a,
      b,
      thickness
        ? [
            ...outer,
            ...outer.map(([share, radius]) => [share, Math.max(radius - thickness, 0)]).reverse(),
            outer[0],
          ]
        : [[outer[0][0], 0], ...outer, [outer.at(-1)[0], 0]],
    );
  },
  ring(mesh, spec) {
    const [a, b = Vec.add(a, [0, 0, 1])] = spec.punkte,
      axis = Vec.unit(Vec.subtract(b, a)),
      tubeRadius = spec.r2 || spec.r * 0.15;
    SOLIDS.lathe(
      mesh,
      Vec.add(a, axis, -tubeRadius),
      Vec.add(a, axis, tubeRadius),
      Array.from({ length: 21 }, (_, i) => [
        tubeRadius - tubeRadius * Math.cos((i / 10) * Math.PI),
        spec.r + tubeRadius * Math.sin((i / 10) * Math.PI),
      ]),
      64,
    );
  },
  platte(mesh, spec) {
    // A flat polygon with thickness.
    const points = spec.punkte.filter(
        (point, i, list) => Vec.length(Vec.subtract(point, list[(i + 1) % list.length])) > 1e-9,
      ),
      normal = Vec.unit(
        points.reduce(
          (sum, point, i) => Vec.add(sum, Vec.cross(point, points[(i + 1) % points.length])),
          [0, 0, 0],
        ),
      ),
      [x, y] = Vec.perpendiculars(normal),
      flat = points.map(point => [Vec.dot(point, x), Vec.dot(point, y)]),
      half = spec.dicke / 2;
    const turnOf = (before, after, c) =>
        (after[0] - before[0]) * (c[1] - before[1]) - (after[1] - before[1]) * (c[0] - before[0]),
      triangles = [],
      remaining = points.map((_, i) => i); // cutting off ears
    for (let guard = 0; remaining.length > 2 && guard < 400; guard++) {
      const i = remaining.findIndex((corner, at) => {
          const before = remaining.at(at - 1),
            after = remaining[(at + 1) % remaining.length];
          return (
            turnOf(flat[before], flat[corner], flat[after]) > 1e-12 &&
            !remaining.some(
              other =>
                other !== before &&
                other !== corner &&
                other !== after &&
                turnOf(flat[before], flat[corner], flat[other]) >= 0 &&
                turnOf(flat[corner], flat[after], flat[other]) >= 0 &&
                turnOf(flat[after], flat[before], flat[other]) >= 0,
            )
          );
        }),
        at = i < 0 ? 0 : i;
      triangles.push([remaining.at(at - 1), remaining[at], remaining[(at + 1) % remaining.length]]);
      remaining.splice(at, 1);
    }
    for (const side of [1, -1]) {
      const sideNormal = Vec.scale(normal, side),
        corners = points.map(point =>
          mesh.addCorner(Vec.add(point, normal, side * half), sideNormal),
        );
      for (const triangle of triangles) mesh.addTriangle(...triangle.map(i => corners[i]));
    }
    points.forEach((point, i) => {
      const next = points[(i + 1) % points.length];
      mesh.addFace(
        [
          Vec.add(point, normal, -half),
          Vec.add(next, normal, -half),
          Vec.add(next, normal, half),
          Vec.add(point, normal, half),
        ],
        Vec.unit(Vec.cross(Vec.subtract(next, point), normal)),
      );
    });
  },
  tube(mesh, path, radius, segments = 16) {
    // A circle moves along a path without twisting; radius(i) may change.
    const directions = path.map((_, i) =>
        Vec.subtract(path[Math.min(i + 1, path.length - 1)], path[Math.max(i - 1, 0)]),
      ),
      rings = [];
    let last = Vec.unit(directions.find(direction => Vec.length(direction) > 1e-9) || [1, 0, 0]);
    let length = 0;
    // this far it is from its start: along that the marks travel when something flows
    const lengths = (mesh.lengths ??= []);
    const tangents = directions.map(
      direction => (last = Vec.length(direction) > 1e-9 ? Vec.unit(direction) : last),
    );
    // if it goes back exactly the same way, the direction so far counts
    let [x, y] = Vec.perpendiculars(tangents[0]);
    path.forEach((point, i) => {
      const tangent = tangents[i],
        projected = Vec.add(x, tangent, -Vec.dot(x, tangent));
      // If the path bends exactly into x, y carries the circle on: otherwise only a point would be
      // left of it.
      if (Vec.length(projected) > 0.05) {
        x = Vec.unit(projected);
        y = Vec.cross(tangent, x);
      } else {
        y = Vec.unit(Vec.add(y, tangent, -Vec.dot(y, tangent)));
        x = Vec.cross(y, tangent);
      }
      length += i ? Vec.length(Vec.subtract(point, path[i - 1])) : 0;
      rings.push(
        Array.from({ length: segments + 1 }, (_, j) => {
          const angle = (j / segments) * Math.PI * 2,
            radial = Vec.add(Vec.scale(x, Math.cos(angle)), y, Math.sin(angle)),
            corner = mesh.addCorner(Vec.add(point, radial, radius), radial);
          lengths[corner] = length;
          return corner;
        }),
      );
    });
    for (let i = 1; i < rings.length; i++)
      for (let j = 0; j < segments; j++)
        mesh.addQuad(rings[i - 1][j], rings[i - 1][j + 1], rings[i][j + 1], rings[i][j]);
    for (const [i, side] of [
      [0, -1],
      [path.length - 1, 1],
    ]) {
      const first = mesh.points.length;
      mesh.addFace(
        rings[i].slice(0, -1).map(corner => mesh.points[corner]),
        Vec.scale(tangents[i], side),
      );
      for (let corner = first; corner < mesh.points.length; corner++)
        lengths[corner] = i ? length : 0;
    }
  },
  rohr(mesh, spec) {
    // Through all points, in a curve.
    const points = spec.punkte,
      path =
        points.length < 3
          ? points
          : points
              .slice(1)
              .flatMap((_, i) => {
                const [a, b, c, d] = [
                  points[i - 1] || points[i],
                  points[i],
                  points[i + 1],
                  points[i + 2] || points[i + 1],
                ];
                return Array.from({ length: 12 }, (_, step) => {
                  const share = step / 12;
                  return [0, 1, 2].map(
                    axis =>
                      0.5 *
                      (2 * b[axis] +
                        (c[axis] - a[axis]) * share +
                        (2 * a[axis] - 5 * b[axis] + 4 * c[axis] - d[axis]) * share * share +
                        (3 * b[axis] - a[axis] - 3 * c[axis] + d[axis]) * share ** 3),
                  );
                });
              })
              .concat([points.at(-1)]);
    SOLIDS.tube(mesh, path, spec.r);
  },
  feder(mesh, spec) {
    const [a, b] = spec.punkte,
      axis = Vec.unit(Vec.subtract(b, a)),
      length = Vec.length(Vec.subtract(b, a)),
      [x, y] = Vec.perpendiculars(axis),
      steps = Math.round(spec.anzahl * 20),
      startAngle = ((spec.winkel || 0) * Math.PI) / 180;
    SOLIDS.tube(
      mesh,
      Array.from({ length: steps + 1 }, (_, i) => {
        const angle = startAngle + (i / 20) * Math.PI * 2;
        return Vec.add(
          Vec.add(Vec.add(a, axis, (length * i) / steps), x, spec.r * Math.cos(angle)),
          y,
          spec.r * Math.sin(angle),
        );
      }),
      spec.r2 || spec.r * 0.12,
      10,
    );
  },
  schaufeln(mesh, spec) {
    // A ring of twisted blades from r to r2, as deep as the axis is long.
    const [a, b] = spec.punkte,
      axis = Vec.unit(Vec.subtract(b, a)),
      length = Vec.length(Vec.subtract(b, a)),
      center = Vec.add(a, axis, length / 2),
      [x, y] = Vec.perpendiculars(axis),
      count = spec.anzahl,
      thickness = Math.min(length * 0.16, (spec.r2 * 1.2) / count),
      twist = ((spec.winkel ?? 30) * Math.PI) / 180;
    for (let k = 0; k < count; k++) {
      const angle = (k / count) * Math.PI * 2,
        radial = Vec.add(Vec.scale(x, Math.cos(angle)), y, Math.sin(angle)),
        tangent = Vec.cross(axis, radial),
        stations = [];
      for (let i = 0; i <= 5; i++) {
        const share = i / 5,
          pitch = twist * (0.6 + 0.8 * share),
          chord = Vec.add(Vec.scale(axis, Math.cos(pitch)), tangent, Math.sin(pitch)),
          normal = Vec.cross(radial, chord),
          at = Vec.add(center, radial, spec.r + (spec.r2 - spec.r) * share),
          halfWidth =
            (length / 2 / Math.max(Math.cos(twist), 0.5)) * (0.8 + 0.2 * Math.sin(share * Math.PI));
        stations.push({
          corners: [
            [-halfWidth, -thickness / 2],
            [halfWidth, -thickness / 2],
            [halfWidth, thickness / 2],
            [-halfWidth, thickness / 2],
          ].map(([p, q]) => Vec.add(Vec.add(at, chord, p), normal, q)),
          chord,
          normal,
        });
      }
      for (let i = 0; i < 5; i++)
        for (let j = 0; j < 4; j++) {
          const [p, q] = [stations[i], stations[i + 1]],
            normalOf = station =>
              [
                Vec.scale(station.normal, -1),
                station.chord,
                station.normal,
                Vec.scale(station.chord, -1),
              ][j],
            corners = [
              mesh.addCorner(p.corners[j], normalOf(p)),
              mesh.addCorner(p.corners[(j + 1) % 4], normalOf(p)),
              mesh.addCorner(q.corners[(j + 1) % 4], normalOf(q)),
              mesh.addCorner(q.corners[j], normalOf(q)),
            ];
          mesh.addQuad(...corners);
        }
      mesh.addFace(stations[0].corners, Vec.scale(radial, -1));
      mesh.addFace(stations[5].corners, radial);
    }
  },
  zahnrad(mesh, spec) {
    // r is the pitch circle; r2 larger than r: a ring gear whose teeth point inwards.
    const [a, b] = spec.punkte,
      axis = Vec.unit(Vec.subtract(b, a)),
      [x, y] = Vec.perpendiculars(axis),
      teeth = spec.anzahl,
      module = (2 * spec.r) / teeth,
      isHollow = spec.r2 > spec.r,
      rim = Math.max(spec.r2, spec.r + 1.2 * module),
      startAngle = ((spec.winkel || 0) * Math.PI) / 180,
      toothSide = isHollow ? -1 : 1,
      outer = [],
      inner = [];
    for (let tooth = 0; tooth < teeth; tooth++)
      for (const [share, height] of [
        [0.0, -1.1],
        [0.14, -1.1],
        [0.27, -1.1],
        [0.38, 0.95],
        [0.62, 0.95],
        [0.73, -1.1],
        [0.86, -1.1],
      ]) {
        const angle = startAngle + ((tooth + share) / teeth) * Math.PI * 2,
          toothPoint = [angle, spec.r + toothSide * height * module],
          smoothPoint = [angle, isHollow ? rim : Math.min(spec.innen || 0, spec.r - 1.3 * module)];
        outer.push(isHollow ? smoothPoint : toothPoint);
        inner.push(isHollow ? toothPoint : smoothPoint);
      }
    const pointAt = ([angle, radius], end) =>
      Vec.add(Vec.add(end, x, radius * Math.cos(angle)), y, radius * Math.sin(angle));
    outer.forEach((p, i) => {
      const q = outer[(i + 1) % outer.length],
        innerPoint = inner[i],
        nextInner = inner[(i + 1) % inner.length];
      for (const [end, side] of [
        [a, -1],
        [b, 1],
      ])
        mesh.addFace(
          [pointAt(p, end), pointAt(q, end), pointAt(nextInner, end), pointAt(innerPoint, end)],
          Vec.scale(axis, side),
        );
      for (const [from, to, side] of [
        [p, q, 1],
        [innerPoint, nextInner, -1],
      ])
        if (from[1] > 1e-9)
          mesh.addFace(
            [pointAt(from, a), pointAt(to, a), pointAt(to, b), pointAt(from, b)],
            Vec.scale(
              Vec.unit(Vec.cross(Vec.subtract(pointAt(to, a), pointAt(from, a)), axis)),
              side,
            ),
          );
    });
  },
  // A surface above a plane (terrain.py): rings around the centre, their heights in shares of the
  // box, -1 means that it does not exist there. It is as thin as a shell and closed all around: so
  // it can be cut open as well.
  flaeche(mesh, spec) {
    const [a, b] = spec.punkte,
      heights = spec.hoehen,
      SPOKES = 96,
      ringCount = (heights.length - 1) / SPOKES,
      middleX = (a[0] + b[0]) / 2,
      middleZ = (a[2] + b[2]) / 2,
      halfX = (b[0] - a[0]) / 2,
      halfZ = (b[2] - a[2]) / 2,
      lift = (b[1] - a[1]) / 1e4,
      indexOf = (ring, spoke) => (ring ? 1 + (ring - 1) * SPOKES + ((spoke + SPOKES) % SPOKES) : 0);
    const rim = Array.from({ length: SPOKES }, (_, spoke) => {
      const angle = (spoke / SPOKES) * Math.PI * 2,
        cos = Math.cos(angle),
        sin = Math.sin(angle),
        scale =
          (Math.abs(cos) ** spec.rund + Math.abs(sin) ** spec.rund) ** (-1 / spec.rund) / ringCount;
      return [scale * cos * halfX, -scale * sin * halfZ];
    });
    const points = heights.map((height, i) => {
      const ring = Math.ceil(i / SPOKES),
        [x, z] = i ? rim[(i - 1) % SPOKES] : [0, 0];
      return height < 0 ? null : [middleX + ring * x, a[1] + height * lift, middleZ + ring * z];
    });
    const neighbour = (i, ring, spoke) =>
        ring > ringCount ? points[i] : points[indexOf(ring, spoke)] || points[i],
      top = points.map((point, i) => {
        if (!point) return -1;
        const ring = Math.ceil(i / SPOKES),
          spoke = (i - 1) % SPOKES,
          normal = Vec.cross(
            ...(i
              ? [
                  Vec.subtract(neighbour(i, ring + 1, spoke), neighbour(i, ring - 1, spoke)),
                  Vec.subtract(neighbour(i, ring, spoke + 1), neighbour(i, ring, spoke - 1)),
                ]
              : [
                  Vec.subtract(neighbour(0, 1, 0), neighbour(0, 1, SPOKES / 2)),
                  Vec.subtract(neighbour(0, 1, SPOKES / 4), neighbour(0, 1, (3 * SPOKES) / 4)),
                ]),
          );
        return mesh.addCorner(
          point,
          Vec.length(normal) < 1e-12
            ? [0, 1, 0]
            : Vec.scale(Vec.unit(normal), normal[1] < 0 ? -1 : 1),
        );
      });
    const bottom = points.map((point, i) =>
        point
          ? mesh.addCorner(
              [point[0], point[1] - spec.dicke, point[2]],
              Vec.scale(mesh.normals[top[i]], -1),
            )
          : -1,
      ),
      edges = new Map();
    for (let ring = 0; ring < ringCount; ring++)
      for (let spoke = 0; spoke < SPOKES; spoke++) {
        const cell = ring
          ? [
              indexOf(ring, spoke),
              indexOf(ring, spoke + 1),
              indexOf(ring + 1, spoke + 1),
              indexOf(ring + 1, spoke),
            ]
          : [0, indexOf(1, spoke), indexOf(1, spoke + 1)];
        if (cell.some(i => !points[i])) continue;
        for (const layer of [top, bottom]) {
          mesh.addTriangle(layer[cell[0]], layer[cell[1]], layer[cell[2]]);
          if (cell[3] !== undefined)
            mesh.addTriangle(layer[cell[0]], layer[cell[2]], layer[cell[3]]);
        }
        cell.forEach((i, k) => {
          const j = cell[(k + 1) % cell.length],
            key = i < j ? i + '_' + j : j + '_' + i;
          if (edges.has(key)) edges.delete(key);
          else edges.set(key, [i, j, cell]);
        });
      }
    for (const [i, j, cell] of edges.values()) {
      // The rim, also around a hole.
      const point = points[i],
        next = points[j],
        inside = Vec.scale(
          cell.reduce((sum, k) => Vec.add(sum, points[k]), [0, 0, 0]),
          1 / cell.length,
        ),
        normal = Vec.unit([next[2] - point[2], 0, point[0] - next[0]]),
        down = [0, -spec.dicke, 0];
      mesh.addFace(
        [point, next, Vec.add(next, down), Vec.add(point, down)],
        Vec.dot(normal, Vec.subtract(point, inside)) < 0 ? Vec.scale(normal, -1) : normal,
      );
    }
  },
  linie(mesh, spec) {
    if (spec.eben) SOLIDS.trail(mesh, spec);
    else SOLIDS.tube(mesh, spec.punkte, spec.r, 8);
  },
  trail(mesh, spec, perPoint = 8) {
    // A path on a surface with a dot at every place Claude named; in order, so that it can be
    // drawn.
    const points = spec.punkte,
      dotSize = 2.2 * spec.r,
      addDot = i =>
        SOLIDS.lathe(
          mesh,
          Vec.add(points[i], [0, 1, 0], -0.6 * dotSize),
          Vec.add(points[i], [0, 1, 0], 1.4 * dotSize),
          Array.from({ length: 9 }, (_, k) => [
            dotSize * (1 - Math.cos((k / 8) * Math.PI)),
            dotSize * Math.sin((k / 8) * Math.PI),
          ]),
          14,
        );
    SOLIDS.tube(mesh, points, spec.r * 0.8, 8);
    const last = points.length - 1,
      tube = mesh.indices,
      lengths = mesh.lengths,
      ringCount = last * 48,
      everyNth = last / perPoint > 40 ? 2 : 1;
    mesh.indices = [];
    let done = 0;
    for (let i = 0; i <= last; i += perPoint) {
      mesh.indices.push(
        ...tube.slice(done, (done = Math.min((i / perPoint) * perPoint * 48, ringCount))),
      );
      if (!((i / perPoint) % everyNth) || i === last) {
        const first = mesh.points.length;
        addDot(i);
        for (let k = first; k < mesh.points.length; k++)
          lengths[k] = lengths[Math.min(i * 9, first - 1)];
      }
    }
    mesh.indices.push(...tube.slice(done));
  },
  pfeil(mesh, spec) {
    const points = spec.punkte,
      tip = points.at(-1);
    let last = points.length - 2;
    // on a surface it consists of many short pieces: the head is longer than the last one
    if (spec.eben)
      while (last > 0 && Vec.length(Vec.subtract(tip, points[last])) < spec.r * 9) last--;
    const from = points[last],
      axis = Vec.unit(Vec.subtract(tip, from)),
      headLength = Math.min(
        spec.r * 9,
        Vec.length(Vec.subtract(tip, from)) * (spec.eben ? 0.95 : 0.5),
      );
    SOLIDS.tube(
      mesh,
      [...points.slice(0, last + 1), Vec.add(tip, axis, -headLength * 0.9)],
      spec.r,
      8,
    );
    SOLIDS.lathe(
      mesh,
      Vec.add(tip, axis, -headLength),
      tip,
      [
        [0, 0],
        [0, spec.r * 3.4],
        [headLength, 0],
      ],
      20,
    );
  },
  punkt(mesh, spec) {
    SOLIDS.lathe(
      mesh,
      Vec.add(spec.punkte[0], [0, 1, 0], -spec.r),
      Vec.add(spec.punkte[0], [0, 1, 0], spec.r),
      Array.from({ length: 13 }, (_, i) => [
        spec.r * (1 - Math.cos((i / 12) * Math.PI)),
        spec.r * Math.sin((i / 12) * Math.PI),
      ]),
      24,
    );
  },
};
function normalizeScale(specs) {
  // Very large and very small models are brought to a size with which the graphics card can
  // calculate (half precision ends at 65504); drawn it looks the same.
  const corners = specs.flatMap(spec => [
      ...spec.punkte,
      ...(spec.schritt ? spec.punkte.map(point => Vec.add(point, spec.schritt, spec.mal - 1)) : []),
    ]),
    thickest = Math.max(
      0,
      ...specs.flatMap(spec => [
        spec.r || 0,
        spec.r2 || 0,
        ...(spec.profil || []).map(point => point[1]),
      ]),
    );
  const low = [0, 1, 2].map(axis => Math.min(...corners.map(point => point[axis]))),
    high = [0, 1, 2].map(axis => Math.max(...corners.map(point => point[axis]))),
    half = Vec.length(Vec.subtract(high, low)) / 2 + thickest,
    center = Vec.scale(Vec.add(low, high), 0.5);
  if (!(half > 1000 || (half < 2 && half > 0))) return specs;
  const scale = 50 / half,
    toScaled = point => Vec.scale(Vec.subtract(point, center), scale),
    result = specs.map(spec => ({
      ...spec,
      punkte: spec.punkte.map(toScaled),
      ...(spec.um ? { um: spec.um.map(toScaled) } : {}),
      ...(spec.schritt ? { schritt: Vec.scale(spec.schritt, scale) } : {}),
      ...(spec.profil ? { profil: spec.profil.map(([a, radius]) => [a, radius * scale]) } : {}),
      ...(spec.linien
        ? { linien: [spec.linien[0] * scale, (spec.linien[1] - center[1]) * scale] }
        : {}),
      ...(spec.zapfen
        ? {
            zapfen: spec.zapfen.map(pin => ({
              punkte: pin.punkte.map(toScaled),
              r: pin.r * scale,
            })),
          }
        : {}),
      ...Object.fromEntries(
        ['r', 'r2', 'innen', 'dicke']
          .filter(name => spec[name])
          .map(name => [name, spec[name] * scale]),
      ),
    }));
  return Object.assign(result, { toScaled, scale });
}
// If a model grows or one part turns red, the others stay the same: their meshes are still there,
// so that no image is dropped.
const meshCache = new Map();
function meshFor(spec) {
  const {
      text,
      farbe,
      gewollt,
      glas,
      ganz,
      an,
      seite,
      von,
      nach,
      gruppe,
      lauf,
      tempo,
      ausdruck,
      selbst,
      ...shape
    } = spec,
    key = JSON.stringify(shape);
  let mesh = meshCache.get(key);
  meshCache.delete(key);
  if (!mesh) {
    mesh = buildMesh(spec);
    const low = (mesh.low = [1e9, 1e9, 1e9]),
      high = (mesh.high = [-1e9, -1e9, -1e9]);
    for (const point of mesh.points)
      for (let i = 0; i < 3; i++) {
        if (point[i] < low[i]) low[i] = point[i];
        if (point[i] > high[i]) high[i] = point[i];
      }
  }
  meshCache.set(key, mesh);
  if (meshCache.size > 90) meshCache.delete(meshCache.keys().next().value);
  return mesh;
}
function buildMesh(spec) {
  // A part with its repetitions: mal times, next to each other in steps of schritt or around an
  // axis.
  const mesh = new Mesh();
  SOLIDS[spec.art](mesh, spec);
  for (const pin of spec.zapfen || []) SOLIDS.zylinder(mesh, pin); // the pins of a crankshaft belong to it
  // the head of an arrow has a path length as well: every corner needs one
  if (mesh.lengths)
    for (let i = 0, length = 0; i < mesh.points.length; i++) length = mesh.lengths[i] ??= length;
  const count = spec.mal || 1,
    points = mesh.points,
    normals = mesh.normals,
    indices = mesh.indices;
  if (count < 2) return mesh;
  const result = new Mesh(),
    axis = spec.um && Vec.unit(Vec.subtract(spec.um[1], spec.um[0]));
  for (let copy = 0; copy < count; copy++) {
    const angle = (copy / count) * Math.PI * 2,
      first = result.points.length;
    points.forEach((point, i) =>
      result.addCorner(
        axis
          ? Vec.add(Vec.rotate(Vec.subtract(point, spec.um[0]), axis, angle), spec.um[0])
          : Vec.add(point, spec.schritt, copy),
        axis ? Vec.rotate(normals[i], axis, angle) : normals[i],
      ),
    );
    for (const i of indices) result.indices.push(first + i);
    if (mesh.lengths) result.lengths = [...(result.lengths || []), ...mesh.lengths];
  }
  return result;
}

// Two passes: the first one stores colour, direction, depth and part number for every pixel, the
// second one turns that into light and edges.
const SHADER_HEAD = `#version 300 es
precision highp float;`,
  SHADER_VIEW = `
uniform mat3 uR; uniform vec3 uM, uC, uO, uK; uniform float uS, uTeil, uRang;`,
  SHADER_WEDGE = `
uniform vec3 uD, uZ; uniform int uSchnitt;
vec2 spanne(float q, float d, float q0) { return abs(d) < 1e-6 ? (q > q0 ? vec2(-1e9, 1e9) : vec2(1., -1.)) : d < 0. ? vec2(-1e9, (q0 - q) / d) : vec2((q0 - q) / d, 1e9); }
vec3 keil(vec3 p) { vec2 z = spanne(p.z, uD.z, uZ.z); if (uSchnitt == 1) return vec3(z, 0.); vec2 y = spanne(p.y, uD.y, uZ.y); return vec3(max(z.x, y.x), min(z.y, y.y), y.y < z.y ? 1. : 0.); }`;
// What the graphics card should do: "" as usual; "schlicht" word for word the shaders and calls of
// v8 that ran on Windows (without moving marks, what is cut open stands still); "aus" nothing at
// all, then there is a still image. Set by stage.py after a crash.
const GPU_MODE = '{{DREID}}',
  IS_PLAIN = GPU_MODE === 'schlicht';
const SHADER_MARKS = `float marke() {  // what nobody would see otherwise: a line on the smooth shaft that turns along, and marks that travel through the pipe, sharp in front and fading behind
  if (uMarke.x < .5) return 0.; if (uMarke.x > 3.5) return 1.; if (uMarke.x > 2.5) { float h = (vQ.y - uMarke.z) / uMarke.y, k = max(fwidth(h), 1e-5); return (1. - smoothstep(k * .7, k * 1.7, abs(fract(h + .5) - .5))) * step(k, .3); }  // contour lines, equally fine everywhere
  vec3 r = vQ - uSp; r -= dot(r, uSu) * uSu; float q = dot(r, cross(uSu, uSx)), s = vS / uMarke.y, k = uMarke.x > 1.5 ? fwidth(s) : fwidth(q), f = fract(s - uMarke.z);
  if (uMarke.x > 1.5) return smoothstep(.35, 1. - k, f) * (1. - smoothstep(1. - k, 1., f));
  return dot(r, uSx) <= 0. ? 0. : 1. - smoothstep(uMarke.y - k, uMarke.y + k, abs(q));
}`;
const SHADER_BRIGHT = `  // on a bright ground: bright faces, dark edges, and what steps back gets bright instead of dark
    innen = mix(c * .62, mix(c, vec3(1.), .52), smoothstep(.02, .85, hell)) + glanz * .25; schraffe = mix(c, vec3(1.), .34 + .4 * smoothstep(.2, .5, abs(fract((gl_FragCoord.x + gl_FragCoord.y) / (uFein * 9.)) - .5) * 2.)); farbe = mix(mix(innen, schraffe, deckel), c * .42, kante);
`;
// The second pass. isFull: with the marks and for both grounds; otherwise as in v8, with a version
// of its own for a bright ground (isBright).
const lightShader = (isFull, isBright) => [
  `${SHADER_HEAD}
in vec2 aQ; void main() { gl_Position = vec4(aQ, 0., 1.); }`,
  `${SHADER_HEAD}
uniform sampler2D uA, uB, uVorn; uniform float uFein, uTief, uGlas${isFull ? ', uHell' : ''}; out vec4 aus;
void main() {
  ivec2 o = ivec2(gl_FragCoord.xy), gr = textureSize(uB, 0) - 1; vec4 g = texelFetch(uB, o, 0), vorn = g; ivec2 wo = o; float kante = 0.;
  int e = int(uFein);
  for (int i = 0; i < 8; i++) {
    ivec2 d = ivec2(i == 0 || i == 4 || i == 5 ? -e : i == 1 || i == 6 || i == 7 ? e : 0, i == 2 || i == 4 || i == 6 ? -e : i == 3 || i == 5 || i == 7 ? e : 0); if (i > 3) d = d * 7 / 10;
    ivec2 q = clamp(o + d, ivec2(0), gr); vec4 h = texelFetch(uB, q, 0), k = texelFetch(uB, clamp(o - d, ivec2(0), gr), 0);
    if (abs(h.w - g.w) > .2) kante = 1.;
    else if (g.w > 0.) {
      vec3 n = vec3(g.xy, sqrt(max(0., 1. - dot(g.xy, g.xy)))), m = vec3(h.xy, sqrt(max(0., 1. - dot(h.xy, h.xy)))); kante = max(kante, smoothstep(.12, .4, 1. - dot(n, m)) * .7);
      if (abs(k.w - g.w) < .2) kante = max(kante, smoothstep(.5, 1.2, abs(h.z + k.z - 2. * g.z) * uTief));
    }
    if (h.w > 0. && (vorn.w <= 0. || h.z > vorn.z + .02 / uTief && abs(h.w - g.w) > .2)) { vorn = h; wo = q; }
  }
  if (vorn.w <= 0.) discard;
  if (uGlas > 0.) { vec4 v = texelFetch(uVorn, wo, 0); if (v.w > 0. && v.z > vorn.z) discard; }
  vec4 f = texelFetch(uA, wo, 0); vec3 n = vec3(g.xy, sqrt(max(0., 1. - dot(g.xy, g.xy)))), c = f.rgb; float an = step(.001, g.w), deckel = step(.25, fract(g.w)) * an;${isFull ? ' float marke = an * (1. - deckel) * fract(g.w) / .1875 * .85, hebt = step(kante, marke); kante = max(kante, marke);' : ''}
  float hell = pow(dot(n, normalize(vec3(-.45, .7, .6))) * .5 + .5, 1.7), rand = pow(1. - n.z, 2.5), glanz = pow(max(dot(n, normalize(vec3(-.3, .5, 1.1))), 0.), 60.);
  vec3 innen = c * (.13 + .55 * hell + .16 * rand) + glanz * .22, schraffe = c * (.34 + .2 * smoothstep(.2, .5, abs(fract((gl_FragCoord.x + gl_FragCoord.y) / (uFein * 9.)) - .5) * 2.));
  ${isFull ? 'float bunt = smoothstep(.04, .25, max(c.r, max(c.g, c.b)) - min(c.r, min(c.g, c.b)));  // grey things have faint edges; a contour line is brighter than the face beside it everywhere, also where light falls on it; what has a colour has bright ones\n  ' : ''}vec3 farbe = mix(mix(innen, schraffe, deckel), ${isFull ? 'mix(mix(c * .74 + .03, max(c * .74 + .03, innen + .22), hebt), c * 1.02 + .05, bunt)' : 'c * 1.02 + .05'}, kante); float deckt = uGlas > 0. ? max(an * (.10 + .5 * rand + glanz * .4), kante * .8) : max(an, kante);
${
  isFull
    ? `  if (uHell > .5) {${SHADER_BRIGHT}    farbe = mix(farbe, mix(mix(vec3(mix(.66, .985, smoothstep(.02, .85, hell))), vec3(.8 + .08 * smoothstep(.2, .5, abs(fract((gl_FragCoord.x + gl_FragCoord.y) / (uFein * 9.)) - .5) * 2.)), deckel), vec3(.5), kante), 1. - bunt); farbe = mix(farbe, c * mix(.54, .8, step(.17, fract(vorn.w)) * step(fract(vorn.w), .2)), kante * bunt);  // grey stays quiet here as well, and what is drawn flat (a path, a point) as bright as the strokes of the board
  }
`
    : isBright
      ? `${SHADER_BRIGHT.slice(SHADER_BRIGHT.indexOf('\n') + 1)}`
      : ''
}  farbe = mix(${isFull ? 'uHell > .5 ? farbe * .22 + .765 : farbe * .26 + .024' : isBright ? 'farbe * .22 + .765' : 'farbe * .26 + vec3(.02, .022, .026)'}, farbe, f.a); aus = vec4(farbe, 1.) * deckt * (uGlas > 0. ? mix(.4, 1., f.a) : 1.);
}`,
];
const MODEL_SHADERS = {
  body: [
    `${SHADER_HEAD}${SHADER_VIEW}
uniform mat3 uB; uniform vec3 uV; in vec3 aP, aN; in float aS; out vec3 vP, vN, vQ; out float vT, vS;
void main() { vec3 q = uB * aP + uV, v = uR * ((q - uC) * uS + uC + uO - uM); vP = q; vN = uR * (uB * aN); vT = v.z; vQ = aP; vS = aS; gl_Position = vec4(v * uK * vec3(1., 1., -1.), 1.); }`,
    `${SHADER_HEAD}${SHADER_WEDGE}
uniform vec4 uFarbe, uMarke; uniform vec3 uSp, uSu, uSx; uniform float uTeil; uniform int uZaehlt; in vec3 vP, vN, vQ; in float vT, vS; layout(location = 0) out vec4 a; layout(location = 1) out vec4 b;
${SHADER_MARKS}
void main() {
  float m = marke();  // before every discard: after that fwidth would no longer be defined
  if (uSchnitt > 0 && vP.z > uZ.z && (uSchnitt == 1 || vP.y > uZ.y)) discard;
  if (uZaehlt == 1) { vec3 k = keil(vP); if (k.x >= k.y || k.y > 0.) discard; }
  a = uFarbe; b = vec4(normalize(vN).xy, vT, uTeil + m * uMarke.w * .1875);
}`,
  ],
  caps: [
    `${SHADER_HEAD}
in vec2 aQ; out vec2 vQ; void main() { vQ = aQ; gl_Position = vec4(aQ, 0., 1.); }`,
    `${SHADER_HEAD}${SHADER_VIEW}${SHADER_WEDGE}
uniform vec4 uFarbe; in vec2 vQ; layout(location = 0) out vec4 a; layout(location = 1) out vec4 b;
void main() {
  vec3 m = (transpose(uR) * vec3(vQ / uK.xy, 0.) + uM - uO - uC) / uS + uC, k = keil(m); if (k.x >= k.y) discard;
  float t = (uR * ((m + k.y * uD - uC) * uS + uC + uO - uM)).z; gl_FragDepth = -t * uK.z * .5 + .5 - uRang * 2e-6;
  a = uFarbe; b = vec4((uR * (k.z > .5 ? vec3(0., 1., 0.) : vec3(0., 0., 1.))).xy, t, uTeil + .5);
}`,
  ],
  light: lightShader(!IS_PLAIN, false),
};
if (IS_PLAIN)
  MODEL_SHADERS.body = [
    `${SHADER_HEAD}${SHADER_VIEW}
in vec3 aP, aN; out vec3 vP, vN; out float vT;
void main() { vec3 v = uR * ((aP - uC) * uS + uC + uO - uM); vP = aP; vN = uR * aN; vT = v.z; gl_Position = vec4(v * uK * vec3(1., 1., -1.), 1.); }`,
    `${SHADER_HEAD}${SHADER_WEDGE}
uniform vec4 uFarbe; uniform float uTeil; uniform int uZaehlt; in vec3 vP, vN; in float vT; layout(location = 0) out vec4 a; layout(location = 1) out vec4 b;
void main() {
  if (uSchnitt > 0 && vP.z > uZ.z && (uSchnitt == 1 || vP.y > uZ.y)) discard;
  if (uZaehlt == 1) { vec3 k = keil(vP); if (k.x >= k.y || k.y > 0.) discard; }
  a = uFarbe; b = vec4(normalize(vN).xy, vT, uTeil);
}`,
  ];
// One single graphics surface for all models: otherwise the browser gives up that of the figure at
// some point.
// renderer is undefined while the card gives none right now, and only null if it cannot draw
// models. "Not now" never counts forever: it asks again, twice as late every time, and at once when
// the figure has its surface back (buehne.js, grafik). If the card took it away three times without
// it ever lasting a minute, the model itself may be to blame: then it waits almost two minutes and
// longer, even if the figure is back already.
const RENDERER_RETRY_MS = 400,
  MAX_RENDERER_RETRY_MS = 300000,
  RENDERER_PROVEN_MS = 60000,
  PATIENCE = 3,
  LONG_WAIT = 8;
let renderer,
  rendererSince = 0,
  rendererAttempts = 0,
  rendererLosses = 0,
  retryAt = 0,
  wakeTimer = 0; // PATIENCE: asked this often, and the models show their still image
const wakeModels = ms => {
  clearTimeout(wakeTimer);
  wakeTimer = setTimeout(() => {
    retryAt = 0;
    for (const element of drawings.children) if (element.model) element.model.wake();
  }, ms);
};
const retryLater = () => {
  const ms = Math.min(RENDERER_RETRY_MS * 2 ** rendererAttempts++, MAX_RENDERER_RETRY_MS);
  retryAt = performance.now() + ms;
  wakeModels(ms);
  renderer = undefined;
  return null;
};
const onRendererLost = () => {
  if (performance.now() - rendererSince > RENDERER_PROVEN_MS) rendererAttempts = rendererLosses = 0;
  if (++rendererLosses > 2) rendererAttempts = Math.max(rendererAttempts, LONG_WAIT);
  return retryLater();
};
function getRenderer() {
  if (renderer !== undefined) return renderer;
  if (GPU_MODE === 'aus') return (renderer = null);
  if (performance.now() < retryAt) return null;
  const canvas = document.createElement('canvas'),
    gl = canvas.getContext('webgl2', {
      antialias: false,
      alpha: true,
      premultipliedAlpha: true,
      preserveDrawingBuffer: true,
      powerPreference: 'low-power',
    });
  if (!gl || gl.isContextLost()) return retryLater();
  rendererSince = performance.now();
  if (!gl.getExtension('EXT_color_buffer_float')) return (renderer = null);
  const build = ([vertex, fragment]) => {
    const program = gl.createProgram();
    for (const [type, source] of [
      [gl.VERTEX_SHADER, vertex],
      [gl.FRAGMENT_SHADER, fragment],
    ]) {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS) && !gl.isContextLost())
        throw Error(gl.getShaderInfoLog(shader));
      gl.attachShader(program, shader);
    }
    gl.bindAttribLocation(program, 0, 'aP');
    gl.bindAttribLocation(program, 1, 'aN');
    if (vertex.includes('aS')) gl.bindAttribLocation(program, 2, 'aS');
    if (vertex.includes('aQ')) gl.bindAttribLocation(program, 0, 'aQ');
    gl.linkProgram(program);
    return {
      program,
      uniforms: new Proxy(
        {},
        { get: (cache, name) => (cache[name] ??= gl.getUniformLocation(program, name)) },
      ),
    };
  };
  try {
    renderer = {
      canvas,
      gl,
      build,
      ...Object.fromEntries(
        Object.entries(MODEL_SHADERS).map(([name, source]) => [name, build(source)]),
      ),
      width: 0,
      height: 0,
    };
  } catch (error) {
    if (gl.isContextLost()) return onRendererLost();
    console.warn('Modell ohne Grafikkarte: ' + error);
    return (renderer = null);
  }
  const quad = gl.createBuffer();
  renderer.quad = gl.createVertexArray();
  gl.bindVertexArray(renderer.quad);
  gl.bindBuffer(gl.ARRAY_BUFFER, quad);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  globalThis.grafik?.add('modell', canvas, gl);
  if (rendererAttempts) wakeModels(0); // it draws again: for all that are on the board
  canvas.addEventListener('webglcontextlost', () => {
    if (renderer && renderer.canvas === canvas) onRendererLost();
  });
  return renderer;
}
function growSurface(target, width, height) {
  // Two layers: solid things and glass. It only grows: with two models it would otherwise be
  // rebuilt for every image.
  if (target.width >= width && target.height >= height) return;
  const { gl } = target;
  width = Math.max(width, target.width);
  height = Math.max(height, target.height);
  target.canvas.width = target.width = width;
  target.canvas.height = target.height = height;
  for (const layer of target.layers || []) {
    gl.deleteTexture(layer.colors);
    gl.deleteTexture(layer.normals);
    gl.deleteRenderbuffer(layer.depth);
    gl.deleteFramebuffer(layer.framebuffer);
  }
  target.layers = [0, 1].map(() => {
    const framebuffer = gl.createFramebuffer(),
      addTexture = (format, index) => {
        const texture = gl.createTexture();
        gl.bindTexture(gl.TEXTURE_2D, texture);
        gl.texStorage2D(gl.TEXTURE_2D, 1, format, width, height);
        for (const [name, value] of [
          [gl.TEXTURE_MIN_FILTER, gl.NEAREST],
          [gl.TEXTURE_MAG_FILTER, gl.NEAREST],
        ])
          gl.texParameteri(gl.TEXTURE_2D, name, value);
        gl.framebufferTexture2D(
          gl.FRAMEBUFFER,
          gl.COLOR_ATTACHMENT0 + index,
          gl.TEXTURE_2D,
          texture,
          0,
        );
        return texture;
      };
    gl.bindFramebuffer(gl.FRAMEBUFFER, framebuffer);
    const colors = addTexture(gl.RGBA8, 0),
      normals = addTexture(gl.RGBA16F, 1),
      depth = gl.createRenderbuffer();
    gl.bindRenderbuffer(gl.RENDERBUFFER, depth);
    gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH24_STENCIL8, width, height);
    gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_STENCIL_ATTACHMENT, gl.RENDERBUFFER, depth);
    gl.drawBuffers([gl.COLOR_ATTACHMENT0, gl.COLOR_ATTACHMENT1]);
    return { framebuffer, colors, normals, depth };
  });
}
// If a model is gone from the board, it gives its memory back at once; with the last one the large
// image surfaces go too.
const boardObserver = new MutationObserver(records => {
  for (const record of records)
    for (const node of record.removedNodes) if (node.model) node.model.dispose();
  if (renderer && renderer.width > 1 && ![...drawings.children].some(element => element.model)) {
    renderer.width = renderer.height = 0;
    growSurface(renderer, 1, 1);
    meshCache.clear();
  }
});
const PART_COLORS = {
    mint: [0.247, 0.89, 0.8],
    gelb: [1, 0.7, 0.23],
    rot: [1, 0.36, 0.42],
    blau: [0.49, 0.74, 1],
    weiss: [0.87, 0.9, 0.93],
    grau: [0.62, 0.635, 0.65],
    grund: [0.52, 0.53, 0.545],
  },
  LINE_KINDS = new Set(['linie', 'pfeil', 'punkt']);
// A model is grey, and one colour says what it is about: yellow if there is one, otherwise the
// first. Whatever else is coloured only has a tone of it, unless the user asked for it for this
// part (gewollt). Paths and places on a surface are mint.
const accentOf = form =>
  form.akzent ||
  (form.teile.some(spec => spec.farbe === 'gelb')
    ? 'gelb'
    : (form.teile.find(spec => spec.farbe && spec.farbe !== 'weiss') || {}).farbe);
const partColor = (spec, form) => {
  if (globalThis.document?.documentElement.dataset.tafel === 'klassisch')
    return PART_COLORS[spec.farbe || form.farbe || 'mint'];
  const color =
    spec.farbe ||
    form.farbe ||
    (LINE_KINDS.has(spec.art) && (spec.eben || spec.art === 'punkt') ? 'mint' : '');
  return !color
    ? PART_COLORS[spec.art === 'flaeche' ? 'grund' : 'grau']
    : spec.farbe && !spec.gewollt && spec.farbe !== accentOf(form) && !LINE_KINDS.has(spec.art)
      ? PART_COLORS[color].map((value, channel) => value * 0.42 + PART_COLORS.grau[channel] * 0.58)
      : PART_COLORS[color];
};
// this large it fits into width by height
const fitScale = (model, width, height) =>
  Math.min(width / 2 / model.halfSize[0], height / 2 / model.halfSize[1]) * 0.975;
// Rows: right, up, towards the viewer.
const viewMatrix = (turn, tilt) => {
  const [cosTurn, sinTurn, cosTilt, sinTilt] = [
    Math.cos(turn),
    Math.sin(turn),
    Math.cos(tilt),
    Math.sin(tilt),
  ];
  return [
    [cosTurn, 0, sinTurn],
    [sinTilt * sinTurn, cosTilt, -sinTilt * cosTurn],
    [-cosTilt * sinTurn, sinTilt, cosTilt * cosTurn],
  ];
};
class Model {
  constructor(form) {
    this.form = form;
    this.cut = form.schnitt === 'halb' ? 1 : form.schnitt === 'viertel' ? 2 : 0;
    const specs = normalizeScale(form.teile);
    this.isOriginalScale = specs === form.teile;
    this.specs = specs;
    this.phase = {};
    this.runScale = 1;
    this.runShift = [0, 0, 0];
    this.markOpacity = 0; // markOpacity: how clearly the marks are seen
    this.parts = this.allParts = form.teile.map((spec, i) => {
      const mesh = meshFor(specs[i]),
        low = [...mesh.low],
        high = [...mesh.high];
      return {
        spec,
        mesh,
        low,
        high,
        number: i + 1,
        center: Vec.scale(Vec.add(low, high), 0.5),
        size: Vec.length(Vec.subtract(high, low)),
        color: partColor(spec, form),
        contourLines: specs[i].linien,
        isTrail: !!spec.eben && LINE_KINDS.has(spec.art) && spec.art !== 'punkt',
        isFlat: spec.art === 'punkt' || (!!spec.eben && LINE_KINDS.has(spec.art)),
        offset: [0, 0, 0],
        presence: 1,
        brightness: 1,
        targetBrightness: 1,
        isWhole: !this.cut || spec.ganz || LINE_KINDS.has(spec.art),
      };
    });
    const solids = this.parts.some(part => !part.isWhole)
        ? this.parts.filter(part => !part.isWhole)
        : this.parts,
      extent = (list, axis, pick) =>
        Math[pick](...list.map(part => part[pick === 'min' ? 'low' : 'high'][axis]));
    const volumeOf = part =>
      [0, 1, 2].reduce((product, axis) => product * (part.high[axis] - part.low[axis] + 1e-6), 1);
    // Where cut faces lie inside one another, the smaller one belongs to the front, whatever the
    // order in which Claude names the parts.
    [...this.parts]
      .sort((a, b) => volumeOf(b) - volumeOf(a) || a.number - b.number)
      .forEach((part, i) => {
        part.rank = i + 1;
      });
    // the cut lies here
    this.cutAt = [0, 1, 2].map(
      axis => (extent(solids, axis, 'min') + extent(solids, axis, 'max')) / 2,
    );
    if (form.zerlegt) {
      // The parts line up along the longest axis. If that gets too long, the hulls lie in a row of
      // their own above what is inside them; arrows would only point into nothing.
      const solidOnly = this.parts.filter(part => !LINE_KINDS.has(part.spec.art));
      if (solidOnly.length) this.parts = solidOnly;
      const spans = [0, 1, 2].map(
          axis => extent(this.parts, axis, 'max') - extent(this.parts, axis, 'min'),
        ),
        axis = spans.indexOf(Math.max(...spans)),
        gap = spans[axis] * 0.07,
        up = axis === 1 ? 0 : 1,
        [axisQ, axisR] = [0, 1, 2].filter(i => i !== axis),
        total = this.parts.reduce((sum, part) => sum + part.high[axis] - part.low[axis] + gap, 0);
      const isHull = part =>
        this.parts.some(
          other =>
            other !== part &&
            other.low[axis] < part.high[axis] &&
            other.high[axis] > part.low[axis] &&
            [axisQ, axisR].every(
              i => other.low[i] > part.low[i] + 1e-6 && other.high[i] < part.high[i] - 1e-6,
            ),
        );
      let rows = [this.parts];
      if (total > spans[axis] * 1.7)
        rows = [this.parts.filter(isHull), this.parts.filter(part => !isHull(part))].filter(
          list => list.length,
        );
      const extents = rows.map(row => [
        Math.min(...row.map(part => part.low[up])),
        Math.max(...row.map(part => part.high[up])),
      ]);
      for (const [index, row] of rows.entries()) {
        const width = row.reduce((sum, part) => sum + part.high[axis] - part.low[axis] + gap, -gap);
        let at = this.cutAt[axis] - width / 2;
        for (const part of [...row].sort(
          (a, b) => a.center[axis] - b.center[axis] || a.size - b.size,
        )) {
          part.offset[axis] = at - part.low[axis];
          at += part.high[axis] - part.low[axis] + gap;
          if (rows.length > 1 && !index)
            part.offset[up] = extents[1][1] - extents[0][0] + gap * 1.5;
        }
      }
    }
    const low = [0, 1, 2].map(axis =>
        Math.min(...this.parts.map(part => part.low[axis] + part.offset[axis])),
      ),
      high = [0, 1, 2].map(axis =>
        Math.max(...this.parts.map(part => part.high[axis] + part.offset[axis])),
      );
    // the centre when it is assembled
    this.assembledCenter = [0, 1, 2].map(
      axis => (extent(this.parts, axis, 'min') + extent(this.parts, axis, 'max')) / 2,
    );
    this.center = this.lookAt = Vec.scale(Vec.add(low, high), 0.5);
    this.zoom = 1;
    this.turn = (form.blick[0] * Math.PI) / 180;
    this.tilt = (form.blick[1] * Math.PI) / 180;
    this.radius = Vec.length(Vec.subtract(high, low)) / 2 || 1;
    const extentOver = turns => {
      let x = 1e-6,
        y = 1e-6;
      for (const turn of turns) {
        const rotation = viewMatrix(this.turn + turn, this.tilt);
        for (const part of this.parts)
          for (
            let i = 0, stride = 1 + 2 * Math.floor(part.mesh.points.length / 700);
            i < part.mesh.points.length;
            i += stride
          ) {
            const point = Vec.subtract(Vec.add(part.mesh.points[i], part.offset), this.center);
            x = Math.max(x, Math.abs(Vec.dot(rotation[0], point)));
            y = Math.max(y, Math.abs(Vec.dot(rotation[1], point)));
          }
      }
      return [x, y];
    };
    this.measureExtent = () => {
      // so large that it also fits while swinging; at the start it stands at more of an angle and
      // therefore a little further away
      this.halfSize = extentOver([-SWING, 0, SWING]);
      const startExtent = extentOver([-START_ANGLE, -START_ANGLE / 2]);
      this.startScale = Math.min(
        1,
        this.halfSize[0] / startExtent[0],
        this.halfSize[1] / startExtent[1],
      );
    };
    this.measureExtent();
    this.centerVertically = () => {
      // So far up or down that it stands in the middle of its box, for every turn around the
      // vertical.
      const cosTilt = Math.cos(this.tilt);
      if (cosTilt < 0.25) return this.measureExtent();
      let low = 1e9,
        high = -1e9;
      for (const turn of [-SWING, 0, SWING]) {
        const upwards = viewMatrix(this.turn + turn, this.tilt)[1];
        for (const part of this.parts)
          for (
            let i = 0, stride = 1 + 2 * Math.floor(part.mesh.points.length / 700);
            i < part.mesh.points.length;
            i += stride
          ) {
            const height = Vec.dot(
              upwards,
              Vec.subtract(Vec.add(part.mesh.points[i], part.offset), this.center),
            );
            low = Math.min(low, height);
            high = Math.max(high, height);
          }
      }
      const shift = [0, (low + high) / 2 / cosTilt, 0];
      this.center = this.lookAt = Vec.add(this.center, shift);
      this.assembledCenter = Vec.add(this.assembledCenter, shift);
      this.measureExtent();
    };
    this.turnScale = () => {
      const turnExtent = extentOver(Array.from({ length: 12 }, (_, i) => (i / 6) * Math.PI));
      return Math.min(1, this.halfSize[0] / turnExtent[0], this.halfSize[1] / turnExtent[1]);
    };
    this.drawOrder = [...this.parts].sort((a, b) => b.size - a.size);
  }
  // It runs: the plan (motion.py) says for every part what it turns around, how far it moves back
  // and forth and whom it follows. phase: how far every train is already.
  setMotion(motions) {
    const toScaled = this.specs.toScaled || (motion => motion),
      scale = this.specs.scale || 1,
      scaledAxis = axis => [toScaled(axis[0]), axis[1]];
    this.motions =
      motions &&
      motions.length === this.allParts.length &&
      motions.some(motion => motion) &&
      !(IS_PLAIN && this.cut)
        ? motions
        : null;
    this.stepLimits = {};
    this.frameNumber = (this.frameNumber || 0) + 1;
    this.allParts.forEach((part, i) => {
      const motion = this.motions && this.motions[i],
        spec = this.specs[i];
      if (!motion) {
        part.motion = null;
        return;
      }
      part.motion = {
        ...motion,
        ...Object.fromEntries(
          ['um', 'bahn', 'strich']
            .filter(name => motion[name])
            .map(name => [name, scaledAxis(motion[name])]),
        ),
        ...(motion.hin ? { hin: Vec.scale(motion.hin, scale) } : {}),
        ...(motion.schub
          ? {
              schub: [
                motion.schub[0],
                motion.schub[1],
                toScaled(motion.schub[2]),
                toScaled(motion.schub[3]),
              ],
            }
          : {}),
        ...(motion.stab
          ? {
              stab: [
                motion.stab[0],
                toScaled(motion.stab[1]),
                motion.stab[2],
                toScaled(motion.stab[3]),
              ],
            }
          : {}),
      };
      if (motion.je)
        part.motion.je = Array.from({ length: spec.mal || 1 }, (_, copy) => {
          if (!spec.um) return [Vec.add(part.motion.um[0], spec.schritt, copy), part.motion.um[1]];
          const pose = turnAbout(
            [spec.um[0], Vec.unit(Vec.subtract(spec.um[1], spec.um[0]))],
            (copy / spec.mal) * Math.PI * 2,
          );
          return [
            applyPose(pose, part.motion.um[0]),
            applyPose({ rotation: pose.rotation, shift: [0, 0, 0] }, part.motion.um[1]),
          ];
        });
      if (motion.fliesst) {
        const start = spec.punkte[0],
          axis = Vec.unit(Vec.subtract(spec.punkte.at(-1), start));
        part.mesh.lengths ??= part.mesh.points.map(point =>
          Vec.dot(Vec.subtract(point, start), axis),
        );
        part.pathLength =
          part.mesh.lengths.reduce((longest, value) => Math.max(longest, value), 0) || 1;
        part.markSpacing = clamp(
          9 * (spec.r || part.size * 0.1),
          this.radius * 0.1,
          Math.max(part.pathLength / 1.3, this.radius * 0.02),
        );
      }
      if (motion.strich)
        part.markWidth =
          Math.max(spec.r || 0, spec.r2 || 0, ...(spec.profil || []).map(point => point[1])) *
          0.045;
    });
    return !!this.motions;
  }
  poseOf(part, copy = 0) {
    const motion = part.motion;
    if (!motion || this.isAtRest) return null;
    if (!motion.je && part.poseFrame === this.frameNumber) return part.pose;
    const turned = this.phase[motion.zug] || 0;
    let pose = null;
    if (motion.um) {
      pose = turnAbout(
        motion.je ? motion.je[copy] : motion.um,
        motion.schwingt
          ? (motion.mitte || 0) + motion.schwingt * Math.sin(motion.w * turned + (motion.ab || 0))
          : motion.w * turned + (motion.rest || 0),
      );
      if (motion.bahn) pose = composePoses(pose, turnAbout(motion.bahn, motion.wb * turned));
    } else if (motion.hin)
      pose = {
        rotation: IDENTITY,
        shift: Vec.scale(motion.hin, Math.sin(motion.w * turned + motion.ab) - Math.sin(motion.ab)),
      };
    else if (motion.schub) {
      // The piston: so far that its rod always keeps the same length.
      const [direction, crank, crankPin, pistonPin] = motion.schub,
        relative = Vec.subtract(pistonPin, applyPose(this.poseOf(this.allParts[crank]), crankPin)),
        rodLength = Vec.length(Vec.subtract(pistonPin, crankPin)),
        along = Vec.dot(relative, direction);
      pose = {
        rotation: IDENTITY,
        shift: Vec.scale(
          direction,
          Math.sign(Vec.dot(Vec.subtract(pistonPin, crankPin), direction)) *
            Math.sqrt(
              Math.max(0, along * along - Vec.dot(relative, relative) + rodLength * rodLength),
            ) -
            along,
        ),
      };
    } else if (motion.stab) {
      // The rod: one end goes with the crank, the other with the piston.
      const [crank, crankPin, piston, pistonPin] = motion.stab,
        from = applyPose(this.poseOf(this.allParts[crank]), crankPin),
        rodAxis = Vec.unit(Vec.subtract(pistonPin, crankPin)),
        wantedAxis = Vec.unit(
          Vec.subtract(applyPose(this.poseOf(this.allParts[piston]), pistonPin), from),
        ),
        turnAxis = Vec.cross(rodAxis, wantedAxis),
        length = Vec.length(turnAxis),
        rotation =
          length < 1e-9
            ? IDENTITY
            : rotationMatrix(
                Vec.scale(turnAxis, 1 / length),
                Math.atan2(length, Vec.dot(rodAxis, wantedAxis)),
              );
      pose = {
        rotation,
        shift: Vec.subtract(from, [
          Vec.dot(rotation[0], crankPin),
          Vec.dot(rotation[1], crankPin),
          Vec.dot(rotation[2], crankPin),
        ]),
      };
    }
    if (motion.mit !== undefined) pose = composePoses(pose, this.poseOf(this.allParts[motion.mit]));
    if (!motion.je) {
      part.poseFrame = this.frameNumber;
      part.pose = pose;
    }
    return pose;
  }
  setPhase(phase) {
    this.phase = phase;
    this.frameNumber = (this.frameNumber || 0) + 1;
  }
  maxStep(train) {
    // At most this far it may go on per image: with half a tooth and more it would look as if it
    // ran backwards.
    return (this.stepLimits[train] ??= Math.min(
      0.5,
      ...this.allParts
        .filter(part => part.motion && part.motion.zug === train)
        .map(part =>
          part.motion.fliesst
            ? (0.42 * part.markSpacing) / (this.radius * 0.15 * Math.abs(part.motion.fliesst))
            : part.motion.um
              ? (0.42 * Math.PI * 2) /
                ((part.motion.z || 1) *
                  Math.max(
                    Math.abs(part.motion.w) * (part.motion.schwingt || 1),
                    Math.abs(part.motion.wb || 0),
                    1e-3,
                  ))
              : 0.5,
        ),
    ));
  }
  spaceWhileRunning() {
    // Does it need more space while running (blades that come around, planets on their orbits)? How
    // much smaller, and where the centre moves to.
    const rotation = viewMatrix(this.turn, this.tilt),
      phaseBefore = this.phase,
      low = [1e9, 1e9],
      high = [-1e9, -1e9],
      include = point => {
        const relative = Vec.subtract(point, this.center);
        for (const axis of [0, 1]) {
          const value = Vec.dot(rotation[axis], relative);
          low[axis] = Math.min(low[axis], value);
          high[axis] = Math.max(high[axis], value);
        }
      };
    const slowestOf = part =>
      Math.min(
        ...[part.motion.w, part.motion.wb].filter(speed => speed).map(Math.abs),
        part.motion.mit !== undefined
          ? slowestOf(this.allParts[part.motion.mit])
          : part.motion.schub
            ? slowestOf(this.allParts[part.motion.schub[1]])
            : part.motion.stab
              ? slowestOf(this.allParts[part.motion.stab[0]])
              : 1e9,
      );
    for (const part of this.parts) {
      const isMoving = part.motion && !part.motion.fliesst,
        stride = Math.max(1, Math.floor(part.mesh.points.length / 120)),
        fullTurn = isMoving ? (Math.PI * 2) / slowestOf(part) : 0,
        copies = isMoving && part.motion.je ? part.motion.je.length : 1;
      for (let step = 0; step < (isMoving ? 12 : 1); step++) {
        if (isMoving) this.setPhase({ [part.motion.zug]: (fullTurn * step) / 12 });
        for (let i = 0; i < part.mesh.points.length; i += stride)
          include(
            Vec.add(
              isMoving
                ? applyPose(
                    this.poseOf(part, Math.floor((i / part.mesh.points.length) * copies)),
                    part.mesh.points[i],
                  )
                : part.mesh.points[i],
              part.offset,
            ),
          );
      }
    }
    this.setPhase(phaseBefore);
    const growth = [0, 1].map(axis => Math.max(high[axis], -low[axis]) / this.halfSize[axis]);
    if (Math.max(...growth) < 1.01) return [1, [0, 0, 0]];
    const middle = [0, 1].map(axis => (low[axis] + high[axis]) / 2),
      shrink =
        Math.max(...[0, 1].map(axis => (high[axis] - low[axis]) / 2 / this.halfSize[axis])) * 1.03;
    return [
      Math.min(1, 1 / shrink),
      Vec.add(Vec.scale(rotation[0], middle[0]), rotation[1], middle[1]),
    ];
  }
  // This far beside its place: taken apart, or still on its way during a change.
  offsetOf(part) {
    const offset = Vec.scale(part.offset, this.openness ?? 1);
    return part.slide ? Vec.add(offset, part.slide) : offset;
  }
  // Where its name points to: on a wheel the point stands still, with the piston it moves along.
  pointedAt(part) {
    if (!part.motion || (!part.motion.folgt && !part.motion.zeigt)) return part.labelPoint;
    const offset = Vec.scale(part.offset, this.openness ?? 1),
      pose = this.poseOf(part);
    return part.spec.mal > 1 || (part.spec.art !== 'kugel' && part.spec.art !== 'ring')
      ? Vec.add(applyPose(pose, Vec.subtract(part.labelPoint, offset)), offset)
      : Vec.add(part.labelPoint, Vec.subtract(applyPose(pose, part.center), part.center));
  }
  uploadMeshes(target) {
    // Meshes to the graphics card, once per surface.
    if (this.uploadedTo === target) return;
    this.uploadedTo = target;
    const { gl } = target;
    for (const part of this.parts) {
      part.vao = gl.createVertexArray();
      gl.bindVertexArray(part.vao);
      part.buffers = [];
      part.lengthBuffer = null;
      const raw = (part.mesh.raw ??= [
        new Float32Array(part.mesh.points.flat()),
        new Float32Array(part.mesh.normals.flat()),
        new Uint32Array(part.mesh.indices),
      ]);
      for (const i of [0, 1]) {
        const buffer = gl.createBuffer();
        part.buffers.push(buffer);
        gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
        gl.bufferData(gl.ARRAY_BUFFER, raw[i], gl.STATIC_DRAW);
        gl.enableVertexAttribArray(i);
        gl.vertexAttribPointer(i, 3, gl.FLOAT, false, 0, 0);
      }
      const indexBuffer = gl.createBuffer();
      part.buffers.push(indexBuffer);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, indexBuffer);
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, raw[2], gl.STATIC_DRAW);
      if (!IS_PLAIN) this.uploadLengths(gl, part);
    }
  }
  uploadLengths(gl, part) {
    // The path length: only what flows needs it, but the attribute always has a buffer. Without it
    // the first model on Windows took the whole stage down.
    if (!part.lengthBuffer) {
      part.buffers.push((part.lengthBuffer = gl.createBuffer()));
      gl.bindBuffer(gl.ARRAY_BUFFER, part.lengthBuffer);
      gl.enableVertexAttribArray(2);
      gl.vertexAttribPointer(2, 1, gl.FLOAT, false, 0, 0);
    } else gl.bindBuffer(gl.ARRAY_BUFFER, part.lengthBuffer);
    part.hasLengths = !!part.mesh.lengths;
    gl.bufferData(
      gl.ARRAY_BUFFER,
      new Float32Array(part.mesh.lengths || part.mesh.points.length),
      gl.STATIC_DRAW,
    );
  }
  dispose() {
    const target = this.uploadedTo;
    if (!target || target !== renderer) return;
    for (const part of this.parts) {
      target.gl.deleteVertexArray(part.vao);
      part.buffers.forEach(buffer => target.gl.deleteBuffer(buffer));
    }
    this.uploadedTo = null;
  }
  draw(target, width, height, turn, seeThrough = this.seeThrough) {
    // seeThrough: parts that are transparent right now because they lie in front of what is
    // enlarged.
    const isGlassy = part =>
      !(this.solidParts && this.solidParts.has(part)) &&
      (!!part.spec.glas || (!!seeThrough && seeThrough.has(part)));
    // Draws into the shared surface; scale: pixels per unit. isUncut: a pipe in which something
    // flows is not cut open, otherwise the cut face would lie in front of the marks.
    const { gl } = target;
    growSurface(target, width, height);
    this.uploadMeshes(target);
    const rotation = (this.rotation = viewMatrix(turn, this.tilt)),
      scale = (this.pixelsPerUnit =
        fitScale(this, width, height) * (this.distanceScale ?? 1) * this.zoom * this.viewNow()[0]),
      projection = [(2 * scale) / width, (2 * scale) / height, 1 / (2.4 * this.radius)],
      columns = [0, 1, 2].flatMap(column => rotation.map(row => row[column])),
      hasGlass = this.drawOrder.some(isGlassy);
    const center = this.viewNow()[1],
      isUncut = part => part.isWhole || (!!part.motion && !!part.motion.fliesst),
      useProgram = (program, part) => {
        gl.useProgram(program.program);
        gl.uniformMatrix3fv(program.uniforms.uR, false, columns);
        gl.uniform3fv(program.uniforms.uM, center);
        gl.uniform3fv(program.uniforms.uK, projection);
        gl.uniform3fv(program.uniforms.uD, Vec.scale(rotation[2], -1));
        gl.uniform3fv(program.uniforms.uZ, this.cutAt);
        gl.uniform1i(program.uniforms.uSchnitt, isUncut(part) ? 0 : this.cut);
        gl.uniform3fv(program.uniforms.uC, part.center);
        gl.uniform3fv(program.uniforms.uO, this.offsetOf(part));
        gl.uniform1f(program.uniforms.uS, part.isTrail ? 1 : Math.max(part.presence, 1e-3));
        gl.uniform4f(program.uniforms.uFarbe, ...part.color, part.brightness);
        gl.uniform1f(program.uniforms.uTeil, part.number);
        gl.uniform1f(program.uniforms.uRang, part.rank);
      };
    const uniforms = target.body.uniforms,
      isRunning = !!this.motions && !this.isAtRest;
    let currentPose;
    const setPose = (pose, part) => {
      if (IS_PLAIN) {
        // The shaders of v8 know no pose of their own: it is put into turn and offset (the same
        // calculation, only earlier).
        if (!pose) return;
        const size = part.isTrail ? 1 : Math.max(part.presence, 1e-3),
          shift = Vec.add(
            Vec.add(Vec.scale(Vec.subtract(pose.shift, part.center), size), part.center),
            Vec.subtract(this.offsetOf(part), center),
          ),
          combined = rotation.map(row =>
            [0, 1, 2].map(
              axis =>
                row[0] * pose.rotation[0][axis] +
                row[1] * pose.rotation[1][axis] +
                row[2] * pose.rotation[2][axis],
            ),
          );
        gl.uniformMatrix3fv(
          uniforms.uR,
          false,
          [0, 1, 2].flatMap(column => combined.map(row => row[column])),
        );
        gl.uniform3fv(uniforms.uC, [0, 0, 0]);
        gl.uniform3fv(uniforms.uM, [0, 0, 0]);
        gl.uniform3fv(
          uniforms.uO,
          [0, 1, 2].map(
            axis =>
              pose.rotation[0][axis] * shift[0] +
              pose.rotation[1][axis] * shift[1] +
              pose.rotation[2][axis] * shift[2],
          ),
        );
        return;
      }
      if (pose === currentPose) return;
      currentPose = pose;
      gl.uniformMatrix3fv(
        uniforms.uB,
        false,
        pose
          ? [
              pose.rotation[0][0],
              pose.rotation[1][0],
              pose.rotation[2][0],
              pose.rotation[0][1],
              pose.rotation[1][1],
              pose.rotation[2][1],
              pose.rotation[0][2],
              pose.rotation[1][2],
              pose.rotation[2][2],
            ]
          : [1, 0, 0, 0, 1, 0, 0, 0, 1],
      );
      gl.uniform3fv(uniforms.uV, pose ? pose.shift : [0, 0, 0]);
    };
    const setMarkAxis = ([pivot, axis]) => {
      gl.uniform3fv(uniforms.uSp, pivot);
      gl.uniform3fv(uniforms.uSu, axis);
      gl.uniform3fv(uniforms.uSx, Vec.perpendiculars(axis)[0]);
    };
    // Several wheels: each around its own axis.
    const drawMesh = part => {
      const copies = isRunning && part.motion && part.motion.je ? part.motion.je.length : 1,
        count = part.mesh.indices.length / copies;
      for (let copy = 0; copy < copies; copy++) {
        if (copies > 1 && part.motion.strich && !IS_PLAIN) setMarkAxis(part.motion.je[copy]);
        setPose(isRunning ? this.poseOf(part, copy) : null, part);
        gl.drawElements(
          gl.TRIANGLES,
          part.isTrail && part.presence < 1 ? Math.floor((count / 3) * part.presence) * 3 : count,
          gl.UNSIGNED_INT,
          copy * count * 4,
        );
      }
    };
    const setMarks = part => {
      if (IS_PLAIN) return;
      if (part.contourLines) {
        gl.uniform4f(uniforms.uMarke, 3, part.contourLines[0], part.contourLines[1], 0.5);
        return;
      }
      if (part.isFlat && !(isRunning && part.motion && part.motion.fliesst)) {
        gl.uniform4f(uniforms.uMarke, 4, 1, 0, 1);
        return;
      }
      const motion = isRunning && this.markOpacity > 0.01 ? part.motion : null;
      if (!motion || (!motion.strich && !motion.fliesst)) {
        gl.uniform4f(uniforms.uMarke, 0, 1, 0, 0);
        return;
      }
      if (motion.fliesst) {
        if (!part.hasLengths) this.uploadLengths(gl, part);
        gl.uniform4f(
          uniforms.uMarke,
          2,
          part.markSpacing * Math.sign(motion.fliesst),
          (((this.phase[motion.zug] || 0) * Math.abs(motion.fliesst) * this.radius * 0.15) /
            part.markSpacing) %
            1,
          this.markOpacity,
        );
        return;
      }
      gl.uniform4f(
        uniforms.uMarke,
        1,
        Math.max(part.markWidth, (0.9 * this.lineWidth) / scale),
        0,
        this.markOpacity,
      );
      setMarkAxis(motion.strich);
    };
    gl.viewport(0, 0, width, height);
    gl.disable(gl.BLEND);
    for (const [index, layer] of target.layers.entries()) {
      if (index && !hasGlass) break;
      gl.bindFramebuffer(gl.FRAMEBUFFER, layer.framebuffer);
      gl.depthMask(true);
      gl.colorMask(true, true, true, true);
      gl.stencilMask(255);
      gl.clearBufferfv(gl.COLOR, 0, [0, 0, 0, 0]);
      gl.clearBufferfv(gl.COLOR, 1, [0, 0, 0, 0]);
      gl.clearBufferfi(gl.DEPTH_STENCIL, 0, 1, 0);
      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.LEQUAL);
      for (const part of this.drawOrder) {
        if (isGlassy(part) !== !!index || part.presence < 0.01) continue;
        useProgram(target.body, part);
        gl.uniform1i(target.body.uniforms.uZaehlt, 0);
        gl.bindVertexArray(part.vao);
        setMarks(part);
        gl.enable(gl.CULL_FACE);
        gl.cullFace(gl.BACK);
        drawMesh(part);
        gl.disable(gl.CULL_FACE);
        // the cut face: where more back sides than front sides lie behind the cut, the cut is
        // inside the solid
        if (isUncut(part)) continue;
        gl.uniform1i(target.body.uniforms.uZaehlt, 1);
        gl.disable(gl.DEPTH_TEST);
        gl.depthMask(false);
        gl.colorMask(false, false, false, false);
        gl.enable(gl.STENCIL_TEST);
        gl.stencilFunc(gl.ALWAYS, 0, 255);
        gl.stencilOpSeparate(gl.BACK, gl.KEEP, gl.KEEP, gl.INCR_WRAP);
        gl.stencilOpSeparate(gl.FRONT, gl.KEEP, gl.KEEP, gl.DECR_WRAP);
        drawMesh(part);
        useProgram(target.caps, part);
        gl.bindVertexArray(target.quad);
        gl.enable(gl.DEPTH_TEST);
        gl.depthMask(true);
        gl.colorMask(true, true, true, true);
        gl.stencilFunc(gl.NOTEQUAL, 0, 255);
        gl.stencilOp(gl.KEEP, gl.ZERO, gl.ZERO);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
        gl.disable(gl.STENCIL_TEST);
      }
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.disable(gl.DEPTH_TEST);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    const isBright = document.documentElement.dataset.tafel === 'hell',
      lightProgram =
        IS_PLAIN && isBright
          ? (target.brightLight ??= target.build(lightShader(false, true)))
          : target.light;
    gl.useProgram(lightProgram.program);
    gl.bindVertexArray(target.quad);
    gl.uniform1f(lightProgram.uniforms.uFein, Math.max(1, Math.round(this.lineWidth)));
    gl.uniform1f(lightProgram.uniforms.uTief, scale / this.lineWidth / 3);
    if (!IS_PLAIN) gl.uniform1f(lightProgram.uniforms.uHell, isBright ? 1 : 0);
    for (const [index, layer] of target.layers.entries()) {
      if (index && !hasGlass) break;
      [layer.colors, layer.normals, target.layers[0].normals].forEach((texture, i) => {
        gl.activeTexture(gl.TEXTURE0 + i);
        gl.bindTexture(gl.TEXTURE_2D, texture);
      });
      ['uA', 'uB', 'uVorn'].forEach((name, i) => gl.uniform1i(lightProgram.uniforms[name], i));
      gl.uniform1f(lightProgram.uniforms.uGlas, index);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    }
  }
  // Fast enough to be computed even without a graphics card.
  isLightweight() {
    return this.parts.reduce((sum, part) => sum + part.mesh.indices.length, 0) < 200000;
  }
  findBestTurn(target) {
    runToEnd(this.tryTurns(target));
  }
  *tryTurns(target) {
    // Claude usually does not say from where one looks: look at a few turns and take the one in
    // which the fewest parts are hidden.
    const firstTurn = this.turn;
    let best = Infinity,
      bestTurn = firstTurn;
    for (const delta of [0, -0.22, 0.22, -0.42, 0.42, 0.9]) {
      this.turn = firstTurn + delta;
      yield* this.computeLabelPoints(target);
      const hiddenCount = this.parts.filter(part => part.isHidden).length + Math.abs(delta) * 0.4;
      if (hiddenCount < best) {
        best = hiddenCount;
        bestTurn = this.turn;
      }
      if (hiddenCount <= Math.abs(delta) * 0.4 && !delta) break;
    }
    this.turn = bestTurn;
    yield* this.computeLabelPoints(target);
  }
  findLabelPoints(target) {
    runToEnd(this.computeLabelPoints(target));
  }
  *computeLabelPoints(target) {
    // (target null: computed instead of drawn) Where does the name of a part point to? To a point
    // that is really seen, if possible in the middle of its visible piece and not right next to
    // another part.
    const width = target ? 260 : 200,
      height = clamp(Math.round((width * this.halfSize[1]) / this.halfSize[0]), 40, 400),
      gl = target && target.gl;
    this.lineWidth = 1;
    let raw = null;
    if (target) {
      this.isAtRest = true;
      this.draw(target, width, height, this.turn);
      this.isAtRest = false;
    } else {
      const raster = yield* this.rasterize(width, height, this.turn);
      this.rotation = raster.rotation;
      this.pixelsPerUnit = raster.scale;
      raw = raster.layers;
    }
    const hasGlass = this.drawOrder.some(
        part => part.spec.glas || (this.seeThrough && this.seeThrough.has(part)),
      ),
      layers = [],
      slots = this.allParts.length + 1;
    for (const index of hasGlass ? [0, 1] : [0]) {
      let pixels = raw && raw[index];
      if (target) {
        pixels = new Float32Array(width * height * 4);
        gl.bindFramebuffer(gl.FRAMEBUFFER, target.layers[index].framebuffer);
        gl.readBuffer(gl.COLOR_ATTACHMENT1);
        gl.readPixels(0, 0, width, height, gl.RGBA, gl.FLOAT, pixels);
      }
      const numbers = new Int16Array(width * height),
        depths = new Int16Array(width * height),
        front = layers[0];
      // depths: this far it is from this pixel to the edge of the part
      for (let i = 0; i < numbers.length; i++) numbers[i] = Math.floor(pixels[i * 4 + 3]);
      for (let y = 1; y < height - 1; y++)
        for (let x = 1; x < width - 1; x++) {
          const i = y * width + x,
            number = numbers[i];
          if (number)
            depths[i] =
              1 +
              Math.min(
                numbers[i - 1] === number ? depths[i - 1] : 0,
                numbers[i - width] === number ? depths[i - width] : 0,
              );
        }
      for (let y = height - 2; y > 0; y--)
        for (let x = width - 2; x > 0; x--) {
          const i = y * width + x,
            number = numbers[i];
          if (number)
            depths[i] = Math.min(
              depths[i],
              1 +
                Math.min(
                  numbers[i + 1] === number ? depths[i + 1] : 0,
                  numbers[i + width] === number ? depths[i + width] : 0,
                ),
            );
        }
      layers.push({ pixels, numbers, depths, isFree: i => !front || !front.numbers[i] });
      yield; // isFree: nothing else is seen through the glass here
    }
    if (target) gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    // Counted per part: all its pixels (0) and the thick ones that are not at the edge (1); how
    // many, where on average, how many of them are free and how deep it is at most.
    const newCounts = () => [new Float64Array(slots), new Float64Array(slots)],
      pixelCount = newCounts(),
      sumX = newCounts(),
      sumY = newCounts(),
      freeCount = newCounts(),
      deepest = newCounts(),
      deepestFree = newCounts(),
      forEachPixel = visit => {
        for (const layer of layers)
          for (let y = 1; y < height - 1; y++)
            for (let x = 1; x < width - 1; x++) {
              const i = y * width + x,
                number = layer.numbers[i];
              if (number) visit(layer, i, number, x, y, layer.depths[i]);
            }
      };
    forEachPixel((layer, i, number, x, y, depth) => {
      const isFree = layer.isFree(i);
      for (let kind = 0; kind < (depth > 1 ? 2 : 1); kind++) {
        pixelCount[kind][number]++;
        sumX[kind][number] += x;
        sumY[kind][number] += y;
        if (depth > deepest[kind][number]) deepest[kind][number] = depth;
        if (isFree) {
          freeCount[kind][number]++;
          if (depth > deepestFree[kind][number]) deepestFree[kind][number] = depth;
        }
      }
    });
    yield;
    const searches = [],
      surfaces = this.parts.filter(part => part.spec.art === 'flaeche');
    for (const part of this.parts) {
      // A pointer is often only two pixels wide: then all count.
      const number = part.number,
        kind = pixelCount[1][number] > 5 || pixelCount[0][number] < 12 ? 1 : 0,
        pixelTotal = pixelCount[kind][number];
      part.isHidden = pixelTotal < 6;
      if (!pixelTotal || (part.isHidden && part.spec.art === 'ring')) {
        // A thin orbit: somewhere on it, never into its empty middle.
        const direction = Vec.add(
          this.rotation[2],
          this.rotation[0],
          ((part.number % 3) - 1) * 0.9,
        );
        part.labelPoint = Vec.add(
          part.spec.art === 'ring'
            ? part.mesh.points.reduce((best, point) =>
                Vec.dot(point, direction) > Vec.dot(best, direction) ? point : best,
              )
            : part.center,
          part.offset,
        );
        part.isHidden &&= part.spec.art !== 'ring';
        continue;
      }
      const onlyFree = freeCount[kind][number] > 20,
        depth = (onlyFree ? deepestFree : deepest)[kind][number];
      // On glass right onto the largest empty spot: otherwise it would point at what is inside.
      searches[number] = {
        part,
        isThick: kind,
        onlyFree,
        wantedDepth: part.spec.glas ? depth : 0.7 * Math.min(12, depth),
        meanX: sumX[kind][number] / pixelTotal,
        meanY: sumY[kind][number] / pixelTotal,
        best: Infinity,
        i: -1,
        layer: null,
        edges:
          surfaces.length > 1 && part.spec.art === 'flaeche'
            ? [
                [0, 1],
                [-1, 0],
                [1, 0],
                [0, -1],
              ].map(direction => ({ direction, best: -Infinity, i: -1 }))
            : null,
      };
    }
    forEachPixel((layer, i, number, x, y, depth) => {
      const search = searches[number];
      if (!search || (search.isThick && depth < 2)) return;
      if (search.edges && depth > 2)
        for (const edge of search.edges) {
          const along = x * edge.direction[0] + y * edge.direction[1];
          if (along > edge.best) {
            edge.best = along;
            edge.i = i;
          }
        }
      if (depth < search.wantedDepth || (search.onlyFree && !layer.isFree(i))) return;
      const distance = Math.hypot(x - search.meanX, y - search.meanY);
      if (distance < search.best) {
        search.best = distance;
        search.i = i;
        search.layer = layer;
      }
    });
    const toXY = i => [i % width, Math.floor(i / width)],
      taken = [];
    for (const search of searches)
      if (search && search.layer) {
        // If there are several surfaces, the name points to their edge, each to another side: so
        // one sees which is which.
        if (search.edges) {
          const clearance = edge =>
              Math.min(
                width,
                ...taken.map(other =>
                  Math.hypot(...Vec.subtract([...toXY(edge.i), 0], [...other, 0])),
                ),
              ),
            edge = search.edges
              .filter(edge => edge.i >= 0)
              .reduce(
                (best, edge) => (!best || clearance(edge) > 1.3 * clearance(best) ? edge : best),
                null,
              );
          if (edge) {
            search.i = edge.i;
            taken.push(toXY(edge.i));
          }
        }
        const [x, y] = toXY(search.i),
          inView = [
            (x + 0.5 - width / 2) / this.pixelsPerUnit,
            (y + 0.5 - height / 2) / this.pixelsPerUnit,
            search.layer.pixels[search.i * 4 + 2],
          ];
        search.part.labelPoint = [0, 1, 2].map(
          axis =>
            this.rotation[0][axis] * inView[0] +
            this.rotation[1][axis] * inView[1] +
            this.rotation[2][axis] * inView[2] +
            this.lookAt[axis],
        );
      }
  }
  // Its name stands above it: a path is named in its middle.
  topOf(part) {
    return part.isTrail
      ? part.mesh.points[Math.floor(part.spec.punkte.length / 2) * 9]
      : part.spec.art === 'flaeche'
        ? Vec.subtract(part.labelPoint, part.offset)
        : [part.center[0], part.high[1], part.center[2]];
  }
  closeUp(target, numbers, turn = this.turn) {
    // From close up: what belongs to it, how close, and what lies in front of it? This does not
    // change the picture yet.
    const boxOf = part => [part.low, part.high].map(corner => Vec.add(corner, part.offset)),
      targets = this.parts.filter(part => numbers.includes(part.number));
    if (!targets.length) return null;
    const [low, high] = ['min', 'max'].map((pick, i) =>
        [0, 1, 2].map(axis => Math[pick](...targets.map(part => boxOf(part)[i][axis]))),
      ),
      margin = Vec.length(Vec.subtract(high, low)) * 0.06;
    const isInside = part => {
      const [partLow, partHigh] = boxOf(part);
      return (
        [0, 1, 2].reduce(
          (product, axis) =>
            (product *
              Math.max(
                0,
                Math.min(partHigh[axis], high[axis] + margin) -
                  Math.max(partLow[axis], low[axis] - margin) +
                  1e-6,
              )) /
            (partHigh[axis] - partLow[axis] + 1e-6),
          1,
        ) > 0.5
      );
    };
    const included = new Set(this.parts.filter(part => targets.includes(part) || isInside(part)));
    // What is it inside of? Nozzles without their combustion chamber would float in nothing: the
    // smallest part around it stays visible if it is not much larger.
    const volumeOf = (from, to) =>
        [0, 1, 2].reduce((product, axis) => product * Math.max(to[axis] - from[axis], 0), 1),
      ownVolume = volumeOf(low, high),
      host = this.parts
        .filter(part => {
          if (included.has(part) || !part.spec.text || part.spec.art === 'flaeche') return false;
          const [low2, high2] = boxOf(part);
          return (
            ownVolume > volumeOf(low2, high2) * 0.15 &&
            volumeOf(
              low2.map((value, axis) => Math.max(value, low[axis])),
              high2.map((value, axis) => Math.min(value, high[axis])),
            ) >
              ownVolume * 0.3
          );
        })
        .sort((a, width) => volumeOf(...boxOf(a)) - volumeOf(...boxOf(width)))[0];
    // A place on a surface: one wants to see it in the landscape, not only the dot. The surface
    // stays, also what lies on it, and the picture shows a good quarter of it.
    const surfaces = targets.some(part => part.spec.art === 'flaeche')
      ? []
      : this.parts.filter(part => part.spec.art === 'flaeche');
    for (const part of surfaces) included.add(part);
    const center = Vec.scale(Vec.add(low, high), 0.5),
      rotation = viewMatrix(turn, this.tilt),
      half = surfaces.length ? this.halfSize.map(value => value * 0.27) : [1e-6, 1e-6];
    for (const part of targets)
      for (let i = 0; i < part.mesh.points.length; i += 3) {
        const relative = Vec.subtract(Vec.add(part.mesh.points[i], part.offset), center);
        for (const axis of [0, 1])
          half[axis] = Math.max(half[axis], Math.abs(Vec.dot(rotation[axis], relative)));
      }
    const zoom = clamp(
        Math.min(this.halfSize[0] / half[0], this.halfSize[1] / half[1]) * 0.72,
        1,
        7,
      ),
      seeThrough = new Set(),
      current = [this.lookAt, this.zoom, this.seeThrough, this.lineWidth, this.distanceScale],
      labelsBefore = this.parts.map(part => [part.labelPoint, part.isHidden]);
    // Who hides it? Draw only the target, then everything, and compare; what lies in front becomes
    // glass, and behind that it looks again.
    const width = 200,
      height = clamp(Math.round((width * this.halfSize[1]) / this.halfSize[0]), 40, 320),
      presence = this.parts.map(part => part.presence),
      { gl } = target,
      readNumbers = () => {
        this.isAtRest = true;
        this.draw(target, width, height, turn, seeThrough);
        this.isAtRest = false;
        const pixels = new Float32Array(width * height * 4);
        gl.bindFramebuffer(gl.FRAMEBUFFER, target.layers[0].framebuffer);
        gl.readBuffer(gl.COLOR_ATTACHMENT1);
        gl.readPixels(0, 0, width, height, gl.RGBA, gl.FLOAT, pixels);
        gl.bindFramebuffer(gl.FRAMEBUFFER, null);
        return Array.from({ length: width * height }, (_, i) => Math.floor(pixels[i * 4 + 3]));
      };
    this.lookAt = center;
    this.zoom = zoom;
    this.distanceScale = 1;
    this.lineWidth = 1;
    // a target made of glass (a lens) has a surface here as well: otherwise one would never find
    // what lies in front of it
    this.solidParts = included;
    for (const part of this.parts) part.presence = included.has(part) ? 1 : 0;
    const targetPixels = readNumbers()
      .map((number, i) => (number ? i : -1))
      .filter(i => i >= 0);
    this.parts.forEach(part => {
      part.presence = 1;
    });
    for (let round = 0; round < 5 && targetPixels.length; round++) {
      const inFront = new Map(),
        image = readNumbers();
      for (const i of targetPixels) {
        const number = image[i];
        if (number) inFront.set(number, (inFront.get(number) || 0) + 1);
      }
      const added = this.parts.filter(
        part =>
          !included.has(part) &&
          !seeThrough.has(part) &&
          !part.spec.glas &&
          (inFront.get(part.number) || 0) > targetPixels.length * 0.04,
      );
      if (!added.length) break;
      for (const part of added) seeThrough.add(part);
    }
    this.solidParts = null;
    this.seeThrough = seeThrough;
    this.findLabelPoints(target);
    const labelPoints = this.parts.map(part => [part.labelPoint, part.isHidden]);
    this.parts.forEach((part, i) => {
      part.presence = presence[i];
      [part.labelPoint, part.isHidden] = labelsBefore[i];
    });
    [this.lookAt, this.zoom, this.seeThrough, this.lineWidth, this.distanceScale] = current;
    // Names of what lies beside the picture would stand at the edge without their part.
    const isClose = part => {
      const relative = Vec.subtract(Vec.add(this.topOf(part), part.offset), center);
      return [0, 1].every(
        axis => Math.abs(Vec.dot(rotation[axis], relative)) * zoom < this.halfSize[axis] * 0.95,
      );
    };
    return {
      center,
      zoom,
      seeThrough,
      host: surfaces.length ? undefined : host,
      labelPoints,
      included: surfaces.length ? new Set(this.parts) : included,
      ...(surfaces.length
        ? {
            visibility: this.parts.map(part =>
              surfaces.includes(part) || targets.includes(part) || isClose(part) ? 1 : 0,
            ),
          }
        : {}),
    };
  }
  // Scale and centre while running; from close up (runShare 0) what the zoom says counts.
  viewNow() {
    const share = this.isAtRest ? 0 : (this.runShare ?? 1);
    return [
      1 + (this.runScale - 1) * share,
      share ? Vec.add(this.lookAt, this.runShift, share) : this.lookAt,
    ];
  }
  project(point, turn) {
    const rotation = viewMatrix(turn, this.tilt),
      relative = Vec.subtract(point, this.viewNow()[1]);
    return [Vec.dot(rotation[0], relative), -Vec.dot(rotation[1], relative)];
  }
  // Without a graphics card: the same two passes, computed. A still image; moving it would be too
  // slow. The thread belongs to the whole stage: both stop after every small piece (yield).
  *rasterize(width, height, turn, seeThrough = this.seeThrough) {
    // Per pixel direction, depth and part (like uB), solid things and glass apart, the rows from
    // bottom to top.
    const rotation = viewMatrix(turn, this.tilt),
      scale = fitScale(this, width, height) * (this.distanceScale ?? 1) * this.zoom,
      layers = [0, 1].map(() => new Float32Array(width * height * 4)),
      cut = this.cut,
      rowFrom = new Int32Array(height).fill(width),
      rowTo = new Int32Array(height).fill(-1);
    for (const part of this.parts) {
      const { points, normals, indices } = part.mesh,
        count = points.length,
        projected = new Float32Array(count * 5),
        offset = Vec.subtract(part.offset, this.lookAt),
        isCut = !part.isWhole && cut > 0,
        capNormal = cut === 1 ? [0, 0, 1] : [0, 1, 0];
      for (let i = 0; i < count; i++) {
        const point = points[i],
          normal = normals[i],
          x = point[0] + offset[0],
          y = point[1] + offset[1],
          z = point[2] + offset[2];
        projected[i * 5] =
          width / 2 + (rotation[0][0] * x + rotation[0][1] * y + rotation[0][2] * z) * scale;
        projected[i * 5 + 1] =
          height / 2 + (rotation[1][0] * x + rotation[1][1] * y + rotation[1][2] * z) * scale;
        projected[i * 5 + 2] = rotation[2][0] * x + rotation[2][1] * y + rotation[2][2] * z;
        projected[i * 5 + 3] =
          rotation[0][0] * normal[0] + rotation[0][1] * normal[1] + rotation[0][2] * normal[2];
        projected[i * 5 + 4] =
          rotation[1][0] * normal[0] + rotation[1][1] * normal[1] + rotation[1][2] * normal[2];
      }
      const job = {
        points,
        indices,
        projected,
        pixels: layers[part.spec.glas || (seeThrough && seeThrough.has(part)) ? 1 : 0],
        width,
        height,
        rowFrom,
        rowTo,
        number: part.number,
        isFlat: part.isFlat,
        contourLines: part.contourLines,
        isCut,
        cut,
        cutAt: this.cutAt,
        capNormal: [Vec.dot(rotation[0], capNormal), Vec.dot(rotation[1], capNormal)],
      };
      yield;
      for (let j = 0; j < indices.length; j += 240) {
        rasterTriangles(job, j, Math.min(j + 240, indices.length));
        yield;
      }
    }
    return { layers, rotation, scale, rowFrom, rowTo };
  }
  *render(ctx, width, height, edgeWidth, strength = 1) {
    // The second pass: light and edges as in the shader (lightShader). edgeWidth: an edge is this
    // many pixels wide; strength: how clear.
    const { layers, scale, rowFrom, rowTo } = yield* this.rasterize(width, height, this.turn),
      image = ctx.createImageData(width, height),
      hasGlass = this.parts.some(part => part.spec.glas),
      normalsZ = layers.map(() => new Float32Array(width * height));
    const job = {
      layers: hasGlass ? layers : [layers[0]],
      width,
      height,
      edgeWidth,
      strength,
      normalsZ,
      output: image.data,
      depthScale: scale / edgeWidth / 3,
      rowFrom,
      rowTo,
      onBright: document.documentElement.dataset.tafel === 'hell',
      colors: [
        null,
        ...this.allParts.map(part => [
          ...part.color,
          ramp(0.04, 0.25, Math.max(...part.color) - Math.min(...part.color)),
          part.brightness,
        ]),
      ],
    };
    for (let y = 0; y < height; y += 32) {
      computeNormals(job, y, Math.min(y + 32, height));
      yield;
    }
    for (let y = 0; y < height; y += 8) {
      shadeRows(job, y, Math.min(y + 8, height));
      yield;
    }
    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    canvas.getContext('2d').putImageData(image, 0, 0);
    return canvas;
  }
  startStill(ctx, targetWidth, targetHeight) {
    // First coarse, then fine: computed at twice the size and scaled down. Both in small pieces,
    // everything else on the stage goes on meanwhile.
    const number = (this.stillNumber = (this.stillNumber || 0) + 1);
    return runInSlices(
      this.renderStill(ctx, targetWidth, targetHeight),
      () => this.stillNumber === number && ctx.canvas?.isConnected !== false,
    );
  }
  *renderStill(ctx, targetWidth, targetHeight) {
    // when it is coarse a line is as wide as four: then it is paler
    const oversampling = Math.min(2, Math.sqrt(9e5 / (targetWidth * targetHeight)));
    for (const scale of [
      Math.min(oversampling / 2, Math.sqrt(4e4 / (targetWidth * targetHeight))),
      oversampling,
    ]) {
      const canvas = yield* this.render(
        ctx,
        Math.max(2, Math.round(targetWidth * scale)),
        Math.max(2, Math.round(targetHeight * scale)),
        Math.max(
          1,
          Math.round(((this.lineWidth || 1) * targetWidth * scale) / this.stillWidth || 1),
        ),
        scale < oversampling ? 0.45 : 1,
      );
      ctx.clearRect(0, 0, targetWidth, targetHeight);
      ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(canvas, 0, 0, targetWidth, targetHeight);
    }
  }
}
const ramp = (from, to, x) => {
  const share = clamp((x - from) / (to - from), 0, 1);
  return share * share * (3 - 2 * share);
};
const runToEnd = generator => {
  for (;;) {
    const result = generator.next();
    if (result.done) return result.value;
  }
};
const pendingWork = new Set(),
  SLICE_MS = 9; // what is still being computed in pieces: a photo waits for it (buehne.js, fertig)
function runInSlices(generator, isCurrent) {
  // As much at once as possible without dropping an image. false: it no longer counts, another one
  // has been ordered meanwhile.
  const work = new Promise((resolve, reject) => {
    const next = () => {
      try {
        if (!isCurrent()) return resolve(false);
        const deadline = performance.now() + SLICE_MS;
        let result;
        do result = generator.next();
        while (!result.done && performance.now() < deadline);
        if (result.done) resolve(true);
        else setTimeout(next, 0);
      } catch (error) {
        reject(error);
      }
    };
    next();
  }).finally(() => pendingWork.delete(work));
  pendingWork.add(work);
  work.catch(error => console.warn('Zeichnung ohne Grafikkarte: ' + error));
  return work;
}
// The meshes of a model, one after the other.
function* prebuildMeshes(specs) {
  for (const spec of normalizeScale(specs)) {
    meshFor(spec);
    yield;
  }
}
function rasterTriangles(job, from, to) {
  // One triangle after the other, every row only from edge to edge.
  const { points, indices, projected, pixels, width, height, contourLines, isCut, cut, cutAt } =
    job;
  for (let j = from; j < to; j += 3) {
    const cornerA = indices[j],
      cornerB = indices[j + 1],
      cornerC = indices[j + 2],
      x0 = projected[cornerA * 5],
      y0 = projected[cornerA * 5 + 1],
      x1 = projected[cornerB * 5] - x0,
      y1 = projected[cornerB * 5 + 1] - y0,
      x2 = projected[cornerC * 5] - x0,
      y2 = projected[cornerC * 5 + 1] - y0,
      area = x1 * y2 - x2 * y1;
    if (!(Math.abs(area) > 1e-9) || (area < 0 && !isCut)) continue;
    const fromX = Math.max(0, Math.ceil(x0 + Math.min(0, x1, x2) - 0.5)),
      toX = Math.min(width - 1, Math.floor(x0 + Math.max(0, x1, x2) - 0.5)),
      fromY = Math.max(0, Math.ceil(y0 + Math.min(0, y1, y2) - 0.5)),
      toY = Math.min(height - 1, Math.floor(y0 + Math.max(0, y1, y2) - 0.5));
    if (fromX > toX || fromY > toY) continue;
    const pointA = points[cornerA],
      pointB = points[cornerB],
      pointC = points[cornerC],
      contour0 = contourLines ? (pointA[1] - contourLines[1]) / contourLines[0] : 0,
      contour1 = contourLines ? (pointB[1] - pointA[1]) / contourLines[0] : 0,
      contour2 = contourLines ? (pointC[1] - pointA[1]) / contourLines[0] : 0,
      steepness = contourLines
        ? Math.max(
            1e-5,
            (Math.abs(contour1 * y2 - contour2 * y1) + Math.abs(contour2 * x1 - contour1 * x2)) /
              Math.abs(area),
          )
        : 1; // contour lines
    const z0 = projected[cornerA * 5 + 2],
      z1 = projected[cornerB * 5 + 2] - z0,
      z2 = projected[cornerC * 5 + 2] - z0,
      nx0 = projected[cornerA * 5 + 3],
      nx1 = projected[cornerB * 5 + 3] - nx0,
      nx2 = projected[cornerC * 5 + 3] - nx0,
      ny0 = projected[cornerA * 5 + 4],
      ny1 = projected[cornerB * 5 + 4] - ny0,
      ny2 = projected[cornerC * 5 + 4] - ny0,
      du = y2 / area,
      dw = -y1 / area,
      centerX = fromX + 0.5 - x0;
    for (let y = fromY; y <= toY; y++) {
      const centerY = y + 0.5 - y0,
        u0 = (centerX * y2 - x2 * centerY) / area,
        w0 = (x1 * centerY - centerX * y1) / area;
      let left = 0,
        right = toX - fromX;
      if (du > 0) left = Math.max(left, -u0 / du);
      else if (du < 0) right = Math.min(right, -u0 / du);
      else if (u0 < 0) continue;
      if (dw > 0) left = Math.max(left, -w0 / dw);
      else if (dw < 0) right = Math.min(right, -w0 / dw);
      else if (w0 < 0) continue;
      const v0 = 1 - u0 - w0,
        dv = -du - dw;
      if (dv > 0) left = Math.max(left, -v0 / dv);
      else if (dv < 0) right = Math.min(right, -v0 / dv);
      else if (v0 < 0) continue;
      left = Math.ceil(left - 1e-6);
      right = Math.floor(right + 1e-6);
      if (left > right) continue;
      if (fromX + left < job.rowFrom[y]) job.rowFrom[y] = fromX + left;
      if (fromX + right > job.rowTo[y]) job.rowTo[y] = fromX + right;
      for (let i = left, at = (y * width + fromX + left) * 4; i <= right; i++, at += 4) {
        const u = u0 + i * du,
          w = w0 + i * dw,
          z = z0 + z1 * u + z2 * w;
        if (pixels[at + 3] > 0 && pixels[at + 2] >= z) continue;
        if (
          isCut &&
          pointA[2] + (pointB[2] - pointA[2]) * u + (pointC[2] - pointA[2]) * w > cutAt[2] &&
          (cut === 1 ||
            pointA[1] + (pointB[1] - pointA[1]) * u + (pointC[1] - pointA[1]) * w > cutAt[1])
        )
          continue;
        let number = job.number;
        // Seen from the inside: this is how a solid looks that is cut open there.
        if (area < 0) {
          pixels[at] = job.capNormal[0];
          pixels[at + 1] = job.capNormal[1];
          number += 0.5;
        } else {
          let nx = nx0 + nx1 * u + nx2 * w,
            ny = ny0 + ny1 * u + ny2 * w;
          const lengthSquared = nx * nx + ny * ny;
          if (lengthSquared > 1) {
            const inverse = 1 / Math.sqrt(lengthSquared);
            nx *= inverse;
            ny *= inverse;
          }
          pixels[at] = nx;
          pixels[at + 1] = ny;
          if (job.isFlat) number += 0.1875;
          else if (contourLines && steepness < 0.3) {
            const contour = contour0 + contour1 * u + contour2 * w,
              lineShare = 1.7 - Math.abs(contour - Math.round(contour)) / steepness;
            if (lineShare > 0) number += 0.09375 * Math.min(lineShare, 1);
          }
        }
        pixels[at + 2] = z;
        pixels[at + 3] = number;
      }
    }
  }
}
function computeNormals(job, from, to) {
  for (const [index, pixels] of job.layers.entries()) {
    const normalsZ = job.normalsZ[index];
    for (let i = from * job.width; i < to * job.width; i++)
      if (pixels[i * 4 + 3] > 0) {
        const x = pixels[i * 4],
          y = pixels[i * 4 + 1],
          rest = 1 - x * x - y * y;
        normalsZ[i] = rest > 0 ? Math.sqrt(rest) : 0;
      }
  }
}
const LIGHT_DIRECTION = Vec.unit([-0.45, 0.7, 0.6]),
  SHINE_DIRECTION = Vec.unit([-0.3, 0.5, 1.1]),
  NEIGHBOURS = [
    [-1, 0],
    [0, -1],
    [-0.7, -0.7],
    [-0.7, 0.7],
    [1, 0],
    [0, 1],
    [0.7, 0.7],
    [0.7, -0.7],
  ]; // the second half lies opposite the first
function shadeRows(job, from, to) {
  const { width, height, edgeWidth, output, depthScale, colors, onBright } = job,
    light = LIGHT_DIRECTION,
    shine = SHINE_DIRECTION,
    offsetsX = NEIGHBOURS.map(offset => Math.round(offset[0] * edgeWidth)),
    offsetsY = NEIGHBOURS.map(offset => Math.round(offset[1] * edgeWidth)),
    neighbours = new Int32Array(8);
  for (const [index, pixels] of job.layers.entries())
    for (let y = from; y < to; y++) {
      const normalsZ = job.normalsZ[index];
      let fromX = width,
        toX = -1;
      // There is nothing beside it.
      for (
        let row = Math.max(0, y - edgeWidth);
        row <= Math.min(height - 1, y + edgeWidth);
        row++
      ) {
        if (job.rowFrom[row] < fromX) fromX = job.rowFrom[row];
        if (job.rowTo[row] > toX) toX = job.rowTo[row];
      }
      for (let x = Math.max(0, fromX - edgeWidth); x <= Math.min(width - 1, toX + edgeWidth); x++) {
        const cell = y * width + x,
          at = cell * 4,
          number = pixels[at + 3],
          nx = pixels[at],
          ny = pixels[at + 1],
          nz = number > 0 ? normalsZ[cell] : 1;
        let edge = 0,
          front = number,
          frontZ = pixels[at + 2];
        for (let side = 0; side < 8; side++) {
          const other = (neighbours[side] =
              clamp(y + offsetsY[side], 0, height - 1) * width +
              clamp(x + offsetsX[side], 0, width - 1)),
            otherNumber = pixels[other * 4 + 3],
            difference = Math.abs(otherNumber - number);
          if (difference > 0.2) edge = 1;
          else if (number > 0 && edge < 0.7) {
            const value =
              1 - nx * pixels[other * 4] - ny * pixels[other * 4 + 1] - nz * normalsZ[other];
            if (value > 0.12) edge = Math.max(edge, ramp(0.12, 0.4, value) * 0.7);
          }
          if (
            otherNumber > 0 &&
            (front <= 0 || (difference > 0.2 && pixels[other * 4 + 2] > frontZ + 0.02 / depthScale))
          ) {
            front = otherNumber;
            frontZ = pixels[other * 4 + 2];
          }
        }
        if (front <= 0 || (index && job.layers[0][at + 3] > 0 && job.layers[0][at + 2] > frontZ))
          continue;
        if (number > 0 && edge < 1)
          for (let side = 0; side < 4; side++) {
            const other = neighbours[side] * 4,
              opposite = neighbours[side + 4] * 4;
            if (
              Math.abs(pixels[other + 3] - number) < 0.2 &&
              Math.abs(pixels[opposite + 3] - number) < 0.2
            ) {
              const value =
                Math.abs(pixels[other + 2] + pixels[opposite + 2] - 2 * pixels[at + 2]) *
                depthScale;
              if (value > 0.5) edge = Math.max(edge, ramp(0.5, 1.2, value));
            }
          }
        const partNumber = Math.floor(front),
          color = colors[partNumber],
          colorfulness = color[3],
          brightness = color[4],
          isOn = number > 0 ? 1 : 0,
          fraction = number - Math.floor(number),
          isCap = isOn && fraction >= 0.25,
          mark = isOn && !isCap ? (fraction / 0.1875) * 0.85 : 0,
          isRaised = mark >= edge;
        edge = Math.max(edge, mark) * job.strength;
        const lightness = (nx * light[0] + ny * light[1] + nz * light[2]) * 0.5 + 0.5,
          bright = lightness ** 1.7,
          rim = (1 - nz) ** 2.5,
          shineAngle = nx * shine[0] + ny * shine[1] + nz * shine[2],
          gloss = shineAngle > 0.8 ? shineAngle ** 60 : 0,
          // In the first, coarse picture the hatching of a cut would be a row of large dark squares:
          // there it is one even tone, as bright as the stripes are on average.
          stripe = !isCap
            ? 0
            : job.strength < 1
              ? 0.65
              : ramp(0.2, 0.5, Math.abs((((x + y) / (edgeWidth * 9)) % 1) - 0.5) * 2),
          alpha = index
            ? Math.max(isOn * (0.1 + 0.5 * rim + gloss * 0.4), edge * 0.8)
            : Math.max(isOn, edge),
          target = ((height - 1 - y) * width + x) * 4,
          below = index ? output[target + 3] / 255 : 0,
          total = alpha + below * (1 - alpha),
          tone = onBright ? ramp(0.02, 0.85, bright) : 0,
          flatness = onBright && front - partNumber > 0.17 && front - partNumber < 0.2 ? 0.8 : 0.54;
        for (let index = 0; index < 3; index++) {
          const channel = color[index];
          let value;
          if (onBright) {
            value = isCap
              ? channel + (1 - channel) * (0.34 + 0.4 * stripe)
              : channel * 0.62 + (channel * 0.38 + (1 - channel) * 0.52) * tone + gloss * 0.25;
            value += (channel * flatness - value) * edge;
            let gray = isCap ? 0.8 + 0.08 * stripe : 0.66 + 0.325 * tone;
            gray += (0.5 - gray) * edge;
            value = gray + (value - gray) * colorfulness;
            value = value * 0.22 + 0.765 + (value * 0.78 - 0.765) * brightness;
          } else {
            value = isCap
              ? channel * (0.34 + 0.2 * stripe)
              : channel * (0.13 + 0.55 * bright + 0.16 * rim) + gloss * 0.22;
            const gray = isRaised
                ? Math.max(channel * 0.74 + 0.03, value + 0.22)
                : channel * 0.74 + 0.03,
              edgeColor = gray + (channel * 1.02 + 0.05 - gray) * colorfulness;
            value += (edgeColor - value) * edge;
            value = value * 0.26 + 0.024 + (value * 0.74 - 0.024) * brightness;
          }
          output[target + index] = Math.round(
            255 *
              clamp(
                (value * alpha + (output[target + index] / 255) * below * (1 - alpha)) /
                  Math.max(total, 1e-6),
                0,
                1,
              ),
          );
        }
        output[target + 3] = Math.round(255 * total);
      }
    }
}
// what can be seen from close up: one part, or all it consists of
const zoomedParts = form => (form.zoom ? [form.zoom, ...(form.mit || [])] : []);
// the same part, even if Claude only says now how it moves
const partKey = spec => JSON.stringify({ ...spec, lauf: undefined, tempo: undefined });
const RUN_MS = 60000,
  RUN_SPEED = Math.PI / 3,
  // this long it runs, this fast it turns (one round in 6 s), and from this much time per image on
  // it computes more coarsely
  TOO_SLOW_S = 0.045;
const softStep = t => t * t * (3 - 2 * t),
  SWING = 0.3,
  SWING_S = 9,
  START_ANGLE = 0.9,
  TURN_MS = 6500; // this far and this long it swings back and forth
// The time of this image, the same for everything in it. performance.now() says when the program
// got its turn, sometimes one, sometimes four milliseconds later: at 144 Hz every image ran at
// another speed.
const frameTime = () => {
  const now = performance.now(),
    frame = Number(document.timeline?.currentTime);
  return frame > now - 100 && frame < now + 50 ? frame : now;
};
// who is who, before and after a change
const partName = (part, index) =>
  part.spec.text ? 'n' + part.spec.text + part.spec.art : 'z' + index + part.spec.art;
let lastSnapshot = null; // how the last model stood when it left the board
// The figure has its surface back.
BOARD_FORMS.onCardBack = () => {
  if (renderer === undefined && rendererAttempts && rendererLosses < 3) wakeModels(0);
};
Object.assign(BOARD_FORMS, {
  async modell(group, form, isInstant, previous) {
    // previous: the same model is there already and is only shown differently.
    if (!previous && form.steht) {
      const old = [...drawings.children].findLast(
        element =>
          element !== group && element.model && element.model.snapshot().title === form.steht,
      );
      previous = old
        ? old.model.snapshot()
        : lastSnapshot && lastSnapshot.title === form.steht
          ? lastSnapshot
          : undefined;
    }
    const area = fitForm(form, group, 34),
      bodyTop = await drawHeading(group, form, area, previous ? () => true : isInstant);
    if (!group.isConnected) return; // removed singly or faded in the meantime
    const target = getRenderer();
    if (!target) {
      await runInSlices(prebuildMeshes(form.teile), () => group.isConnected);
      if (!group.isConnected) return;
    }
    const model = new Model(form),
      instantly = isInstant();
    let searchedAt = (previous && previous.searchedAt) || 0;
    if (
      form.blick_frei &&
      (target || model.isLightweight()) &&
      !(previous && previous.isFreeView && form.teile.length < 1.6 * searchedAt)
    ) {
      if (target) model.findBestTurn(target);
      else if (!(await runInSlices(model.tryTurns(null), () => group.isConnected))) return;
      searchedAt = form.teile.length;
    } else {
      if (form.blick_frei && previous) model.turn = previous.baseTurn;
      if (target) model.findLabelPoints(target);
      else if (!(await runInSlices(model.computeLabelPoints(null), () => group.isConnected)))
        return;
    }
    model.centerVertically(); // if it grows, one goes on looking from the same side
    let baseTurn = model.turn;
    // What consists of finer parts (gruppe) has one common name from afar and only from close up
    // that of every part: otherwise there would be too many words.
    // "Hour hand, minute hand, second hand" on one label would point to only one of them: then
    // every part keeps its own.
    const groupName = part => {
      const name = (part.spec.gruppe || [])[0];
      return name &&
        name.includes(', ') &&
        model.parts.some(
          other => other.spec.text && other.spec.gruppe && other.spec.gruppe[0] === name,
        )
        ? ''
        : name;
    };
    const wholes = new Map();
    if (!form.zerlegt)
      for (const part of model.parts) {
        const label = groupName(part);
        if (label && !(wholes.get(label)?.size >= part.size)) wholes.set(label, part);
      }
    // On a surface the name stands like a small flag above its place and turns along; the surface
    // itself is named small below the picture, or at its edge if there are several. Otherwise the
    // names stand left and right.
    const isLandscape =
      form.teile.some(part => part.art === 'flaeche') &&
      !form.zerlegt &&
      form.teile.filter(part => part.text && part.art !== 'flaeche').length < 10;
    const hasOneSurface = form.teile.filter(part => part.art === 'flaeche').length < 2;
    const labels = [
        ...model.parts
          .filter(
            part =>
              part.spec.text &&
              !(part.spec.art === 'flaeche' && form.titel && part.spec.text === form.text),
          )
          .map(part => ({
            part,
            text: part.spec.text,
            onlyAt: groupName(part) && !form.zerlegt ? 'nah' : '',
          })),
        ...[...wholes].map(([text, part]) => ({ part, text, onlyAt: 'fern' })),
      ].map(label => ({
        ...label,
        isFlag: isLandscape && !(hasOneSurface && label.part.spec.art === 'flaeche'),
        isBelow: isLandscape && hasOneSurface && label.part.spec.art === 'flaeche',
        opacity: 0,
      })),
      shownCount = labels.filter(label => label.onlyAt !== 'nah').length;
    const em = clamp(
        area.em * (shownCount > 12 ? 0.72 : shownCount > 7 ? 0.85 : 1),
        12 * screenScale(),
        Math.max(area.em, 12 * screenScale()),
      ),
      labelBefore = label =>
        previous && previous.labels ? previous.labels[label.onlyAt + label.text] : undefined;
    for (const label of labels) {
      // A long name stands in two lines instead of getting small.
      label.group = addSvg(
        'g',
        {
          class: 'f-' + (label.part.spec.farbe || form.farbe || (label.isFlag ? 'weiss' : 'grau3')),
        },
        group,
      );
      const className = label.isBelow ? 'klein hof' : 'bunt hof name3';
      label.element = addText(label.group, label.text, className);
      label.width = textWidth(label.element) * em;
      label.lines = [label.element];
      const breakAt = [...label.text.matchAll(/[ -]/g)]
        .map(index => index.index + 1)
        .sort(
          (at, index) =>
            Math.abs(at - label.text.length / 2) - Math.abs(index - label.text.length / 2),
        )[0];
      if (!label.isBelow && breakAt && label.width > Math.max(area.width * 0.24, 7 * em)) {
        label.element.remove();
        label.element = addSvg('g', {}, label.group);
        label.lines = [label.text.slice(0, breakAt), label.text.slice(breakAt)].map(line =>
          addText(label.element, line.trim(), className),
        );
        label.width = Math.max(...label.lines.map(textWidth)) * em;
      }
      label.words =
        label.lines.length > 1
          ? [label.text.slice(0, breakAt), label.text.slice(breakAt)]
          : [label.text];
      label.height = label.lines.length * 1.15 * em;
      label.placeAt = (x, y, anchor, maxWidth) =>
        label.lines.forEach((line, i) =>
          positionText(
            line,
            x,
            y + (i - (label.lines.length - 1) / 2) * 1.15 * em,
            em,
            anchor,
            maxWidth,
          ),
        );
      label.reveal = () => {
        for (const line of label.lines) line.style.clipPath = 'none';
      };
      label.element.style.opacity = 0;
    }
    const sideLabels = labels.filter(label => !label.isFlag && !label.isBelow),
      widestLabel = Math.max(0, ...sideLabels.map(label => label.width)),
      columnWidth = sideLabels.length ? Math.min(widestLabel + 1.4 * em, area.width * 0.3) : 0,
      leftColumn = sideLabels.length > 2 ? columnWidth : 0,
      fullHeight = area.y + area.height - bodyTop,
      footer = labels.some(label => label.isBelow) ? 1.3 * em : 0,
      axisSpace = isLandscape && form.achsen ? 1.5 * em : 0;
    // A wide solid gets its names above and below in a row: then it has the whole width. Once so,
    // it stays so as long as possible.
    const byHeight = [...sideLabels].sort(
        (first, second) =>
          model.project(first.part.labelPoint, model.turn)[1] -
          model.project(second.part.labelPoint, model.turn)[1],
      ),
      totalWidth = list => list.reduce((sum, label) => sum + label.width + 1.5 * em, 0),
      maxRowWidth = area.width * 0.97,
      splitAt =
        sideLabels.length < 4 && totalWidth(byHeight) < maxRowWidth
          ? byHeight.length
          : [...byHeight.keys()]
              .filter(
                i =>
                  i &&
                  totalWidth(byHeight.slice(0, i)) < maxRowWidth &&
                  totalWidth(byHeight.slice(i)) < maxRowWidth,
              )
              .sort(
                (first, second) =>
                  Math.abs(first - byHeight.length / 2) - Math.abs(second - byHeight.length / 2),
              )[0];
    const rowGain =
        splitAt === undefined
          ? 0
          : fitScale(model, area.width, fullHeight - (splitAt < byHeight.length ? 3.8 : 1.9) * em) /
            fitScale(model, Math.max(area.width - leftColumn - columnWidth, 40), fullHeight),
      usesRows =
        !isLandscape &&
        !wholes.size &&
        sideLabels.length > 0 &&
        sideLabels.every(label => label.lines.length < 2) &&
        // two names would otherwise both stand on the right, and the line to the left part would
        // run across everything
        rowGain >
          (previous ? (previous.usesRows ? 1 : 1.35) : 1.1) * (sideLabels.length < 3 ? 0.8 : 1);
    if (usesRows)
      byHeight.forEach((label, i) => {
        label.isFlag = true;
        label.row = i < splitAt ? 0 : 1;
      });
    const flags = labels.filter(label => label.isFlag),
      headerSpace = flags.length ? 1.9 * em : 0,
      footerSpace = usesRows ? (splitAt < byHeight.length ? 1.9 * em : 0) : footer + axisSpace,
      top = bodyTop + headerSpace,
      imageHeight = Math.max(fullHeight - headerSpace - footerSpace, 40);
    const availableWidth = Math.max(
        usesRows ? area.width : area.width - leftColumn - columnWidth - 2 * axisSpace,
        40,
      ),
      imageWidth =
        sideLabels.length && !usesRows
          ? Math.min(
              availableWidth,
              (2 * model.halfSize[0] * fitScale(model, availableWidth, imageHeight)) / 0.975 +
                1.6 * em,
            )
          : availableWidth,
      // the names stand next to the picture and not at the edge of the board
      scale = fitScale(model, imageWidth, imageHeight);
    const left =
        area.x + (usesRows ? 0 : leftColumn + axisSpace) + (availableWidth - imageWidth) / 2,
      middleX = left + imageWidth / 2,
      middleY = top + imageHeight / 2;
    const holder = addSvg(
        'foreignObject',
        { x: left, y: top, width: imageWidth, height: imageHeight },
        group,
      ),
      canvas = document.createElement('canvas'),
      density = Math.min(devicePixelRatio || 1, 2),
      ctx = canvas.getContext('2d');
    group.prepend(holder);
    canvas.width = Math.round(imageWidth * density);
    canvas.height = Math.round(imageHeight * density);
    Object.assign(canvas.style, {
      width: imageWidth + 'px',
      height: imageHeight + 'px',
      display: 'block',
    });
    holder.append(canvas);
    // This picture lies on the card as well: if its process dies, it is empty until it is painted
    // again.
    canvas.addEventListener('contextrestored', () => {
      if (group.model) group.model.redraw();
    });
    const oversampling = Math.min(2, 2400 / Math.max(canvas.width, canvas.height)),
      width = Math.round(canvas.width * oversampling),
      height = Math.round(canvas.height * oversampling);
    const lineWidth = Math.max(1, density * oversampling * 0.8);
    model.lineWidth = lineWidth;
    model.stillWidth = width;
    // Until the new one is there, the old one stands.
    if (!target) {
      const image = previous && previous.image;
      if (image) {
        const ratio = Math.min(canvas.width / image.width, canvas.height / image.height);
        ctx.drawImage(
          image,
          (canvas.width - image.width * ratio) / 2,
          (canvas.height - image.height * ratio) / 2,
          image.width * ratio,
          image.height * ratio,
        );
        image.parentNode?.remove(); // it was still standing there (change)
      }
      model.startStill(ctx, canvas.width, canvas.height);
    }
    const renderAgain = async () => {
      // From another side: then the names point to other places as well.
      const number = (model.stillNumber = (model.stillNumber || 0) + 1);
      if (
        !(await runInSlices(
          model.computeLabelPoints(null),
          () => model.stillNumber === number && isStill && group.isConnected,
        ))
      )
        return;
      model.lineWidth = lineWidth;
      model.startStill(ctx, canvas.width, canvas.height);
      show(model.turn);
    };
    // Names on the left and on the right, in the order of their parts: so the leader lines do not
    // cross.
    const labelPointOf = part => {
        const [x, y] = model.project(part.labelPoint, model.turn);
        return [middleX + x * scale, middleY + y * scale];
      },
      maxPerSide = Math.max(1, Math.floor(imageHeight / (1.3 * em)));
    const previousSide = label =>
      previous && previous.labels && Math.abs(model.turn - previous.baseTurn) < 0.3
        ? previous.labels[label.onlyAt + label.text]?.side
        : undefined; // whoever has a name already keeps it on its side
    const splitSides = (toSplit, middle) => {
      // Left or right? middle: the centre of what can be seen then.
      const sides = [[], []];
      for (const label of [...toSplit].sort(
        (first, second) =>
          (previousSide(first) === undefined) - (previousSide(second) === undefined) ||
          Math.abs(labelPointOf(second.part)[0] - middle) -
            Math.abs(labelPointOf(first.part)[0] - middle),
      )) {
        const sideBefore = leftColumn < em ? undefined : previousSide(label),
          side =
            leftColumn < em ? 1 : (sideBefore ?? (labelPointOf(label.part)[0] >= middle ? 1 : 0));
        sides[
          leftColumn >= em &&
          (sides[side].length >= maxPerSide ||
            (sideBefore === undefined && sides[side].length > sides[1 - side].length + 2))
            ? 1 - side
            : side
        ].push(label);
      }
      return [...sides.entries()];
    };
    const stackLabels = (list, wantedY, place) => {
      // Every name at the height of its part, and where they would collide, close below one
      // another.
      const heights = list.map(label => label.height + 0.3 * em),
        total = heights.reduce((sum, value) => sum + value, 0),
        squeeze = Math.min(1, (imageHeight + 0.4 * em) / Math.max(total, 1)),
        ys = [];
      let y = top - 0.2 * em;
      list.forEach((label, i) => {
        ys[i] = Math.max(y + (heights[i] * squeeze) / 2, wantedY(label));
        y = ys[i] + (heights[i] * squeeze) / 2;
      });
      y = top + imageHeight + 0.2 * em;
      for (let i = list.length - 1; i >= 0; i--) {
        ys[i] = Math.min(ys[i], y - (heights[i] * squeeze) / 2);
        y = ys[i] - (heights[i] * squeeze) / 2;
        place(list[i], ys[i]);
      }
    };
    const closeGroups = [...wholes.keys()]
      .map(ctx =>
        sideLabels.filter(label => label.onlyAt === 'nah' && label.part.spec.gruppe[0] === ctx),
      )
      .filter(list => list.length);
    for (const [side, list] of usesRows
      ? []
      : [
          ...splitSides(
            sideLabels.filter(label => label.onlyAt !== 'nah'),
            middleX,
          ),
          ...closeGroups.flatMap(list =>
            splitSides(
              list,
              list.reduce((sum, label) => sum + labelPointOf(label.part)[0], 0) / list.length,
            ),
          ),
        ]) {
      list.sort((first, second) => labelPointOf(first.part)[1] - labelPointOf(second.part)[1]);
      stackLabels(
        list,
        label => labelPointOf(label.part)[1],
        (label, y) => {
          label.y = y;
        },
      );
      for (const label of list) {
        label.side = side;
        label.y0 = label.y;
        label.x = label.x0 = side ? left + imageWidth + 0.55 * em : left - 0.55 * em;
        label.placeAt(label.x, label.y, side ? 'start' : 'end', columnWidth - 0.8 * em);
        label.leader = ['k', 's'].map(className =>
          addSvg('path', { class: className + ' bezug' }, label.group),
        );
        label.dot = addSvg('circle', { class: 'ziel', r: Math.max(3.4, 0.17 * em) }, label.group);
        label.group.append(label.element);
      }
    }
    // The flags: on a surface each above its place, and where two would collide, the one behind
    // higher; on a wide solid in a row above or below. They glide, otherwise they would jump while
    // turning.
    let closeness = 0; // how close it is to a part: 0 to be seen completely, 1 from close up
    const placeFlags = (turn, scaleNow, dt) => {
      const occupied = (closeness > 0.5 ? [] : axes).map(axis => {
          const { textX: tx, textY: ty } = axisAt(axis, turn, scaleNow);
          return { x: tx, y: ty, width: axis.width, height: 1.2 * em };
        }),
        share = dt === undefined ? 1 : 1 - Math.exp(-9 * dt);
      let isMoving = false;
      for (const label of flags) {
        const [x, y] = model.project(
          label.row === undefined
            ? Vec.add(
                applyPose(model.poseOf(label.part), model.topOf(label.part)),
                model.offsetOf(label.part),
              )
            : model.pointedAt(label.part),
          turn,
        );
        label.anchorX = middleX + x * scaleNow;
        label.anchorY = middleY + y * scaleNow;
      }
      for (const row of [0, 1]) {
        const list = flags
          .filter(label => label.row === row && (label.part.visibility ?? 1) > 0.01)
          .sort((first, second) => first.anchorX - second.anchorX);
        let x = area.x - 0.75 * em;
        for (const label of list) {
          label.targetX = Math.max(x + label.width / 2 + 0.75 * em, label.anchorX);
          x = label.targetX + label.width / 2 + 0.75 * em;
        }
        x = area.x + area.width + 0.75 * em;
        for (const label of [...list].reverse()) {
          label.targetX = Math.min(label.targetX, x - label.width / 2 - 0.75 * em);
          x = label.targetX - label.width / 2 - 0.75 * em;
          label.y = row ? area.y + area.height - 0.7 * em : bodyTop + 0.7 * em;
          const from = (label.x ??= label.targetX);
          label.x = from + (label.targetX - from) * share;
          isMoving ||= Math.abs(label.targetX - label.x) > 0.4;
        }
      }
      for (const label of flags
        .filter(label => label.row === undefined)
        .sort((first, second) => second.anchorY - first.anchorY)) {
        const half = label.width / 2,
          hitAt = (x, y) =>
            occupied.find(
              other =>
                Math.abs(other.x - x) < (other.width + label.width) / 2 + 0.5 * em &&
                Math.abs(other.y - y) < (other.height + label.height) / 2 + 0.1 * em,
            );
        const plumbX = clamp(label.anchorX, area.x + half, area.x + area.width - half);
        let x = plumbX,
          y = label.anchorY - 1.4 * em - label.height / 2;
        for (let row = 0; row < flags.length; row++) {
          const obstacle = hitAt(x, y);
          if (!obstacle) break;
          y = obstacle.y - (obstacle.height + label.height) / 2 - 0.15 * em;
        }
        // There is no more space at the top: beside it.
        if (y < bodyTop + label.height / 2) {
          y = bodyTop + label.height / 2;
          const obstacle = hitAt(x, y);
          if (obstacle)
            x = clamp(
              obstacle.x +
                (label.anchorX < obstacle.x ? -1 : 1) *
                  ((obstacle.width + label.width) / 2 + 0.5 * em),
              area.x + half,
              area.x + area.width - half,
            );
        }
        if ((label.part.visibility ?? 1) > 0.01)
          occupied.push({ x, y, width: label.width, height: label.height });
        const wanted = label.anchorY - y;
        label.lift ??= wanted;
        label.lift += (wanted - label.lift) * share;
        label.shift ??= x - plumbX;
        label.shift += (x - plumbX - label.shift) * share;
        isMoving ||= Math.abs(wanted - label.lift) + Math.abs(x - plumbX - label.shift) > 0.4;
        label.x = plumbX + label.shift;
        label.y = label.anchorY - label.lift;
      }
      return isMoving;
    };
    // What the two directions of the plane mean: a short arrow at the edge, pointing to where it
    // gets more.
    const surface = axisSpace && model.parts.find(part => part.spec.art === 'flaeche'),
      axes = !surface
        ? []
        : form.achsen
            .map((text, i) => {
              if (!text) return null;
              const [low, high] = [surface.low, surface.high],
                SPOKES = 96,
                heights = surface.spec.hoehen,
                height = heights[heights.length - SPOKES + (i * SPOKES) / 4],
                center = Vec.scale(Vec.add(low, high), 0.5),
                reach = i ? [0, 0, low[2] - center[2]] : [high[0] - center[0], 0, 0],
                surfaceY = surface.mesh.points.reduce(
                  (nearest, point) => {
                    const distance = Vec.length(
                      Vec.subtract(
                        [point[0], 0, point[2]],
                        [center[0] + reach[0], 0, center[2] + reach[2]],
                      ),
                    );
                    return distance < nearest[0] ? [distance, point[1]] : nearest;
                  },
                  [1e9, 0],
                )[1],
                axisGroup = addSvg('g', { class: 'f-neben' }, group);
              const origin = [center[0], surfaceY, center[2]],
                axisLabel = addText(axisGroup, text, 'klein hof'),
                axisEm = Math.max(em * 0.86, 12 * screenScale()),
                labelWidth = textWidth(axisLabel) * axisEm;
              axisLabel.style.clipPath = 'none';
              positionText(axisLabel, 0, 0, axisEm, 'middle');
              return {
                from: Vec.add(origin, reach, 1.03),
                to: Vec.add(origin, reach, 1.16),
                label: axisLabel,
                group: axisGroup,
                width: labelWidth,
                arrow: addSvg('path', { class: 's duenn' }, axisGroup),
              };
            })
            .filter(first => first);
    // At the edge of the board it stands below the tip instead of beside it.
    const axisAt = (axis, turn, scaleNow) => {
      const [x, y, x2, y2] = [axis.from, axis.to].flatMap(point => {
          const [x, y] = model.project(point, turn);
          return [middleX + x * scaleNow, middleY + y * scaleNow];
        }),
        angle = Math.atan2(y2 - y, x2 - x),
        wantedX = x2 + Math.cos(angle) * (axis.width / 2 + 0.4 * em),
        textX = clamp(wantedX, area.x + axis.width / 2, area.x + area.width - axis.width / 2),
        crowding =
          Math.min(Math.abs(wantedX - textX) / em, 1) * (Math.sin(angle) < 0 ? -0.8 : 0.8) * em;
      return {
        x,
        y,
        x2,
        y2,
        angle,
        textX,
        textY: clamp(
          y2 + Math.sin(angle) * 0.9 * em + crowding,
          bodyTop + 0.5 * em,
          area.y + area.height - 0.5 * em,
        ),
      };
    };
    const placeAxes = (turn, scaleNow) => {
      for (const axis of axes) {
        axis.group.style.opacity = 1 - closeness;
        const { x, y, x2, y2, angle, textX, textY } = axisAt(axis, turn, scaleNow);
        axis.arrow.setAttribute(
          'd',
          `M${x.toFixed(1)},${y.toFixed(1)}L${x2.toFixed(1)},${y2.toFixed(1)}` +
            arrowHead(x2, y2, angle, 0.42 * em),
        );
        axis.label.style.translate = `${textX.toFixed(1)}px ${textY.toFixed(1)}px`;
      }
    };
    for (const label of flags) {
      label.leader = ['k', 's'].map(className =>
        addSvg('path', { class: className + ' bezug fahne' }, label.group),
      );
      label.dot = addSvg(
        'circle',
        label.row === undefined ? { r: 0 } : { class: 'ziel', r: Math.max(3.4, 0.17 * em) },
        label.group,
      );
      label.group.append(label.element);
    }
    if (flags.length) {
      placeFlags(model.turn, scale);
      for (const label of flags) {
        label.x0 = label.x;
        label.y0 = label.y;
        label.placeAt(label.x, label.y, 'middle');
      }
    }
    for (const label of labels)
      if (label.isBelow) {
        label.x = label.x0 = middleX;
        label.y = label.y0 = Math.min(
          area.y + area.height - 0.6 * em,
          middleY + model.halfSize[1] * scale + axisSpace + 0.8 * em,
        );
        label.leader = [];
        label.dot = addSvg('circle', { r: 0 }, label.group);
        positionText(
          label.element,
          label.x,
          label.y,
          Math.max(em * 0.86, 12 * screenScale()),
          'middle',
          area.width,
        );
      }
    // It runs: run.trains says for every train how far and how fast it is. After a change (red, cut
    // open, one more part) it goes on where it was.
    const runningBefore =
      form.lauf && !previous && instantly
        ? [...drawings.children]
            .findLast(
              element =>
                element !== group && element.model && element.model.snapshot().title === form.text,
            )
            ?.model.snapshot() ||
          (lastSnapshot && lastSnapshot.title === form.text ? lastSnapshot : null)
        : previous; // instantly: the board is only moving
    const run = (runningBefore && runningBefore.run) || {
      trains: {},
      lastAdvance: 0,
      until: 0,
      tempo: 1,
    };
    let coarseness = 1,
      slowFrames = 0,
      slowSteps = 0;
    const handOver = () => {
      // A new plan, often with other ratios (a faster wheel was added): every part goes on turning
      // where it stands.
      const motionsBefore = run.motionsByPart || {},
        trains = { ...run.trains },
        changed = {},
        moving = [],
        standing = [],
        circle = Math.PI * 2;
      run.motionsByPart = {};
      model.allParts.forEach((part, i) => {
        const name = partName(part, i),
          motion = part.motion,
          before = motionsBefore[name];
        run.motionsByPart[name] = 0;
        if (!motion || !motion.um || motion.bahn) return;
        run.motionsByPart[name] = motion;
        if (before === 0 && !motion.schwingt) standing.push(motion);
        if (before && trains[before.zug] && !before.schwingt === !motion.schwingt)
          moving.push([part, motion, before, trains[before.zug]]);
      });
      // The first one sets the tone.
      for (const [, motion, before, train] of moving)
        if (!motion.schwingt && !changed[motion.zug] && Math.abs(motion.w) > 1e-6) {
          const ratio = before.w / motion.w,
            limit = Math.max(Math.abs(train.speed), train.targetSpeed, 1);
          changed[motion.zug] = {
            ...train,
            turned: train.turned * ratio,
            speed: clamp(train.speed * ratio, -limit, limit),
          };
        }
      Object.assign(run.trains, changed);
      const numbers = trainNumbers();
      for (const number of Object.keys(run.trains))
        if (!numbers.includes(+number)) delete run.trains[number];
      const setRest = (motion, wanted) => {
        const toothAngle = circle / (motion.z || 1);
        motion.rest = wanted - Math.round(wanted / toothAngle) * toothAngle;
      };
      // stood still so far
      for (const motion of standing)
        if (run.trains[motion.zug]) setRest(motion, -motion.w * run.trains[motion.zug].turned);
      for (const [part, motion, before, train] of moving) {
        // What meshes differently than before glides over (advanceRun), by half a tooth at most.
        const turned = (run.trains[motion.zug] || train).turned;
        if (motion.schwingt) {
          motion.ab = before.w * train.turned + (before.ab || 0) - motion.w * turned;
          continue;
        }
        setRest(motion, before.w * train.turned + (before.rest || 0) - motion.w * turned);
      }
    };
    const trainNumbers = () => [
      ...new Set((model.motions || []).filter(motion => motion).map(motion => motion.zug)),
    ];
    if (form.lauf) {
      model.setMotion(form.lauf.plan);
      const trains = Object.values(run.trains),
        template =
          trains.length && trains.every(train => train.targetSpeed)
            ? trains[0]
            : { turned: 0, speed: 0, targetSpeed: 0 };
      if (model.motions) handOver();
      // if everything runs, what was just added runs along
      for (const train of trainNumbers()) run.trains[train] ||= { ...template };
      if (runningBefore) [model.runScale, model.runShift] = runningBefore.runView;
      model.runSpace = model.motions ? model.spaceWhileRunning() : [1, [0, 0, 0]];
      model.setPhase(
        Object.fromEntries(
          Object.entries(run.trains).map(([number, train]) => [number, train.turned]),
        ),
      );
    }
    const isLively = () =>
      !!model.motions &&
      (model.markOpacity > 0.004 ||
        Object.values(run.trains).some(train => train.speed || train.targetSpeed));
    const advanceRun = now => {
      // One step further, starting and ending softly; called by every image, also that of a change.
      if (!model.motions) return;
      const dt = clamp((now - run.lastAdvance) / 1000, 0, 0.1),
        easing = rate => 1 - Math.exp(-rate * dt);
      run.lastAdvance = now;
      if (reducedMotion) return;
      // this long an image takes, smoothed: the limit is measured by that, otherwise it would run
      // at another speed in every image
      if (dt)
        run.frameTime = run.frameTime
          ? run.frameTime + (Math.min(dt, 0.05) - run.frameTime) * 0.06
          : Math.min(dt, 0.05);
      const isOn = now < run.until,
        phase = {};
      let isRunning = false;
      for (const [number, train] of Object.entries(run.trains)) {
        const wanted = isOn ? train.targetSpeed : 0;
        if (!isOn) train.targetSpeed = 0;
        train.speed += (wanted - train.speed) * easing(wanted ? 1.8 : train.isStopping ? 8 : 1.4);
        if (Math.abs(wanted - train.speed) < 0.01) train.speed = wanted;
        train.turned +=
          Math.sign(train.speed) *
          Math.min(
            Math.abs(train.speed) * RUN_SPEED,
            model.maxStep(number) / (run.frameTime || 1 / 60),
          ) *
          dt;
        phase[number] = train.turned;
        isRunning ||= wanted > 0;
      }
      model.markOpacity += ((isRunning ? 1 : 0) - model.markOpacity) * easing(4);
      if (!isRunning && model.markOpacity < 0.01) model.markOpacity = 0;
      for (const part of model.allParts)
        if (part.motion && part.motion.rest)
          part.motion.rest =
            Math.abs(part.motion.rest) < 1e-4 ? 0 : part.motion.rest * (1 - easing(5));
      const share = easing(2.5);
      model.runScale += (model.runSpace[0] - model.runScale) * share;
      model.runShift = Vec.add(Vec.scale(model.runShift, 1 - share), model.runSpace[1], share);
      model.setPhase(phase);
    };
    let areFlagsMoving = false,
      lastFlagsAt = 0; // is a flag still moving? when the last image was
    let isStill = !target,
      // without a graphics card the picture stands still, and so do the names. wantedRun: what
      // should run as soon as it works again
      wantedRun = null;
    const show = turn => {
      // gone from the board: put nothing more onto the graphics card, otherwise it would stay there
      if (!group.isConnected) return;
      model.runShare = 1 - closeness;
      advanceRun(frameTime());
      const drawer = isStill ? null : getRenderer(); // if the surface was lost, this image builds a new one
      // Otherwise the card is just restarting: the old picture stays for that time.
      if (drawer) {
        const [glassBefore, glassNow] = [model.seeThroughBefore, model.seeThrough].map(
            parts => parts || new Set(),
          ),
          share =
            glassBefore.size === glassNow.size && [...glassBefore].every(part => glassNow.has(part))
              ? 1
              : (model.glassShare ?? 1),
          [drawWidth, drawHeight] = [width, height].map(value => Math.round(value * coarseness)),
          blend = (seeThrough, alpha, mode) => {
            model.lineWidth = Math.max(1, lineWidth * coarseness);
            model.draw(drawer, drawWidth, drawHeight, turn, seeThrough);
            if (drawer.gl.isContextLost()) return;
            if (mode === 'copy') ctx.clearRect(0, 0, canvas.width, canvas.height);
            ctx.globalAlpha = alpha;
            ctx.globalCompositeOperation = mode === 'copy' ? 'source-over' : mode;
            ctx.imageSmoothingQuality = 'high';
            ctx.drawImage(
              drawer.canvas,
              0,
              drawer.height - drawHeight,
              drawWidth,
              drawHeight,
              0,
              0,
              canvas.width,
              canvas.height,
            );
            ctx.globalAlpha = 1;
            ctx.globalCompositeOperation = 'source-over';
          };
        // Hulls in front of the part softly turn to glass.
        if (share >= 1) blend(model.seeThrough, 1, 'copy');
        else {
          blend(glassBefore, 1 - share, 'copy');
          if (share > 0) blend(model.seeThrough, share, 'lighter');
        }
      } else if (isStill || renderer === null || rendererAttempts > PATIENCE) {
        if (!isStill) {
          isStill = true;
          leaveZoom();
          renderAgain();
        }
        turn = model.turn;
      }
      model.currentTurn = turn;
      const scaleNow = scale * (model.distanceScale ?? 1) * model.zoom * model.viewNow()[0],
        now = frameTime();
      areFlagsMoving =
        flags.length > 0 &&
        placeFlags(
          turn,
          scaleNow,
          reducedMotion || !lastFlagsAt ? undefined : clamp((now - lastFlagsAt) / 1000, 0, 0.1),
        );
      lastFlagsAt = now;
      placeAxes(turn, scaleNow);
      for (const label of labels) {
        if (label.isFlag) {
          const half = Math.max(label.width / 2 - 0.3 * em, 0),
            opacity =
              label.opacity *
              (label.onlyAt === 'nah' ? closeness : label.onlyAt ? 1 - closeness : 1) *
              (label.part.visibility ?? 1) *
              clamp(label.part.presence * 1.4 - 0.4, 0, 1),
            path = `M${clamp(label.anchorX, label.x - half, label.x + half).toFixed(1)},${(label.y + (label.row ? -1 : 1) * (label.height / 2 + 0.08 * em)).toFixed(1)}L${label.anchorX.toFixed(1)},${(label.anchorY - (label.row === undefined ? 1 : 0)).toFixed(1)}`;
          for (const leader of label.leader) {
            leader.setAttribute('d', path);
            leader.style.opacity =
              opacity * (label.part.brightness * 0.6 + 0.2) * (label.part.isHidden ? 0.5 : 0.9);
          }
          label.dot.setAttribute('cx', label.anchorX);
          label.dot.setAttribute('cy', label.anchorY);
          label.dot.style.opacity = opacity * label.part.brightness;
          label.element.style.translate = `${(label.x - label.x0).toFixed(2)}px ${(label.y - label.y0).toFixed(2)}px`;
          label.element.style.opacity = opacity * (0.25 + 0.75 * label.part.brightness);
          continue;
        }
        if (label.isBelow) {
          label.element.style.opacity = label.opacity * (0.25 + 0.75 * label.part.brightness);
          continue;
        }
        const [x, y] = model.project(model.pointedAt(label.part), turn),
          partX = middleX + x * scaleNow,
          partY = middleY + y * scaleNow,
          startX = label.x + (label.side ? -1 : 1) * 0.25 * em,
          bendX = label.x + (label.side ? -1 : 1) * 0.9 * em,
          path = `M${startX.toFixed(1)},${label.y.toFixed(1)}L${bendX.toFixed(1)},${label.y.toFixed(1)}L${partX.toFixed(1)},${partY.toFixed(1)}`;
        const opacity =
          label.opacity *
          (label.onlyAt === 'nah' ? closeness : label.onlyAt ? 1 - closeness : 1) *
          (label.part.visibility ?? 1) *
          clamp(label.part.presence * 1.4 - 0.4, 0, 1);
        for (const leader of label.leader) {
          leader.setAttribute('d', path);
          leader.style.opacity =
            opacity * (label.part.brightness * 0.6 + 0.2) * (label.part.isHidden ? 0.5 : 1);
        }
        label.dot.setAttribute('cx', partX);
        label.dot.setAttribute('cy', partY);
        label.dot.style.opacity = opacity * label.part.brightness;
        label.element.style.opacity = opacity * (0.25 + 0.75 * label.part.brightness);
      }
    };
    // Once all the way around: if "turn it" is said again on the way, one more round is added, and
    // it goes on turning in the same swing.
    let fullTurn = null,
      turnShare = 0,
      swing = 0,
      swingRest = 0,
      turnBefore = null,
      turnSpeed = 0; // turnSpeed: how fast it is turning right now, radians per millisecond
    const turnAt = now => {
      const { startedAt, duration, from, to, speed } = fullTurn,
        t = clamp((now - startedAt) / duration, 0, 1);
      return [
        from + (to - from) * softStep(t) + speed * duration * t * (1 - t) ** 2,
        t,
        ((to - from) * 6 * t * (1 - t) + speed * duration * (1 - t) * (1 - 3 * t)) / duration,
      ];
    };
    let frame = 0,
      slowCount = 0,
      isReplaced = false,
      startedAt = frameTime(),
      until = startedAt + (instantly ? 0 : form.dreht === false ? 0 : 28000),
      lastFrame = 0,
      isBuilt = instantly || reducedMotion || !!previous;
    const growParts = now => {
      // What is new grows into its place while everything else makes room: it is done before the
      // next part.
      if (!growthSince) return false;
      let isDone = true;
      addedParts.forEach((part, i) => {
        const progress = clamp((now - growthSince - i * 180) / 520, 0, 1);
        part.presence = progress >= 1 ? 1 : 1 - Math.exp(-6.5 * progress) * Math.cos(9 * progress);
        isDone &&= progress >= 1;
      });
      if (isDone) growthSince = 0;
      return !isDone;
    };
    // Back and forth anew, from the position it is in right now.
    const startSwing = ms => {
      swingRest = swing;
      startedAt = frameTime();
      until = startedAt + ms;
    };
    const step = now => {
      frame = 0;
      if (isReplaced) return;
      if (!group.isConnected) {
        model.dispose();
        return;
      }
      const dt = clamp((now - lastFrame) / 1000, 0, 0.1),
        easing = rate => 1 - Math.exp(-rate * dt);
      lastFrame = now;
      let isRestless = false;
      // Too slow for a soft movement: then rather stand still.
      if (dt <= 0.07) slowCount = Math.max(0, slowCount - 0.2);
      else if (++slowCount >= 12) {
        slowCount = 0;
        until = Math.min(until, now + 3000);
      }
      for (const part of model.parts) {
        const difference = part.targetBrightness - part.brightness;
        if (Math.abs(difference) > 0.004) {
          part.brightness += difference * easing(7);
          isRestless = true;
        } else part.brightness = part.targetBrightness;
      }
      if (growParts(now)) isRestless = true;
      // Standing still it is fully sharp again.
      if (isLively()) {
        // Too slow: first compute more coarsely, and if that does not help, it will soon run out.
        isRestless = true;
        if (dt <= TOO_SLOW_S) slowFrames = Math.max(0, slowFrames - 0.2);
        else if (++slowFrames > 8) {
          slowFrames = 0;
          if (coarseness > 0.6) coarseness *= 0.75;
          else if (++slowSteps > 2) run.until = Math.min(run.until, now + 3000);
        }
      } else if (coarseness < 1) {
        coarseness = 1;
        isRestless = true;
      }
      if (zoomFlight) {
        const progress = clamp((now - zoomFlight.startedAt) / zoomFlight.duration, 0, 1);
        flyStep(progress);
        if (progress >= 1) {
          zoomFlight.finish();
          zoomFlight = null;
        } else isRestless = true;
      }
      const rest = clamp((until - now) / 3000, 0, 1),
        onset = clamp((now - startedAt) / 1500, 0, 1),
        envelope = reducedMotion ? 0 : softStep(rest) * softStep(onset);
      swing =
        SWING * Math.sin(((now - startedAt) / 1000 / SWING_S) * Math.PI * 2) * envelope +
        swingRest * (1 - softStep(onset));
      let [turned, progressOfTurn] = fullTurn ? turnAt(now) : [0, 1];
      if (progressOfTurn >= 1) {
        fullTurn = null;
        turned = 0;
      }
      turnShare += ((progressOfTurn < 0.82 ? 1 : 0) - turnShare) * easing(3.4);
      if (progressOfTurn >= 1 && turnShare < 0.004) turnShare = 0;
      else isRestless = true; // a little further away during this, and the names paler
      if (model.turnDistance) {
        model.distanceScale = 1 - (1 - model.turnDistance) * turnShare;
        if (!turnShare) model.turnDistance = 0;
      }
      // a flag goes along, the others would point beside it
      for (const label of labels)
        if (isBuilt) label.opacity = label.isFlag || label.isBelow ? 1 : 1 - 0.9 * turnShare;
      const turn = model.turn + swing + turned;
      turnSpeed = turnBefore ? (turn - turnBefore[0]) / Math.max(now - turnBefore[1], 1) : 0;
      turnBefore = [turn, now];
      show(turn);
      isRestless ||= areFlagsMoving;
      if (!isBuilt || progressOfTurn < 1 || (rest > 0 && !reducedMotion && !isStill) || isRestless)
        frame = requestAnimationFrame(step);
    };
    // The zoom: it flies to a part, the rest steps back, and what lies in front becomes
    // transparent. numbers empty: to be seen completely again.
    let zoomFlight = null,
      growthSince = 0;
    const wholeLabelPoints = model.parts.map(part => [part.labelPoint, part.isHidden]),
      fadeEdges = share => {
        const stops =
          'transparent, #000 ' +
          (7 * share).toFixed(2) +
          '%, #000 ' +
          (100 - 7 * share).toFixed(2) +
          '%, transparent';
        Object.assign(
          canvas.style,
          share > 0.01
            ? {
                maskImage: `linear-gradient(90deg, ${stops}), linear-gradient(${stops})`,
                maskComposite: 'intersect',
              }
            : { maskImage: '', maskComposite: '' },
        );
      };
    const leaveZoom = () => {
      // The graphics card is gone: the still image always shows everything, then the names have to
      // point there, too.
      zoomFlight = fullTurn = null;
      closeness = form.zoom = 0;
      model.seeThroughBefore = model.seeThrough = new Set();
      model.lookAt = model.center;
      model.zoom = model.distanceScale = 1;
      fadeEdges(0);
      for (const part of model.parts) {
        part.visibility = part.brightness = part.targetBrightness = 1;
        part.isHidden = false;
      }
      for (const label of labels) {
        label.y = label.y0;
        label.element.style.translate = '';
      }
    };
    const flyStep = progress => {
      const share = softStep(progress),
        { from, to } = zoomFlight;
      model.zoom = from.zoom * (to.zoom / from.zoom) ** share;
      const remaining =
        Math.abs(to.zoom / from.zoom - 1) < 0.02
          ? 1 - share
          : // so the part runs straight towards the middle
            (1 / model.zoom - 1 / to.zoom) / (1 / from.zoom - 1 / to.zoom);
      model.lookAt = Vec.add(to.center, Vec.scale(Vec.subtract(from.center, to.center), remaining));
      model.glassShare = share;
      closeness = from.closeness + (to.closeness - from.closeness) * share;
      fadeEdges(closeness);
      model.parts.forEach((part, i) => {
        part.labelPoint = Vec.add(
          Vec.scale(from.labelPoints[i][0], 1 - share),
          Vec.scale(to.labelPoints[i][0], share),
        );
        part.isHidden = (share < 0.5 ? from : to).labelPoints[i][1];
        part.visibility = from.visibility[i] + (to.visibility[i] - from.visibility[i]) * share;
      });
      labels.forEach((label, i) => {
        label.y = from.y[i] + (to.y[i] - from.y[i]) * share;
        label.element.style.translate = `0 ${(label.y - label.y0).toFixed(2)}px`;
      });
    };
    const zoomTo = (numbers, instantly) => {
      if (!group.isConnected) return false;
      const drawer = !isStill && getRenderer(),
        closeUp = numbers.length && drawer ? model.closeUp(drawer, numbers) : null;
      if ((!closeUp && !closeness && !zoomFlight) || !drawer) return !!closeUp;
      const from = {
        center: model.lookAt,
        zoom: model.zoom,
        closeness,
        labelPoints: model.parts.map(part => [part.labelPoint, part.isHidden]),
        visibility: model.parts.map(part => part.visibility ?? 1),
        y: labels.map(label => label.y),
      };
      const to = closeUp
        ? {
            ...closeUp,
            closeness: 1,
            visibility:
              closeUp.visibility ||
              model.parts.map(part =>
                closeUp.included.has(part) || part === closeUp.host ? 1 : 0,
              ),
          }
        : {
            center: model.center,
            zoom: 1,
            seeThrough: new Set(),
            closeness: 0,
            labelPoints: wholeLabelPoints,
            visibility: model.parts.map(() => 1),
          };
      to.y = labels.map(label => label.y0);
      if (closeUp)
        for (const side of [0, 1]) {
          // The names that stay move next to their parts, in their order: so the lines do not
          // cross.
          const rotation = viewMatrix(model.turn, model.tilt),
            heightOf = label =>
              clamp(
                middleY -
                  Vec.dot(
                    rotation[1],
                    Vec.subtract(
                      to.labelPoints[model.parts.indexOf(label.part)][0],
                      closeUp.center,
                    ),
                  ) *
                    scale *
                    closeUp.zoom,
                top + 0.6 * em,
                top + imageHeight - 0.6 * em,
              ),
            staying = sideLabels
              .filter(
                label =>
                  label.side === side &&
                  label.onlyAt !== 'fern' &&
                  to.visibility[model.parts.indexOf(label.part)],
              )
              .sort((first, second) => heightOf(first) - heightOf(second));
          stackLabels(staying, heightOf, (label, y) => {
            label.targetY = to.y[labels.indexOf(label)] = y;
          });
        }
      model.seeThroughBefore = model.seeThrough;
      model.seeThrough = to.seeThrough;
      for (const part of model.parts)
        part.targetBrightness =
          !closeUp || closeUp.included.has(part) ? 1 : part === closeUp.host ? 0.75 : 0.22;
      zoomFlight = {
        from,
        to,
        startedAt: frameTime(),
        duration: 1100,
        finish: () => {
          model.seeThroughBefore = model.seeThrough;
        },
      };
      if (instantly || reducedMotion) {
        flyStep(1);
        zoomFlight.finish();
        zoomFlight = null;
        for (const part of model.parts) part.brightness = part.targetBrightness;
        show(model.turn);
      } else start();
      return true;
    };
    // "Turn it" without a graphics card: a quarter further every time.
    const quarterTurn = () => {
      baseTurn = model.turn += Math.PI / 2;
      renderAgain();
    };
    const start = () => {
      if (!frame) {
        lastFrame = frameTime();
        turnBefore = null;
        turnSpeed = 0;
        frame = requestAnimationFrame(step);
      }
    };
    const stop = () => {
      // "Stop": it does not finish the turn, it runs out within half a second and stays where it is
      // then. After that this is its position.
      if (isStill || reducedMotion || !frame || (!fullTurn && !(until > frameTime()))) return;
      const duration = 500,
        coast = (turnSpeed * duration) / 2;
      baseTurn = model.turn = (model.currentTurn ?? model.turn) + coast;
      swing = swingRest = until = 0;
      fullTurn = { startedAt: frameTime(), duration, from: -coast, to: 0, speed: turnSpeed };
    };
    const revive = () => {
      // The card draws again: the still image, just as it stands, becomes a model, and what was
      // wanted from it meanwhile comes now.
      const drawer = isStill && isBuilt && !isReplaced && getRenderer();
      if (!drawer) return;
      isStill = false;
      model.stillNumber = (model.stillNumber || 0) + 1;
      model.findLabelPoints(drawer);
      swing = 0;
      if (until > frameTime()) startSwing(until - frameTime());
      if (form.zoom) zoomTo(zoomedParts(form));
      if (wantedRun && frameTime() - wantedRun[1] < RUN_MS) setRun(wantedRun[0]);
      wantedRun = null;
      start();
    };
    boardObserver.observe(drawings, { childList: true });
    const snapshot = () => ({
      title: form.text,
      turn: model.currentTurn ?? model.turn,
      tilt: model.tilt,
      isExploded: form.zerlegt,
      scale: scale * model.zoom * (model.distanceScale ?? 1),
      center: model.lookAt,
      isOriginalScale: model.isOriginalScale,
      partKeys: new Set(form.teile.map(partKey)),
      closeParts: zoomedParts(form),
      run,
      runView: [model.runScale, model.runShift],
      searchedAt,
      isFreeView: form.blick_frei,
      baseTurn,
      imageCenter: [middleX, middleY],
      labels: Object.fromEntries(
        labels.map(label => [
          label.onlyAt + label.text,
          {
            x: label.x,
            y: label.y,
            side: label.side,
            opacity: label.opacity,
            lift: label.lift,
            row: label.row,
          },
        ]),
      ),
      usesRows,
      partPlaces: Object.fromEntries(
        model.allParts.map((part, i) => [
          partName(part, i),
          {
            labelPoint: part.labelPoint,
            center: Vec.add(part.center, part.slide || [0, 0, 0]),
            size: part.size * part.presence,
          },
        ]),
      ),
    });
    const setRun = message => {
      // {an, plan, tempo, nur}: only these trains; an false stops.
      if (!message) return;
      if (isStill) {
        if (message.an === false && !message.nur) until = 0;
        wantedRun = [message, frameTime()];
        return;
      }
      if (message.an === false && !message.nur) stop();
      const wasResting = !isLively();
      if (message.plan) {
        form.lauf = { plan: message.plan };
        model.setMotion(message.plan);
        if (model.motions) handOver();
        model.runSpace = model.motions ? model.spaceWhileRunning() : [1, [0, 0, 0]];
      }
      if (!model.motions) return;
      const now = frameTime(),
        numbers = trainNumbers(),
        only = message.nur ? new Set(message.nur) : null;
      for (const number of Object.keys(run.trains))
        if (!numbers.includes(+number)) delete run.trains[number];
      for (const number of numbers) {
        const train = (run.trains[number] ||= { turned: 0, speed: 0, targetSpeed: 0 });
        if (message.an === false) {
          if (!only || only.has(number)) {
            train.targetSpeed = 0;
            train.isStopping = true;
          }
        } else if (message.weiter ? train.targetSpeed > 0 : !only || only.has(number)) {
          train.targetSpeed = message.tempo || 1;
          train.isStopping = false;
        } else if (train.targetSpeed) train.targetSpeed = message.tempo || 1;
      }
      if (message.an !== false) {
        run.until = now + RUN_MS;
        if (wasResting) run.lastAdvance = now;
        slowSteps = slowFrames = 0;
      }
      // Without animations: a little further, and the marks show where it goes.
      if (reducedMotion) {
        const isOn = message.an !== false;
        for (const number of numbers)
          if (isOn && run.trains[number].targetSpeed)
            run.trains[number].turned += Math.min(0.4, model.maxStep(number) * 5);
        model.markOpacity = isOn ? 1 : 0;
        [model.runScale, model.runShift] = model.runSpace;
        model.setPhase(
          Object.fromEntries(numbers.map(number => [number, run.trains[number].turned])),
        );
        show(model.currentTurn ?? model.turn);
        return;
      }
      start();
    };
    group.model = {
      dispose: () => {
        lastSnapshot = snapshot();
        model.dispose();
      },
      snapshot,
      // Bright or dark has changed: the same picture in the other colours.
      redraw: () => {
        if (isStill) model.startStill(ctx, canvas.width, canvas.height);
        else if (!frame) show(model.currentTurn ?? model.turn);
      },
      // What stands still lies on the same card and would otherwise never draw itself again after a
      // loss.
      wake: () => {
        if (isStill) revive();
        else if (!frame) show(model.currentTurn ?? model.turn);
      },
      zoom: numbers => {
        form.zoom = numbers[0] || 0;
        form.mit = numbers.slice(1);
        zoomTo(numbers);
      },
      turnAround: tempo => {
        if (isStill) return quarterTurn();
        const now = frameTime(),
          done = fullTurn && turnAt(now),
          duration = TURN_MS / (tempo || form.tempo || 1);
        // In the middle of the round: from there on at the new speed.
        if (tempo) {
          form.tempo = tempo;
          if (done && done[1] < 1 && !reducedMotion) {
            fullTurn = {
              ...fullTurn,
              startedAt: now - done[1] * duration,
              speed: (fullTurn.speed * fullTurn.duration) / duration,
              duration,
            };
            return;
          }
        }
        // Without animations: a quarter turn further.
        if (reducedMotion) {
          baseTurn = model.turn += Math.PI / 2;
          show(model.turn);
          return;
        }
        // From close up: what would come in front during the round is transparent.
        if (closeness && form.zoom && getRenderer()) {
          model.seeThrough = new Set(model.seeThrough);
          for (const sixth of [1, 2, 3, 4, 5])
            for (const part of model.closeUp(
              getRenderer(),
              zoomedParts(form),
              model.turn + (sixth * Math.PI) / 3,
            )?.seeThrough || [])
              model.seeThrough.add(part);
          model.seeThroughBefore = model.seeThrough;
        }
        model.turnDistance = closeness ? 0.8 : Math.max(0.3, model.turnScale());
        const remaining = done && done[1] < 1 ? fullTurn.to - done[0] : 0;
        fullTurn = {
          startedAt: now,
          duration: duration * (1 + remaining / Math.PI / 2),
          from: remaining ? done[0] : 0,
          to: (remaining ? fullTurn.to : 0) + Math.PI * 2,
          speed: remaining ? done[2] : 0,
        };
        start();
      },
      resizeTo: async placement => {
        // The board got larger or smaller: computed anew at this size, otherwise the picture would
        // be blurred. Position, turn and run go on.
        if (!group.isConnected) return;
        isReplaced = true;
        cancelAnimationFrame(frame);
        frame = 0;
        const state = { ...snapshot(), image: isStill && canvas },
          toNew = (x, y) => [placement[0] * x + placement[1], placement[0] * y + placement[2]],
          toReal = (name, axis) => {
            const origin = axis ? currentScreen.oben : currentScreen.links;
            return (
              placement[0] * (form[name] - origin) + placement[1 + axis] * devicePixelRatio + origin
            );
          };
        state.scale *= placement[0];
        state.imageCenter = toNew(...state.imageCenter);
        for (const label of Object.values(state.labels))
          [label.x, label.y] = toNew(label.x, label.y);
        model.dispose();
        group.replaceChildren();
        group.removeAttribute('transform');
        group.placement = null;
        await BOARD_FORMS.modell(
          group,
          {
            ...form,
            x: toReal('x', 0),
            y: toReal('y', 1),
            x2: toReal('x2', 0),
            y2: toReal('y2', 1),
            frei: 1,
          },
          () => false,
          state,
        );
      },
      run: setRun,
      change: async message => {
        const { lauf: running, ...rest } = message;
        if (running && !Object.keys(rest).length) return setRun(running);
        // what is running goes on running after the change
        if (running) message = { ...rest, lauf: { plan: running.plan } };
        const startChapter = chapter,
          wipesBefore = wipeCount,
          lessonWipesBefore = lessonWipeCount;
        // a call is new: the change also moves after "stop" or after the stage has moved
        isInstant = () =>
          startChapter !== chapter ||
          wipesBefore !== wipeCount ||
          lessonWipesBefore !== lessonWipeCount;
        isReplaced = true;
        cancelAnimationFrame(frame);
        frame = 0;
        // From here on only the change moves: two at once tremble.
        const turnNow = model.currentTurn ?? model.turn,
          fadeLabels = (progress, rate) => {
            for (const label of labels)
              label.opacity = Math.min(label.opacity, Math.max(0, 1 - rate * progress));
          };
        // First back to the whole, then apart.
        if (message.zerlegt && closeness && !isStill && !reducedMotion && zoomTo([])) {
          await runProgress(900, isInstant, progress => {
            if (zoomFlight) flyStep(progress);
            show(turnNow);
          });
          zoomFlight = null;
          model.seeThroughBefore = model.seeThrough;
          form.zoom = 0;
        }
        // The view goes along, otherwise it would slip out of the board at the bottom.
        // The names step back before it turns and come back afterwards.
        if (form.zerlegt && message.zerlegt === false && !isStill && !reducedMotion) {
          const from = model.lookAt,
            goal = closeness ? from : model.assembledCenter;
          await runProgress(600, isInstant, progress => {
            const share = softStep(progress);
            model.openness = 1 - share;
            model.lookAt = Vec.add(from, Vec.subtract(goal, from), share);
            fadeLabels(progress, 4);
            show(turnNow);
          });
        } else if (
          ((message.blick && String(message.blick) !== String(form.blick)) ||
            (message.zerlegt && !form.zerlegt)) &&
          !isStill &&
          !reducedMotion
        )
          await runProgress(160, isInstant, progress => {
            fadeLabels(progress, 1);
            show(turnNow);
          });
        if (!group.isConnected) return;
        model.dispose();
        // Without a graphics card the parts are first computed in small pieces: the old picture
        // stays that long, otherwise the board would be empty for a few pictures.
        group.replaceChildren(...(isStill ? [holder] : []));
        await BOARD_FORMS.modell(group, { ...form, ...message }, isInstant, {
          ...snapshot(),
          image: isStill && canvas,
        });
        // goes on where it stands right now, also in the middle of the round
        if (running && running.an) group.model.run(running);
      },
      highlight: (list, isClose) => {
        // What is named stays bright, the rest steps back, and it turns a little once more.
        const wanted = list.map(name => String(name).toLowerCase()),
          matches = part =>
            [part.spec.text || '', ...(part.spec.gruppe || []), 'z' + part.number].some(name =>
              wanted.includes(name.toLowerCase()),
            ),
          hasMatch = model.parts.some(matches),
          numbers = isClose ? model.parts.filter(matches).map(part => part.number) : [];
        form.zoom = numbers[0] || 0;
        form.mit = numbers.slice(1);
        if (zoomTo(numbers) && numbers.length) {
          startSwing(14000);
          return;
        }
        for (const part of model.parts)
          part.targetBrightness =
            !hasMatch ||
            matches(part) ||
            (part.spec.art === 'flaeche' &&
              !model.parts.some(other => other.spec.art === 'flaeche' && matches(other)))
              ? 1
              : 0.22;
        if (reducedMotion) for (const part of model.parts) part.brightness = part.targetBrightness;
        else if (hasMatch && until < frameTime()) startSwing(12000);
        start();
      },
    };
    // If the program only straightened a part, it does not grow again: it glides to its new place.
    const isFamiliar =
        previous &&
        previous.partPlaces &&
        model.isOriginalScale &&
        previous.isOriginalScale &&
        !form.zerlegt &&
        !previous.isExploded,
      partBefore = part =>
        isFamiliar ? previous.partPlaces[partName(part, part.number - 1)] : null;
    const newParts =
        previous && previous.partKeys
          ? model.parts.filter(part => {
              if (previous.partKeys.has(partKey(part.spec))) return false;
              const before = partBefore(part);
              if (
                !before ||
                Math.abs(before.size / part.size - 1) > 0.35 ||
                Vec.length(Vec.subtract(before.center, part.center)) > 0.5 * model.radius
              )
                return true;
              part.slideFrom = Vec.subtract(before.center, part.center);
              return false;
            })
          : [],
      addedParts = newParts.length < model.parts.length ? newParts : [];
    if (addedParts.length && target && !reducedMotion && !instantly) {
      for (const part of addedParts) part.presence = 0;
    }
    const wasClose = !!previous && previous.closeParts.length > 0;
    // It was close and stays close during the change.
    if (wasClose && target && !instantly)
      zoomTo(
        previous.closeParts[0] === form.zoom
          ? zoomedParts(form)
          : previous.closeParts.filter(number => model.parts.some(part => part.number === number)),
        true,
      );
    if (previous) for (const label of labels) label.reveal();
    if (previous && target && !reducedMotion) {
      // From the old position into the new one, and apart if that is wanted now.
      const goalView = [model.turn, model.tilt],
        opensUp = form.zerlegt && !previous.isExploded,
        difference = goalView[0] - previous.turn,
        fromTurn = goalView[0] - Math.atan2(Math.sin(difference), Math.cos(difference));
      model.openness = opensUp ? 0 : 1;
      // Taken apart or with a new part it needs more space: it glides into the new size instead of
      // jumping.
      const glides = model.isOriginalScale && previous.isOriginalScale && !form.zoom && !wasClose,
        fromZoom = glides ? previous.scale / scale : 1,
        backShift = glides ? Vec.subtract(previous.center, model.center) : [0, 0, 0];
      const imageShift =
          glides && previous.imageCenter
            ? [previous.imageCenter[0] - middleX, previous.imageCenter[1] - middleY]
            : [0, 0],
        // a longer name also moves the middle of the picture
        beside = Math.hypot(...imageShift) < 0.5 * imageWidth ? imageShift : [0, 0];
      const shiftAt = share => {
        const rotation = viewMatrix(model.turn, model.tilt),
          pixels = scale * model.zoom * model.viewNow()[0];
        return Vec.add(
          Vec.scale(rotation[0], (-beside[0] * (1 - share)) / pixels),
          rotation[1],
          (beside[1] * (1 - share)) / pixels,
        );
      };
      // Whoever has a name already keeps it: it moves to its new place instead of disappearing and
      // reappearing with every new part.
      const kept = new Map(),
        ways = new Map(),
        resized = model.parts
          .filter(part => !addedParts.includes(part) && partBefore(part))
          .map(part => [part, partBefore(part).size / part.size])
          .filter(([part, ratio]) => part.slideFrom || Math.abs(ratio - 1) > 0.01);
      if (glides && previous.labels)
        for (const label of labels) {
          const before = previous.labels[label.onlyAt + label.text];
          if (
            before &&
            label.row === before.row &&
            !label.isBelow ===
              (before.side !== undefined ||
                before.lift !== undefined ||
                before.row !== undefined) &&
            before.opacity > 0.5
          ) {
            if (label.isFlag && before.side === undefined) {
              label.staysPut = true;
              label.opacity = 1;
              if (before.lift !== undefined) label.lift = before.lift;
            } else if (before.side === label.side && !label.isFlag) kept.set(label, before);
          }
        }
      if (glides && isFamiliar && !previous.closeParts.length)
        for (const part of model.parts) {
          const before = partBefore(part);
          if (before && before.labelPoint && part.labelPoint)
            ways.set(part, [before.labelPoint, part.labelPoint]);
        }
      const slideTo = share => {
          for (const label of labels) if (label.staysPut) label.opacity = 1; // flags find their place themselves
          for (const [label, before] of kept) {
            label.x = label.x0 + (before.x - label.x0) * (1 - share);
            label.y = label.y0 + (before.y - label.y0) * (1 - share);
            label.element.style.translate =
              share < 1
                ? `${(label.x - label.x0).toFixed(2)}px ${(label.y - label.y0).toFixed(2)}px`
                : '';
            label.opacity = before.opacity + (1 - before.opacity) * share;
          }
          for (const [part, [from, goal]] of ways)
            part.labelPoint = share < 1 ? Vec.add(Vec.scale(from, 1 - share), goal, share) : goal;
          for (const [part, ratio] of resized) {
            if (part.slideFrom)
              part.slide = share < 1 ? Vec.scale(part.slideFrom, 1 - share) : null;
            part.presence = 1 + (ratio - 1) * (1 - share);
          }
        },
        hasMoves =
          kept.size < labels.length ||
          [...kept].some(
            ([label, before]) => Math.hypot(before.x - label.x0, before.y - label.y0) > 1,
          ) ||
          resized.length;
      if (addedParts.length && !addedParts[0].presence) growthSince = frameTime() + 250;
      if (
        opensUp ||
        hasMoves ||
        Math.abs(fromZoom - 1) > 0.005 ||
        Vec.length(backShift) * scale > 1 ||
        Math.abs(goalView[0] - fromTurn) + Math.abs(goalView[1] - previous.tilt) > 0.01
      )
        await runProgress(1000, isInstant, at => {
          const share = softStep(at);
          model.turn = fromTurn + (goalView[0] - fromTurn) * share;
          model.tilt = previous.tilt + (goalView[1] - previous.tilt) * share;
          if (opensUp) model.openness = share;
          model.zoom = fromZoom ** (1 - share);
          model.lookAt = Vec.add(model.center, backShift, 1 - share);
          if (beside[0] || beside[1]) model.lookAt = Vec.add(model.lookAt, shiftAt(share));
          for (const label of labels) if (!kept.has(label)) label.opacity = clamp(at * 3 - 2, 0, 1);
          slideTo(share);
          growParts(frameTime());
          show(model.turn);
        });
      model.openness = model.zoom = 1;
      model.lookAt = model.center;
      [model.turn, model.tilt] = goalView;
      // the back and forth only starts now: otherwise it would jump here to where it would already
      // be
      startedAt = frameTime();
    }
    const startRun = () => {
      if (form.lauf && form.lauf.an && !(runningBefore && runningBefore.run)) setRun(form.lauf);
      if (form.lauf) form.lauf = { plan: form.lauf.plan };
      if (isLively()) start();
    };
    if (isBuilt) {
      for (const label of labels) {
        label.opacity = 1;
        label.reveal();
      }
      if (form.zoom || wasClose) zoomTo(zoomedParts(form), instantly);
      if (addedParts.length && !addedParts[0].presence && !growthSince)
        growthSince = frameTime() + (zoomFlight ? 900 : 0);
      if (growthSince) start();
      show(model.turn);
      startRun();
      revive();
      if (instantly) return;
    } else {
      // Part by part to its place, while the model turns into the right position.
      const count = model.parts.length,
        perPart = clamp(3200 / count, 90, 420),
        totalMs = perPart * count + 420,
        startTime = frameTime(),
        spring = time => 1 - Math.exp(-6.5 * time) * Math.cos(9 * time);
      if (form.zerlegt) model.openness = 0;
      for (const part of model.parts) part.presence = 0;
      await runProgress(totalMs, isInstant, at => {
        const elapsed = at >= 1 ? 1e9 : Math.max(frameTime() - startTime, 0);
        model.parts.forEach((part, i) => {
          const progress = clamp((elapsed - i * perPart) / 520, 0, 1);
          part.presence = progress >= 1 ? 1 : progress <= 0 ? 0 : spring(progress);
        });
        const share = at >= 1 ? 1 : softStep(at);
        model.startTurn = -START_ANGLE * (1 - share);
        model.distanceScale = model.startScale + (1 - model.startScale) * share;
        show(model.turn + model.startTurn);
        const part = model.parts[Math.min(count - 1, Math.floor(elapsed / perPart))],
          [x, y] = model.project(
            Vec.add(part.center, part.offset, model.openness ?? 1),
            model.turn + model.startTurn,
          );
        if (at < 1)
          leadPen(
            middleX + x * scale * model.distanceScale,
            middleY + y * scale * model.distanceScale,
            isInstant,
          );
      });
      if (form.zerlegt)
        await runProgress(900, isInstant, at => {
          model.openness = softStep(at);
          show(model.turn);
        });
      model.openness = 1;
      model.startTurn = 0;
      for (const label of labels) {
        if (label.onlyAt === 'nah') {
          label.opacity = 1;
          label.reveal();
          continue;
        }
        await runProgress(110, isInstant, at => {
          label.opacity = at;
          show(model.turn);
        });
        for (const [i, line] of label.lines.entries())
          await writeText(line, isInstant, writingTime(label.words[i].length, 8, 50, 140));
        label.opacity = 1;
      }
      isBuilt = true;
      startedAt = frameTime();
      if (until > 0) until = startedAt + (form.dreht === false ? 0 : 28000);
      if (form.zoom) zoomTo(zoomedParts(form));
      startRun();
      revive();
    }
    start();
  },
});
