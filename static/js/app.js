document.addEventListener('DOMContentLoaded', () => {
  const toggles = Array.from(document.querySelectorAll('[data-menu-toggle]'));
  const sidebar = document.querySelector('#sidebar');
  const mobileMenu = window.matchMedia('(max-width: 820px)');

  if (toggles.length && sidebar) {
    const actualizarBoton = (menuVisible) => {
      toggles.forEach((toggle) => {
        toggle.setAttribute('aria-expanded', String(menuVisible));
        toggle.setAttribute('aria-label', menuVisible ? 'Contraer menú' : 'Expandir menú');
        toggle.setAttribute('title', menuVisible ? 'Contraer menú' : 'Expandir menú');
      });
    };

    actualizarBoton(!mobileMenu.matches);
    toggles.forEach((toggle) => toggle.addEventListener('click', () => {
      if (mobileMenu.matches) {
        const abierto = sidebar.classList.toggle('is-open');
        actualizarBoton(abierto);
        return;
      }

      const oculto = document.body.classList.toggle('menu-collapsed');
      actualizarBoton(!oculto);
    }));
  }

  document.querySelectorAll('[data-home-slideshow]').forEach((slideshow) => {
    const slides = Array.from(slideshow.querySelectorAll('img'));
    if (slides.length < 2 || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;

    let index = 0;
    window.setInterval(() => {
      slides[index].classList.remove('is-active');
      index = (index + 1) % slides.length;
      slides[index].classList.add('is-active');
    }, 6000);
  });

  window.setTimeout(() => {
    document.querySelectorAll('.message').forEach((message) => {
      message.classList.add('message-hide');
    });
  }, 5000);
});
