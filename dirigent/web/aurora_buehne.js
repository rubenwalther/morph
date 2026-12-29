// Aurora on the stage (aurora.js): she lives above the taskbar, bottom centre, and always returns
// there, even when dragged away. There she rests, listens, thinks and speaks. She takes off only to
// point, click and explain, and then flies home.
// This file comes before figuren.js in the same module and uses what buehne.js provides. While
// Morph is chosen, flug is empty and nothing of this runs.
// flyTo(x, y): there (middle of the figure). pointAt(x, y): with the tip exactly on this place,
// like a mouse pointer. goHome(): home. hold(x, y): she hangs on the mouse. work: what she becomes
// while Morph works (aurora_arbeit.js).
// how long she stays afterwards: after the click; until the click if it is still to come; beside a
// mark; otherwise
const STAY_MS = { klick: 550, zeig: 4000, marke: 2600, neben: 1200, tinte: 320 };
// CLICK_OFFSET: when clicking, her middle is this far to the lower right of the place, at size 1.
// DOME_RADIUS, HOVER_HEIGHT: her radius and how high she hovers above the taskbar, in units (128
// are one size).
const CLICK_OFFSET = [26, 30],
  DOME_RADIUS = 30.5,
  HOVER_HEIGHT = 41.5;
const isAtBottom = y => floorY() - (HOVER_HEIGHT * 120 * figureScale) / 128 - y < 46;

// The plop when she comes home from a flight: a drop falling into water, very quiet and a good
// tenth of a second. Whether it may sound is decided by the main program in advance (controls.py):
// never during a call or a recording or when it is quiet. Never into a word, and never more often
// than every few seconds. In between the audio output is closed again.
const PLOP = { isOn: false, lastAt: -1e9, pauseMs: 5000, volume: 0.045, audio: null, timer: 0 };
function playPlop(soon) {
  // soon: she is on her way. The audio output opens already, otherwise the sound would come too
  // late.
  if (
    !PLOP.isOn ||
    reducedMotion ||
    document.hidden ||
    ['listening', 'speaking', 'confirm'].includes(figureState) ||
    performance.now() - PLOP.lastAt < PLOP.pauseMs
  )
    return;
  try {
    const audio = (PLOP.audio ||= new AudioContext({ latencyHint: 'interactive' }));
    clearTimeout(PLOP.timer);
    PLOP.timer = setTimeout(() => audio.suspend(), 1500);
    if (audio.state === 'suspended') audio.resume();
    if (soon) return;
    PLOP.lastAt = performance.now();
    const start = audio.currentTime + 0.004,
      oscillator = audio.createOscillator(),
      volume = audio.createGain();
    oscillator.frequency.setValueAtTime(210, start);
    oscillator.frequency.exponentialRampToValueAtTime(640, start + 0.055);
    volume.gain.setValueAtTime(0, start);
    volume.gain.linearRampToValueAtTime(PLOP.volume, start + 0.006);
    volume.gain.exponentialRampToValueAtTime(0.0002, start + 0.12);
    oscillator.connect(volume);
    volume.connect(audio.destination);
    oscillator.start(start);
    oscillator.stop(start + 0.13);
  } catch (error) {
    PLOP.isOn = false;
    console.warn('Plopp', error);
  }
}
handlers.plopp = message => {
  PLOP.isOn = !!message.an;
};

