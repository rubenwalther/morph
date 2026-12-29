// Aurora at work (AuroraWork in aurora.js), connected to what Morph is really doing. She becomes
// that for as long as Morph does it, and never something that is not happening.
// Line of light: reads the whole window in front. She arrives at the bottom only when all of it has
// been read; if that failed she breaks off. ("taetig" liest, busy_sign.py)
// Frame: exactly this place. First she closes around it, then she steps beside it as always.
// (marken.js) Also carries what is dragged with the mouse, and a board that glides.
// Caret: writes, exactly where the caret of the program is. ("taetig" schreibt)
// Reading bar: reads aloud. (aurora_stab.js)
// Card: asks. She unfolds into the edge of the card and contracts again afterwards. While Morph
// listens, thinks or speaks next to the card she is herself, because an edge cannot show that.
// If Morph already knows what it will do ("taetig" gleich), she is there beforehand and becomes it:
// the line lies ready at the top of the window, the caret stands in the text, the frame around the
// place. If it then begins, it goes on without a pause; if not, she flies home (ahead).
// Only her body travels (isOn). For everything else she stays at home: her drop, her sentence and
// her buttons are there. So no area of hers ever lies on the card: a yes only comes from its own
// buttons, and only once they are fully visible (bedienung.js). Nobody waits for her: when
// something new comes she lets go at once (dropWork).
// While an add-on shows something around her (abstand in buehne.js), such as the ring of a reflex,
// her body stays at home: the add-on only knows where she lives and would surround an empty place.
// Comes after aurora_buehne.js in the same module and uses what buehne.js provides. Without Aurora
// flug is empty, and nothing of this runs.
// the most pixels her canvas may have: above that (a card over half a 4K screen) she stays as she
// is
const MAX_CANVAS_PIXELS = 3.4e6;
// this long after the last message she goes home in any case
const TIME_LIMIT_MS = { linie: 90000, marke: 20000, rahmen: 8000, stab: 60000 };

class AuroraOnTask extends AuroraWork {
  constructor(flight) {
    super({ figure: flight.figure, home: flight.home });
    Object.assign(this, {
      flight,
      isOn: false,
      isAsking: false,
      isGoingHome: false,
      mark: null,
      lastNews: 0,
      readShare: 0,
      hasRead: false,
      box: null,
      next: null,
      waited: 0,
      cardSize: '',
      isNewCard: false,
      isSpeaking: false,
      ahead: '',
      framing: null,
      holdUntil: 0,
    });
  }
  canStart() {
    const flight = this.flight,
      state = flight.home.state;
    return (
      !reducedMotion &&
      !keepsDistance &&
      flight.figure.works &&
      flight.figure.isConnected &&
      !document.hidden &&
      !isAway() &&
      !restMode &&
      !isInTransit() &&
      !isAsleep &&
      !movingFrom &&
      !penGrip &&
      !coveredBy &&
      state !== 'hand' &&
      !flight.next &&
      !figure.classList.contains('versteckt')
    );
  }
  fitsCanvas(width, height) {
    const density = ((devicePixelRatio * this.figure.size) / 120) ** 2;
    return (width + 96) * (height + 96) * density < MAX_CANVAS_PIXELS;
  }
  toBox(area) {
    // [left, top, right, bottom] in screen pixels as a box in page pixels, only the part on this
    // screen.
    if (!Array.isArray(area) || area.length !== 4 || !area.every(Number.isFinite)) return null;
    const [left, top] = toPage(area[0], area[1]),
      [right, bottom] = toPage(area[2], area[3]),
      visibleLeft = Math.max(left, 0),
      visibleTop = Math.max(top, 0),
      visibleRight = Math.min(right, innerWidth),
      visibleBottom = Math.min(bottom, innerHeight);
    return visibleRight > visibleLeft && visibleBottom > visibleTop
      ? {
          x: visibleLeft,
          y: visibleTop,
          width: visibleRight - visibleLeft,
          height: visibleBottom - visibleTop,
        }
      : null;
  }

