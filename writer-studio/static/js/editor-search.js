// Ищет совпадения даже внутри слов, разделённых форматированием.
// Диапазоны вычисляются отдельно для каждого абзаца и не пересекают его границы.
function matchingRanges(paper, query) {
  if (!query) return [];
  const walker = document.createTreeWalker(paper, NodeFilter.SHOW_TEXT);
  const groups = [];
  let previousBlock = null;
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const block = node.parentElement.closest('p,li,h1,h2,h3,blockquote,div');
    if (block !== previousBlock) groups.push([]);
    groups[groups.length - 1].push(node);
    previousBlock = block;
  }
  const ranges = [];
  for (const nodes of groups) {
    const paragraph = nodes.map(node => node.data).join('');
    let offset = 0;
    while ((offset = paragraph.indexOf(query, offset)) !== -1) {
      const range = document.createRange();
      let start = 0;
      for (const node of nodes) {
        const end = start + node.length;
        if (start <= offset && offset < end) range.setStart(node, offset - start);
        const matchEnd = offset + query.length;
        if (start < matchEnd && matchEnd <= end) {
          range.setEnd(node, matchEnd - start);
          break;
        }
        start = end;
      }
      ranges.push(range);
      offset += query.length;
    }
  }
  return ranges;
}

// Переходит к следующему совпадению или заменяет его с сохранением истории отмены.
// После изменения редактор заново определяет позиции относительно обновлённого текста.
function initializeSearch(editor) {
  const paper = editor.querySelector('.paper');
  const query = editor.querySelector('[data-query]');
  const replacement = editor.querySelector('[data-replacement]');
  const status = editor.querySelector('[data-status]');
  let position = 0;
  let selected = null;
  query.addEventListener('input', () => { position = 0; selected = null; });
  for (const button of editor.querySelectorAll('[data-search]')) {
    button.addEventListener('click', () => {
      const matches = matchingRanges(paper, query.value);
      if (!matches.length) {
        status.textContent = query.value ? 'Совпадений нет.' : 'Введите текст для поиска.';
        return;
      }
      const replace = button.dataset.search === 'replace';
      position = position % matches.length;
      const range = replace && selected && paper.contains(selected.commonAncestorContainer) && selected.toString() === query.value ? selected : matches[position];
      paper.focus();
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      if (replace) {
        document.execCommand(replacement.value ? 'insertText' : 'delete', false, replacement.value);
        selected = null;
        status.textContent = 'Совпадение заменено.';
      } else {
        selected = range;
        range.startContainer.parentElement.scrollIntoView({block:'nearest'});
        status.textContent = 'Совпадение ' + (position + 1) + ' из ' + matches.length;
        position++;
      }
    });
  }
}

// Привязывает поиск к конкретной рукописи.
// На страницах чтения обработчики поиска не создаются.
document.querySelectorAll('[data-editor]').forEach(initializeSearch);
