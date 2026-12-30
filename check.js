/* Checks that this browser can run the page. It is written in old JavaScript on purpose, so
   that an old browser can still run it and say what is wrong. */
(function () {
  function problems() {
    var video = document.createElement('video'), box = document.createElement('div'), bad = [];
    if (!video.canPlayType || !video.canPlayType('video/mp4; codecs="avc1.640028, mp4a.40.2"')) bad.push('play the film, which is an H.264 video');
    if (!window.CSS || !CSS.supports || !CSS.supports('width', '1cqw') || !CSS.supports('aspect-ratio', '16 / 9')) bad.push('place captions on the picture');
    try { box.contentEditable = 'plaintext-only'; } catch (e) { /* not supported */ }
    if (box.contentEditable !== 'plaintext-only' || !window.PointerEvent) bad.push('edit captions on the picture');
    if (!window.HTMLDialogElement || !Array.prototype.findLast || !window.fetch) bad.push('run the buttons and windows on this page');
    return bad;
  }
  function ask(path, body, done) {
    var r = new XMLHttpRequest();
    r.open(body ? 'POST' : 'GET', path);
    if (body) r.setRequestHeader('Content-Type', 'application/json');
    r.onload = function () { if (r.status === 200) done(JSON.parse(r.responseText)); };
    r.send(body ? JSON.stringify(body) : null);
  }
  window.warnBrowser = function (bad) {
    if (document.getElementById('browser-warning')) return;
    var box = document.createElement('div'), title = document.createElement('strong'), text = document.createElement('p'), row = document.createElement('p');
    box.id = 'browser-warning';
    box.setAttribute('role', 'alert');
    box.style.cssText = 'padding:16px 20px;background:#4a2f00;color:#fff;font:16px/1.45 system-ui,sans-serif;border-bottom:1px solid #f5b83d';
    title.textContent = 'This browser will not work well with Finite Timeline';
    text.textContent = 'It cannot ' + bad.join(', or ') + '. Please switch to a recent version of Safari, Chrome, Edge or Firefox.';
    text.style.margin = row.style.margin = '6px 0 0';
    function button(label, act) {
      var b = document.createElement('button');
      b.type = 'button'; b.textContent = label; b.onclick = act;
      b.style.cssText = 'margin:4px 8px 0 0;padding:7px 12px;font:inherit;color:#fff;background:#0006;border:1px solid #fff8;border-radius:6px;cursor:pointer';
      row.appendChild(b);
      return b;
    }
    var stay = button('Continue here anyway', function () { box.parentNode.removeChild(box); });
    box.appendChild(title); box.appendChild(text); box.appendChild(row);
    document.body.insertBefore(box, document.body.firstChild);
    ask('/api/browsers', null, function (names) {
      var i, name, mine = navigator.userAgent;
      for (i = 0; i < names.length; i++) {
        name = names[i];
        // Do not offer the browser this page is already in.
        if (name === 'Safari' ? /Version\/.*Safari/.test(mine) : name === 'Firefox' ? /Firefox/.test(mine) : name === 'Microsoft Edge' ? /Edg\//.test(mine)
          : name === 'Google Chrome' && /Chrome\//.test(mine) && !/Edg\/|OPR\//.test(mine)) continue;
        (function (n) { row.insertBefore(button('Open in ' + n, function () { ask('/api/browser', { name: n }, function () {}); }), stay); })(name);
      }
    });
  };
  function start() { var bad = problems(); if (bad.length) window.warnBrowser(bad); }
  if (document.body) start(); else document.addEventListener('DOMContentLoaded', start);
})();