  // Leaving, letting go and coming home.
  run(steps) {
    this.isGoingHome = false;
    return super.run(steps);
  }
  leave() {
    if (readingBar && readingBar.isHerself) readingBar.dismiss();
    this.lastNews = performance.now();
    this.next = this.mark = this.framing = null;
    this.ahead = '';
    if (this.isOn) return !this.isAsking && !keepsDistance;
    if (!this.canStart()) return false;
    const flight = this.flight,
      home = flight.home;
    clearTimeout(flight.timer);
    endCramped();
    this.isOn = true;
    flight.homeAt = homeSpot();
    flight.isOut = flight.hasPressed = flight.shouldPress = flight.isExplaining = false;
    flight.point = flight.drift = flight.lag = flight.ink = null;
    flight.figure.pointTo();
    const [x, y] = flight.homeAt;
    figureGoal = { x, y };
    Object.assign(figureAt, { x, y, vx: 0, vy: 0 });
    updateSmall();
    applyPosition();
    if (home.state === 'daheim') home.moveTo(x, y);
    else this.moveBody(home.x, home.y);
    flight.updateClasses();
    placeAll();
    return true;
  }
  moveBody(x, y) {
    const scale = this.figure.size / (this.flight.visibleSize || 1);
    this.figure.style.transform = `translate(${((x - figureAt.x) * scale).toFixed(2)}px,${((y - figureAt.y) * scale).toFixed(2)}px)`;
  }
  becomePearl() {
    // The pearl again, without a large frame first turning into a large ball.
    const figure = this.figure,
      springs = figure.springs;
    figure.sweep = 0;
    figure.workAs('');
    for (const name of ['width', 'height', 'radius'])
      if (springs[name].x > 50) {
        springs[name].x = 50;
        springs[name].speed = 0;
      }
    if (springs.hollow.x < 30 && springs.hollow.target > 40) springs.hollow.snap();
  }
  stop() {
    if (readingBar && readingBar.isHerself) readingBar.dismiss();
    const wasOn = this.isOn;
    this.halt();
    this.isOn = this.isAsking = this.isGoingHome = false;
    this.activity = this.cardSize = '';
    this.next = this.box = this.mark = this.framing = null;
    this.ahead = '';
    this.holdUntil = 0;
    card.classList.remove('ausihr', 'ihrrand');
    if (wasOn) {
      this.becomePearl();
      this.figure.style.transform = '';
    }
    return wasOn;
  }
  dropWork() {
    // Something else needs her: now she is entirely where her body is.
    if (!this.stop()) return;
    const flight = this.flight,
      home = flight.home;
    flight.isOut = home.state !== 'daheim';
    figureGoal = { x: home.x, y: home.y };
    Object.assign(figureAt, { x: home.x, y: home.y, vx: 0, vy: 0 });
    applyPosition();
  }
  abort() {
    // At home without the way there: she is sent away or grabbed by the mouse, or the stage moves.
    if (!this.stop()) return;
    const home = this.home,
      figure = this.figure;
    home.flight = null;
    home.homeDrop = home.neck = home.vx = home.vy = 0;
    figure.scale = 1;
    figure.flow(0, 0);
    home.enter('daheim');
    home.moveTo(figureAt.x, figureAt.y);
    home.draw();
  }
  goHome() {
    if (!this.isOn || this.isAsking || this.isGoingHome) return;
    if (readingBar && readingBar.isHerself) readingBar.dismiss();
    const home = this.home,
      mark = this.mark;
    if (mark && pointedMark === mark.id && marks.get(mark.id) === mark)
      return this.stepBesideMark(mark);
    this.activity = this.ahead = '';
    this.next = null; // while guiding the user she stays beside the place
    this.run([
      {
        duration: 0.14,
        start: () => {
          this.figure.sweep = 0;
          this.figure.workAs('');
        },
      },
      {
        start: () => {
          if (home.state === 'daheim' || Math.hypot(home.x - figureAt.x, home.y - figureAt.y) < 2) {
            home.flight = null;
            home.homeDrop = home.neck = 0;
            home.moveTo(figureAt.x, figureAt.y);
            home.enter('daheim');
          } else home.flyHome();
        },
        until: () => home.state === 'daheim',
      },
    ]);
    this.isGoingHome = true;
  }
  // This is done. If the next thing comes soon, she waits for it here instead of flying home and
  // back.
  finishTask() {
    const remaining = this.holdUntil - performance.now();
    if (remaining > 0) this.soon(remaining / 1000);
    else this.goHome();
  }
  // She stands still for this long, then does that.
  soon(seconds, next = null) {
    this.next = next || (() => this.goHome());
    this.waited = -seconds;
    this.figure.wake();
  }
  // Home: if something lies there by now, she moves aside.
  arriveHome() {
    this.stop();
    const flight = this.flight;
    flight.updateClasses();
    flight.resize();
    applyPosition();
    placeAll();
    flight.goHome(true);
    updateRest();
    this.updateCard();
  }
  onFrame(dt) {
    // Per image. Returns whether anything still moves.
    const home = this.home;
    home.size = this.flight.visibleSize;
    home.step(dt);
    this.flight.checkLanding();
    this.step(dt);
    if (home.state === 'daheim' && !this.queue && !this.isAsking) {
      this.arriveHome();
      return home.state !== 'daheim';
    }
    if (this.next && !this.queue && (this.waited += dt) > 0) {
      const next = this.next;
      this.next = null;
      next();
    } else if (
      !this.isAsking &&
      !this.next &&
      this.activity &&
      performance.now() - this.lastNews > TIME_LIMIT_MS[this.activity]
    )
      this.goHome();
    return !this.isOn
      ? home.state !== 'daheim'
      : !!this.queue ||
          !!this.next ||
          ['ab', 'flug', 'rueck', 'rast'].includes(home.state) ||
          (this.activity === 'marke' &&
            Math.hypot(this.caretX - home.x, this.caretY - home.y) > 0.2);
  }

