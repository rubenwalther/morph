/*
 * dirigent-blob.js  ·  Morph, the face of Dirigent: the r2 glass drop on a spring engine.
 * Dependency-free ES module. Defines <dirigent-blob>.
 *
 * Attributes / properties
 *   state      idle | listening | thinking | speaking | confirm | stopped | error   (draft_ready = confirm)
 *   theme      dark | light            size  px (default 128)
 *   level      0..1 audio level        motion  auto | on | off (off = reduced)     timescale  0.05..2
 *
 * Method
 *   flow(vx, vy)   px per second while something moves the element: the drop stretches, trails and lands softly
 *   pointTo(x, y)  the drop grows a tip in that direction (it points at something); without arguments it is round again
 *   attribute zeichen = frage | mond: a small sign of light inside the glass (waits for a yes | rests)
 *
 * Look: the r2 shapes, highlights, gradients and colours (24 cubic segments per contour, clockwise,
 * start at 12 o'clock). Motion: dt based springs (maxDt 0.05 s), velocity kept on retarget, so every
 * change is interruptible. Virtual clock for filming: window.__dg.pause(), .step(ms), .resume().
 */

const R2 = {
  'shape': {
    'idle': [
      64.0, 33.0, 67.32, 33.0, 70.63, 33.43, 73.84, 34.26, 77.04, 35.1, 80.13, 36.34, 83.0, 37.96,
      85.87, 39.57, 88.53, 41.55, 90.87, 43.84, 93.21, 46.12, 95.25, 48.7, 96.91, 51.5, 98.57, 54.3,
      99.85, 57.3, 100.71, 60.42, 101.56, 63.54, 102.0, 66.77, 102.0, 70.0, 102.0, 73.23, 101.61,
      76.22, 100.83, 78.88, 100.05, 81.53, 98.87, 83.84, 97.32, 85.76, 95.77, 87.68, 93.83, 89.21,
      91.54, 90.39, 89.26, 91.56, 86.62, 92.37, 83.71, 92.92, 80.8, 93.46, 77.63, 93.73, 74.29,
      93.87, 70.96, 94.0, 67.48, 94.0, 64.0, 94.0, 60.52, 94.0, 57.04, 94.0, 53.71, 93.87, 50.37,
      93.73, 47.2, 93.46, 44.29, 92.92, 41.38, 92.37, 38.74, 91.56, 36.46, 90.39, 34.17, 89.21,
      32.23, 87.68, 30.68, 85.76, 29.13, 83.84, 27.95, 81.53, 27.17, 78.88, 26.39, 76.22, 26.0,
      73.23, 26.0, 70.0, 26.0, 66.77, 26.44, 63.54, 27.29, 60.42, 28.15, 57.3, 29.43, 54.3, 31.09,
      51.5, 32.75, 48.7, 34.79, 46.12, 37.13, 43.84, 39.47, 41.55, 42.13, 39.57, 45.0, 37.96, 47.87,
      36.34, 50.96, 35.1, 54.16, 34.26, 57.37, 33.43, 60.68, 33.0,
    ],
    'listening': [
      64.0, 55.0, 68.01, 55.0, 72.03, 55.27, 75.91, 55.79, 79.78, 56.32, 83.52, 57.09, 87.0, 58.04,
      90.48, 58.99, 93.69, 60.13, 96.53, 61.37, 99.37, 62.61, 101.83, 63.96, 103.84, 65.36, 105.84,
      66.75, 107.39, 68.19, 108.43, 69.63, 109.47, 71.08, 110.0, 72.54, 110.0, 74.0, 110.0, 74.92,
      109.47, 75.84, 108.43, 76.76, 107.39, 77.67, 105.84, 78.58, 103.84, 79.46, 101.83, 80.34,
      99.37, 81.19, 96.53, 81.98, 93.69, 82.76, 90.48, 83.48, 87.0, 84.08, 83.52, 84.68, 79.78,
      85.17, 75.91, 85.5, 72.03, 85.83, 68.01, 86.0, 64.0, 86.0, 59.99, 86.0, 55.97, 85.83, 52.09,
      85.5, 48.22, 85.17, 44.48, 84.68, 41.0, 84.08, 37.52, 83.48, 34.31, 82.76, 31.47, 81.98,
      28.63, 81.19, 26.17, 80.34, 24.16, 79.46, 22.16, 78.58, 20.61, 77.67, 19.57, 76.76, 18.53,
      75.84, 18.0, 74.92, 18.0, 74.0, 18.0, 72.54, 18.53, 71.08, 19.57, 69.63, 20.61, 68.19, 22.16,
      66.75, 24.16, 65.36, 26.17, 63.96, 28.63, 62.61, 31.47, 61.37, 34.31, 60.13, 37.52, 58.99,
      41.0, 58.04, 44.48, 57.09, 48.22, 56.32, 52.09, 55.79, 55.97, 55.27, 59.99, 55.0,
    ],
    'thinking': [
      64.0, 27.2, 67.12, 27.2, 70.24, 27.92, 73.05, 29.21, 75.87, 30.5, 78.37, 32.35, 80.5, 34.42,
      82.63, 36.5, 84.39, 38.79, 85.93, 41.07, 87.48, 43.35, 88.83, 45.62, 90.15, 47.9, 91.47,
      50.18, 92.76, 52.49, 93.96, 54.97, 95.16, 57.45, 96.27, 60.12, 97.0, 63.0, 97.73, 65.88,
      98.08, 68.97, 97.79, 72.05, 97.5, 75.14, 96.57, 78.2, 95.01, 80.9, 93.45, 83.61, 91.26, 85.95,
      88.74, 87.74, 86.21, 89.53, 83.36, 90.77, 80.5, 91.58, 77.64, 92.38, 74.78, 92.76, 72.03,
      92.96, 69.28, 93.16, 66.64, 93.19, 64.0, 93.19, 61.36, 93.19, 58.72, 93.16, 55.97, 92.96,
      53.22, 92.76, 50.36, 92.38, 47.5, 91.58, 44.64, 90.77, 41.79, 89.53, 39.26, 87.74, 36.74,
      85.95, 34.55, 83.61, 32.99, 80.9, 31.43, 78.2, 30.5, 75.14, 30.21, 72.05, 29.92, 68.97, 30.27,
      65.88, 31.0, 63.0, 31.73, 60.12, 32.84, 57.45, 34.04, 54.97, 35.24, 52.49, 36.53, 50.18,
      37.85, 47.9, 39.17, 45.62, 40.52, 43.35, 42.07, 41.07, 43.61, 38.79, 45.37, 36.5, 47.5, 34.42,
      49.63, 32.35, 52.13, 30.5, 54.95, 29.21, 57.76, 27.92, 60.88, 27.2,
    ],
    'speaking': [
      64.0, 41.0, 68.23, 41.0, 72.46, 41.37, 76.55, 42.09, 80.64, 42.81, 84.58, 43.89, 88.25, 45.29,
      91.92, 46.68, 95.3, 48.4, 98.29, 50.37, 101.29, 52.35, 103.89, 54.58, 106.0, 57.0, 108.12,
      59.42, 109.75, 62.02, 110.85, 64.72, 111.94, 67.42, 112.5, 70.21, 112.5, 73.0, 112.5, 75.79,
      111.98, 78.39, 110.96, 80.7, 109.93, 83.0, 108.39, 85.01, 106.37, 86.7, 104.35, 88.38, 101.84,
      89.73, 98.89, 90.77, 95.95, 91.8, 92.58, 92.53, 88.89, 93.02, 85.19, 93.51, 81.17, 93.76,
      76.96, 93.88, 72.76, 94.0, 68.38, 94.0, 64.0, 94.0, 59.62, 94.0, 55.24, 94.0, 51.04, 93.88,
      46.83, 93.76, 42.81, 93.51, 39.11, 93.02, 35.42, 92.53, 32.05, 91.8, 29.11, 90.77, 26.16,
      89.73, 23.65, 88.38, 21.63, 86.7, 19.61, 85.01, 18.07, 83.0, 17.04, 80.7, 16.02, 78.39, 15.5,
      75.79, 15.5, 73.0, 15.5, 70.21, 16.06, 67.42, 17.15, 64.72, 18.25, 62.02, 19.88, 59.42, 22.0,
      57.0, 24.11, 54.58, 26.71, 52.35, 29.71, 50.37, 32.7, 48.4, 36.08, 46.68, 39.75, 45.29, 43.42,
      43.89, 47.36, 42.81, 51.45, 42.09, 55.54, 41.37, 59.77, 41.0,
    ],
    'confirm': [
      64.0, 47.75, 67.49, 47.75, 70.98, 48.18, 74.35, 49.01, 77.72, 49.85, 80.98, 51.09, 84.0,
      52.71, 87.02, 54.32, 89.82, 56.3, 92.28, 58.59, 94.75, 60.87, 96.9, 63.45, 98.64, 66.25,
      100.39, 69.05, 101.73, 72.05, 102.64, 75.17, 103.54, 78.29, 104.0, 81.52, 104.0, 84.75, 104.0,
      87.98, 103.54, 89.94, 102.64, 91.21, 101.73, 92.48, 100.39, 93.07, 98.64, 93.42, 96.9, 93.77,
      94.75, 93.87, 92.28, 93.93, 89.82, 93.99, 87.02, 93.99, 84.0, 94.0, 80.98, 94.0, 77.72, 94.0,
      74.35, 94.0, 70.98, 94.0, 67.49, 94.0, 64.0, 94.0, 60.51, 94.0, 57.02, 94.0, 53.65, 94.0,
      50.28, 94.0, 47.02, 94.0, 44.0, 94.0, 40.98, 93.99, 38.18, 93.99, 35.72, 93.93, 33.25, 93.87,
      31.1, 93.77, 29.36, 93.42, 27.61, 93.07, 26.27, 92.48, 25.36, 91.21, 24.46, 89.94, 24.0,
      87.98, 24.0, 84.75, 24.0, 81.52, 24.46, 78.29, 25.36, 75.17, 26.27, 72.05, 27.61, 69.05,
      29.36, 66.25, 31.1, 63.45, 33.25, 60.87, 35.72, 58.59, 38.18, 56.3, 40.98, 54.32, 44.0, 52.71,
      47.02, 51.09, 50.28, 49.85, 53.65, 49.01, 57.02, 48.18, 60.51, 47.75,
    ],
    'stopped': [
      64.0, 76.5, 67.93, 76.5, 71.85, 76.62, 75.65, 76.86, 79.44, 77.09, 83.1, 77.45, 86.5, 77.91,
      89.9, 78.36, 93.04, 78.93, 95.82, 79.58, 98.6, 80.22, 101.01, 80.96, 102.97, 81.75, 104.93,
      82.54, 106.45, 83.4, 107.47, 84.28, 108.48, 85.17, 109.0, 86.08, 109.0, 87.0, 109.0, 87.92,
      108.53, 88.77, 107.58, 89.53, 106.64, 90.3, 105.23, 90.96, 103.36, 91.53, 101.5, 92.09, 99.18,
      92.54, 96.46, 92.89, 93.73, 93.24, 90.61, 93.49, 87.17, 93.66, 83.74, 93.82, 80.0, 93.91,
      76.08, 93.96, 72.17, 94.0, 68.08, 94.0, 64.0, 94.0, 59.92, 94.0, 55.83, 94.0, 51.92, 93.96,
      48.0, 93.91, 44.26, 93.82, 40.83, 93.66, 37.39, 93.49, 34.27, 93.24, 31.54, 92.89, 28.82,
      92.54, 26.5, 92.09, 24.64, 91.53, 22.77, 90.96, 21.36, 90.3, 20.42, 89.53, 19.47, 88.77, 19.0,
      87.92, 19.0, 87.0, 19.0, 86.08, 19.52, 85.17, 20.53, 84.28, 21.55, 83.4, 23.07, 82.54, 25.03,
      81.75, 26.99, 80.96, 29.4, 80.22, 32.18, 79.58, 34.96, 78.93, 38.1, 78.36, 41.5, 77.91, 44.9,
      77.45, 48.56, 77.09, 52.35, 76.86, 56.15, 76.62, 60.07, 76.5,
    ],
    'error': [
      64.0, 33.0, 66.66, 33.0, 69.33, 33.13, 72.04, 33.5, 74.74, 33.88, 76.8, 36.98, 76.45, 41.93,
      81.1, 38.22, 85.62, 37.67, 88.13, 39.37, 90.65, 41.06, 92.98, 43.17, 94.89, 45.66, 96.8,
      48.15, 98.29, 51.02, 99.22, 54.06, 100.15, 57.11, 100.5, 60.31, 100.5, 63.5, 100.5, 66.69,
      100.15, 69.89, 99.22, 72.94, 98.29, 75.98, 96.8, 78.85, 94.89, 81.34, 92.98, 83.83, 90.65,
      85.94, 88.13, 87.63, 85.62, 89.33, 82.92, 90.61, 80.2, 91.56, 77.48, 92.51, 74.74, 93.12,
      72.04, 93.5, 69.33, 93.87, 66.66, 94.0, 64.0, 94.0, 61.34, 94.0, 58.67, 93.87, 55.96, 93.5,
      53.26, 93.12, 50.52, 92.51, 47.8, 91.56, 45.08, 90.61, 42.38, 89.33, 39.87, 87.63, 37.35,
      85.94, 35.02, 83.83, 33.11, 81.34, 31.2, 78.85, 29.71, 75.98, 28.78, 72.94, 27.85, 69.89,
      27.5, 66.69, 27.5, 63.5, 27.5, 60.31, 27.85, 57.11, 28.78, 54.06, 29.71, 51.02, 31.2, 48.15,
      33.11, 45.66, 35.02, 43.17, 37.35, 41.06, 39.87, 39.37, 42.38, 37.67, 45.08, 36.39, 47.8,
      35.44, 50.52, 34.49, 53.26, 33.88, 55.96, 33.5, 58.67, 33.13, 61.34, 33.0,
    ],
  },
  'hl': {
    'idle': [
      29.74, 57.89, 31.09, 54.27, 33.06, 50.87, 35.53, 47.87, 38.0, 44.86, 40.98, 42.25, 44.31,
      40.17, 47.64, 38.09, 51.33, 36.54, 55.17, 35.61, 51.35, 36.63, 48.31, 39.59, 45.43, 41.96,
      42.55, 44.34, 39.87, 46.7, 37.16, 49.21, 34.46, 51.73, 31.18, 54.31,
    ],
    'listening': [
      23.5, 67.53, 25.34, 66.05, 27.8, 64.56, 30.75, 63.18, 33.7, 61.8, 37.13, 60.53, 40.9, 59.47,
      44.67, 58.41, 48.78, 57.57, 53.04, 57.03, 48.79, 57.64, 44.93, 59.62, 41.34, 61.02, 37.75,
      62.41, 34.45, 63.64, 31.43, 64.64, 28.42, 65.64, 25.39, 66.1,
    ],
    'thinking': [
      36.95, 53.43, 38.32, 50.84, 39.76, 48.34, 41.27, 45.85, 42.78, 43.36, 44.39, 40.86, 46.33,
      38.51, 48.27, 36.15, 50.56, 33.95, 53.24, 32.28, 50.61, 34.03, 49.43, 37.31, 47.97, 39.85,
      46.51, 42.39, 44.99, 44.76, 43.08, 46.95, 41.17, 49.15, 38.41, 50.88,
    ],
    'speaking': [
      20.35, 61.82, 22.01, 59.11, 24.3, 56.53, 27.12, 54.2, 29.94, 51.88, 33.3, 49.81, 37.06, 48.09,
      40.81, 46.38, 44.97, 45.02, 49.34, 44.08, 44.99, 45.1, 41.3, 47.8, 37.87, 49.86, 34.43, 51.93,
      31.32, 53.85, 28.36, 55.71, 25.4, 57.56, 22.09, 59.15,
    ],
    'confirm': [
      27.42, 73.83, 28.66, 70.31, 30.5, 66.96, 32.86, 63.96, 35.22, 60.96, 38.1, 58.29, 41.35, 56.1,
      44.61, 53.91, 48.25, 52.2, 52.09, 51.05, 48.27, 52.29, 45.34, 55.39, 42.54, 57.86, 39.73,
      60.34, 37.13, 62.75, 34.52, 65.27, 31.92, 67.79, 28.75, 70.34,
    ],
    'stopped': [
      24.07, 83.48, 25.81, 82.65, 28.11, 81.85, 30.86, 81.14, 33.61, 80.42, 36.81, 79.8, 40.33,
      79.28, 43.84, 78.77, 47.68, 78.37, 51.68, 78.1, 47.68, 78.42, 43.93, 79.61, 40.49, 80.37,
      37.04, 81.13, 33.9, 81.75, 31.14, 82.2, 28.37, 82.66, 25.83, 82.69,
    ],
    'error': [
      31.31, 51.71, 32.7, 48.55, 34.77, 45.73, 37.24, 43.42, 39.72, 41.11, 42.58, 39.32, 45.55,
      37.99, 48.51, 36.67, 51.57, 35.81, 54.6, 35.28, 51.59, 35.9, 48.95, 38.12, 46.34, 39.78,
      43.73, 41.43, 41.18, 43.03, 38.57, 44.84, 35.97, 46.66, 32.78, 48.59,
    ],
  },
  'shadow': {
    'idle': [-0.4, 1.11, 1.0],
    'listening': [-6.5, 1.04, 0.5],
    'thinking': [3.19, 0.77, 0.5],
    'speaking': [-0.4, 1.42, 1.0],
    'confirm': [-0.4, 1.17, 1.0],
    'stopped': [-0.4, 1.32, 1.0],
    'error': [-0.4, 1.07, 1.0],
  },
  'defs':
    '\n<radialGradient id="dg-r2-glass" cx=".42" cy=".36" r=".74" fx=".36" fy=".28"><stop offset="0" style="stop-color:var(--dg-ink-3);stop-opacity:0.88"/><stop offset="0.5" style="stop-color:var(--dg-ink-2);stop-opacity:0.92"/><stop offset="0.78" style="stop-color:var(--dg-ink);stop-opacity:0.96"/><stop offset="0.92" style="stop-color:var(--dg-shade);stop-opacity:0.98"/><stop offset="1" style="stop-color:var(--dg-ink-2);stop-opacity:0.98"/></radialGradient>\n<linearGradient id="dg-r2-rim" x1="0" y1="0" x2="1" y2="1"><stop offset="0" style="stop-color:var(--dg-line);stop-opacity:0.85"/><stop offset="0.38" style="stop-color:var(--dg-rim);stop-opacity:0.45"/><stop offset="0.72" style="stop-color:var(--dg-rim);stop-opacity:0.22"/><stop offset="1" style="stop-color:#8FD8FF;stop-opacity:0.5"/></linearGradient>\n<linearGradient id="dg-r2-spec" x1="0" y1="1" x2="1" y2="0"><stop offset="0" style="stop-color:var(--dg-line);stop-opacity:0.55"/><stop offset="0.42" style="stop-color:#FFFFFF;stop-opacity:0.97"/><stop offset="1" style="stop-color:var(--dg-line);stop-opacity:0.7"/></linearGradient>\n<radialGradient id="dg-r2-shadow" cx=".5" cy=".5" r=".5"><stop offset="0" style="stop-color:var(--dg-shade);stop-opacity:0.46"/><stop offset="0.55" style="stop-color:var(--dg-shade);stop-opacity:0.18"/><stop offset="1" style="stop-color:var(--dg-shade);stop-opacity:0"/></radialGradient>\n<radialGradient id="dg-r2-t-idle" cx=".5" cy=".86" r=".6"><stop offset="0" style="stop-color:var(--dg-accent);stop-opacity:0.6"/><stop offset="0.48" style="stop-color:var(--dg-accent-lo);stop-opacity:0.24"/><stop offset="1" style="stop-color:var(--dg-accent-lo);stop-opacity:0"/></radialGradient>\n<radialGradient id="dg-r2-t-listen" cx=".5" cy=".8" r=".58"><stop offset="0" style="stop-color:var(--dg-accent);stop-opacity:0.55"/><stop offset="0.5" style="stop-color:var(--dg-accent-lo);stop-opacity:0.24"/><stop offset="1" style="stop-color:var(--dg-accent-lo);stop-opacity:0"/></radialGradient>\n<radialGradient id="dg-r2-t-think" cx=".5" cy=".6" r=".62"><stop offset="0" style="stop-color:var(--dg-accent-lo);stop-opacity:0.5"/><stop offset="0.6" style="stop-color:var(--dg-accent-lo);stop-opacity:0.18"/><stop offset="1" style="stop-color:var(--dg-accent-lo);stop-opacity:0"/></radialGradient>\n<radialGradient id="dg-r2-t-speak" cx=".5" cy=".84" r=".7"><stop offset="0" style="stop-color:var(--dg-accent);stop-opacity:0.78"/><stop offset="0.42" style="stop-color:var(--dg-accent-lo);stop-opacity:0.42"/><stop offset="1" style="stop-color:var(--dg-accent-lo);stop-opacity:0.04"/></radialGradient>\n<radialGradient id="dg-r2-t-amber" cx=".5" cy=".9" r=".7"><stop offset="0" style="stop-color:var(--dg-amber);stop-opacity:0.85"/><stop offset="0.45" style="stop-color:var(--dg-amber);stop-opacity:0.3"/><stop offset="1" style="stop-color:var(--dg-amber);stop-opacity:0"/></radialGradient>\n<radialGradient id="dg-r2-t-red" cx=".5" cy=".82" r=".66"><stop offset="0" style="stop-color:var(--dg-red);stop-opacity:0.8"/><stop offset="0.5" style="stop-color:var(--dg-red);stop-opacity:0.3"/><stop offset="1" style="stop-color:var(--dg-red);stop-opacity:0"/></radialGradient>\n<linearGradient id="dg-r2-e-mint" x1="0" y1="0" x2="0" y2="1"><stop offset="0.42" style="stop-color:var(--dg-accent);stop-opacity:0"/><stop offset="0.82" style="stop-color:var(--dg-accent);stop-opacity:0.7"/><stop offset="1" style="stop-color:var(--dg-accent-hi);stop-opacity:0.95"/></linearGradient>\n<linearGradient id="dg-r2-e-amber" x1="0" y1="0" x2="0" y2="1"><stop offset="0.4" style="stop-color:var(--dg-amber);stop-opacity:0"/><stop offset="0.8" style="stop-color:var(--dg-amber);stop-opacity:0.8"/><stop offset="1" style="stop-color:var(--dg-amber-hi);stop-opacity:1"/></linearGradient>\n<linearGradient id="dg-r2-e-red" x1="0" y1="0" x2="0" y2="1"><stop offset="0.42" style="stop-color:var(--dg-red);stop-opacity:0"/><stop offset="0.8" style="stop-color:var(--dg-red);stop-opacity:0.8"/><stop offset="1" style="stop-color:var(--dg-red-hi);stop-opacity:1"/></linearGradient>\n<radialGradient id="dg-r2-lamp" cx=".5" cy=".5" r=".5"><stop offset="0" style="stop-color:var(--dg-accent-hi);stop-opacity:0.62"/><stop offset="0.34" style="stop-color:var(--dg-accent);stop-opacity:0.5"/><stop offset="0.7" style="stop-color:var(--dg-accent-lo);stop-opacity:0.16"/><stop offset="1" style="stop-color:var(--dg-accent-lo);stop-opacity:0"/></radialGradient>\n<radialGradient id="dg-r2-lamp-amber" cx=".5" cy=".5" r=".5"><stop offset="0" style="stop-color:var(--dg-amber-hi);stop-opacity:0.95"/><stop offset="0.3" style="stop-color:var(--dg-amber);stop-opacity:0.75"/><stop offset="0.65" style="stop-color:var(--dg-amber);stop-opacity:0.2"/><stop offset="1" style="stop-color:var(--dg-amber);stop-opacity:0"/></radialGradient>\n<radialGradient id="dg-r2-lamp-red" cx=".5" cy=".5" r=".5"><stop offset="0" style="stop-color:var(--dg-red-hi);stop-opacity:0.7"/><stop offset="0.34" style="stop-color:var(--dg-red);stop-opacity:0.6"/><stop offset="0.7" style="stop-color:var(--dg-red);stop-opacity:0.18"/><stop offset="1" style="stop-color:var(--dg-red);stop-opacity:0"/></radialGradient>\n<radialGradient id="dg-r2-lamp-soft" cx=".5" cy=".5" r=".5"><stop offset="0" style="stop-color:var(--dg-accent-hi);stop-opacity:0.5"/><stop offset="0.4" style="stop-color:var(--dg-accent);stop-opacity:0.42"/><stop offset="0.75" style="stop-color:var(--dg-accent-lo);stop-opacity:0.12"/><stop offset="1" style="stop-color:var(--dg-accent-lo);stop-opacity:0"/></radialGradient>\n<radialGradient id="dg-r2-grey" cx=".4" cy=".3" r=".85"><stop offset="0" style="stop-color:var(--dg-grey);stop-opacity:1"/><stop offset="0.7" style="stop-color:var(--dg-grey-lo);stop-opacity:1"/><stop offset="1" style="stop-color:var(--dg-grey-lo);stop-opacity:1"/></radialGradient>\n<linearGradient id="dg-r2-ripple" x1="0" y1="0" x2="0" y2="1"><stop offset="0" style="stop-color:var(--dg-accent-hi);stop-opacity:0.1"/><stop offset="0.5" style="stop-color:var(--dg-accent-hi);stop-opacity:0.3"/><stop offset="0.8" style="stop-color:var(--dg-accent-hi);stop-opacity:0.85"/><stop offset="1" style="stop-color:var(--dg-accent-hi);stop-opacity:1"/></linearGradient>\n<linearGradient id="dg-r2-wave" x1="25" y1="0" x2="103" y2="0" gradientUnits="userSpaceOnUse"><stop offset="0" style="stop-color:var(--dg-accent-hi);stop-opacity:0"/><stop offset="0.2" style="stop-color:var(--dg-accent-hi);stop-opacity:0.85"/><stop offset="0.5" style="stop-color:#FFFFFF;stop-opacity:1"/><stop offset="0.8" style="stop-color:var(--dg-accent-hi);stop-opacity:0.85"/><stop offset="1" style="stop-color:var(--dg-accent-hi);stop-opacity:0"/></linearGradient>\n<linearGradient id="dg-r2-wave-glow" x1="25" y1="0" x2="103" y2="0" gradientUnits="userSpaceOnUse"><stop offset="0" style="stop-color:var(--dg-accent);stop-opacity:0"/><stop offset="0.25" style="stop-color:var(--dg-accent);stop-opacity:0.32"/><stop offset="0.5" style="stop-color:var(--dg-accent);stop-opacity:0.5"/><stop offset="0.75" style="stop-color:var(--dg-accent);stop-opacity:0.32"/><stop offset="1" style="stop-color:var(--dg-accent);stop-opacity:0"/></linearGradient>\n<linearGradient id="dg-r2-oct-sheen" x1="0" y1="0" x2="0.7" y2="1"><stop offset="0" style="stop-color:var(--dg-red-hi);stop-opacity:0.5"/><stop offset="0.38" style="stop-color:var(--dg-red-hi);stop-opacity:0"/></linearGradient>\n<linearGradient id="dg-r2-oct-deep" x1="0" y1="0" x2="0" y2="1"><stop offset="0.45" style="stop-color:var(--dg-shade);stop-opacity:0"/><stop offset="1" style="stop-color:var(--dg-shade);stop-opacity:0.3"/></linearGradient>\n',
};
const N = 24,
  F = N * 6,
  H_STEP = 1 / 240,
  MAX_DT = 0.05,
  TAU = Math.PI * 2,
  DEG = Math.PI / 180;
