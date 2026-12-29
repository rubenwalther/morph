// Runs before anything else, even before the colours. Theme, font size, language, form of address
// and name are in the page's URL (app_window.py, adresse), so the very first frame is already right
// instead of flashing up dark, German and at normal size. app.js takes over from here.
(() => {
  const root = document.documentElement,
    query = new URLSearchParams(location.search),
    known = (window.VON_ANFANG = {});
  for (const [short, id] of [
    ['ton', 'buehne.aussehen'],
    ['schrift', 'buehne.schrift'],
    ['sprache', 'sprache'],
    ['anrede', 'anrede'],
    ['name', 'name'],
  ]) {
    const value = query.get(short);
    if (value) known[id] = short === 'schrift' ? +value || 1 : value;
  }
  root.dataset.tafel = known['buehne.aussehen'] === 'hell' ? 'hell' : 'dunkel';
  if (known.sprache === 'en') root.lang = 'en';
})();