  // Morph knows what it is about to do.
  prepare(message) {
    // {an, wie: liest, schreibt, traegt or meint, feld or ort}. Without a place: something is about
    // to come, so she stays where she is.
    if (!message.an) {
      if (this.ahead) this.goHome();
      this.holdUntil = 0;
      return;
    }
    if (this.isAsking) return;
    if (!message.wie) {
      if (this.isOn && !this.isGoingHome) this.holdUntil = performance.now() + 2500;
      return;
    }
    if (this.flight.isOut && (pointedMark || isTeaching) && message.wie !== 'meint') return;
    const before = this.activity,
      remember = framing => {
        if (!framing) return;
        this.ahead = message.wie;
        this.framing = framing;
        framing.then(arrived => {
          if (arrived && this.ahead) this.soon(message.wie === 'schreibt' ? 14 : 6);
        });
      };
    if (message.wie === 'liest') return this.startReading(message.feld, true);
    if (message.wie === 'schreibt') {
      if (before !== 'marke') remember(this.startWriting(message.ort, message.feld));
      return;
    }
    if (message.wie === 'traegt') {
      if (Array.isArray(message.ort) && this.leave())
        remember(this.frameBox(this.gripBox(toPage(message.ort[0], message.ort[1])), 0, 9));
      return;
    }
    const box = this.toBox(message.feld);
    if (
      box &&
      box.width <= innerWidth * 0.8 &&
      box.height <= innerHeight * 0.7 &&
      this.fitsCanvas(box.width, box.height) &&
      this.leave()
    )
      remember(this.frameBox(box));
  }