function homeSpot() {
  // Where she lives, in page pixels: always bottom centre. Dragged away she flies back there, on
  // another screen to the same place there. While sent away it is the place she went to. If a board
  // or a note lies there, or a long card has no room otherwise, she moves aside along the taskbar.
  if (isAway()) return restMode === 'klein' ? restSpot() : frontSpot();
  const radius = (HOVER_HEIGHT * 120 * figureScale) / 128,
    homeY = floorY() - radius,
    middle = innerWidth / 2;
  const x = middle,
    y = homeY;
  const obstacles = [
    ...listBoards().map(board => ({
      left: board.left,
      right: board.right,
      top: board.top,
      bottom: board.bottom,
    })),
    ...[...document.querySelectorAll('#zettel:not(.aus) .zettelkarte:not(.weg)')].map(element =>
      element.getBoundingClientRect(),
    ),
  ];
  const isFree = centerX =>
      overlapArea(centerX - 0.8 * radius, y - 0.8 * radius, 1.6 * radius, 1.6 * radius, obstacles) <
      60,
    search = isGood => {
      if (isGood(x)) return x;
      for (let offset = 40; offset < innerWidth; offset += 40)
        for (const candidate of [x + offset, x - offset])
          if (candidate > radius && candidate < innerWidth - radius && isGood(candidate))
            return candidate;
      return null;
    };
  if (!card.classList.contains('da') || ignoresCard) return [search(isFree) ?? x, y];
  const cardWidth = card.offsetWidth + 16,
    cardHeight = card.offsetHeight + 16 + 76 * figureScale,
    fits = y - cardHeight >= 0 || y + cardHeight <= floorY(),
    needed = 68 * figureScale + cardWidth; // the card stands above, below or beside her (placed by buehne.js)
  return [
    search(
      candidate =>
        isFree(candidate) && (fits || candidate >= needed || candidate + needed <= innerWidth),
    ) ??
      search(isFree) ??
      x,
    y,
  ];
}