const STATES = ['idle', 'listening', 'thinking', 'speaking', 'confirm', 'stopped', 'error'];
const ALIAS = { draft_ready: 'confirm', ready: 'confirm' };
export const LABEL_DE = {
  idle: 'Ruht',
  listening: 'Hört zu',
  thinking: 'Denkt',
  speaking: 'Spricht',
  confirm: 'Entwurf bereit',
  stopped: 'Gestoppt',
  error: 'Fehler',
};
const FAM = {
  idle: 'teal',
  listening: 'teal',
  thinking: 'teal',
  speaking: 'teal',
  confirm: 'amber',
  stopped: 'grey',
  error: 'red',
};
const SIGNAL_OF = { listening: 'rings', speaking: 'speak', stopped: 'sign' };
const SIGNALS = ['rings', 'speak', 'sign'];
const SIG_DELAY = { rings: 0.06, speak: 0.06, sign: 0.05 };

const clamp = (x, a, b) => (x < a ? a : x > b ? b : x);
const lerp = (a, b, t) => a + (b - a) * t;
const sstep = (a, b, x) => {
  const t = clamp((x - a) / (b - a), 0, 1);
  return t * t * (3 - 2 * t);
};
const f2 = v => (Math.round(v * 100) / 100).toString();
const VIS = w => clamp((w - 0.06) * 1.2, 0, 1); // weight -> visible opacity (an exit is invisible after ~110 ms)