  // Reading.
  startReading(area, isAhead = false) {
    if (this.activity === 'linie' && this.ahead && !isAhead) {
      this.ahead = '';
      this.lastNews = performance.now();
      return;
    }
    // she lies ready at the top already: now she sets off
    if (isAhead && this.activity === 'linie') return;
    const box = this.toBox(area);
    if (
      !box ||
      box.width < 200 ||
      box.height < 140 ||
      !this.fitsCanvas(box.width, 300) ||
      !this.leave()
    )
      return;
    if (isAhead) this.ahead = 'liest';
    const home = this.home,
      figure = this.figure,
      margin = 12 * Math.max(1, home.unit),
      top = Math.max(box.y + margin, 34 * home.unit),
      width = Math.min(box.width - 2 * margin, innerWidth - 24),
      x = box.x + box.width / 2,
      height = Math.min(box.y + box.height - margin, innerHeight - 8) - top;
    const continues = this.activity === 'linie' && home.state === 'dort' && figure.workForm,
      startY = continues ? home.y : 0;
    this.activity = 'linie';
    this.readShare = 0;
    this.hasRead = false;
    const becomeLine = () => figure.workAs('linie', { width, height: 0, moving: 'runter' });
    this.run([
      ...(continues
        ? [
            {
              duration: 0.22,
              start: () => {
                figure.sweep = 0;
                becomeLine();
              },
              frame: t => {
                const eased = t * t * (3 - 2 * t);
                home.moveTo(x, startY + (top - startY) * eased);
              },
            },
          ]
        : [
            { ...this.flyThere(x, top), end: becomeLine },
            { until: () => !this.ahead && this.queue.time > 0.2 },
          ]), // a new page: the line starts at the top again
      {
        start: () => {
          figure.sweep = 1;
        },
        until: () => this.readShare >= 1,
        frame: (t, elapsed, dt) => {
          this.readShare = Math.min(
            1,
            this.readShare +
              (this.hasRead ? dt / 0.7 : dt * 0.5 * Math.max(0, 1 - this.readShare / 0.93)),
          );
          home.moveTo(x, top + height * this.readShare);
        },
      },
      {
        duration: 0.16,
        start: () => {
          figure.sweep = 0;
        },
      },
    ]).then(finished => {
      if (finished) this.finishTask();
    });
  }
  // Also if she is exactly there already.
  flyThere(x, y) {
    const home = this.home;
    return {
      start: () => {
        home.goHomeIn = -1;
        home.flyTo(x, y);
        if (home.state === 'daheim') home.enter('dort');
      },
      until: () => home.state === 'dort',
    };
  }
  readingDone(succeeded) {
    if (this.activity !== 'linie') return;
    this.lastNews = performance.now();
    if (succeeded) this.hasRead = true;
    else this.goHome();
  }

  // Writing.
  startWriting(caret, field) {
    const box = this.toBox(
        Array.isArray(caret)
          ? [caret[0], caret[1], Math.max(caret[2], caret[0] + 1), caret[3]]
          : null,
      ),
      figure = this.figure; // some programs report a caret without a width
    if (box) {
      const x = box.x + box.width / 2,
        y = box.y + box.height / 2,
        height = clamp(box.height, 12, 90);
      if (this.activity === 'marke' && this.isOn) {
        this.ahead = '';
        this.next = null;
        this.lastNews = performance.now();
        this.caretX = x;
        this.caretY = y;
        if (Math.abs(height - this.caretHeight) > 2 && figure.workForm)
          figure.workAs('marke', { height: (this.caretHeight = height) });
        return figure.wake();
      }
      if (!this.leave()) return;
      this.caretHeight = height;
      this.activity = 'marke';
      this.caretX = x;
      this.caretY = y;
      return this.run([
        { ...this.flyThere(x, y), end: () => figure.workAs('marke', { height }) },
        { duration: 0.2 },
      ]);
    }
    const fieldBox = this.toBox(field);
    if (fieldBox && this.activity === 'rahmen' && this.ahead === 'schreibt') {
      this.ahead = '';
      this.next = null;
      return;
    }
    if (
      fieldBox &&
      this.activity !== 'marke' &&
      this.fitsCanvas(fieldBox.width, fieldBox.height) &&
      this.leave()
    )
      return this.frameBox(fieldBox, 3, 8);
  }
  writingDone() {
    if (this.activity === 'marke' || this.activity === 'rahmen')
      this.soon(0.45, () => this.finishTask());
  }

