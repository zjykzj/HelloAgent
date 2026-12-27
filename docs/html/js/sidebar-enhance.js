(function () {
  function setExpanded(item, expanded) {
    item.classList.toggle('open', expanded);
    var wrap = item.firstElementChild;
    if (!wrap || !wrap.classList.contains('vp-sidebar-link-wrap')) return;

    var toggle = wrap.querySelector('.vp-sidebar-toggle');
    if (toggle) toggle.setAttribute('aria-expanded', expanded ? 'true' : 'false');

    var title = wrap.querySelector('.vp-sidebar-link-section');
    if (title && title.tagName !== 'A') {
      title.setAttribute('aria-expanded', expanded ? 'true' : 'false');
    }
  }

  function keepActiveVisible() {
    var sidebar = document.getElementById('vp-sidebar');
    if (!sidebar) return;

    var activeLink = sidebar.querySelector('.vp-sidebar-item.active > .vp-sidebar-link') ||
      sidebar.querySelector('.vp-sidebar-item.active > .vp-sidebar-link-wrap > .vp-sidebar-link');
    if (!activeLink) return;

    var sidebarRect = sidebar.getBoundingClientRect();
    var linkRect = activeLink.getBoundingClientRect();
    var margin = 24;

    if (linkRect.top < sidebarRect.top + margin || linkRect.bottom > sidebarRect.bottom - margin) {
      var target = sidebar.scrollTop + (linkRect.top - sidebarRect.top) -
        (sidebarRect.height - linkRect.height) / 2;
      sidebar.scrollTop = Math.max(0, target);
    }
  }

  function normalizeSidebar() {
    document.querySelectorAll('.vp-sidebar-item-collapsible').forEach(function (item) {
      var shouldOpen = item.classList.contains('active') ||
        !!item.querySelector('.vp-sidebar-item.active');
      setExpanded(item, shouldOpen);
    });

    keepActiveVisible();
    window.requestAnimationFrame(keepActiveVisible);
  }

  function bindSectionTitles() {
    document.querySelectorAll('.vp-sidebar-link-section').forEach(function (title) {
      if (title.tagName === 'A') return;

      title.addEventListener('click', function () {
        var item = title.closest('.vp-sidebar-item-collapsible');
        if (!item) return;
        setExpanded(item, !item.classList.contains('open'));
      });

      title.addEventListener('keydown', function (event) {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          title.click();
        }
      });
    });

    document.querySelectorAll('.vp-sidebar-toggle').forEach(function (toggle) {
      toggle.addEventListener('click', function () {
        var item = toggle.closest('.vp-sidebar-item-collapsible');
        if (!item) return;
        window.requestAnimationFrame(function () {
          setExpanded(item, item.classList.contains('open'));
        });
      });
    });
  }

  function init() {
    normalizeSidebar();
    bindSectionTitles();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  window.addEventListener('load', keepActiveVisible);
})();
