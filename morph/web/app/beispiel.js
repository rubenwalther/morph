// A fake core for viewing and using the app without Morph: app.html#beispiel/start,
// /einstellungen/stimme, /protokoll, /einrichten, /erstprobe (or beispiel.html). Does nothing
// without "#beispiel". Also documents which message is answered by what. All names and data are
// made up.
(() => {
  if (!location.hash.startsWith('#beispiel')) return;
  const toPage = message => window.nachricht(message),
    later = (delay, what) =>
      setTimeout(() => (typeof what === 'function' ? what() : toPage(what)), delay),
    query = new URLSearchParams(location.search),
    isEnglish = query.get('sprache') === 'en';
  let nextTaskNumber = 5,
    workTimer = 0,
    meterTimer = 0,
    lastEscape = 0,
    values = {
      name: 'Juno',
      nutzer: '',
      anrede: query.get('anrede') || 'sie',
      sprache: isEnglish ? 'en' : 'de',
      'mund.redet': 'normal',
      'mund.nicht_hineinreden': true,
      'mund.stimme': 'google:Algenib',
      'mund.tempo': 1,
      'ohr.hoert': query.get('hoert') || 'name',
      'ohr.frei_handeln': false,
      'ohr.mikrofon': '',
      'tasten.sprechen': 'rshift',
      'ohr.woerter': 'Kubernetes, Urnersee, Fourier',
      'ohr.zweisprachig': true,
      'buehne.aussehen': query.get('ton') || 'dunkel',
      'buehne.schrift': +query.get('schrift') || 1,
      'buehne.figur': 1,
      'buehne.skin': query.get('figur') || 'morph',
      'aurora.bewegung': 'bogen',
      'aurora.look': 'auto',
      'aurora.plopp': true,
      'buehne.klein': false,
      'buehne.stammplatz': false,
      'buehne.zeiger': true,
      'buehne.videomodus': false,
      'buehne.video_stumm': true,
      'buehne.video_untertitel': true,
      'freigabe.karten': query.get('karten') || 'immer',
      'freigabe.erklaeren': true,
      'freigabe.countdown_s': 3,
      'freigabe.countdown_nur_mit_taste': true,
      'freigabe.ja_ohne_taste': false,
      'freigabe.einstellungen_nur_mit_taste': true,
      'pfoertner.zahlwoerter': true,
      'gehirn.weg': 'api',
      'gehirn.modell': 'claude-sonnet-5-5',
      'gehirn.gruendlichkeit': 'low',
      'gehirn.vorausdenken': true,
      'gehirn.konto': 'privat',
      'kosten.je_auftrag': 1,
      'kosten.je_tag': 5,
      'kosten.je_monat': 40,
      'augen.bildschirm': 'maus',
      'app.autostart': true,
      'dauer.immer': false,
      'schwarm.max_helfer': 4,
      'verbinden.an': false,
      'versuche.zuschauen': true,
      'versuche.ohne_blinzeln': true,
      'versuche.austausch': true,
      'versuche.frueh': true,
      'versuche.zeigen': true,
      'versuche.datei_schreiben': true,
      'versuche.von_selbst': true,
      'versuche.vorschlagen': true,
      'versuche.erklaeren': false,
      'mund.lautstaerke': 100,
      'buehne.rahmen': true,
      'hand.klickpause_s': 0,
      'lernen.nachlesen': true,
      'lernen.papier': true,
      'lernen.umstellen': true,
      'buehne.tafel_ordnet': true,
      'addons.an': true,
      'versuche.reflexe': true,
      'schwarm.an': true,
      'versuche.anrufe': true,
      'versuche.ablaeufe': true,
      'versuche.gespraech': true,
      'versuche.chat': true,
    };
  if (query.has('schlank'))
    for (const id of [
      'versuche.reflexe',
      'schwarm.an',
      'versuche.anrufe',
      'versuche.ablaeufe',
      'versuche.gespraech',
      'versuche.chat',
      'versuche.frueh',
      'versuche.vorschlagen',
      'versuche.austausch',
      'versuche.von_selbst',
      'lernen.nachlesen',
      'lernen.papier',
      'buehne.tafel_ordnet',
      'addons.an',
    ])
      values[id] = false; // like a new user (configuration.OFF_AT_FIRST)
  let reflexes = [
      {
        id: 'blockspiel',
        titel: isEnglish ? 'Block game' : 'Blockspiel',
        kann: true,
        einheit: isEnglish ? 'rows' : 'Reihen',
        punkte: true,
        zuerst: 0,
        jetzt: 24,
        gelaufen: 4,
        versuche: 5,
        griffe: [0, 0],
        linie: [
          [0, 1, 1],
          [0.18, 0.92, 1],
          [0.33, 0.7, 1],
          [0.5, 0.55, 1],
          [0.66, 0.36, 1],
          [0.82, 0.2, 1],
          [1, 0, 1],
        ],
      },
      {
        id: 'pdf',
        titel: isEnglish ? 'Save table as PDF' : 'Tabelle als PDF sichern',
        kann: true,
        einheit: '',
        punkte: false,
        zuerst: 6.2,
        jetzt: 1.1,
        gelaufen: 12,
        versuche: 4,
        griffe: [5, 5],
        linie: [
          [0.04, 0.1, 1],
          [0.1, 0.45, 1],
          [0.45, 0.6, 1],
          [0.47, 0.8, 1],
          [0.95, 0.95, 1],
        ],
      },
      {
        id: 'leiser',
        titel: isEnglish ? 'Music quieter' : 'Musik leiser',
        kann: true,
        einheit: '',
        punkte: false,
        zuerst: 1.8,
        jetzt: 0.4,
        gelaufen: 31,
        versuche: 3,
        griffe: [2, 2],
        linie: [
          [0, 0.2, 1],
          [0.5, 0.75, 1],
          [1, 0.5, 1],
        ],
      },
      {
        id: 'ordner',
        titel: isEnglish ? 'New folder with date' : 'Neuer Ordner mit Datum',
        kann: false,
        einheit: '',
        punkte: false,
        zuerst: 6.2,
        jetzt: 4.4,
        gelaufen: 0,
        versuche: 3,
        griffe: [7, 4],
        linie: [
          [0, 0.6, 1],
          [0.17, 0.4, 1],
          [0.33, 0.7, 1],
          [0.5, 0.45, 1],
          [0.67, 0.85, 0],
          [0.83, 0.2, 0],
          [1, 0.6, 0],
        ],
      },
      {
        id: 'lied auf youtube',
        titel: isEnglish ? 'Song on YouTube' : 'Lied auf YouTube',
        kann: true,
        zustand: 'kann',
        zuerst: 6.7,
        jetzt: 1.9,
        gelaufen: 31,
        versuche: 3,
        griffe: [2, 2],
        linie: [
          [0, 0.7, 1],
          [0.5, 0.3, 1],
          [1, 0.1, 1],
        ],
      },
      {
        id: 'wetter',
        titel: isEnglish ? 'Weather for tomorrow' : 'Wetter für morgen',
        kann: true,
        zustand: 'gebrochen',
        zuerst: 7.2,
        jetzt: 1.4,
        gelaufen: 12,
        versuche: 2,
        griffe: [3, 1],
        linie: [
          [0, 0.6, 1],
          [1, 0.2, 1],
        ],
      },
      {
        id: 'vier gewinnt',
        titel: isEnglish ? 'Four in a row' : 'Vier gewinnt',
        kann: true,
        zustand: 'kann',
        zeigt: true,
        zuerst: null,
        jetzt: null,
        gelaufen: 3,
        versuche: 0,
        griffe: [0, 0],
        linie: [],
      },
    ],
    forgotten = null;
  const choices = {
    'mund.stimme': [
      { wert: 'google:Algenib', name: isEnglish ? 'Calm and deep' : 'Ruhig und tief' },
      { wert: 'google:Kore', name: isEnglish ? 'Bright and awake' : 'Hell und wach' },
      { wert: 'windows:Beispiel', name: 'Windows' },
      { wert: 'piper:beispiel', name: isEnglish ? 'Matter-of-fact' : 'Sachlich', mb: 114 },
    ],
    'ohr.mikrofon': [
      { wert: 'headset', name: 'Headset (USB)' },
      { wert: 'kamera', name: isEnglish ? 'Webcam microphone' : 'Mikrofon der Kamera' },
    ],
    'gehirn.modell': [
      { wert: 'claude-haiku-5-5', name: 'Haiku 5.5' },
      { wert: 'claude-sonnet-5-5', name: 'Sonnet 5.5', empfohlen: true },
      { wert: 'claude-opus-5-6', name: 'Opus 5.6' },
      { wert: 'claude-fable-5-2', name: 'Fable 5.2' },
    ],
    'gehirn.weg': [{ wert: 'api' }, { wert: 'abo', fehlt: true }, { wert: 'lokal', fehlt: true }],
    'gehirn.konto': [],
  };
  let recent = isEnglish
    ? [
        { nr: 4, text: 'Put the invoice into the folder Receipts', wann: '11:42', wie: 'fertig' },
        { nr: 3, text: 'Sent a mail to the property management', wann: '10:15', wie: 'fertig' },
        {
          nr: 2,
          text: 'Compare flights to Lisbon',
          mehr: 'You stopped it at the third page.',
          wann: '09:58',
          wie: 'angehalten',
        },
        {
          nr: 1,
          text: 'Set up the printer',
          mehr: 'You have to enter the password yourself.',
          wann: '17:20',
          wie: 'fehler',
          tag: 'gestern',
        },
      ]
    : [
        { nr: 4, text: 'Rechnung in den Ordner Belege gelegt', wann: '11:42', wie: 'fertig' },
        { nr: 3, text: 'Mail an die Hausverwaltung geschickt', wann: '10:15', wie: 'fertig' },
        {
          nr: 2,
          text: 'Flüge nach Lissabon vergleichen',
          mehr: 'Bei der dritten Seite angehalten.',
          wann: '09:58',
          wie: 'angehalten',
        },
        {
          nr: 1,
          text: 'Drucker einrichten',
          mehr: 'Das Passwort müssen Sie selbst eingeben.',
          wann: '17:20',
          wie: 'fehler',
          tag: 'gestern',
        },
      ];
  const sendStatus = (condition, extra = {}) =>
    toPage({ art: 'lage', zustand: condition, mikrofon: micMode, ...extra });
  let micMode = query.get('mikrofon') || 'name';
  const clock = () => new Date().toTimeString().slice(0, 5),
    addLogLine = (text, kind) =>
      toPage({
        art: 'protokoll',
        neu: true,
        zeilen: [{ zeit: new Date().toTimeString().slice(0, 8), text, klasse: kind }],
      });
  function work(text) {
    clearTimeout(workTimer);
    sendStatus('denkt', { tut: text, schritt: isEnglish ? 'First look' : 'Ich sehe mich um' });
    addLogLine('> ' + text, 'hinweis');
    workTimer = later(1800, () => {
      sendStatus('denkt', {
        tut: text,
        schritt: isEnglish ? 'Step two of three' : 'Schritt zwei von drei',
      });
      workTimer = later(2200, () => {
        recent = [{ nr: nextTaskNumber++, text, wann: clock(), wie: 'fertig' }, ...recent];
        toPage({ art: 'zuletzt', eintraege: recent });
        sendStatus('ruht');
        addLogLine('[fertig] ' + text);
      });
    });
  }
  let wishes = (
    isEnglish
      ? ['Make a quiet sound when you click', 'Water my plants']
      : ['Beim Klicken ein leises Geräusch machen', 'Den Bildschirm am Abend wärmer stellen']
  ).map((wish, i) => ({ text: wish, mal: 2 - i }));
  const ACTIONS = {
    wunsch_weg: message => {
      wishes = wishes.filter(wish => wish.text !== message.text);
      toPage({ art: 'wuensche', eintraege: wishes });
    },
    auftrag: message => work(message.text),
    nochmal: message => work((recent.find(task => task.nr === message.nr) || recent[0]).text),
    einschalten: () => sendStatus('ruht'),
    anhalten: () => {
      clearTimeout(workTimer);
      sendStatus('gestoppt');
      later(1600, () => sendStatus('ruht'));
    },
    mikrofon: message => {
      micMode = message.auf;
      sendStatus('ruht');
    },
    anhoeren: message => {
      toPage({ art: 'stimme_spielt', stimme: message.stimme });
      clearTimeout(ACTIONS.voiceTimer);
      if (message.stimme) ACTIONS.voiceTimer = later(2600, { art: 'stimme_spielt', stimme: '' });
    },
    stimme_laden: message => {
      choices['mund.stimme'].find(voice => voice.wert === message.stimme).mb = 0;
      later(900, { art: 'einstellungen', wahl: { 'mund.stimme': choices['mund.stimme'] } });
    },
    rufprobe: message => {
      clearTimeout(ACTIONS.callTimer);
      if (message.an) ACTIONS.callTimer = later(2200, { art: 'gerufen', gehoert: true });
    },
    pegel: message => {
      clearInterval(meterTimer);
      if (message.an)
        meterTimer = setInterval(
          () =>
            toPage({
              art: 'pegel',
              wert: Math.max(
                0,
                0.35 + 0.35 * Math.sin(performance.now() / 210) * Math.sin(performance.now() / 730),
              ),
            }),
          80,
        );
      else toPage({ art: 'pegel', wert: 0 });
    },
    taste_waehlen: message => {
      ACTIONS.isChoosingKey = message.an;
    },
    verbinden: message => {
      choices['gehirn.weg'].find(way => way.wert === message.weg).fehlt = false;
      values['gehirn.weg'] = message.weg;
      later(700, {
        art: 'einstellungen',
        werte: { 'gehirn.weg': message.weg },
        wahl: { 'gehirn.weg': choices['gehirn.weg'] },
      });
    },
    reflex: message => {
      const reflex = reflexes.find(other => other.id === message.id);
      if (message.tat === 'vergessen') {
        forgotten = reflex;
        reflexes = reflexes.filter(other => other !== reflex);
      } else if (message.tat === 'zurueck' && forgotten) reflexes = [forgotten, ...reflexes];
      else if (message.tat === 'umbenennen') reflex.titel = message.neu;
      else if (message.tat === 'ausprobieren') {
        reflex.gelaufen++;
        work(reflex.titel);
      } else work((isEnglish ? 'Keep practicing ' : 'Weiter üben: ') + reflex.titel);
      toPage({ art: 'reflexe', an: true, liste: reflexes });
    },
    pruefen: () => addLogLine(isEnglish ? 'Checking myself' : 'Ich prüfe mich'),
    bericht: () =>
      toPage({ art: 'meldung', text: isEnglish ? 'Report saved' : 'Bericht gespeichert' }),
    protokoll_ordner: () => {},
    neustart: () => {
      sendStatus('aus');
      later(1500, () => sendStatus('ruht'));
    },
  };
  // The first start: normally driven by the conversation (introduction.py); "setup" plays just
  // enough of it for a demo.
  const setup = {
    steps: () => [
      'hallo',
      'name',
      'anrede',
      'stimme',
      'aussehen',
      ...(query.get('schritt') === 'denken' ? ['denken'] : []),
      'auftrag',
      'anhalten',
      'nie',
    ],
    status: { gang: 0 },
    voice: 1,
    timer: 0,
    choices: step =>
      ({
        name: ['Nova', 'Atlas', 'Kepler'].map(name => ({ id: name, name })),
        anrede: isEnglish
          ? []
          : ['sie', 'du'].map(value => ({ id: value, gewaehlt: values.anrede === value })),
        stimme: choices['mund.stimme'].slice(0, 3).map((voice, i) => ({
          id: String(i + 1),
          name: voice.name,
          art: voice.wert.split(':')[0],
          gewaehlt: setup.voice === i + 1,
          spielt: setup.playing === i + 1,
        })),
        aussehen: ['dunkel', 'hell', 'klassisch'].map(value => ({
          id: value,
          gewaehlt: values['buehne.aussehen'] === value,
        })),
        denken: ['abo', 'api', 'lokal'].map(value => ({
          id: value,
          gewaehlt: setup.brain === value,
        })),
        auftrag: (isEnglish
          ? [
              'Draw the solar system for me',
              'Open the calculator',
              'Write milk and bread on a note',
            ]
          : [
              'Zeichne mir das Sonnensystem',
              'Öffne den Rechner',
              'Schreib Milch und Brot auf einen Merkzettel',
            ]
        ).map((name, i) => ({ id: String(i + 1), name })),
      })[step] || [],
    send(changes = {}) {
      const steps = setup.steps();
      Object.assign(setup.status, changes);
      setup.status.gang += 'schritt' in changes || 'phase' in changes ? 1 : 0;
      const step = setup.status.schritt;
      toPage({
        art: 'einrichten',
        werte: Object.fromEntries(
          [
            'name',
            'nutzer',
            'anrede',
            'sprache',
            'buehne.aussehen',
            'buehne.skin',
            'aurora.look',
            'tasten.sprechen',
            'gehirn.vorausdenken',
          ].map(id => [id, values[id]]),
        ),
        schritte: steps,
        rest: steps.length - 1 - steps.indexOf(step),
        erster: step === steps[0],
        hoert: true,
        bilder: 'frueh',
        ...setup.status,
        wahl: setup.choices(step),
        wert: step === 'name' ? values.name : step === 'anrede' ? values.nutzer : '',
      });
    },
    setStep(step) {
      clearTimeout(setup.timer);
      if (!step) {
        setup.status.schritt = '';
        return toPage({ art: 'einrichten', schritt: '' });
      }
      setup.send({
        schritt: step,
        phase: step === 'anhalten' ? 'zaehlt' : '',
        stand: 'wartet',
        satz: '',
        gehoert: '',
        wie: '',
        haltung: step === 'anhalten' ? 'denkt' : 'ruht',
        taste: false,
      });
    },
    succeed(changes = {}, delay = 1500) {
      setup.send({ stand: 'gut', phase: '', ...changes });
      setup.timer = later(delay, () => setup.go(1));
    },
    go(direction) {
      const steps = setup.steps();
      setup.setStep(steps[Math.max(steps.indexOf(setup.status.schritt) + direction, 0)] || '');
    },
    giveName(name) {
      values.name = name;
      setup.send({ phase: 'rufen', haltung: 'hoert' });
      setup.timer = later(2600, () => setup.succeed({ haltung: 'ruht' }));
    },
    actions: {
      da: () => {},
      fort: () => {},
      zurueck: () => setup.go(-1),
      weiter: message => {
        const step = setup.status.schritt;
        if (
          step === 'name' &&
          setup.status.phase !== 'rufen' &&
          message.feld &&
          message.feld !== values.name
        )
          return setup.giveName(message.feld);
        if (step === 'anrede') values.nutzer = message.feld;
        setup.go(1);
      },
      spaeter: () => setup.setStep(''),
      nochmals: () => setup.setStep(setup.status.schritt),
      sprache: () => {},
      taste: () => setup.send({ phase: 'taste' }),
      abbrechen: () => setup.send({ phase: '' }),
      klemmt: () =>
        setup.send({
          stand: 'problem',
          grund: 'stumm',
          satz: 'Die Taste sehe ich, aber vom Mikrofon «Rode NT-USB» kommt nur Stille. Ist es stumm geschaltet, oder erlaubt Windows es den Programmen nicht?',
        }),
      anhalten: () => setup.succeed({ wie: 'knopf', haltung: 'gestoppt' }),
      probe: message => {
        setup.playing = +message.wert;
        setup.send({ haltung: 'spricht' });
        clearTimeout(ACTIONS.voiceTimer);
        ACTIONS.voiceTimer = later(2600, () => {
          setup.playing = 0;
          setup.send({ haltung: 'ruht' });
        });
      },
      wahl: message =>
        ({
          name: () => setup.giveName(message.wert),
          anrede: () => {
            values.anrede = message.wert;
            setup.send({ phase: 'nur_name' });
          },
          stimme: () => {
            setup.voice = +message.wert;
            setup.send({ stand: 'gut' });
          },
          aussehen: () => {
            values['buehne.aussehen'] = message.wert;
            setup.send({ stand: 'gut' });
          },
          denken: () => {
            setup.brain = message.wert;
            setup.send({ phase: 'prueft' });
            later(900, () => setup.succeed());
          },
          auftrag: () => {
            setup.send({ phase: 'laeuft', haltung: 'denkt' });
            setup.timer = later(2400, () => setup.succeed({ haltung: 'ruht' }));
          },
        })[setup.status.schritt]?.(),
    },
  };
  // The three steps before that (first_try.py). ?lade=1 starts while the speech model is still
  // loading, ?langsam=1 takes too long for the first sentence.
  const firstTry = {
    status: {
      schritt: '',
      stand: {},
      hoert: true,
      laedt: null,
      grund: '',
      arbeitet: !!query.get('arbeitet'),
      bilder: 'frueh',
      gehoert: '',
      dauer: 0,
      langsam: false,
      kleinstes: false,
      kleiner: null,
      vorher: 0,
      taste: false,
      denkt: false,
      spielt: false,
      gespielt: false,
      denken: !!query.get('denken'),
      haltung: 'ruht',
    },
    timer: 0,
    send(changes = {}) {
      Object.assign(firstTry.status, changes);
      toPage(
        firstTry.status.schritt
          ? { art: 'erstprobe', ...firstTry.status }
          : { art: 'erstprobe', schritt: '' },
      );
    },
    go(step) {
      firstTry.send({
        schritt: step,
        grund: '',
        gehoert: '',
        spielt: false,
        gespielt: false,
        vorher: 0,
        kleiner: null,
        haltung: firstTry.status.hoert ? 'ruht' : 'laedt',
      });
      if (step === 'mikrofon' && firstTry.status.hoert && !query.get('still'))
        later(2600, () => {
          if (firstTry.status.schritt === 'mikrofon') firstTry.succeed();
        });
    },
    succeed(changes = {}) {
      firstTry.send({
        stand: { ...firstTry.status.stand, [firstTry.status.schritt]: 'gut' },
        ...changes,
      });
    },
    load(name, total, whenDone) {
      let mb = 0;
      clearInterval(firstTry.timer);
      firstTry.timer = setInterval(() => {
        mb = Math.min(mb + total / 40, total);
        firstTry.send({
          laedt: { modell: name, neu: true, mb: Math.round(mb), von: total, fehler: '' },
        });
        if (mb >= total) {
          clearInterval(firstTry.timer);
          later(900, () =>
            firstTry.send({ laedt: null, hoert: true, haltung: 'ruht', ...whenDone }),
          );
        }
      }, 150);
    },
    start() {
      if (query.get('lade')) {
        firstTry.status.hoert = false;
        firstTry.status.haltung = 'laedt';
        firstTry.load('small', 486, {});
      }
      firstTry.go('mikrofon');
    },
    actions: {
      neu: () => {
        firstTry.status.stand = {};
        firstTry.go('mikrofon');
      },
      da: () => firstTry.send(),
      fort: () => {},
      weg: () => {
        firstTry.status.schritt = '';
      },
      spaeter: () => firstTry.go('fertig'),
      geh: message => firstTry.go(message.wert),
      nochmals: () => firstTry.go(firstTry.status.schritt),
      hoeren: () => {
        firstTry.send({ spielt: true, haltung: 'spricht' });
        later(2600, () => firstTry.send({ spielt: false, gespielt: true, haltung: 'ruht' }));
      },
      ja: () => {
        firstTry.succeed();
        firstTry.go('fertig');
      },
      nein: () => firstTry.send({ grund: 'nicht_gehoert', gespielt: false }),
      so_lassen: () => firstTry.send({ kleiner: null }),
      kleiner: () =>
        firstTry.load('base', 148, { kleiner: null, gehoert: '', vorher: firstTry.status.dauer }),
      kennenlernen: () => {
        firstTry.send({ schritt: '' });
        setup.setStep('hallo');
      },
      weiter: () => {
        const order = ['mikrofon', 'sprechen', 'stimme', 'fertig'],
          step = firstTry.status.schritt;
        if (step === 'fertig') return firstTry.send({ schritt: '' });
        firstTry.status.stand = { [step]: 'uebersprungen', ...firstTry.status.stand };
        firstTry.go(order[order.indexOf(step) + 1]);
      },
    },
    pressKey(isDown) {
      if (isDown) return firstTry.send({ taste: true, haltung: 'hoert' });
      firstTry.send({ taste: false, denkt: true, haltung: 'denkt' });
      const isSlow = query.get('langsam') && !firstTry.status.vorher;
      later(isSlow ? 2500 : 900, () =>
        firstTry.succeed({
          denkt: false,
          haltung: 'ruht',
          gehoert: isEnglish
            ? 'Tonight I want to go for a walk.'
            : 'Heute Abend möchte ich noch spazieren gehen.',
          dauer: isSlow ? 6.2 : 1.4,
          langsam: !!isSlow,
          kleiner: isSlow ? { name: 'base', mb: 148, neu: true } : null,
        }),
      );
    },
  };
  // Three add-ons as the core describes them (addons.for_page), one of them broken
  const inBoth = (de, en) => ({ de, en }),
    STRENGTH = {
      id: 'staerke',
      name: inBoth('Stärke', 'Strength'),
      werte: [inBoth('leise', 'subtle'), inBoth('normal', 'normal'), inBoth('kräftig', 'strong')],
      wert: 1,
    },
    makeAddon = (id, name, sentence, more) => ({
      id,
      name,
      satz: sentence,
      art: 'moment',
      an: true,
      kaputt: false,
      geht: true,
      anlass: inBoth('', ''),
      bild: `../../addons/${id}/vorschau.png`,
      regler: [{ ...STRENGTH }],
      ...more,
    });
  const ADDONS = [
    makeAddon(
      'fokus',
      inBoth('Fokus', 'Focus'),
      inBoth(
        'Alles wird dunkel ausser dem vordersten Fenster.',
        'Everything goes dark except the window in front.',
      ),
      {
        art: 'funktion',
        anlass: inBoth('Auf Ihren Zuruf', 'When you ask for it'),
        regler: [
          { ...STRENGTH, name: inBoth('Wie dunkel', 'How dark') },
          {
            id: 'dauer',
            name: inBoth('Wie lange', 'How long'),
            werte: [
              inBoth('15 min', '15 min'),
              inBoth('30 min', '30 min'),
              inBoth('60 min', '60 min'),
            ],
            wert: 1,
          },
        ],
      },
    ),
    makeAddon(
      'goldnaht',
      inBoth('Goldnaht', 'Golden seam'),
      inBoth(
        'Klappt es später doch, heilt der Riss mit Gold.',
        'When it works out later, the crack heals with gold.',
      ),
      { an: false, kaputt: true },
    ),
    makeAddon(
      'schwarzes-loch',
      inBoth('Schwarzes Loch', 'Black hole'),
      inBoth(
        'Liest er einen ganzen Ordner, stürzen die Zeilen in ihn hinein.',
        'When it reads a whole folder, the lines fall into it.',
      ),
      {},
    ),
  ];
  let shownAddon = '';
  const preview = id => {
    shownAddon = id;
    sendAddons();
  };
  const sendAddons = () =>
    toPage({
      art: 'addons',
      laeuft: shownAddon,
      liste: ADDONS.map(addon => ({
        ...addon,
        regler: addon.regler.map(slider => ({ ...slider })),
      })),
    });
  const CORE = {
    bereit: () => {
      toPage({ art: 'fenster', leiste: query.get('leiste') || 'eigen' });
      toPage({
        art: 'einstellungen',
        ganz: true,
        werte: values,
        wahl: choices,
        neustart: ['ohr.mikrofon'],
        schirme: [
          { wert: 'links', x: 0, y: 120, b: 1920, h: 1080 },
          { wert: 'haupt', x: 1920, y: 0, b: 2560, h: 1440 },
        ],
      });
      sendAddons();
      toPage({ art: 'zuletzt', eintraege: recent });
      toPage({ art: 'kosten', heute: 0.42, monat: 11.8 });
      toPage({ art: 'wuensche', eintraege: wishes });
      toPage({ art: 'reflexe', an: values['versuche.reflexe'], liste: reflexes });
      const condition = query.get('zustand');
      sendStatus(
        condition || 'ruht',
        condition === 'denkt'
          ? {
              tut: isEnglish ? 'Comparing the prices' : 'Ich vergleiche die Preise',
              schritt: isEnglish ? 'Second of three shops' : 'Zweiter von drei Läden',
            }
          : condition === 'fehler'
            ? {
                grund: isEnglish
                  ? 'There is no internet connection.'
                  : 'Es gibt gerade kein Internet.',
              }
            : {},
      );
      toPage({
        art: 'protokoll',
        zeilen: [
          ['11:41:52', '> Leg die Rechnung ab', 'hinweis'],
          ['11:41:53', 'art=auftrag modell=sonnet runde=1'],
          ['11:41:55', 'klick "Speichern unter" (Knopf), 38 ms'],
          ['11:41:58', '! Fenster war kurz nicht vorn, zweiter Versuch', 'fehler'],
          ['11:42:01', '[fertig] 9.1 s, 3 Runden, 0.02 USD'],
        ].map(([time, text, kind]) => ({ zeit: time, text, klasse: kind })),
      });
      const step = query.get('schritt');
      if (location.hash.includes('erstprobe')) firstTry.start();
      else if (step || location.hash.includes('einrichten')) setup.setStep(step || 'hallo');
    },
    setze: message => {
      if (
        message.id === 'freigabe.ja_ohne_taste' &&
        message.wert &&
        values['ohr.hoert'] === 'immer'
      )
        return later(200, {
          art: 'abgelehnt',
          id: message.id,
          grund: isEnglish
            ? 'Not while it listens to every sentence.'
            : 'Nicht, solange er auf jeden Satz hört.',
        });
      values[message.id] = message.wert;
      if (message.id === 'ohr.hoert') {
        micMode = message.wert;
        sendStatus('ruht');
      }
      toPage({ art: 'einstellungen', werte: { [message.id]: message.wert } });
    },
    tu: message =>
      message.was === 'addon'
        ? (addon => {
            if (message.tat === 'an' || message.tat === 'aus') {
              addon.an = message.tat === 'an';
              addon.kaputt = false;
            } else if (message.tat === 'ansehen') {
              clearTimeout(ACTIONS.previewTimer);
              ACTIONS.previewTimer = later(700, () => {
                preview(message.id);
                ACTIONS.previewTimer = later(4000, () => preview(''));
              });
              return;
            } else if (message.tat === 'stopp') {
              clearTimeout(ACTIONS.previewTimer);
              shownAddon = '';
            } else if (message.tat === 'regler')
              addon.regler.find(slider => slider.id === message.regler).wert = message.wert;
            sendAddons();
          })(ADDONS.find(addon => addon.id === message.id))
        : message.was === 'erstprobe'
          ? firstTry.actions[message.tat]?.(message)
          : message.was !== 'einrichten'
            ? ACTIONS[message.was]?.(message)
            : message.gang === setup.status.gang || message.tat === 'fort'
              ? setup.actions[message.tat]?.(message)
              : setup.send(),
  };
  window.kern = message => {
    const handler = CORE[message.art];
    if (handler) setTimeout(() => handler(message), 0);
  };
  const stopBy = way => {
    if (setup.status.phase === 'zaehlt') setup.succeed({ wie: way, haltung: 'gestoppt' });
    else ACTIONS.anhalten();
  };
  // The push-to-talk key: hold and release. What is "said" is always the same here.
  addEventListener('keydown', event => {
    if (ACTIONS.isChoosingKey && event.code !== 'Escape') {
      event.preventDefault();
      const id =
        {
          ShiftRight: 'rshift',
          ControlRight: 'rctrl',
          AltRight: 'ralt',
          Insert: 'insert',
          Pause: 'pause',
          ScrollLock: 'scrolllock',
        }[event.code] || (/^F\d+$/.test(event.code) ? event.code.toLowerCase() : '');
      if (id) {
        ACTIONS.isChoosingKey = false;
        values['tasten.sprechen'] = id;
        toPage({ art: 'taste', id });
      }
      return;
    }
    if (event.code === 'ShiftRight' && !event.repeat && firstTry.status.schritt === 'sprechen')
      return firstTry.pressKey(true);
    if (event.code === 'ShiftRight' && !event.repeat && setup.status.schritt === 'hallo')
      return setup.send({ taste: true, stand: 'hoert', haltung: 'hoert' });
    if (event.code === 'ShiftRight' && !event.repeat) {
      toPage({ art: 'taste', gedrueckt: true });
      sendStatus('hoert');
      later(500, {
        art: 'gehoert',
        text: isEnglish
          ? 'Hello, can you hear me?'
          : values.anrede === 'du'
            ? 'Hallo, hörst du mich?'
            : 'Hallo, hören Sie mich?',
      });
    }
    if (event.code === 'Pause') stopBy('pause');
    if (event.code === 'Escape') {
      if (performance.now() - lastEscape < 600) stopBy('esc');
      lastEscape = performance.now();
    }
  });
  addEventListener('keyup', event => {
    if (event.code === 'ShiftRight' && firstTry.status.schritt === 'sprechen')
      return firstTry.pressKey(false);
    if (event.code === 'ShiftRight' && setup.status.schritt === 'hallo')
      return setup.succeed(
        {
          taste: false,
          haltung: 'ruht',
          gehoert: isEnglish ? 'Hello, can you hear me?' : 'Hallo, hören Sie mich?',
        },
        2500,
      );
    if (event.code === 'ShiftRight') {
      toPage({ art: 'taste', gedrueckt: false });
      toPage({
        art: 'gehoert',
        text: isEnglish
          ? 'Hello, can you hear me?'
          : values.anrede === 'du'
            ? 'Hallo, hörst du mich?'
            : 'Hallo, hören Sie mich?',
        fertig: true,
      });
      sendStatus('ruht');
    }
  });
})();
