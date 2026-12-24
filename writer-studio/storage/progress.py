from datetime import date, datetime

from .chapters import list_chapters


# Показатели вкладки «Прогресс». W – сумма слов всех глав, T – планируемое количество слов
# книги, d – дней до дедлайна. P = min(100; W / T · 100) – процент написанного; v* = ⌈(T −
# W) / d⌉ – сколько слов в день нужно, чтобы успеть.
def book_progress(database_connection, book, now=None):
    now = now or datetime.now()
    chapters = list_chapters(database_connection, book['id'], now)
    written_words, target_words = sum(chapter['words'] for chapter in chapters), book['target_words']
    days_left = (date.fromisoformat(book['deadline']) - now.date()).days
    remaining_word_count = max(0, target_words - written_words)
    if written_words >= target_words:
        state = 'done'  # цель по объёму достигнута
    elif days_left < 0:
        state = 'late'  # дедлайн прошёл
    elif written_words == 0:
        state = 'empty'  # слов пока нет
    else:
        state = 'go'
    chapter_status_counts = {}
    for chapter in chapters:
        chapter_status_counts[chapter['status']] = chapter_status_counts.get(chapter['status'], 0) + 1
    return {
        'chapters': chapters,
        'words': written_words,
        'target': target_words,
        'left': remaining_word_count,
        'percent': min(100, written_words * 100 // target_words),
        'ready': chapter_status_counts.get('готова', 0),
        'counts': chapter_status_counts,
        'days_left': days_left,
        'per_day': -(-remaining_word_count // max(1, days_left))
        if days_left >= 0
        else None,  # округление вверх
        'state': state,
    }
