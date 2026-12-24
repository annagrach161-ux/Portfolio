// Управляет открытием и закрытием диалоговых окон.
// Выбирает окно по идентификатору на кнопке.

// Окна подтверждения: <button data-open="id-окна"> открывает <dialog id="id-окна">, [data-close] закрывает.
document.addEventListener('click', function (event) {
  var opener = event.target.closest('[data-open]');
  if (opener) {
    var dialog = document.getElementById(opener.dataset.open);
    if (dialog && dialog.showModal) dialog.showModal();
    return;
  }
  var closer = event.target.closest('[data-close]');
  if (closer) closer.closest('dialog').close();
});

// Щелчок по затемнённому фону закрывает окно.
document.addEventListener('click', function (event) {
  if (event.target.tagName === 'DIALOG') event.target.close();
});

