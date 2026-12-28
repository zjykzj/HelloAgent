(function () {
  'use strict';

  var COPY_LABEL = '复制';
  var COPIED_LABEL = '已复制';
  var COPY_FAILED_LABEL = '复制失败';

  function detectLanguage(block) {
    var nodes = [block];
    var code = block.querySelector('code');
    if (code) nodes.push(code);

    for (var i = 0; i < nodes.length; i++) {
      var classes = (nodes[i].className || '').split(/\s+/);
      for (var j = 0; j < classes.length; j++) {
        if (classes[j].indexOf('language-') === 0) {
          return classes[j].slice('language-'.length);
        }
      }
    }
    return 'text';
  }

  function getCodeText(block) {
    var code = block.querySelector('code');
    var text = (code || block).textContent || '';
    return text.replace(/\r?\n$/, '');
  }

  function legacyCopy(text) {
    var textarea = document.createElement('textarea');
    textarea.value = text;
    textarea.setAttribute('readonly', '');
    textarea.style.position = 'fixed';
    textarea.style.top = '-9999px';
    textarea.style.left = '-9999px';
    document.body.appendChild(textarea);
    textarea.select();

    var ok = false;
    try {
      ok = document.execCommand('copy');
    } catch (e) {
      ok = false;
    }
    document.body.removeChild(textarea);
    return ok;
  }

  function bindCopyButton(button, block) {
    var resetTimer = null;

    function showResult(label, copied) {
      button.textContent = label;
      button.classList.toggle('copied', copied);
      button.setAttribute('aria-label', copied ? '已复制代码' : '复制代码');
      window.clearTimeout(resetTimer);
      resetTimer = window.setTimeout(function () {
        button.textContent = COPY_LABEL;
        button.classList.remove('copied');
        button.setAttribute('aria-label', '复制代码');
      }, 1600);
    }

    button.addEventListener('click', function () {
      var text = getCodeText(block);

      function succeed() {
        showResult(COPIED_LABEL, true);
      }

      function fail() {
        showResult(COPY_FAILED_LABEL, false);
      }

      if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
        navigator.clipboard.writeText(text).then(succeed, function () {
          if (legacyCopy(text)) succeed();
          else fail();
        });
        return;
      }

      if (legacyCopy(text)) succeed();
      else fail();
    });
  }

  function enhanceCodeBlocks() {
    var blocks = document.querySelectorAll('.vp-doc div.highlight');
    Array.prototype.forEach.call(blocks, function (block) {
      if (block.classList.contains('language-mermaid')) return;
      if (block.querySelector('code.language-mermaid')) return;
      if (block.parentElement && block.parentElement.classList.contains('code-block')) return;

      var wrapper = document.createElement('div');
      wrapper.className = 'code-block';

      var header = document.createElement('div');
      header.className = 'code-block-header';

      var lang = document.createElement('span');
      lang.className = 'code-block-lang';
      lang.textContent = detectLanguage(block);

      var button = document.createElement('button');
      button.type = 'button';
      button.className = 'code-copy';
      button.textContent = COPY_LABEL;
      button.setAttribute('aria-label', '复制代码');
      button.title = '复制代码';

      bindCopyButton(button, block);
      header.appendChild(lang);
      header.appendChild(button);

      block.parentNode.insertBefore(wrapper, block);
      wrapper.appendChild(header);
      wrapper.appendChild(block);
    });
  }

  function syncTableScroll(wrapper) {
    var scrollable = wrapper.scrollWidth > wrapper.clientWidth + 1;
    if (scrollable) {
      wrapper.classList.add('is-scrollable');
      wrapper.setAttribute('tabindex', '0');
      wrapper.setAttribute('role', 'region');
      wrapper.setAttribute('aria-label', '表格，可横向滚动');
    } else {
      wrapper.classList.remove('is-scrollable');
      wrapper.removeAttribute('tabindex');
      wrapper.removeAttribute('role');
      wrapper.removeAttribute('aria-label');
    }
  }

  function wrapTables() {
    var tables = document.querySelectorAll('.vp-doc table');
    Array.prototype.forEach.call(tables, function (table) {
      if (table.parentElement && table.parentElement.classList.contains('table-scroll')) return;

      var wrapper = document.createElement('div');
      wrapper.className = 'table-scroll';
      table.parentNode.insertBefore(wrapper, table);
      wrapper.appendChild(table);
      syncTableScroll(wrapper);
    });
  }

  function updateTableScrollState() {
    var wrappers = document.querySelectorAll('.vp-doc .table-scroll');
    Array.prototype.forEach.call(wrappers, syncTableScroll);
  }

  function enhance() {
    enhanceCodeBlocks();
    wrapTables();

    var resizeTimer = null;
    window.addEventListener('resize', function () {
      window.clearTimeout(resizeTimer);
      resizeTimer = window.setTimeout(updateTableScrollState, 150);
    });
    window.addEventListener('load', updateTableScrollState);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', enhance);
  } else {
    enhance();
  }
})();