  // Exactly this.
  frameBox(box, gap = 7, radius = 11) {
    // The promise resolves as soon as she is all around it.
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
    this.box = box;
    let start;
    return this.run(
      isClose
        ? [
            {
              duration: 0.34,
              start: () => {
                start = [home.x, home.y];
                figure.sweep = 0;
                takeShape();
              },
              frame: t => {
                const eased = 1 - (1 - t) ** 3;
                home.moveTo(start[0] + (x - start[0]) * eased, start[1] + (y - start[1]) * eased);
              },
            },
          ]
        : [
            this.flyThere(x, y),
            {
              duration: 0.3,
              start: takeShape,
              frame: t => {
                const eased = 1 - (1 - t) ** 3;
                if (!t) start = [home.x, home.y];
                home.moveTo(start[0] + (x - start[0]) * eased, start[1] + (y - start[1]) * eased);
              },
            },
          ],
    );
  }
  boxOfMark(mark) {
    const spec = mark.spec,
      box = spec.hin
        ? boxOf({ x: spec.hin[0], y: spec.hin[1], x2: spec.hin[2], y2: spec.hin[3] })
        : ['kreis', 'rahmen'].includes(spec.form)
          ? boxOf(spec)
          : null;
    return box && { x: box.left, y: box.top, width: box.width, height: box.height };
  }
  frameMark(mark) {
    // A mark (marken.js). Returns the promise of frameBox, or null: then she points as usual.
    if (this.isAsking || (flight.isOut && isTeaching) || isElsewhere(mark)) return null;
    const box = this.boxOfMark(mark);
    if (
      !box ||
      box.width > innerWidth * 0.8 ||
      box.height > innerHeight * 0.7 ||
      !this.fitsCanvas(box.width, box.height)
    )
      return null;
    const known = this.ahead === 'meint' && this.framing && this.box,
      framing =
        known &&
        Math.hypot(
          known.x + known.width / 2 - box.x - box.width / 2,
          known.y + known.height / 2 - box.y - box.height / 2,
        ) < 14 &&
        Math.abs(known.width - box.width) + Math.abs(known.height - box.height) < 40
          ? this.framing
          : null;
    // She is around it already, or on her way there.
    if (framing) {
      this.ahead = '';
      this.next = null;
      this.mark = mark;
      return framing;
    }
    if (!this.leave()) return null;
    this.mark = mark;
    return this.frameBox(box);
  }
  // And after that she points at it with her tip, as always.
  stepBesideMark(mark) {
    this.dropWork();
    stepBeside(mark);
  }
  markMoved(mark) {
    // Its window has just scrolled a little.
    if (this.activity !== 'rahmen' || this.mark !== mark || this.queue || !this.isOn) return;
    const box = this.boxOfMark(mark);
    if (box) this.home.moveTo(box.x + box.width / 2, box.y + box.height / 2);
    this.figure.wake();
  }

  // Reading aloud: she is the reading bar (aurora_stab.js).
  becomeBar(x, y) {
    if (this.isAsking || !this.leave()) return null;
    this.activity = 'stab';
    return this.run([this.flyThere(x, y)]);
  }

  // Taking it along.
  gripBox(from) {
    return { x: from[0] - 27, y: from[1] - 19, width: 54, height: 38 };
  }
  carryAlong(from, to) {
    // Something is dragged with the mouse. Windows does not say how large it is, so the frame lies
    // around the place where it is held.
    const grip = this.gripBox(from),
      framing = this.ahead === 'traegt' && this.framing;
    if (framing) {
      this.ahead = '';
      this.next = null;
    } else if (!this.leave()) return;
    (framing || this.frameBox(grip, 0, 9)).then(
      arrived =>
        arrived &&
        this.isOn &&
        ((this.activity = 'rahmen'),
        super
          .carry(grip, { x: to[0], y: to[1] }, () => {})
          .then(succeeded => {
            if (succeeded) this.soon(0.12, () => this.finishTask());
          })),
    );
  }
  carryBoard(board, goal) {
    // Its board glides, and nobody waits: she catches up with it on the way and puts it down with
    // it.
    const before = ['l', 'o', 'r', 'u'].map(side => +board.dataset[side]),
      distance = Math.max(Math.abs(goal.left - before[0]), Math.abs(goal.top - before[1]));
    if (
      this.isAsking ||
      distance < 40 ||
      rushCount ||
      performance.now() - this.fetchedAt < 100 ||
      (isTeaching && this.flight.isOut) ||
      !this.fitsCanvas(goal.right - goal.left, goal.bottom - goal.top) ||
      !this.leave()
    )
      return;
    const home = this.home,
      figure = this.figure;
    let start,
      lastSize = '';
    const boardBox = () => {
        const box = board.getBoundingClientRect();
        return {
          x: box.left + box.width / 2,
          y: box.top + box.height / 2,
          width: box.width,
          height: box.height,
        };
      },
      wrap = box => {
        const size = [box.width, box.height].map(Math.round).join();
        if (size !== lastSize) {
          lastSize = size;
          figure.workAs('rahmen', { width: box.width + 10, height: box.height + 10, radius: 24 });
        }
      };
    this.activity = 'rahmen';
    this.fetchedAt = performance.now();
    this.run([
      {
        duration: 0.42,
        start: () => {
          start = [home.x, home.y];
          home.flight = null;
          home.homeDrop = 1;
          home.neck = 0;
          figure.scale = 1;
          figure.flow(0, 0);
          home.enter('dort');
          figure.springs.thinking.x *= 0.3;
          wrap(boardBox());
        },
        frame: t => {
          const box = boardBox(),
            progress = Math.min(1, t / 0.7),
            eased = progress * progress * (3 - 2 * progress);
          home.moveTo(start[0] + (box.x - start[0]) * eased, start[1] + (box.y - start[1]) * eased);
          wrap(box);
        },
      }, // if she was thinking she quickly becomes the frame, because the board glides only briefly
      {
        duration: 0.42,
        start: () => figure.nudge(0.5),
        frame: () => {
          const box = boardBox();
          wrap(box);
          home.moveTo(box.x, box.y);
        },
      },
    ]).then(finished => {
      if (finished) this.soon(0.05);
    });
  }

