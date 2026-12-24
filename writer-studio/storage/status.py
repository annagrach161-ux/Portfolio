from datetime import datetime, timedelta

from .connection import parse_dt

PAUSE_AFTER_MONTHS = 3

FREEZE_AFTER_DAYS = 14


# Вычисляет дату сравнения для
# определения активности книги.
def _months_ago(moment, months):
    year, month = moment.year, moment.month - months
    while month <= 0:
        year, month = year - 1, month + 12
    day = min(moment.day, 28)
    return moment.replace(year=year, month=month, day=day)


# «в процессе», а если книгу не
# редактировали больше 3 месяцев –
# «приостановлено».
def book_status(updated_at, now=None):
    now = now or datetime.now()
    return (
        'приостановлено' if parse_dt(updated_at) < _months_ago(now, PAUSE_AFTER_MONTHS) else 'в процессе'
    )


# «готова» – план слов выполнен; «не начата» – слов нет;
# «заморожена» – записи были, но новых нет больше 14 дней; иначе
# «пишется».
def chapter_status(words, target_words, last_entry_at=None, now=None):
    now = now or datetime.now()
    if target_words and words >= target_words:
        return 'готова'
    if words <= 0:
        return 'не начата'
    if last_entry_at and parse_dt(last_entry_at) < now - timedelta(days=FREEZE_AFTER_DAYS):
        return 'заморожена'
    return 'пишется'