// CSS cubic-bezier easing, as r2 used them
function bezier(x1, y1, x2, y2) {
  const cx = 3 * x1,
    bx = 3 * (x2 - x1) - cx,
    ax = 1 - cx - bx,
    cy = 3 * y1,
    by = 3 * (y2 - y1) - cy,
    ay = 1 - cy - by;
  const X = s => ((ax * s + bx) * s + cx) * s,
    Y = s => ((ay * s + by) * s + cy) * s,
    dX = s => (3 * ax * s + 2 * bx) * s + cx;
  return t => {
    if (t <= 0) return 0;
    if (t >= 1) return 1;
    let s = t;
    for (let i = 0; i < 6; i++) {
      const e = X(s) - t,
        d = dX(s);
      if (Math.abs(e) < 1e-5 || Math.abs(d) < 1e-6) break;
      s -= e / d;
    }
    return Y(clamp(s, 0, 1));
  };
}
const E_INOUT = bezier(0.42, 0, 0.58, 1),
  E_BEAT = bezier(0.45, 0, 0.35, 1),
  E_IN = bezier(0.45, 0, 0.75, 0.6),
  E_OUT = bezier(0.25, 0.55, 0.45, 1),
  E_EASEOUT = bezier(0, 0, 0.58, 1);
// keyframe track: [[offset, value...]], eased per segment
function track(keys, ease, u) {
  for (let i = 0; i < keys.length - 1; i++) {
    const a = keys[i],
      b = keys[i + 1];
    if (u <= b[0]) {
      const t = ease((u - a[0]) / (b[0] - a[0] || 1));
      return a.slice(1).map((v, k) => lerp(v, b[k + 1], t));
    }
  }
  return keys[keys.length - 1].slice(1);
}
const BEAT = [
  [0, 0, 1, 1],
  [0.12, 0, 1.015, 0.985],
  [1 / 3, 7, 1, 1],
  [2 / 3, -6, 1, 1],
  [1, 0, 1, 1],
]; // deg, sx, sy (r2 dgR2-beat)
const RING = u => [
  lerp(1.04, 0.3, E_IN(u)),
  u < 0.25
    ? lerp(0, 0.95, E_IN(u / 0.25))
    : u < 0.8
      ? lerp(0.95, 0.2, E_IN((u - 0.25) / 0.55))
      : lerp(0.2, 0, E_IN((u - 0.8) / 0.2)),
];
const RIP = u => [
  lerp(0.28, 1, E_OUT(u)),
  u < 0.25 ? lerp(0, 1, E_OUT(u / 0.25)) : lerp(1, 0, E_OUT((u - 0.25) / 0.75)),
];
const FLASH = [
  [0, 1],
  [0.35, 0.25],
  [0.55, 0.7],
  [1, 0],
];