  // Asking: she is the edge of the card.
  cardBox() {
    const shift = getComputedStyle(card).translate.split(' ').map(parseFloat);
    return {
      x: card.offsetLeft + (shift[0] || 0) + card.offsetWidth / 2,
      y: card.offsetTop + (shift[1] || 0) + card.offsetHeight / 2,
      width: card.offsetWidth,
      height: card.offsetHeight,
    };
  }
  // Just outside: the card itself lies above her.
  frameCard(box) {
    const size = [box.width, box.height].join();
    if (size !== this.cardSize) {
      const springs = this.figure.springs;
      this.cardSize = size;
      this.figure.workAs('karte', {
        width: box.width + 2.2,
        height: box.height + 2.2,
        radius: 18.5,
      });
      for (const name of ['width', 'height', 'radius']) {
        springs[name].stiffness = 24;
        springs[name].damping = 0.9;
      }
    }
  }
  // While a clock runs down there is no question, and that edge belongs to the clock. isSpeaking:
  // the question is still being spoken.
  shouldBeCard() {
    return (
      card.classList.contains('da') &&
      !card.classList.contains('zaehlt') &&
      !ignoresCard &&
      !keepsDistance &&
      !this.isSpeaking &&
      !['listening', 'thinking', 'speaking'].includes(figureState)
    );
  }
  updateCard() {
    // As soon as she is at home. The content fades in without waiting for her (.ausihr in
    // figuren.css): if her drawing failed, the card would still be there. isNew: the card has only
    // just appeared.
    const isNew = this.isNewCard,
      isWanted = this.shouldBeCard();
    this.isNewCard = false;
    if (this.isAsking) return isWanted ? undefined : this.closeCard();
    if (!isWanted) return;
    const home = this.home,
      figure = this.figure,
      isOut = this.isOn && home.state !== 'daheim';
    if (!isOut && (this.isOn || home.state !== 'daheim' || !this.canStart()))
      return this.isOn ? this.goHome() : undefined;
    const box = this.cardBox();
    if (!this.fitsCanvas(box.width, box.height)) return isOut ? this.goHome() : undefined;
    if (!this.leave() && !isOut) return;
    this.isAsking = true;
    this.isGoingHome = false;
    this.cardSize = '';
    this.activity = 'karte';
    if (isNew && !isOut) card.classList.add('ausihr');
    const [x, y] = [home.x, home.y];
    home.enter('dort');
    home.goHomeIn = -1;
    home.homeDrop = +isOut;
    // If she is still on her way she goes to the card from there, without a detour. The card is
    // there already.
    if (isOut) {
      home.flight = null;
      home.neck = figure.sweep = 0;
      figure.scale = 1;
      figure.flow(0, 0);
    }
    this.run([
      {
        duration: 0.42,
        start: () => this.frameCard(box),
        frame: t => {
          const eased = 1 - (1 - t) ** 3.2,
            box = this.cardBox();
          home.homeDrop = Math.max(home.homeDrop, smoothBetween(0.12, 0.5, t));
          home.neck = isOut ? 0 : 1 - smoothBetween(0.1, 0.5, t);
          home.moveTo(x + (box.x - x) * eased, y + (box.y - y) * eased);
          this.frameCard(box);
        },
        end: () => {
          home.homeDrop = 1;
          home.neck = 0;
        },
      },
    ]).then(() => {
      if (!this.isAsking) return;
      card.classList.add('ihrrand');
      onEdgeChange();
    });
  }
  // The card moves, or its text is longer now.
  followCard() {
    if (!this.isAsking || this.queue) return;
    const box = this.cardBox();
    this.frameCard(box);
    this.home.moveTo(box.x, box.y);
    this.figure.wake();
  }
  closeCard() {
    // It is answered or gone, or Morph is doing something else: then she is below it again.
    if (!this.isAsking) return;
    const home = this.home,
      figure = this.figure,
      start = [home.x, home.y],
      [x, y] = home.homeAt();
    this.isAsking = false;
    this.activity = '';
    card.classList.remove('ausihr', 'ihrrand');
    this.run([
      {
        duration: 0.4,
        start: () => figure.workAs(''),
        frame: t => {
          const eased = t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2;
          home.homeDrop = 1 - smoothBetween(0.55, 0.95, t);
          home.neck = smoothBetween(0.4, 0.8, t);
          home.moveTo(start[0] + (x - start[0]) * eased, start[1] + (y - start[1]) * eased);
        },
        end: () => {
          home.homeDrop = home.neck = 0;
          home.moveTo(x, y);
          home.enter('daheim');
          home.draw();
          figure.nudge(0.6);
        },
      },
    ]);
  }
}
const smoothBetween = (from, to, x) => {
  const ratio = clamp((x - from) / (to - from), 0, 1);
  return ratio * ratio * (3 - 2 * ratio);
};

