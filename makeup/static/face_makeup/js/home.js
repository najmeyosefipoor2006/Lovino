(() => {
  const slides = [...document.querySelectorAll('[data-slide]')];
  const dots = [...document.querySelectorAll('[data-slide-to]')];
  if (!slides.length) return;
  let current = 0, timer;
  function show(index) { current = (index + slides.length) % slides.length; slides.forEach((slide, i) => { slide.hidden = i !== current; slide.classList.toggle('is-active', i === current); slide.setAttribute('aria-hidden', String(i !== current)); }); dots.forEach((dot,i) => { dot.classList.toggle('active',i === current); dot.setAttribute('aria-pressed', String(i === current)); }); }
  function restart() { clearInterval(timer); if (!matchMedia('(prefers-reduced-motion: reduce)').matches) timer = setInterval(() => show(current + 1), 6000); }
  document.querySelector('[data-previous]').addEventListener('click', () => { show(current - 1); restart(); });
  document.querySelector('[data-next]').addEventListener('click', () => { show(current + 1); restart(); });
  dots.forEach(dot => dot.addEventListener('click', () => { show(Number(dot.dataset.slideTo)); restart(); }));
  document.addEventListener('visibilitychange', () => { if (document.hidden) clearInterval(timer); else restart(); });
  restart();
})();