/* ------------------------------------------------------------------ affine 2D */
const mat = { id: () => [1, 0, 0, 1, 0, 0] };
mat.mul = (m, n) => [
  m[0] * n[0] + m[2] * n[1],
  m[1] * n[0] + m[3] * n[1],
  m[0] * n[2] + m[2] * n[3],
  m[1] * n[2] + m[3] * n[3],
  m[0] * n[4] + m[2] * n[5] + m[4],
  m[1] * n[4] + m[3] * n[5] + m[5],
];
mat.about = (cx, cy, m) => mat.mul([1, 0, 0, 1, cx, cy], mat.mul(m, [1, 0, 0, 1, -cx, -cy]));
mat.rot = a => [Math.cos(a), Math.sin(a), -Math.sin(a), Math.cos(a), 0, 0];
mat.scale = (sx, sy) => [sx, 0, 0, sy, 0, 0];
mat.str = m => `matrix(${m.map((v, i) => (i < 4 ? v.toFixed(5) : f2(v))).join(' ')})`;

/* ------------------------------------------------------------------ springs */
class Spring {
  constructor(x, k = 273, c = 19.8) {
    this.x = x;
    this.v = 0;
    this.t = x;
    this.k = k;
    this.c = c;
  }
  to(t, k, c) {
    this.t = t;
    if (k !== undefined) {
      this.k = k;
      this.c = c;
    }
  }
  step(h) {
    const a = -this.k * (this.x - this.t) - this.c * this.v;
    this.v += a * h;
    this.x += this.v * h;
  }
  get rest() {
    return Math.abs(this.x - this.t) < 2e-4 && Math.abs(this.v) < 2e-3;
  }
  snap() {
    this.x = this.t;
    this.v = 0;
  }
}
const spring = (zeta, response) => {
  const w = TAU / response;
  return [w * w, 2 * zeta * w];
};
const K_SHAPE = spring(0.6, 0.38); // r2 liveliness: about 10 % overshoot, like cubic-bezier(.34,1.3,.64,1)
const K_ROT = spring(0.45, 0.5); // rotational follow-through
const K_JOLT = [1330, 11.7]; // error jolt, r2 dgR2-jolt rhythm
const K_X = [300, 34.6]; // light cross-fade inside a colour family (about 200 ms, no overshoot)
const K_LOUT = [1400, 75]; // light of another family goes out first
const K_OUT = [1400, 75],
  K_IN = [240, 31]; // inner signals: leave fast, arrive calm
const K_AMB = [120, 22]; // ambient loop weights
const K_FLOW = spring(0.38, 0.34); // flight: follows the speed, sloshes forward once or twice on landing
const K_SQ = spring(0.55, 0.26); // anticipation: a short crouch before growing, a short rise before flattening
const K_TIP = spring(0.62, 0.42); // pointing: grows with a small give
const TALL = {}; // height of each state's contour, decides the direction of the anticipation
const P_BREATH = 4.8,
  BREATH = [0.011, 0.017],
  DONE_S = 0.9;
const BASE = 94; // the drop stands on this line
// liquid: the base answers first, the top lags behind (overlapping action), one side a touch later than the other
const lag = (x, y) =>
  clamp(1.32 - 0.62 * clamp((BASE - y) / 61, 0, 1) + (0.05 * (x - 64)) / 38, 0.6, 1.4);
const GATE = 0.12;

/* ------------------------------------------------------------------ shared clock */
const CLK = { virtual: false, set: new Set(), raf: 0, last: 0 };
const reduceMQ =
  typeof matchMedia === 'function' ? matchMedia('(prefers-reduced-motion: reduce)') : null;
function wake() {
  if (CLK.virtual || CLK.raf) return;
  CLK.last = performance.now();
  CLK.raf = requestAnimationFrame(loop);
}
function loop(ts) {
  CLK.raf = 0;
  if (CLK.virtual || document.hidden) return;
  const dt = Math.max(0, (ts - CLK.last) / 1000);
  CLK.last = ts;
  let need = false;
  for (const el of CLK.set) if (el._vis && el._frame(dt)) need = true;
  if (need) CLK.raf = requestAnimationFrame(loop);
}
if (typeof document !== 'undefined')
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) wake();
  });
const io =
  typeof IntersectionObserver === 'function'
    ? new IntersectionObserver(es => {
        for (const e of es) {
          const t = e.target;
          t._vis = e.isIntersecting;
          for (const a of t._anims || []) {
            if (t._vis) a.play();
            else a.pause();
          }
          if (t._vis) wake();
        }
      })
    : null;
export const clock = {
  pause() {
    CLK.virtual = true;
    if (CLK.raf) cancelAnimationFrame(CLK.raf);
    CLK.raf = 0;
    for (const el of CLK.set) el._exitRest();
  },
  resume() {
    CLK.virtual = false;
    wake();
  },
  step(ms) {
    if (!CLK.virtual) this.pause();
    const n = Math.max(1, Math.ceil(ms / (1000 / 60) - 1e-9)),
      dt = ms / n / 1000;
    for (const el of CLK.set) {
      for (let i = 0; i < n; i++) el._advance(dt * el._ts);
      el._render();
    }
  },
  get paused() {
    return CLK.virtual;
  },
};
if (typeof window !== 'undefined') window.__dg = clock;