// What she shows only while it happens (dirigent/busy_sign.py): {was: 'liest', an, feld, gut},
// {was: 'schreibt', an, ort or feld}, {was: 'gleich', an, wie, ort or feld}. zug with traegt: a
// thing is dragged, not a stroke or a selection.
Object.assign(handlers, {
  taetig: message => {
    if (!flight) return;
    const work = flight.work;
    if (message.was === 'liest') {
      if (message.an) work.startReading(message.feld);
      else work.readingDone(!!message.gut);
    } else if (message.was === 'schreibt') {
      if (message.an) work.startWriting(message.ort, message.feld);
      else work.writingDone();
    } else if (message.was === 'traegt' && !message.an && work.activity === 'rahmen') work.goHome();
    else if (message.was === 'gleich') work.prepare(message);
  },
});
{
  const previous = {
      zug: handlers.zug,
      arbeit: handlers.arbeit,
      karte: handlers.karte,
      karte_weg: handlers.karte_weg,
      wo: handlers.wo,
    },
    previousSetState = setState,
    previousChooseEdge = chooseEdge,
    previousMovePart = placeText,
    previousBoardGlides = glideBoard;
  handlers.zug = message => {
    previous.zug(message);
    if (flight && message.traegt)
      flight.work.carryAlong(toPage(message.x, message.y), toPage(message.x2, message.y2));
  };
  // The task is over.
  handlers.arbeit = message => {
    previous.arbeit(message);
    if (flight && !message.an && ['linie', 'marke'].includes(flight.work.activity))
      flight.work.goHome();
  };
  // Only once figuren.js and bedienung.js are done as well: then the size of the card is certain.
  const askSoon = () => {
    if (flight)
      queueMicrotask(() => {
        if (flight) flight.work.updateCard();
      });
  };
  handlers.karte = message => {
    const isNew = !card.classList.contains('da');
    previous.karte(message);
    if (flight) Object.assign(flight.work, { isNewCard: isNew, isSpeaking: !!message.spricht });
    askSoon();
  };
  // Whatever she is right now: home. When the add-on goes and the card is still there, she is its
  // edge again.
  handlers.wo = message => {
    previous.wo(message);
    if (flight && keepsDistance) flight.work.goHome();
    askSoon();
  };
  handlers.karte_weg = message => {
    if (flight) flight.work.closeCard();
    previous.karte_weg(message);
  };
  // This has priority now. If she is the card, updateCard decides whether she stays it.
  setState = state => {
    previousSetState(state);
    if (!flight) return;
    flight.updateState();
    flight.work.isSpeaking = false;
    if (['listening', 'confirm', 'error', 'stopped'].includes(state)) flight.work.goHome();
    askSoon();
  };
  // She goes away.
  chooseEdge = edge => {
    if (flight) flight.work.abort();
    previousChooseEdge(edge);
  };
  placeText = (element, position) => {
    previousMovePart(element, position);
    if (element === card && flight) flight.work.followCard();
  };
  glideBoard = (board, goal, ...rest) => {
    if (flight) flight.work.carryBoard(board, goal);
    return previousBoardGlides(board, goal, ...rest);
  };
}
