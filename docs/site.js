const $ = id => document.getElementById(id), film = $('film'), strip = $('strip'), text = document.body.dataset;
const LENGTH = 11.25, NOTE = [4.6, 7];
const clock = t => `0:${t.toFixed(1).padStart(4, '0')}`;

function draw() {
  const t = Math.min(film.currentTime, LENGTH);
  $('head').style.left = t / LENGTH * 100 + '%';
  $('clock').textContent = `${clock(t)} / ${clock(LENGTH)}`;
  strip.setAttribute('aria-valuenow', t.toFixed(1));
  strip.setAttribute('aria-valuetext', clock(t));
  $('screen').classList.toggle('noted', t >= NOTE[0] && t < NOTE[1]);
  $('play').lastChild.textContent = film.paused ? text.play : text.pause;
  $('play').querySelector('path').setAttribute('d', film.paused ? 'M6 3v18l15-9z' : 'M5 3h5v18H5zM14 3h5v18h-5z');
  $('sound').textContent = film.muted ? text.on : text.off;
}
(function tick() { draw(); requestAnimationFrame(tick); })();

const seek = t => { film.currentTime = Math.min(Math.max(t, 0), LENGTH - .05); };
$('play').onclick = () => film.paused ? film.play() : film.pause();
$('sound').onclick = () => { film.muted = !film.muted; if (!film.muted) film.play(); };
$('watch').onclick = () => {
  $('player').scrollIntoView({ block: 'center' });
  film.muted = false; film.loop = false; seek(0); film.play();
};
let held = false;
const at = e => { const box = $('head').parentElement.getBoundingClientRect(); seek((e.clientX - box.left) / box.width * LENGTH); };
strip.onpointerdown = e => { held = true; strip.setPointerCapture(e.pointerId); film.pause(); at(e); };
strip.onpointermove = e => { if (held) at(e); };
strip.onpointerup = strip.onpointercancel = () => { held = false; };
strip.onkeydown = e => {
  const by = { ArrowLeft: -.5, ArrowRight: .5, Home: -LENGTH, End: LENGTH }[e.key];
  if (by) { e.preventDefault(); film.pause(); seek(film.currentTime + by); }
};

$('copy').onclick = async () => {
  let ok = true;
  try { await navigator.clipboard.writeText($('prompt').textContent.trim()); }
  catch { getSelection().selectAllChildren($('prompt')); ok = document.execCommand('copy'); }  // the text stays selected
  if (ok) $('copy').textContent = text.copied;
  setTimeout(() => { $('copy').textContent = text.copy; }, 2000);
};

// Plays silently at first, unless the visitor's computer is set to reduce motion.
if (!matchMedia('(prefers-reduced-motion: reduce)').matches) film.play().catch(() => {});