/* ------------------------------------------------------------------ simulated voice (deterministic) */
function mulberry32(a) {
  return function () {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
export function makeVoice(
  seed = 7,
  { gain = 1, span = 240, start = 0.1, phrase = [1.3, 2.4], pause = [0.2, 0.42] } = {},
) {
  const rnd = mulberry32(seed),
    syl = [],
    ph = [];
  let t = start;
  while (t < span) {
    const end = t + phrase[0] + rnd() * (phrase[1] - phrase[0]),
      floor = (0.26 + rnd() * 0.12) * gain;
    ph.push([t, end, floor]);
    let u = t;
    while (u < end - 0.08) {
      const d = 0.11 + rnd() * 0.12,
        pk = (0.5 + rnd() * 0.5) * gain;
      syl.push([u, d, pk]);
      u += d + (rnd() < 0.18 ? 0.07 + rnd() * 0.06 : 0.01 + rnd() * 0.03);
    }
    t = end + pause[0] + rnd() * (pause[1] - pause[0]);
  }
  const find = (arr, time) => {
    let lo = 0,
      hi = arr.length - 1;
    while (lo < hi) {
      const m = (lo + hi + 1) >> 1;
      if (arr[m][0] <= time) lo = m;
      else hi = m - 1;
    }
    return lo;
  };
  return function level(time) {
    let v = 0;
    const p = ph[find(ph, time)];
    if (p && time >= p[0] && time <= p[1] + 0.06)
      v =
        p[2] *
        Math.min(1, (time - p[0]) / 0.04) *
        Math.min(1, Math.max(0, (p[1] + 0.06 - time) / 0.06)) *
        (0.85 + 0.15 * Math.sin(time * 23.1));
    const k = find(syl, time);
    for (let i = Math.max(0, k - 2); i <= k; i++) {
      const [t0, d, pk] = syl[i],
        x = time - t0;
      if (x < 0 || x > d + 0.1) continue;
      v = Math.max(v, pk * (x < 0.02 ? x / 0.02 : Math.exp(-(x - 0.02) / (d * 0.5))));
    }
    if (v > 0.02) v *= 0.92 + 0.08 * Math.sin(time * 197.3) * Math.sin(time * 61.7);
    return clamp(v, 0, 1);
  };
}

/* ------------------------------------------------------------------ markup (r2 layers) */
const TOKENS =
  ':host{display:inline-block;line-height:0;--dg-ink:#0D1015;--dg-ink-2:#161B22;--dg-ink-3:#232A34;--dg-line:#E6EDF5;--dg-rim:#C9D4E0;--dg-shade:#04060A;--dg-accent:#3FE3CC;--dg-accent-hi:#CFFFF7;--dg-accent-lo:#168A7C;--dg-amber:#FFB23F;--dg-amber-hi:#FFE6BF;--dg-red:#FF4B5C;--dg-red-hi:#FFD0D5;--dg-grey:#8B95A3;--dg-grey-lo:#4A5361}svg{display:block;overflow:visible;transform-origin:50% 73.4%}' +
  // Signs of light in the glass: hidden ones are gone completely and cost nothing when idle.
  '.zeichen{display:none}:host([zeichen=frage]) .z-frage,:host([zeichen=mond]) .z-mond{display:inline;animation:zeichen .5s .16s both}' +
  '@keyframes zeichen{from{opacity:0}}@media (prefers-reduced-motion:reduce){.zeichen{animation:none!important}}';
const OCT =
  'points="80.72,63.13 70.93,72.92 57.07,72.92 47.28,63.13 47.28,49.27 57.07,39.48 70.93,39.48 80.72,49.27"';
const OCT2 =
  'points="79.89,62.78 70.58,72.09 57.42,72.09 48.11,62.78 48.11,49.62 57.42,40.31 70.58,40.31 79.89,49.62"';
function markup(u) {
  const U = id => `url(#${u}-${id})`,
    S = `href="#${u}-shape"`,
    C = `clip-path="url(#${u}-clip)"`;
  // like the wave while speaking: a bright thread with a soft glow below
  const thread = (className, path, color) =>
    `<g class="zeichen ${className}" fill="none" stroke-linecap="round" stroke-linejoin="round"><path d="${path}" stroke="var(--dg-${color})" stroke-opacity=".34" stroke-width="7"/><path d="${path}" stroke="var(--dg-${color}-hi)" stroke-width="2.7"/></g>`;
  const QUESTION =
    'M57.6 62.2C57.6 57.9 60.4 55.6 64.1 55.6C67.9 55.6 70.6 58 70.6 61.3C70.6 66 64.2 66.2 64.2 71.4M64.2 77.2V77.3';
  const MOON = 'M68.4 50.2A10.4 10.4 0 1 0 76.2 62.6A8.6 8.6 0 0 1 68.4 50.2Z';
  const tintEdge = (t, e) =>
    `<use ${S} fill="${U(t)}"/><use ${S} fill="none" stroke="${U(e)}" stroke-width="1.25"/>`;
  return `<svg viewBox="0 0 128 128" role="img" aria-label="Dirigent"><defs>${R2.defs.replaceAll('dg-r2-', u + '-')}
<path id="${u}-shape" vector-effect="non-scaling-stroke"/><path id="${u}-hl"/>
<clipPath id="${u}-clip"><use ${S}/></clipPath>
<linearGradient id="${u}-wv" gradientUnits="userSpaceOnUse" x1="25" x2="103" y1="0" y2="0"><stop offset="0" style="stop-color:var(--dg-accent-hi);stop-opacity:0"/><stop offset="0.12" style="stop-color:var(--dg-accent-hi);stop-opacity:0.85"/><stop offset="0.5" style="stop-color:#FFFFFF;stop-opacity:1"/><stop offset="0.88" style="stop-color:var(--dg-accent-hi);stop-opacity:0.85"/><stop offset="1" style="stop-color:var(--dg-accent-hi);stop-opacity:0"/></linearGradient>
<linearGradient id="${u}-wg" gradientUnits="userSpaceOnUse" x1="25" x2="103" y1="0" y2="0"><stop offset="0" style="stop-color:var(--dg-accent);stop-opacity:0"/><stop offset="0.12" style="stop-color:var(--dg-accent);stop-opacity:0.32"/><stop offset="0.5" style="stop-color:var(--dg-accent);stop-opacity:0.5"/><stop offset="0.88" style="stop-color:var(--dg-accent);stop-opacity:0.32"/><stop offset="1" style="stop-color:var(--dg-accent);stop-opacity:0"/></linearGradient>
</defs>
<ellipse class="shadow" cx="64" cy="97" rx="30" ry="4.6" fill="${U('shadow')}"/>
<g class="signback" opacity="0"><polygon ${OCT} fill="var(--dg-shade)" fill-opacity=".38"/><polygon ${OCT2} fill="var(--dg-red)"/><polygon ${OCT2} fill="${U('oct-deep')}"/><polygon ${OCT2} fill="${U('oct-sheen')}"/></g>
<use ${S} fill="${U('glass')}"/>
<use class="rim" ${S} fill="none" stroke="${U('rim')}" stroke-width="1.05"/>
<g ${C}><use href="#${u}-hl" fill="${U('spec')}"/></g>
<g class="L" data-s="idle" opacity="0">${tintEdge('t-idle', 'e-mint')}<g ${C}><g class="M"><g class="drift" opacity=".8"><ellipse cx="64" cy="83" rx="25" ry="9.5" fill="${U('lamp')}"/></g><ellipse class="donerip" cx="64" cy="82" rx="40" ry="8.5" fill="none" stroke="${U('ripple')}" stroke-width="1.3" vector-effect="non-scaling-stroke" opacity="0"/>${thread('z-mond', MOON, 'accent')}</g></g><use class="done" ${S} fill="none" stroke="var(--dg-accent-hi)" stroke-width="1.7" opacity="0"/></g>
<g class="L" data-s="listening" opacity="0">${tintEdge('t-listen', 'e-mint')}<g ${C}><g class="M"><g class="sig rings" opacity="0"><g class="pull"><ellipse class="ring" cx="64" cy="77" rx="36" ry="7.2" fill="none" stroke="var(--dg-accent-hi)" stroke-opacity="0.8" stroke-width="1.2" vector-effect="non-scaling-stroke"/><ellipse class="ring" cx="64" cy="77" rx="36" ry="7.2" fill="none" stroke="var(--dg-accent-hi)" stroke-opacity="0.8" stroke-width="1.2" vector-effect="non-scaling-stroke"/></g></g><ellipse class="lcore" cx="64" cy="78.5" rx="17" ry="4.2" fill="${U('lamp')}"/></g></g></g>
<g class="L" data-s="thinking" opacity="0">${tintEdge('t-think', 'e-mint')}<g ${C}><g class="M"><g class="orbit"><ellipse cx="64" cy="63" rx="20" ry="14.5" fill="${U('lamp-soft')}"/></g></g></g></g>
<g class="L" data-s="speaking" opacity="0">${tintEdge('t-speak', 'e-mint')}<g ${C}><g class="M"><ellipse class="score" cx="64" cy="84" rx="34" ry="7.5" fill="${U('lamp')}"/><g class="sig speak" opacity="0"><g class="wake"><ellipse class="rip" cx="64" cy="82" rx="40" ry="8.5" fill="none" stroke="${U('ripple')}" stroke-width="1.3" vector-effect="non-scaling-stroke"/><ellipse class="rip" cx="64" cy="82" rx="40" ry="8.5" fill="none" stroke="${U('ripple')}" stroke-width="1.3" vector-effect="non-scaling-stroke"/></g></g></g>
<g class="sig speak2" opacity="0"><path class="wglow" fill="none" stroke="${U('wg')}" stroke-width="4" stroke-linecap="round" vector-effect="non-scaling-stroke"/><path class="wline" fill="none" stroke="${U('wv')}" stroke-width="1.6" stroke-linecap="round" vector-effect="non-scaling-stroke"/></g></g></g>
<g class="L" data-s="confirm" opacity="0">${tintEdge('t-amber', 'e-amber')}<g ${C}><g class="M"><ellipse class="held" cx="64" cy="89" rx="30" ry="5.2" fill="${U('lamp-amber')}" opacity=".9"/>${thread('z-frage', QUESTION, 'amber')}</g></g></g>
<g class="L" data-s="stopped" opacity="0"><use ${S} fill="${U('grey')}"/><use ${S} fill="none" stroke="var(--dg-grey-lo)" stroke-width="1.1"/><g ${C}><use href="#${u}-hl" fill="${U('spec')}" fill-opacity=".28"/></g><ellipse class="signshadow" cx="64" cy="78.2" rx="17" ry="2.6" fill="${U('shadow')}" fill-opacity=".9" opacity="0"/></g>
<g class="L" data-s="error" opacity="0">${tintEdge('t-red', 'e-red')}<g ${C}><g class="M"><ellipse cx="64" cy="83" rx="26" ry="7" fill="${U('lamp-red')}"/></g></g><use class="flash" ${S} fill="var(--dg-red)" fill-opacity=".55" opacity="0"/></g>
</svg>`;
}

/* ------------------------------------------------------------------ the element */
let UID = 0;
const TARGET = {},
  HL = {},
  SHADOW = R2.shadow;
for (const s of STATES) {
  TARGET[s] = Float64Array.from(R2.shape[s]);
  HL[s] = Float64Array.from(R2.hl[s]);
}
const HLN = R2.hl.idle.length;
for (const s of STATES) {
  let a = 1e9,
    b = -1e9;
  for (let j = 1; j < F; j += 6) {
    a = Math.min(a, TARGET[s][j]);
    b = Math.max(b, TARGET[s][j]);
  }
  TALL[s] = b - a;
}
const LAG = new Float64Array(F),
  LAGH = new Float64Array(HLN); // stiffness factor per coordinate, from the idle contour
for (let j = 0; j < F; j += 2) LAG[j] = LAG[j + 1] = lag(TARGET.idle[j], TARGET.idle[j + 1]);
for (let j = 0; j < HLN; j += 2) LAGH[j] = LAGH[j + 1] = lag(HL.idle[j], HL.idle[j + 1]);
const LAGC = LAG.map(Math.sqrt),
  LAGHC = LAGH.map(Math.sqrt); // damping ratio stays the same

export class DirigentBlob extends HTMLElement {
  static get observedAttributes() {
    return ['state', 'theme', 'size', 'level', 'motion', 'timescale'];
  }
  constructor() {
    super();
    this._uid = 'dgm' + (++UID).toString(36) + Math.random().toString(36).slice(2, 6);
    this._state = 'idle';
    this._theme = 'dark';
    this._size = 128;
    this._lvl = 0;
    this._motion = 'auto';
    this._ts = 1;
    this._vis = true;
    this._t = 0;
    this._tin = 10;
    this._env = 0;
    this._lvlS = 0;
    this._lvlSlow = 0;
    this._kicks = [];
    this._lastKick = -1;
    this._wph = [0, 1.7, 4.1];
    this._cache = Object.create(null);
    this._rest = null;
    this._anims = [];
    const root = this.attachShadow({ mode: 'open' });
    root.innerHTML = `<style>${TOKENS}</style>` + markup(this._uid);
    this._svg = root.querySelector('svg');
    const q = s => root.querySelector(s),
      qa = s => [...root.querySelectorAll(s)];
    this._shapeEl = root.getElementById(this._uid + '-shape');
    this._hlEl = root.getElementById(this._uid + '-hl');
    this._shadow = q('.shadow');
    this._signback = q('.signback');
    this._signshadow = q('.signshadow');
    this._L = {};
    for (const g of qa('.L')) this._L[g.dataset.s] = g;
    this._M = qa('.M');
    this._drift = q('.drift');
    this._rings = q('.rings');
    this._ringEls = qa('.ring');
    this._pull = q('.pull');
    this._lcore = q('.lcore');
    this._orbit = q('.orbit');
    this._score = q('.score');
    this._speak = q('.speak');
    this._speak2 = q('.speak2');
    this._wake = q('.wake');
    this._rips = qa('.rip');
    this._wline = q('.wline');
    this._wglow = q('.wglow');
    this._wv = root.getElementById(this._uid + '-wv');
    this._wg = root.getElementById(this._uid + '-wg');
    this._held = q('.held');
    this._flash = q('.flash');
    this._done = q('.done');
    this._donerip = q('.donerip');
    this._doneAt = -10;
    this._P = new Float64Array(F);
    this._H = new Float64Array(HLN);
    this._init();
  }

  attributeChangedCallback(name, _o, v) {
    if (name === 'state') this.state = v;
    else if (name === 'theme') this.theme = v;
    else if (name === 'size') this.size = v;
    else if (name === 'level') this.level = v;
    else if (name === 'motion') {
      this._motion = v || 'auto';
      this._wakeUp();
    } else if (name === 'timescale') {
      const t = parseFloat(v);
      this._ts = isFinite(t) ? clamp(t, 0.05, 2) : 1;
      for (const a of this._anims) a.playbackRate = this._ts;
    }
  }
  get state() {
    return this._state;
  }
  set state(v) {
    v = ALIAS[v] || v;
    if (!STATES.includes(v) || v === this._state) return;
    this._apply(v, !this._born);
    this._wakeUp();
  }
  get theme() {
    return this._theme;
  }
  set theme(v) {
    v = v === 'light' ? 'light' : 'dark';
    if (v === this._theme) return;
    this._theme = v;
    this._wakeUp();
  }
  get size() {
    return this._size;
  }
  set size(v) {
    const n = clamp(parseFloat(v) || 128, 16, 1024);
    this._size = n;
    this.style.width = this.style.height = n + 'px';
    this._svg.setAttribute('width', n);
    this._svg.setAttribute('height', n);
    this._wakeUp();
  }
  get level() {
    return this._lvl;
  }
  set level(v) {
    const n = clamp(parseFloat(v) || 0, 0, 1);
    if (n === this._lvl) return;
    this._lvl = n;
    if (!this._rest || this._state === 'listening' || this._state === 'speaking') this._wakeUp();
  }
  flow(vx, vy) {
    if (this.reduced) return;
    // a drop of this size at 21 body lengths per second is fully stretched
    const v = Math.hypot(vx, vy),
      m = v > 1 ? Math.tanh(v / (this._size * 21)) / v : 0,
      s = this._s;
    const mx = m * v > 0.02 ? vx * m : 0,
      my = m * v > 0.02 ? vy * m : 0;
    if (mx === s.mx.t && my === s.my.t) return;
    s.mx.to(mx);
    s.my.to(my);
    this._wakeUp();
  }
  pointTo(x = 0, y = 0) {
    // It points by itself: the drop stays what it is and needs no hand.
    const l = Math.hypot(x, y),
      s = this._s;
    s.zx.to(l > 1 ? x / l : 0);
    s.zy.to(l > 1 ? y / l : 0);
    if (this.reduced) {
      s.zx.snap();
      s.zy.snap();
    }
    this._wakeUp();
  }
  get motion() {
    return this._motion;
  }
  set motion(v) {
    this.setAttribute('motion', v);
  }
  get timescale() {
    return this._ts;
  }
  set timescale(v) {
    this.setAttribute('timescale', v);
  }
  get reduced() {
    return this._motion === 'off' || (this._motion !== 'on' && !!(reduceMQ && reduceMQ.matches));
  }
  connectedCallback() {
    if (!this.style.width) this.size = this.getAttribute('size') || this._size;
    CLK.set.add(this);
    if (io) io.observe(this);
    this._born = true;
    this._render();
    this._wakeUp();
  }
  disconnectedCallback() {
    this._exitRest();
    CLK.set.delete(this);
    if (io) io.unobserve(this);
  }
  _wakeUp() {
    this._exitRest();
    wake();
  }

  _init() {
    this._x = new Float64Array(TARGET.idle);
    this._v = new Float64Array(F);
    this._t1 = new Float64Array(TARGET.idle);
    this._hx = new Float64Array(HL.idle);
    this._hv = new Float64Array(HLN);
    this._ht = new Float64Array(HL.idle);
    this._shapeActive = false;
    const S = (x, k = K_SHAPE) => new Spring(x, k[0], k[1]);
    this._s = {
      shY: S(SHADOW.idle[0]),
      shX: S(SHADOW.idle[1]),
      shO: S(SHADOW.idle[2]),
      rot: S(0, K_ROT),
      jolt: S(0, K_JOLT),
      mx: S(0, K_FLOW),
      my: S(0, K_FLOW),
      sq: S(0, K_SQ),
      zx: S(0, K_TIP),
      zy: S(0, K_TIP),
      rings: S(0, K_OUT),
      speak: S(0, K_OUT),
      sign: S(0, K_OUT),
      sY: S(6, K_SHAPE),
      sS: S(0.8, K_SHAPE),
      aIdle: S(1, K_AMB),
      aListen: S(0, K_AMB),
      aThink: S(0, K_AMB),
      aSpeak: S(0, K_AMB),
      aConfirm: S(0, K_AMB),
    };
    this._w = {};
    for (const s of STATES) this._w[s] = new Spring(s === 'idle' ? 1 : 0, K_X[0], K_X[1]);
    this._sl = Object.values(this._s).concat(Object.values(this._w));
    this._apply('idle', true);
  }

  _apply(next, instant) {
    const prev = this._state,
      red = this.reduced,
      s = this._s;
    this._state = next;
    this._tin = 0;
    this._t1.set(TARGET[next]);
    this._ht.set(HL[next]);
    this._shapeActive = true;
    const crit = k => (red ? [k[0], 2 * Math.sqrt(k[0])] : k);
    this._kS = crit(K_SHAPE);
    for (const q of [s.shY, s.shX, s.shO]) q.to(q.t, ...this._kS);
    s.shY.to(SHADOW[next][0]);
    s.shX.to(SHADOW[next][1]);
    s.shO.to(SHADOW[next][2]);
    const amb = {
      idle: 'aIdle',
      listening: 'aListen',
      thinking: 'aThink',
      speaking: 'aSpeak',
      confirm: 'aConfirm',
    };
    for (const st in amb) s[amb[st]].to(st === next ? 1 : 0);
    // light layers: same family cross-fades, another family goes out first (the new one is gated in _advance)
    for (const st of STATES)
      if (st !== next) this._w[st].to(0, ...(FAM[st] === FAM[next] ? K_X : K_LOUT));
    // follow-through: the drop turns a few degrees and settles; error: r2's damped jolt
    if (!instant && !red && prev !== next) {
      s.rot.v += (STATES.indexOf(next) > STATES.indexOf(prev) ? 1 : -1) * 1.0;
      if (next === 'error') s.jolt.v += -165;
      s.sq.v += clamp((TALL[next] - TALL[prev]) / 40, -1, 1) * 2.6;
      if (next === 'idle' && (prev === 'thinking' || prev === 'speaking')) this._doneAt = this._t; // finished: the light blooms once
    }
    if (instant) {
      this._x.set(TARGET[next]);
      this._v.fill(0);
      this._hx.set(HL[next]);
      this._hv.fill(0);
      this._shapeActive = false;
      for (const q of this._sl) q.snap();
      for (const st of STATES) {
        this._w[st].x = this._w[st].t = st === next ? 1 : 0;
        this._w[st].v = 0;
      }
      const want = SIGNAL_OF[next];
      for (const n of SIGNALS) {
        s[n].x = s[n].t = n === want ? 1 : 0;
        s[n].v = 0;
      }
      if (want === 'sign') {
        s.sY.x = s.sY.t = 0;
        s.sS.x = s.sS.t = 1;
      }
    }
  }

  _frame(dt) {
    if (this._rest) return false;
    const st = this._state,
      settled = !this._shapeActive && this._restAll() && this._t - this._doneAt > DONE_S;
    if (
      settled &&
      (st === 'stopped' || st === 'error' || (this.reduced && (st === 'idle' || st === 'confirm')))
    )
      return false;
    if (settled && (st === 'idle' || st === 'confirm') && typeof this._svg.animate === 'function') {
      this._enterRest();
      return false;
    }
    this._advance(Math.min(dt, MAX_DT) * this._ts);
    this._render();
    return true;
  }
  _restAll() {
    for (const q of this._sl) if (!q.rest) return false;
    return true;
  }

  /* rest mode: idle light drift and confirm glow run as WAAPI animations, the loop sleeps */
  _enterRest() {
    if (this._rest) return;
    const idle = this._state === 'idle',
      t0 = this._t;
    this._rest = { t0 };
    this._render();
    const P = idle ? 7.2 : 3.6,
      start = (((t0 / P) % 1) + 1) % 1;
    const opts = { duration: P * 1000, iterations: Infinity, iterationStart: start };
    if (idle) {
      this._anims = [
        this._drift.animate(
          [
            { transform: 'translate(-4px,0px)', opacity: 0.66, easing: 'ease-in-out' },
            { transform: 'translate(4px,-1.2px)', opacity: 0.92, easing: 'ease-in-out' },
            { transform: 'translate(-4px,0px)', opacity: 0.66 },
          ],
          opts,
        ),
      ];
      const lo = `scale(${1 + BREATH[0]},${1 - BREATH[1]})`,
        hi = `scale(${1 - BREATH[0]},${1 + BREATH[1]})`;
      this._anims.push(
        this._svg.animate(
          [
            { transform: lo, easing: 'ease-in-out' },
            { transform: hi, easing: 'ease-in-out' },
            { transform: lo },
          ],
          {
            duration: P_BREATH * 1000,
            iterations: Infinity,
            iterationStart: (((t0 / P_BREATH) % 1) + 1) % 1,
          },
        ),
      );
    } else {
      this._held.style.transformBox = 'fill-box';
      this._held.style.transformOrigin = 'center';
      this._anims = [
        this._held.animate(
          [
            { transform: 'scale(.94,1)', opacity: 0.72, easing: 'ease-in-out' },
            { transform: 'scale(1.04,1)', opacity: 1, easing: 'ease-in-out' },
            { transform: 'scale(.94,1)', opacity: 0.72 },
          ],
          opts,
        ),
      ];
    }
    for (const a of this._anims) {
      a.playbackRate = this._ts;
      if (!this._vis) a.pause();
    }
  }
  _exitRest() {
    if (!this._rest) return;
    const a = this._anims[0],
      e = a && a.currentTime ? a.currentTime / 1000 : 0;
    for (const x of this._anims) x.cancel();
    this._t = this._rest.t0 + e;
    this._rest = null;
    this._anims = [];
    this._render();
  }

  _advance(dt) {
    if (dt <= 0) return;
    const s = this._s,
      st = this._state,
      red = this.reduced;
    this._t += dt;
    this._tin += dt;
    const lv = this._lvl;
    this._env += (lv - this._env) * (1 - Math.exp(-dt / (lv > this._env ? 0.05 : 0.05)));
    this._lvlS += (lv - this._lvlS) * (1 - Math.exp(-dt / (lv > this._lvlS ? 0.07 : 0.22)));
    const rise = lv - this._lvlSlow;
    this._lvlSlow += (lv - this._lvlSlow) * (1 - Math.exp(-dt / 0.12));
    if (st === 'speaking' && !red && rise > 0.12 && this._t - this._lastKick > 0.09) {
      this._lastKick = this._t;
      this._kicks.push({ t0: this._t, a: clamp(rise / 0.45, 0.35, 1) });
      if (this._kicks.length > 4) this._kicks.shift();
    }
    if (this._kicks.length && this._t - this._kicks[0].t0 > 0.55) this._kicks.shift();
    // light of the new state: waits while light of another family is still visible
    let other = 0;
    for (const x of STATES) if (FAM[x] !== FAM[st]) other = Math.max(other, this._w[x].x);
    const w = this._w[st];
    if (other < GATE || red) w.to(1, ...K_X);
    else w.to(Math.min(w.x, w.t), ...K_LOUT);
    // inner signals: the old one leaves fast, the new one waits until it is invisible
    const want = SIGNAL_OF[st];
    for (const n of SIGNALS) {
      const q = s[n];
      if (n !== want) {
        q.to(0, ...K_OUT);
        continue;
      }
      let o = 0;
      for (const m of SIGNALS) if (m !== n) o = Math.max(o, VIS(s[m].x));
      if (o <= 0 && this._tin >= (red ? 0 : SIG_DELAY[n])) {
        if (n === 'sign' && q.x < 0.02 && q.t === 0) {
          s.sY.x = 6;
          s.sS.x = 0.8;
          s.sY.v = s.sS.v = 0;
        }
        q.to(1, ...K_IN);
      } else q.to(0, ...K_OUT);
    }
    if (want === 'sign' && s.sign.t === 1) {
      s.sY.to(0, ...this._kS);
      s.sS.to(1, ...this._kS);
    } else {
      s.sY.to(3, ...K_OUT);
      s.sS.to(0.92, ...K_OUT);
    }
    const e = this._env,
      sp = red ? 0.3 : 1;
    this._wph[0] += dt * sp * (1.1 + 5.2 * e);
    this._wph[1] -= dt * sp * (1.5 + 6.8 * e);
    this._wph[2] += dt * sp * (2.0 + 9.0 * e);
    const n = Math.max(1, Math.ceil(dt / H_STEP)),
      h = dt / n,
      [k, c] = this._kS;
    for (let i = 0; i < n; i++) {
      if (this._shapeActive) {
        const x = this._x,
          v = this._v,
          t = this._t1,
          hx = this._hx,
          hv = this._hv,
          ht = this._ht;
        for (let j = 0; j < F; j++) {
          const q = red ? 1 : LAG[j];
          v[j] += (-k * q * (x[j] - t[j]) - c * LAGC[j] * v[j]) * h;
          x[j] += v[j] * h;
        }
        for (let j = 0; j < HLN; j++) {
          const q = red ? 1 : LAGH[j];
          hv[j] += (-k * q * (hx[j] - ht[j]) - c * LAGHC[j] * hv[j]) * h;
          hx[j] += hv[j] * h;
        }
      }
      for (const q of this._sl) if (!q.rest) q.step(h);
    }
    if (this._shapeActive) {
      let ok = true;
      for (let j = 0; j < F; j++)
        if (Math.abs(this._x[j] - this._t1[j]) > 0.004 || Math.abs(this._v[j]) > 0.02) {
          ok = false;
          break;
        }
      if (ok) {
        this._x.set(this._t1);
        this._v.fill(0);
        this._hx.set(this._ht);
        this._hv.fill(0);
        this._shapeActive = false;
      }
    }
    for (const q of this._sl) if (q.rest) q.snap();
  }

  _render() {
    if (!this._svg) return;
    const s = this._s,
      red = this.reduced,
      t = this._t,
      X = this._x,
      P = this._P;
    // live centre of the spring contour
    let x0 = 1e9,
      x1 = -1e9,
      y0 = 1e9,
      y1 = -1e9;
    for (let j = 0; j < F; j += 6) {
      x0 = Math.min(x0, X[j]);
      x1 = Math.max(x1, X[j]);
      y0 = Math.min(y0, X[j + 1]);
      y1 = Math.max(y1, X[j + 1]);
    }
    const cx = (x0 + x1) / 2,
      cy = (y0 + y1) / 2;
    // r2 transform chain: rig (error jolt) . lvl (voice level) . turn (thinking sway + follow-through)
    const aT = red ? 0 : s.aThink.x,
      ph = (t / 3.2) % 1,
      beat = track(BEAT, E_BEAT, ph);
    const turn = mat.mul(
      mat.about(
        64,
        63,
        mat.mul(mat.rot(beat[0] * aT * DEG), mat.scale(lerp(1, beat[1], aT), lerp(1, beat[2], aT))),
      ),
      mat.about(cx, cy, mat.rot(red ? 0 : s.rot.x)),
    );
    const L = this._lvlS,
      E = this._env,
      aL = s.aListen.x,
      aS = s.aSpeak.x;
    const lsx = 1 + aL * (0.02 - 0.07 * L) + aS * (-0.015 + 0.03 * E),
      lsy = 1 + aL * (0.06 - 0.2 * L) + aS * (-0.05 + 0.09 * E);
    // breathing (idle, 4.8 s) and anticipation stand on the base line; in rest mode the breathing runs as an animation of the svg
    const br =
        this._rest || red
          ? 0
          : s.aIdle.x * (2 * E_INOUT(1 - Math.abs(1 - 2 * ((t / P_BREATH) % 1))) - 1),
      sq = red ? 0 : s.sq.x;
    const lvl = mat.mul(
      mat.about(
        64,
        BASE,
        mat.scale((1 - BREATH[0] * br) * (1 + 0.7 * sq), (1 + BREATH[1] * br) * (1 - sq)),
      ),
      mat.about(64, 86, mat.scale(lsx, lsy)),
    );
    const fx = red ? 0 : s.mx.x,
      fy = red ? 0 : s.my.x,
      fm = Math.min(Math.hypot(fx, fy), 1.15);
    const j = red ? 0 : s.jolt.x,
      jk = clamp(-j / 3.6, -1, 1);
    const rig = mat.about(
      64,
      94,
      mat.mul(
        [1, 0, 0, 1, j, 0],
        mat.scale(
          1 + 0.03 * Math.max(0, jk) - 0.02 * Math.max(0, -jk),
          1 - 0.04 * Math.max(0, jk) + 0.02 * Math.max(0, -jk),
        ),
      ),
    );
    const M = mat.mul(rig, mat.mul(lvl, turn)),
      Mh = mat.mul(rig, lvl);
    for (let i = 0; i < F; i += 2) {
      const x = X[i],
        y = X[i + 1];
      P[i] = M[0] * x + M[2] * y + M[4];
      P[i + 1] = M[1] * x + M[3] * y + M[5];
    }
    if (fm > 0.004) this._stretch(P, F, fx, fy, fm);
    const zx = s.zx.x,
      zy = s.zy.x,
      zm = Math.min(Math.hypot(zx, zy), 1.15);
    if (zm > 0.01) this._stretchTip(P, F, zx, zy, zm);
    let d = 'M' + f2(P[0]) + ' ' + f2(P[1]);
    for (let i = 0; i < N; i++) {
      const a = i * 6,
        b = ((i + 1) % N) * 6;
      d +=
        'C' +
        f2(P[a + 2]) +
        ' ' +
        f2(P[a + 3]) +
        ' ' +
        f2(P[a + 4]) +
        ' ' +
        f2(P[a + 5]) +
        ' ' +
        f2(P[b]) +
        ' ' +
        f2(P[b + 1]);
    }
    this._attr(this._shapeEl, 'd', d + 'Z');
    // highlight: r2's per-state crescent, fixed to the light (no turn), clipped to the live silhouette
    const HX = this._hx,
      H = this._H;
    for (let i = 0; i < HLN; i += 2) {
      const x = HX[i],
        y = HX[i + 1];
      H[i] = Mh[0] * x + Mh[2] * y + Mh[4];
      H[i + 1] = Mh[1] * x + Mh[3] * y + Mh[5];
    }
    if (fm > 0.004) this._stretch(H, HLN, fx, fy, fm);
    const hn = HLN / 6;
    let hd = 'M' + f2(H[0]) + ' ' + f2(H[1]);
    for (let i = 0; i < hn; i++) {
      const a = i * 6,
        b = ((i + 1) % hn) * 6;
      hd +=
        'C' +
        f2(H[a + 2]) +
        ' ' +
        f2(H[a + 3]) +
        ' ' +
        f2(H[a + 4]) +
        ' ' +
        f2(H[a + 5]) +
        ' ' +
        f2(H[b]) +
        ' ' +
        f2(H[b + 1]);
    }
    this._attr(this._hlEl, 'd', hd + 'Z');
    // contact shadow: r2 per-state values, follows the voice squash and the turn of the base
    const shx = s.shX.x * lsx * (1 - 0.3 * Math.min(fm, 1)),
      shc = 64 - (94 - cy) * Math.sin(red ? 0 : s.rot.x) + j;
    this._attr(
      this._shadow,
      'transform',
      `translate(${f2(shc)} ${f2(97 + s.shY.x)}) scale(${f2(shx)} 1) translate(-64 -97)`,
    );
    this._attr(this._shadow, 'opacity', f2(s.shO.x * (1 - 0.85 * Math.min(fm, 1)))); // in flight the ground is far away
    // light layers and the shared body transform for everything inside them
    const Ms = mat.str(fm > 0.004 ? mat.mul([1, 0, 0, 1, -6.5 * fx, -5 * fy], M) : M); // the light sloshes behind the glass
    for (const st of STATES) this._attr(this._L[st], 'opacity', f2(clamp(this._w[st].x, 0, 1)));
    for (const g of this._M)
      if (g.parentNode.parentNode.getAttribute('opacity') !== '0') this._attr(g, 'transform', Ms);
    // finished: the edge lights up once and a ring runs outward
    const du = (t - this._doneAt) / DONE_S,
      dg =
        !red && du >= 0 && du < 1
          ? du < 0.13
            ? E_EASEOUT(du / 0.13)
            : 1 - E_INOUT((du - 0.13) / 0.87)
          : 0;
    this._attr(this._done, 'opacity', f2(0.85 * dg));
    this._attr(this._donerip, 'opacity', f2(dg));
    if (dg > 0)
      this._attr(
        this._donerip,
        'transform',
        `translate(64 82) scale(${(0.3 + 0.75 * E_OUT(du)).toFixed(4)}) translate(-64 -82)`,
      );
    // idle: the light wanders slowly (r2 dgR2-drift, 7.2 s); confirm: the held glow breathes (3.6 s)
    if (!this._rest) {
      const ai = red ? 0 : s.aIdle.x,
        u = E_INOUT(1 - Math.abs(1 - 2 * ((t / 7.2) % 1)));
      this._attr(
        this._drift,
        'transform',
        `translate(${f2(lerp(-4, 4, u) * ai)} ${f2(lerp(0, -1.2, u) * ai)})`,
      );
      this._attr(
        this._drift,
        'opacity',
        f2(Math.min(1, lerp(0.8, lerp(0.66, 0.92, u), ai) + 0.35 * dg)),
      );
      const ac = red ? 0 : s.aConfirm.x,
        uc = E_INOUT(1 - Math.abs(1 - 2 * ((t / 3.6) % 1)));
      this._attr(this._held, 'opacity', f2(lerp(0.9, lerp(0.72, 1, uc), ac)));
      this._attr(
        this._held,
        'transform',
        `translate(64 89) scale(${lerp(1, lerp(0.94, 1.04, uc), ac).toFixed(4)} 1) translate(-64 -89)`,
      );
    }
    // listening: rings contract to the centre (r2 dgR2-in, 1.4 s), brightness follows the mic
    if (this._w.listening.x > 0.002) {
      this._attr(this._rings, 'opacity', f2(VIS(s.rings.x)));
      this._attr(this._pull, 'opacity', f2(lerp(0.35 + 0.65 * L, 1, 0)));
      [
        [0.78, 0.75],
        [0.44, 0.5],
      ].forEach(([s0, o0], k) => {
        const r = red ? [s0, o0] : RING((t / 1.4 + k * 0.5) % 1),
          sc = r[0] * (0.92 + 0.08 * s.rings.x);
        this._attr(
          this._ringEls[k],
          'transform',
          `translate(64 78) scale(${sc.toFixed(4)}) translate(-64 -78)`,
        );
        this._attr(this._ringEls[k], 'opacity', f2(r[1]));
      });
      this._attr(
        this._lcore,
        'transform',
        `translate(64 78.5) scale(${(1.25 - 0.5 * L * aL - 0.25 * (1 - aL)).toFixed(4)} 1) translate(-64 -78.5)`,
      );
      this._attr(this._lcore, 'opacity', f2(0.5 + 0.5 * L));
    }
    // thinking: the light orbits (3.2 s) and breathes in three lobes (1.0667 s), r2 transform order
    if (this._w.thinking.x > 0.002) {
      const ang = red ? 0 : ph * 360,
        ul = E_INOUT(1 - Math.abs(1 - 2 * ((t / 1.0667) % 1))),
        sc = red ? 1 : lerp(1.04, 0.88, ul),
        ty = red ? -14 : lerp(-14, -7, ul);
      this._attr(
        this._orbit,
        'transform',
        `rotate(${f2(ang)} 64 63) translate(0 ${f2(ty)}) scale(${sc.toFixed(4)})`,
      );
    }
    // speaking: core and wake follow the voice, ripples travel outward (1.6 s), the wave line follows syllables
    const ws = s.speak.x;
    if (this._w.speaking.x > 0.002) {
      this._attr(
        this._score,
        'transform',
        `translate(64 84) scale(${(0.75 + 0.35 * E).toFixed(4)} ${(0.8 + 0.4 * E).toFixed(4)}) translate(-64 -84)`,
      );
      this._attr(this._score, 'opacity', f2(0.45 + 0.55 * E));
      this._attr(this._speak, 'opacity', f2(VIS(ws)));
      this._attr(
        this._wake,
        'transform',
        `translate(64 82) scale(${(0.85 + 0.15 * E).toFixed(4)}) translate(-64 -82)`,
      );
      this._attr(this._wake, 'opacity', f2(0.25 + 0.75 * E));
      [
        [0.5, 0.9],
        [0.86, 0.45],
      ].forEach(([s0, o0], k) => {
        const r = red ? [s0, o0] : RIP((t / 1.6 + k * 0.5) % 1);
        this._attr(
          this._rips[k],
          'transform',
          `translate(64 82) scale(${r[0].toFixed(4)}) translate(-64 -82)`,
        );
        this._attr(this._rips[k], 'opacity', f2(r[1]));
      });
    }
    this._attr(this._speak2, 'opacity', f2(VIS(ws)));
    if (VIS(ws) > 0) this._waveRender(P, y0, y1, ws, red);
    // stop sign: rises from behind the drop (r2 translate(0,6) scale(.8) to rest)
    const so = VIS(s.sign.x),
      sgn = `translate(64 76) translate(0 ${f2(s.sY.x)}) scale(${s.sS.x.toFixed(4)}) translate(-64 -76)`;
    this._attr(this._signback, 'opacity', f2(so));
    this._attr(this._signshadow, 'opacity', f2(so));
    if (so > 0) {
      this._attr(this._signback, 'transform', sgn);
      this._attr(this._signshadow, 'transform', sgn);
    }
    // error: r2's double flash on entry (480 ms)
    this._attr(
      this._flash,
      'opacity',
      f2(
        this._state === 'error' && !red
          ? track(FLASH, E_EASEOUT, clamp(this._tin / 0.48, 0, 1))[0]
          : 0,
      ),
    );
  }

  // flight: rounder in front, a tapering tail behind, roughly the same volume
  _stretch(A, n, fx, fy, m) {
    const len = Math.hypot(fx, fy),
      ux = fx / len,
      uy = fy / len,
      cx = 64,
      cy = 68,
      R = 42;
    for (let i = 0; i < n; i += 2) {
      const dx = A[i] - cx,
        dy = A[i + 1] - cy,
        t = Math.max(0, -(dx * ux + dy * uy) / R),
        q = Math.min(t * t, 1.4);
      const a = (dx * ux + dy * uy) * (1 + 0.12 * m) - 15 * m * q,
        p = (dy * ux - dx * uy) * (1 - 0.13 * m) * (1 - 0.3 * m * q);
      A[i] = cx + a * ux - p * uy;
      A[i + 1] = cy + a * uy + p * ux;
    }
  }
  // Pointing: the drop gets rounder and runs out into a soft tip towards the goal. Computed from
  // the centre, otherwise the flat base would get an edge and the tip would look different in every
  // direction.
  _stretchTip(A, n, zx, zy, m) {
    const w0 = Math.atan2(zy, zx),
      cx = 64,
      cy = 64;
    for (let i = 0; i < n; i += 2) {
      const dx = A[i] - cx,
        dy = A[i + 1] - cy,
        r = Math.hypot(dx, dy) || 1,
        w = Math.atan2(dy, dx) - w0,
        t = Math.abs(Math.atan2(Math.sin(w), Math.cos(w)));
      const q =
        (r +
          (33.5 - r) * 0.72 * m +
          m * (10 * Math.exp(-((t / 0.72) ** 2)) + 13 * Math.exp(-((t / 0.3) ** 2)))) /
        r;
      A[i] = cx + dx * q;
      A[i + 1] = cy + dy * q;
    }
  }
  _waveRender(P, y0, y1, ws, red) {
    // live contour bounds after the transform
    let a = 1e9,
      b = -1e9;
    for (let j = 1; j < F; j += 6) {
      a = Math.min(a, P[j]);
      b = Math.max(b, P[j]);
    }
    const yw = a + (b - a) * 0.4,
      span = this._chord(P, yw);
    if (!span) return;
    const e = this._env,
      wk = Math.pow(ws, 1.5),
      amp = wk * (1.2 + 6.0 * Math.pow(e, 1.15)) * (red ? 0.45 : 1); // speech always shows a clear wave, dips between syllables
    const bx = (span[0] + span[1]) / 2,
      sc = 0.92 + 0.08 * ws,
      xl = bx + (span[0] - bx) * sc,
      xr = bx + (span[1] - bx) * sc;
    const kicks = this._kicks.map(k => {
      const age = this._t - k.t0,
        g = 0.25 + 0.75 * sstep(0, 0.045, age);
      return [10 + 95 * age, -4.2 * k.a * g * Math.pow(Math.max(0, 1 - age / 0.55), 1.5) * wk];
    });
    const pts = [],
      M = 34;
    for (let i = 0; i < M; i++) {
      const u = i / (M - 1),
        x = xl + (xr - xl) * u,
        tp = sstep(0, 0.12, u) * sstep(0, 0.12, 1 - u);
      let y =
        amp *
        (0.62 * Math.sin((x * TAU) / 54 + this._wph[0]) +
          0.3 * Math.sin((x * TAU) / 33 + this._wph[1]) +
          0.15 * e * Math.sin((x * TAU) / 20 + this._wph[2]));
      for (const [dx, ka] of kicks) {
        const u1 = (x - bx - dx) / 6.5,
          u2 = (x - bx + dx) / 6.5;
        y += ka * (Math.exp((-u1 * u1) / 2) + Math.exp((-u2 * u2) / 2));
      }
      pts.push(x, yw + tp * y);
    }
    const d = this._smooth(pts);
    this._attr(this._wline, 'd', d);
    this._attr(this._wglow, 'd', d);
    const ks = Math.sqrt(this._size / 128); // r2 widths at 128 px (4 px glow, 1.6 px core), more presence when larger
    this._attr(this._wglow, 'stroke-width', f2(4 * ks));
    this._attr(this._wline, 'stroke-width', f2(1.6 * ks));
    for (const g of [this._wv, this._wg]) {
      this._attr(g, 'x1', f2(xl));
      this._attr(g, 'x2', f2(xr));
    }
  }
  _chord(P, yw) {
    let xl = 1e9,
      xr = -1e9,
      px = 0,
      py = 0,
      first = true;
    const hit = (ax, ay, bx2, by2) => {
      if ((ay - yw) * (by2 - yw) <= 0 && ay !== by2) {
        const xi = ax + ((yw - ay) / (by2 - ay)) * (bx2 - ax);
        xl = Math.min(xl, xi);
        xr = Math.max(xr, xi);
      }
    };
    for (let i = 0; i < N; i++) {
      const j = i * 6,
        n = ((i + 1) % N) * 6;
      for (let q = 0; q < 4; q++) {
        const tt = q / 4,
          mt = 1 - tt;
        const x =
          mt * mt * mt * P[j] +
          3 * mt * mt * tt * P[j + 2] +
          3 * mt * tt * tt * P[j + 4] +
          tt * tt * tt * P[n];
        const y =
          mt * mt * mt * P[j + 1] +
          3 * mt * mt * tt * P[j + 3] +
          3 * mt * tt * tt * P[j + 5] +
          tt * tt * tt * P[n + 1];
        if (!first) hit(px, py, x, y);
        px = x;
        py = y;
        first = false;
      }
    }
    hit(px, py, P[0], P[1]);
    return xr > xl ? [xl, xr] : null;
  }
  _smooth(p) {
    const n = p.length / 2;
    let d = 'M' + f2(p[0]) + ' ' + f2(p[1]);
    for (let i = 0; i < n - 1; i++) {
      const i0 = Math.max(0, i - 1),
        i2 = i + 1,
        i3 = Math.min(n - 1, i + 2);
      d +=
        'C' +
        f2(p[i * 2] + (p[i2 * 2] - p[i0 * 2]) / 6) +
        ' ' +
        f2(p[i * 2 + 1] + (p[i2 * 2 + 1] - p[i0 * 2 + 1]) / 6) +
        ' ' +
        f2(p[i2 * 2] - (p[i3 * 2] - p[i * 2]) / 6) +
        ' ' +
        f2(p[i2 * 2 + 1] - (p[i3 * 2 + 1] - p[i * 2 + 1]) / 6) +
        ' ' +
        f2(p[i2 * 2]) +
        ' ' +
        f2(p[i2 * 2 + 1]);
    }
    return d;
  }
  _attr(node, name, val) {
    const key = name + (node.__k || (node.__k = Math.random().toString(36).slice(2, 8)));
    if (this._cache[key] !== val) {
      this._cache[key] = val;
      node.setAttribute(name, val);
      // invisible layers leave the render tree (saves gradient rasterising, about 2 % of a core)
      if (name === 'opacity') {
        const off = +val < 0.004;
        if (node.__off !== off) {
          node.__off = off;
          node.style.display = off ? 'none' : '';
        }
      }
    }
  }
}

DirigentBlob.outlines = R2.shape; // morph.js forms the same body from the same outlines
if (typeof customElements !== 'undefined' && !customElements.get('dirigent-blob'))
  customElements.define('dirigent-blob', DirigentBlob);
if (typeof window !== 'undefined') window.DirigentBlobKit = { makeVoice, LABEL_DE, STATES, clock };
