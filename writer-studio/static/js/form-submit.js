// Сохранение только кнопкой: в форме с атрибутом data-save-only клавиша Enter в строке ввода ничего не отправляет.
// (В поле для длинного текста Enter по-прежнему делает новую строку, на самих кнопках – нажимает их.)
document.addEventListener('keydown', function (event) {
  if (event.key !== 'Enter') return;
  var field = event.target;
  if (field.tagName !== 'INPUT' || !field.form || !field.form.hasAttribute('data-save-only')) return;
  if (['submit', 'button', 'file', 'checkbox', 'radio'].indexOf(field.type) === -1) event.preventDefault();
});

