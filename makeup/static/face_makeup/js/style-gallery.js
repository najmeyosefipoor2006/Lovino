(() => {
 const dialog = document.getElementById('gallery-dialog');
 const image = document.getElementById('gallery-enlarged');
 document.querySelectorAll('[data-gallery-image]').forEach(button => button.addEventListener('click', () => { image.style.backgroundImage = 'url(' + JSON.stringify(button.dataset.src) + ')'; image.classList.toggle('gallery-full', button.dataset.atlas !== 'true'); image.style.setProperty('--col', button.dataset.col); image.style.setProperty('--row', button.dataset.row); image.setAttribute('aria-label', button.getAttribute('aria-label').replace('بزرگ‌نمایی', 'نمایش بزرگ')); dialog.showModal(); }));
 dialog.querySelector('.dialog-close').addEventListener('click', () => dialog.close());
 dialog.addEventListener('click', event => { if (event.target === dialog) dialog.close(); });
})();
