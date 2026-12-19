// Section bar: shows once the contents map is scrolled past and marks the section you are reading.
(() => {
  const rail = document.getElementById('sectionRail');
  const map = document.getElementById('contents');
  if (!rail || !map) return;
  const box = rail.querySelector('.rail-links');
  const links = [...box.querySelectorAll('a[href^="#"]')];
  const sections = links.map((a) => document.getElementById(a.getAttribute('href').slice(1)));
  let ticking = false;
  function update() {
    ticking = false;
    rail.classList.toggle('show', map.getBoundingClientRect().bottom < 0);
    let current = -1;
    sections.forEach((sec, i) => { if (sec && sec.getBoundingClientRect().top < 140) current = i; });
    if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4) current = links.length - 1;
    links.forEach((a, i) => {
      const on = i === current;
      a.classList.toggle('current', on);
      if (on) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current');
      if (on && rail.classList.contains('show')) {
        const left = a.offsetLeft - box.offsetLeft;
        if (left < box.scrollLeft || left + a.offsetWidth > box.scrollLeft + box.clientWidth) {
          box.scrollTo({ left: Math.max(0, left - 16), behavior: 'smooth' });
        }
      }
    });
  }
  const onScroll = () => { if (!ticking) { ticking = true; requestAnimationFrame(update); } };
  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', onScroll);
  window.addEventListener('hashchange', update);
  update();
})();
