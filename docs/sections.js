// Top bar: underline the section you are reading and keep it in view on phones.
(() => {
  const box = document.querySelector('.site-bar .bar-sections');
  if (!box) return;
  const links = [...box.querySelectorAll('a[href^="#"]')];
  const sections = links.map((a) => document.getElementById(a.getAttribute('href').slice(1)));
  const bar = document.getElementById('siteBar');
  let ticking = false;
  let last = -2;
  function update() {
    ticking = false;
    const offset = bar.offsetHeight + 40;
    let current = -1;
    sections.forEach((sec, i) => { if (sec && sec.getBoundingClientRect().top < offset) current = i; });
    if (current >= 0 && window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4) current = links.length - 1;
    if (current === last) return;
    last = current;
    links.forEach((a, i) => {
      const on = i === current;
      a.classList.toggle('current', on);
      if (on) a.setAttribute('aria-current', 'location'); else a.removeAttribute('aria-current');
    });
    const a = links[current];
    if (a && box.scrollWidth > box.clientWidth) {
      const left = a.offsetLeft - box.offsetLeft;
      if (left < box.scrollLeft || left + a.offsetWidth > box.scrollLeft + box.clientWidth) {
        box.scrollTo({ left: Math.max(0, left - 16), behavior: 'smooth' });
      }
    }
  }
  const onScroll = () => { if (!ticking) { ticking = true; requestAnimationFrame(update); } };
  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', onScroll);
  window.addEventListener('hashchange', update);
  update();
})();