class AuroraFlight {
  constructor(aurora) {
    const flight = this;
    this.figure = aurora;
    this.isOut = false;
    this.timer = 0;
    this.until = 0;
    this.point = null;
    this.hasPressed = this.shouldPress = false;
    this.manner = 'neben';
    this.ink = this.lag = this.next = null;
    this.homeAt = homeSpot();
    const HomeInFlight = class extends AuroraHome {
      homeAt() {
        return flight.homeAt;
      }
      // drift: how far the ink has flowed on since she took off.
      moveTo(x, y) {
        if (flight.drift) {
          x += flight.drift[0];
          y += flight.drift[1];
        }
        super.moveTo(x, y);
      }
    };
    this.layer = document.createElement('div');
    this.layer.id = 'auroradaheim';
    this.layer.setAttribute('aria-hidden', 'true');
    figure.before(this.layer);
    this.home = new HomeInFlight({
      figure: aurora,
      width: innerWidth,
      height: innerHeight,
      floor: floorY(),
      size: 120 * figureScale,
      isCalm: reducedMotion,
      layer: this.layer,
      onMove: (x, y) => {
        if (this.work && this.work.isOn) return this.work.moveBody(x, y);
        figureAt.x = x;
        figureAt.y = y;
        figureAt.vx = figureAt.vy = 0;
        applyPosition();
      },
    });
    this.work = new AuroraOnTask(this);
    setGlassStyle(true);
    this.updateClasses();
    figureGoal = { x: this.homeAt[0], y: this.homeAt[1] };
  }
  // She stays small meanwhile: otherwise she would lie large on what she has just drawn.
  get isDrawing() {
    return this.isOut && this.manner === 'tinte';
  }
  // At work (aurora_arbeit.js) only her body is on the way.
  get isFlying() {
    return (
      !this.work.isOn &&
      ((this.isOut && !!penGrip) ||
        ['ab', 'flug', 'rueck', 'hand', 'rast'].includes(this.home.state))
    );
  }
  // The size at which she is visible right now; otherwise the drop at home would lie beside her.
  get visibleSize() {
    const scale = (this.figure.size / 120) * (parseFloat(getComputedStyle(this.figure).scale) || 1);
    return 120 * (Number.isFinite(scale) && scale > 0.1 ? scale : figureScale);
  }
  resize() {
    const home = this.home;
    Object.assign(home, {
      width: innerWidth,
      height: innerHeight,
      floor: floorY(),
      size: this.visibleSize,
    });
    if (!this.isFlying && !this.work.isOn) {
      home.x = figureAt.x;
      home.y = figureAt.y;
    }
  }
  updateState() {
    // She thinks and speaks visibly only at home. On the way she is the pearl: as three drops or a
    // ribbon she would be a mess in flight, and no shape could calmly emerge from that.
    const aurora = this.figure,
      isTravelling =
        !isAway() &&
        !isInTransit() &&
        !this.work.isAsking &&
        (this.work.isOn || !['daheim', 'hand'].includes(this.home.state)),
      wanted =
        ((isTravelling || coveredBy === 'oben') &&
          ['thinking', 'speaking'].includes(figureState)) ||
        (coveredBy === 'oben' && figureState === 'listening')
          ? 'idle'
          : figureState;
    if (aurora.state === wanted) return;
    aurora.state = wanted;
    if (isTravelling && wanted === 'idle') aurora.sinceDone = 9;
  }
  updateClasses() {
    // The subtitles of a video stay above her too while she lives at the bottom, also when she
    // flies away briefly.
    this.updateState();
    const state = this.work.isOn ? 'daheim' : this.home.state,
      aboveHer = innerHeight - floorY() + 73 * figureScale + 62;
    $('prompt').style.bottom =
      !isAway() && !isFullscreen() && state !== 'hand' && isAtBottom(this.homeAt[1])
        ? aboveHer.toFixed(1) + 'px'
        : '';
    figure.classList.toggle(
      'daheim',
      !this.isOut && !isAway() && state !== 'hand' && isAtBottom(this.homeAt[1]),
    );
    figure.classList.toggle('unterwegs', ['ab', 'flug', 'rueck'].includes(state));
  }
  refresh() {
    this.updateClasses();
    this.figure.wake();
    startAnimation();
    placeAll();
  }
  // Leaving.
  flyTo(x, y, manner = 'neben') {
    this.work.dropWork();
    const home = this.home;
    if (home.state === 'hand') return;
    const margin = 34 * figureScale,
      goal = {
        x: clamp(x, margin, innerWidth - margin),
        y: clamp(y, margin, innerHeight - margin),
      };
    // She is only just coming out of the edge.
    if (isInTransit() || restMode === 'weg') {
      this.next = [goal.x, goal.y, manner];
      this.isOut = true;
      figureGoal = goal;
      if (restMode === 'weg' && !isAway()) comeOut();
      return;
    }
    if (!this.isOut && manner === 'neben' && Math.hypot(x - this.homeAt[0], y - this.homeAt[1]) < 3)
      // "stay where you are", for example because she has just become larger: that is home
      return this.goHome(true);
    if (!this.isOut) this.homeAt = homeSpot();
    this.manner = manner;
    this.isOut = true;
    this.drift = this.lag = null;
    if (manner === 'neben') this.point = null;
    if (!this.point || Math.hypot(goal.x - figureAt.x, goal.y - figureAt.y) > 220)
      this.figure.pointTo();
    this.until = Infinity;
    updateSmall();
    this.resize();
    figureGoal = goal;
    home.flyTo(goal.x, goal.y);
    if (home.state === 'daheim') home.enter('dort');
    if (home.state === 'dort') this.arrived();
    this.wait();
    this.refresh();
  }
  pointAt(x, y, isExplaining) {
    // One has to see what it is about: only the tip is on the place, she herself to the lower right
    // of it. At the edge she stands on the other side.
    if (isDragged()) return;
    endCramped();
    this.isOut = true;
    updateSmall();
    const scale = figure.classList.contains('klein') ? SMALL_SCALE : figureScale,
      sideX = x > innerWidth - 62 * scale ? -1 : 1,
      sideY = y > innerHeight - 66 * scale ? -1 : 1;
    this.hasPressed = this.shouldPress = false;
    this.isExplaining = !!isExplaining;
    this.point = [clamp(x, 0, innerWidth), clamp(y, 0, innerHeight)];
    this.flyTo(x + sideX * CLICK_OFFSET[0] * scale, y + sideY * CLICK_OFFSET[1] * scale, 'zeig');
  }
  refit() {
    // Her size has changed: if she is pointing, her tip is on the same place again.
    if (this.work.isOn) return this.appearAtHome();
    if (!this.isOut) return this.goHome(true);
    if (!this.point) return this.flyTo(figureGoal.x, figureGoal.y);
    if (this.manner === 'zeig' && !this.hasPressed)
      return this.pointAt(...this.point, this.isExplaining);
    this.resize();
    if (this.home.state === 'dort') this.aimTip();
    this.refresh();
  }
  lookAt(point, manner = 'marke') {
    if (this.work.isOn || (!this.point && !point)) return;
    this.point = point;
    if (point) this.manner = manner;
    else if (!penGrip) {
      this.manner = 'neben';
      this.figure.pointTo();
    }
    if (this.home.state === 'dort') this.arrived();
  }
  aimTip() {
    // Her tip exactly on the place, whatever her size. She cannot reach further than her canvas:
    // then she points in that direction.
    if (!this.point || penGrip) return;
    const scale = figure.classList.contains('klein') ? SMALL_SCALE : 1,
      unit = this.figure.size / 128,
      x = (this.point[0] - figureGoal.x) / scale,
      y = (this.point[1] - figureGoal.y) / scale,
      reach = Math.min(1, (116 * unit) / (Math.abs(x) || 1), (96 * unit) / (Math.abs(y) || 1));
    this.figure.pointTo(x * reach, y * reach);
  }
  // The click often happens before she is there.
  press() {
    if (!this.isOut || this.manner !== 'zeig')
      return this.isOut || this.work.isOn || isInTransit() || restMode === 'weg'
        ? undefined
        : this.figure.press();
    this.hasPressed = true;
    if (this.home.state === 'dort') this.pressNow();
    else this.shouldPress = true;
  }
  pressNow() {
    this.shouldPress = false;
    this.until = performance.now() + STAY_MS.klick;
    this.figure.press();
  }
  arrived() {
    this.drift = null;
    if (penGrip && this.ink) this.lag = [figureAt.x - this.ink[0], figureAt.y - this.ink[1]];
    this.aimTip();
    this.until =
      performance.now() +
      (this.manner === 'zeig' && figureState === 'idle' && !this.hasPressed
        ? 1500
        : STAY_MS[this.manner] || STAY_MS.neben);
    // First one sees the tip.
    if (this.shouldPress) {
      this.until += 400;
      setTimeout(
        () => {
          if (this.shouldPress && this.isOut) this.pressNow();
        },
        reducedMotion ? 0 : 150,
      );
    }
    this.updateClasses();
    this.wait();
  }
  // Drawing: until she is there the ink already flows, then her tip sits on it.
  leadInk(x, y) {
    this.work.dropWork();
    const home = this.home,
      before = this.ink;
    this.ink = [x, y];
    this.point = null;
    // inkRun: how far the ink flowed last time. Far beyond that it starts anew elsewhere, and only
    // there she glides. A quick stroke she follows exactly.
    if (!before) {
      this.inkRun = 0;
      if (home.state === 'dort') {
        this.manner = 'tinte';
        this.until = Infinity;
        this.lag = [figureAt.x - x, figureAt.y - y];
      } else {
        this.flyTo(x, y, 'tinte');
        this.inkStart = [x, y];
        this.drift = [0, 0];
      }
      this.isPointing = false;
    } else {
      const step = Math.hypot(x - before[0], y - before[1]),
        startsAnew = step > this.inkRun + 28;
      this.inkRun = startsAnew ? 0 : step;
      if (startsAnew && home.state === 'dort') this.lag = [figureAt.x - x, figureAt.y - y];
    }
    if (before && home.state === 'dort') this.followInk();
    this.figure.wake(); // in the same image as the ink, otherwise she would lag one behind
  }
  followInk() {
    const rest = this.lag || [0, 0];
    this.home.moveTo(this.ink[0] + rest[0], this.ink[1] + rest[1]);
  }
  glideToInk(dt) {
    const home = this.home;
    if (home.state === 'dort') {
      const rest = this.lag;
      if (rest) {
        const decay = Math.exp(-dt * (reducedMotion ? 999 : 38));
        rest[0] *= decay;
        rest[1] *= decay;
        if (Math.hypot(...rest) < 0.3) this.lag = null;
      }
      this.followInk();
    } else if (home.flight && this.drift) {
      const t = clamp(home.time / home.flight.duration, 0, 1),
        share = t * t * (3 - 2 * t);
      this.drift = [
        (this.ink[0] - this.inkStart[0]) * share,
        (this.ink[1] - this.inkStart[1]) * share,
      ];
    }
    if (
      !this.isPointing &&
      (home.state === 'dort' || (home.flight && home.flight.duration - home.time < 0.1))
    ) {
      this.isPointing = true;
      this.figure.pointTo(...TIP_OFFSET);
    }
  }
  stopInk() {
    this.ink = this.lag = null;
    this.isPointing = false;
    if (!this.isOut) return;
    this.manner = 'tinte';
    this.until = this.home.state === 'dort' ? performance.now() + STAY_MS.tinte : Infinity;
    this.wait();
  }
  // The user drags her.
  hold(x, y) {
    this.work.abort();
    const home = this.home;
    clearTimeout(this.timer);
    if (home.state !== 'hand') {
      this.resize();
      this.point = this.drift = this.next = null;
      this.figure.pointTo();
      this.isOut = false;
      home.flight = null;
      this.figure.scale = 1;
      home.grip = { x, y, dx: 0, dy: 0 };
      home.homeDrop = home.neck = 0;
      home.enter('hand');
      this.figure.nudge(0.35);
    }
    home.grip.x = x;
    home.grip.y = y;
    figureGoal = { x, y };
    this.refresh();
  }
  stayOnMouse() {
    // The stage has moved to the next screen together with the mouse: she hangs on it there
    // already, without flying over.
    const home = this.home;
    if (home.state !== 'hand') return;
    this.resize();
    home.vx = home.vy = 0;
    home.moveTo(figureGoal.x, figureGoal.y);
    home.draw();
    this.updateClasses();
  }
  // Going home.
  hasReasonToStay() {
    return (
      !!penGrip ||
      penTip.classList.contains('an') ||
      !!pointedMark ||
      isDragged() ||
      !!movingFrom ||
      (isTeaching && figureState !== 'idle') ||
      (!!this.isExplaining && bubble.classList.contains('da'))
    );
  }
  wait() {
    clearTimeout(this.timer);
    if (this.isOut)
      this.timer = setTimeout(
        () => {
          if (performance.now() < this.until || this.hasReasonToStay()) this.wait();
          else this.goHome(true);
        },
        clamp(this.until - performance.now(), 60, 300),
      );
  }
  goHome(instantly) {
    if (this.work.isOn) return;
    const home = this.home,
      state = home.state;
    if (state === 'hand' || isInTransit() || restMode === 'weg') return;
    if (this.isOut && (!instantly || this.hasReasonToStay())) return this.wait();
    if (!this.isOut && isInUse()) return;
    clearTimeout(this.timer);
    const wasOut = this.isOut,
      before = this.homeAt;
    this.homeAt = homeSpot();
    const [x, y] = this.homeAt;
    this.isOut = this.hasPressed = this.shouldPress = this.isExplaining = false;
    this.point = this.drift = this.lag = this.ink = null;
    figureGoal = { x, y };
    if (isCramped) endCramped();
    else updateSmall();
    this.figure.pointTo();
    this.resize();
    if (['ab', 'flug', 'dort'].includes(state)) home.flyHome();
    else if (
      state === 'rueck'
        ? Math.hypot(x - before[0], y - before[1]) > 1
        : Math.hypot(x - home.x, y - home.y) > 1
    ) {
      if (state !== 'rueck' && Math.hypot(x - home.x, y - home.y) < 140) {
        home.restFrom = [home.x, home.y];
        home.enter('rast');
      } else home.flyHome();
    } else if (!wasOut) return this.updateClasses();
    this.refresh();
  }
  appearAtHome() {
    // Without a flight: another screen, or she was not there at all until now.
    this.work.abort();
    const home = this.home,
      figure = this.figure;
    clearTimeout(this.timer);
    this.isOut = this.hasPressed = this.shouldPress = this.isExplaining = false;
    this.point = this.drift = this.lag = this.ink = this.next = null;
    this.homeAt = homeSpot();
    home.flight = home.grip = null;
    home.homeDrop = home.neck = home.vx = home.vy = 0;
    figure.scale = 1;
    figure.style.opacity = '';
    figure.pointTo();
    figure.flow(0, 0);
    home.enter('daheim');
    updateSmall();
    this.resize();
    figureGoal = { x: this.homeAt[0], y: this.homeAt[1] };
    home.moveTo(...this.homeAt);
    home.draw();
    this.refresh();
    this.work.updateCard();
  }
  leftEdge() {
    // She is out of the edge: now to where she wanted to go, otherwise home.
    const next = this.next;
    this.next = null;
    this.resize();
    this.home.enter('dort');
    this.isOut = true;
    if (next) {
      this.isOut = false;
      return this.flyTo(...next);
    }
    this.until = 0;
    this.isOut = false;
    this.homeAt = homeSpot();
    figureGoal = { x: this.homeAt[0], y: this.homeAt[1] };
    this.home.flyHome();
    this.refresh();
  }
  dispose() {
    setGlassStyle(false);
    this.work.abort();
    clearTimeout(this.timer);
    this.layer.remove();
    this.figure.homeDrop = null;
    this.figure.scale = 1;
    this.figure.style.opacity = $('prompt').style.bottom = '';
    figure.classList.remove('daheim', 'unterwegs');
  }
  checkLanding() {
    // Per image: when she touches her place at home for the first time, it makes a quiet plop. She
    // still bounces a little after that.
    const home = this.home,
      distance = Math.hypot(home.x - this.homeAt[0], home.y - this.homeAt[1]) / home.unit;
    if (home.state === 'rueck' && home.flight !== this.flightHome) {
      this.flightHome = home.flight;
      if ((this.isApproaching = distance > 90)) playPlop(true);
    } else if (!['rueck', 'daheim'].includes(home.state)) this.isApproaching = false;
    if (this.isApproaching && distance < 5) {
      this.isApproaching = false;
      playPlop();
    }
  }
  // One image further.
  step(dt) {
    if (this.work.isOn) return this.work.onFrame(dt);
    const home = this.home,
      before = home.state;
    if (before === 'daheim') return false;
    home.size = this.visibleSize;
    if (before === 'hand' && !isDragged()) {
      home.grip = null;
      this.figure.flow(0, 0);
      this.homeAt = homeSpot();
      figureGoal = { x: this.homeAt[0], y: this.homeAt[1] };
      if (Math.hypot(home.x - figureGoal.x, home.y - figureGoal.y) > 140) home.flyHome();
      else {
        home.restFrom = [home.x, home.y];
        home.enter('rast');
      }
      this.updateClasses();
    }
    if (penGrip && this.ink && this.isOut) this.glideToInk(dt);
    home.step(dt);
    this.checkLanding();
    const state = home.state;
    if (this.point && home.flight && state !== 'rueck' && home.flight.duration - home.time < 0.1)
      this.aimTip();
    if (state !== before) {
      if (state === 'dort' && before !== 'dort') this.arrived();
      else if (state === 'daheim') {
        updateSmall();
        this.updateClasses();
        this.resize();
        if (Math.hypot(home.x - this.homeAt[0], home.y - this.homeAt[1]) > 0.5)
          home.moveTo(...this.homeAt);
        applyPosition();
        placeAll();
        updateRest();
        this.work.updateCard();
      } else this.updateClasses();
    }
    return !(state === 'daheim' || (state === 'dort' && !(penGrip && this.ink)));
  }
}

