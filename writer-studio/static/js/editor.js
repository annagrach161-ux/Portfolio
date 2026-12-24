// Подключает панель и передаёт оформленный текст в обычную форму главы.
// Исходное имя файла сохраняется отдельно от доступной для правок копии.
function initializeEditor(editor) {
  const paper = editor.querySelector('.paper');
  const form = editor.closest('form');
  const manuscript = editor.querySelector('[data-manuscript]');
  const status = editor.querySelector('[data-status]');
  const upload = form.elements.text_file;
  const save = form.querySelector('[type=submit]');
  let savedRange = null;
  let importing = false;
  let replacedSource = false;
  let originalPdf = null;
  let originalDocx = null;
  manuscript.name = 'manuscript';
  manuscript.disabled = false;

  // Запоминает позицию курсора перед переходом к элементам панели.
  // Не заменяет её выделением вне рукописи.
  function rememberSelection() {
    const selection = window.getSelection();
    if (selection.rangeCount && paper.contains(selection.anchorNode) && paper.contains(selection.focusNode)) {
      savedRange = selection.getRangeAt(0).cloneRange();
    }
  }

  // Обновляет скрытое поле, счётчик и состояние кнопок начертания.
  // Сервер независимо пересчитает объём при сохранении главы.
  function synchronize() {
    manuscript.value = paper.innerHTML;
    const words = paper.innerText.match(/[\p{L}\p{N}_]+(?:[-'’][\p{L}\p{N}_]+)*/gu) || [];
    editor.querySelector('[data-count]').textContent = 'Слов: ' + words.length;
    for (const command of ['bold', 'italic', 'underline', 'strikeThrough']) {
      editor.querySelector('[data-command="' + command + '"]').setAttribute('aria-pressed', String(document.queryCommandState(command)));
    }
  }

  // Возвращает фокус в рукопись после выбора шрифта или цвета.
  // Применяет команду к сохранённому выделению через историю правок браузера.
  function applyCommand(control) {
    paper.focus();
    if (savedRange && paper.contains(savedRange.commonAncestorContainer)) {
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(savedRange);
    }
    document.execCommand('styleWithCSS', false, false);
    document.execCommand(control.dataset.command, false, control.value || null);
    rememberSelection();
    synchronize();
  }

  // Загружает выбранный файл в редактор до отправки формы.
  // При ошибке чтения сохраняет предыдущую рукопись и показывает причину.
  async function importFile() {
    const file = upload.files[0];
    if (!file) return;
    const body = new FormData();
    body.set('csrf_token', form.elements.csrf_token.value);
    body.set('text_file', file);
    importing = true;
    save.disabled = upload.disabled = true;
    paper.contentEditable = 'false';
    status.textContent = 'Читаю файл…';
    try {
      const response = await fetch(editor.dataset.import, {method:'POST', body});
      if (response.status === 413) throw new Error('Максимальный размер файла — 16 МБ.');
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || 'Не удалось прочитать файл.');
      paper.innerHTML = result.markup;
      replacedSource = true;
      originalPdf = /\.pdf$/i.test(file.name) ? file : null;
      originalDocx = /\.docx$/i.test(file.name) ? file : null;
      savedRange = null;
      form.elements.source_name.value = result.filename;
      status.textContent = 'Загружен файл «' + result.filename + '».';
      synchronize();
    } catch (error) {
      status.textContent = error.message;
    } finally {
      importing = false;
      upload.value = '';
      save.disabled = upload.disabled = false;
      paper.contentEditable = 'true';
    }
  }

  // Связывает действия автора с выделением, импортом и сохранением.
  // Вставляет из буфера обычный текст, у которого можно задать своё оформление.
  for (const control of editor.querySelectorAll('[data-command]')) {
    if (control.tagName === 'BUTTON') control.addEventListener('mousedown', event => event.preventDefault());
    control.addEventListener(control.tagName === 'BUTTON' ? 'click' : 'change', () => applyCommand(control));
  }
  paper.addEventListener('paste', event => {
    event.preventDefault();
    document.execCommand('insertText', false, event.clipboardData.getData('text/plain'));
  });
  paper.addEventListener('drop', event => event.preventDefault());
  document.addEventListener('selectionchange', rememberSelection);
  paper.addEventListener('input', synchronize);
  upload.addEventListener('change', importFile);
  form.addEventListener('formdata', event => {
    if (replacedSource) event.formData.set('replace_source', '1');
    if (originalPdf && !form.elements.original_pdf.files.length) {
      event.formData.set('original_pdf', originalPdf);
    }
    if (originalDocx && !form.elements.original_pdf.files.length) {
      event.formData.set('original_docx', originalDocx);
    }
  });
  form.addEventListener('submit', event => {
    if (importing) event.preventDefault();
    synchronize();
  });
  synchronize();
}

// Активирует редактор после разбора формы браузером.
// Каждая форма на странице хранит собственное состояние выделения.
document.querySelectorAll('[data-editor]').forEach(initializeEditor);
