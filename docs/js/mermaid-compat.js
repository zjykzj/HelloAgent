(function () {
  // Convert the fenced mermaid output from the Markdown renderer into the
  // <div class="mermaid"> form expected by the theme's Mermaid integration.
  function collectMermaidBlocks() {
    document.querySelectorAll('pre.mermaid, pre > code.language-mermaid').forEach(function (block) {
      var pre = block.tagName === 'PRE' ? block : block.parentElement;
      if (!pre || !pre.parentNode) return;
      if (pre.getAttribute('data-mermaid-collected') === '1') return;

      var source = block.textContent || block.innerText;
      var container = document.createElement('div');
      container.className = 'mermaid';
      container.setAttribute('data-mermaid-src', source);
      container.textContent = source;

      pre.setAttribute('data-mermaid-collected', '1');
      pre.parentNode.replaceChild(container, pre);
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', collectMermaidBlocks);
  } else {
    collectMermaidBlocks();
  }
})();