// In the edge of the screen: AuroraHideout behind the same calls as Morph's own hideout (morph.js).
// host is the same stage: visibleSize, place, moveTo, onWatch, onDetached, onFree, onHidden,
// onChange.
class AuroraEdge {
  constructor(figure, host) {
    Object.assign(this, { figure, host, isWatching: false, image: '' });
    const [x, y] = host.place();
    this.hideout = new AuroraHideout({
      figure,
      width: innerWidth,
      height: innerHeight,
      size: host.visibleSize(),
      x,
      y,
      onMove: (q, w) => host.moveTo(q, w),
      onDetached: () => {
        this.watch(false);
        figure.stow(false);
        this.host.onDetached();
      },
    });
  }
  get state() {
    return this.hideout.state;
  }
  get leads() {
    return ['flug', 'hinein', 'schluss', 'heraus'].includes(this.hideout.state);
  }
  resize() {
    Object.assign(this.hideout, {
      width: innerWidth,
      height: innerHeight,
      size: this.host.visibleSize(),
    });
  }
  watch(isOn) {
    if (isOn !== this.isWatching) this.host.onWatch((this.isWatching = isOn));
  }
  // Without the way there.
  jumpTo(state) {
    const hideout = this.hideout;
    hideout.enter(state);
    hideout.peek =
      hideout.peekSpeed =
      hideout.pull =
      hideout.pullTarget =
      hideout.pullSpeed =
      hideout.depth =
        0;
    hideout.pointer = null;
    hideout.isHeld = hideout.wasCalled = hideout.hasSprung = false;
    this.figure.rim = null;
    this.figure.flow(0, 0);
    this.watch(false);
  }
  hide(edge, x, y) {
    const hideout = this.hideout,
      figure = this.figure;
    if (!['da', 'heraus'].includes(hideout.state)) return;
    this.resize();
    [hideout.x, hideout.y] = this.host.place();
    const state = figure.state;
    figure.pointTo();
    figure.homeDrop = null;
    figure.scale = 1;
    hideout.hide(edge);
    if (hideout.state === 'flug') {
      hideout.to = ['rechts', 'links'].includes(edge) ? [hideout.to[0], y] : [x, hideout.to[1]];
      hideout.duration = clamp(
        0.16 + Math.hypot(hideout.to[0] - hideout.x, hideout.to[1] - hideout.y) / 2100,
        state === 'idle' ? 0.17 : 0.32,
        0.42,
      );
    }
    figure.stow(true);
    figure.stateAfter = state;
    this.host.onChange();
    figure.wake();
  }
  comeBack() {
    const hideout = this.hideout,
      figure = this.figure;
    if (['da', 'heraus'].includes(hideout.state)) return;
    this.resize();
    if (hideout.state === 'flug') {
      hideout.comeBack();
      figure.stow(false);
      this.host.onChange();
      return this.host.onFree(0, 0);
    }
    if (hideout.state === 'zug' && !hideout.isHeld) this.jumpTo('weg');
    hideout.comeBack();
    if (hideout.state !== 'zug') this.watch(false);
    this.host.onChange();
    figure.wake();
  }
  detach() {
    if (this.hideout.state === 'da') return;
    this.jumpTo('da');
    this.figure.style.visibility = '';
    this.figure.stow(false);
    this.host.onChange();
    this.figure.wake();
  }
  settle(edge, x, y) {
    // She is there already.
    const hideout = this.hideout,
      figure = this.figure;
    this.resize();
    const isSide = ['rechts', 'links'].includes(edge),
      gap = (DOME_RADIUS + 13) * hideout.unit,
      inset = ['rechts', 'unten'].includes(edge) ? (isSide ? innerWidth : innerHeight) - gap : gap;
    hideout.edge = edge;
    figure.homeDrop = null;
    figure.scale = 1;
    figure.pointTo();
    figure.stow(true);
    this.jumpTo('weg');
    hideout.moveTo(...(isSide ? [inset, y] : [x, inset]));
    hideout.step(0);
    this.host.onChange();
  }
  pointerAt(x, y) {
    this.hideout.pointerAt(x === undefined ? null : x, y);
    if (this.hideout.state === 'weg') this.figure.wake();
  }
  grab(x, y) {
    this.resize();
    if (this.hideout.grab(x, y)) {
      this.host.onChange();
      this.figure.wake();
    }
  }
  drag(x, y) {
    this.hideout.drag(x, y);
    this.figure.wake();
  }
  release() {
    this.hideout.release();
    this.figure.wake();
  }
  step(dt) {
    // "weg": nothing is visible, so nothing is computed. While the mouse rests at the edge, she
    // rests too.
    const hideout = this.hideout,
      figure = this.figure,
      before = hideout.state;
    if (before === 'da') return false;
    const isAlive = hideout.step(dt),
      state = hideout.state;
    if (state === 'heraus' && hideout.isFree) figure.stow(false);
    this.watch((state === 'weg' || state === 'zug') && !!figure.rim);
    if (figure.style.visibility === 'visible') figure.style.visibility = '';
    const image = figure.rim
      ? ['distance', 'blend', 'center', 'line', 'neck', 'shift']
          .map(name => figure.rim[name].toFixed(2))
          .join()
      : '';
    figure.isRimResting = image === this.image && Math.abs(hideout.peekSpeed) < 0.02;
    this.image = image;
    if (state !== before) {
      if (state === 'da' && before === 'heraus') {
        figure.stow(false);
        figure.rim = null;
        this.host.onFree(0, 0);
      } else if (state === 'weg' && before !== 'zug') this.host.onHidden();
      if (this.hideout.state === state) this.host.onChange();
    }
    return state === 'weg' && !isAlive
      ? 'weg'
      : state === 'da' || !(figure.rim && figure.isRimResting);
  }
}
