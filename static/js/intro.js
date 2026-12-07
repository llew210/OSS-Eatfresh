(function () {
  var intro = document.getElementById('intro');
  var root = document.documentElement;
  if (!intro || !root.classList.contains('intro-on')) return;

  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var born = Date.now();
  var opened = false;
  var EVENTS = ['mousemove', 'click', 'keydown', 'touchstart'];

  function finish() {
    intro.classList.add('is-gone');
    root.classList.remove('intro-on', 'intro-open');
  }

  function open(e) {
    // 페이지가 막 뜬 순간의 우연한 마우스 움직임은 무시
    if (e.type === 'mousemove' && Date.now() - born < 700) return;
    if (opened) return;
    opened = true;

    EVENTS.forEach(function (name) { document.removeEventListener(name, open, true); });

    try { sessionStorage.setItem('eatfresh:intro', '1'); } catch (err) {}

    intro.classList.add('is-open');
    root.classList.add('intro-open');
    setTimeout(function () { intro.style.pointerEvents = 'none'; }, 600);
    setTimeout(finish, reduce ? 300 : 2300);
  }

  EVENTS.forEach(function (name) { document.addEventListener(name, open, true); });
})();