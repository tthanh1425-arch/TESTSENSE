/* TextSense homepage quick-entry bridge.
   The compact home form forwards text to the existing analysis form so the
   original model/API, result rendering and history workflow remain in use. */
(() => {
  const quickInput = document.getElementById('hero-comment');
  const quickCount = document.getElementById('hero-count');
  const quickButton = document.getElementById('hero-analyze');
  const quickHint = document.getElementById('hero-quick-hint');
  const singleTab = document.querySelector('[data-quick-mode="single"]');
  const batchTab = document.querySelector('[data-quick-mode="batch"]');

  if (!quickInput || !quickButton) return;

  quickInput.addEventListener('input', () => {
    if (quickCount) quickCount.textContent = `${quickInput.value.length} / 1000`;
    if (quickHint) quickHint.classList.remove('is-visible');
  });

  singleTab?.addEventListener('click', () => {
    singleTab.classList.add('is-active');
    batchTab?.classList.remove('is-active');
    quickInput.placeholder = 'Nhập bình luận tiếng Anh (tối đa 1.000 ký tự)...';
    quickButton.textContent = '✦ Phân tích';
  });

  batchTab?.addEventListener('click', () => {
    batchTab.classList.add('is-active');
    singleTab?.classList.remove('is-active');
    const batchSection = document.getElementById('hang-loat');
    if (batchSection) batchSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
    else if (quickHint) {
      quickHint.textContent = 'Khu vực phân tích hàng loạt đang được mở bên dưới.';
      quickHint.classList.add('is-visible');
    }
  });

  quickButton.addEventListener('click', () => {
    const text = quickInput.value.trim();
    const realInput = document.getElementById('comment');
    const realForm = document.getElementById('comment-form');
    const realSubmit = document.getElementById('submit');
    if (!text) {
      if (quickHint) {
        quickHint.textContent = 'Bạn hãy nhập nội dung bình luận trước khi phân tích.';
        quickHint.classList.add('is-visible');
      }
      quickInput.focus();
      return;
    }
    if (!realInput || !realForm || !realSubmit) {
      if (quickHint) {
        quickHint.textContent = 'Không tìm thấy khu vực phân tích. Vui lòng tải lại trang.';
        quickHint.classList.add('is-visible');
      }
      return;
    }
    realInput.value = text;
    realInput.dispatchEvent(new Event('input', { bubbles: true }));
    document.getElementById('phan-tich')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    window.setTimeout(() => {
      if (!realSubmit.disabled) realForm.requestSubmit();
      else realInput.focus();
    }, 220);
  });

  document.querySelectorAll('.main-nav a[data-nav="panel-history"]').forEach(link => {
    link.addEventListener('click', () => {
      window.setTimeout(() => document.getElementById('subtab-history')?.click(), 0);
    });
  });
  document.querySelectorAll('a[href="#panel-history"]').forEach(link => {
    link.addEventListener('click', (event) => {
      event.preventDefault();
      document.getElementById('subtab-history')?.click();
      document.getElementById('phan-tich')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
  });
})();
