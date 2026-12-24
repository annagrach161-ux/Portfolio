// Поиск срабатывает при вводе: форма с полем [data-autosubmit] отправляется через полсекунды после остановки.
document.querySelectorAll('[data-autosubmit]').forEach(function (input) {
  var timer;
  input.addEventListener('input', function () {
    clearTimeout(timer);
    timer = setTimeout(function () { input.form.submit(); }, 500);
  });
  if (input.value) {            // после перезагрузки вернуть курсор в конец поля
    input.focus();
    input.setSelectionRange(input.value.length, input.value.length);
  }
});
