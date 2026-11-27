from enum import Enum


class Status(str, Enum):
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    VALIDATION = "VALIDATION"
    INFO_REQUIRED = "INFO_REQUIRED"
    ENRICHMENT = "ENRICHMENT"
    SCORING = "SCORING"
    MANUAL_REVIEW = "MANUAL_REVIEW"
    OFFER_READY = "OFFER_READY"
    DECLINED = "DECLINED"
    ACCEPTED = "ACCEPTED"
    DISBURSED = "DISBURSED"
    WITHDRAWN = "WITHDRAWN"


S = Status

TRANSITIONS = {
    S.DRAFT: {S.SUBMITTED, S.WITHDRAWN},
    S.SUBMITTED: {S.VALIDATION, S.WITHDRAWN},
    S.VALIDATION: {S.INFO_REQUIRED, S.ENRICHMENT},
    S.INFO_REQUIRED: {S.SUBMITTED, S.WITHDRAWN},
    S.ENRICHMENT: {S.SCORING},
    S.SCORING: {S.OFFER_READY, S.DECLINED, S.MANUAL_REVIEW},
    S.MANUAL_REVIEW: {S.OFFER_READY, S.DECLINED},
    S.DECLINED: {S.MANUAL_REVIEW},
    S.OFFER_READY: {S.ACCEPTED, S.WITHDRAWN},
    S.ACCEPTED: {S.DISBURSED},
    S.DISBURSED: set(),
    S.WITHDRAWN: set(),
}

LABELS = {
    S.DRAFT: ("Черновик", "Вы", "Заполните данные и отправьте заявку."),
    S.SUBMITTED: ("Заявка принята", "Система", "Заявка получена, начинаем проверку."),
    S.VALIDATION: ("Проверка данных", "Система", "Проверяем полноту и корректность данных."),
    S.INFO_REQUIRED: ("Нужны уточнения", "Вы", "Исправьте отмеченные поля и отправьте заявку снова."),
    S.ENRICHMENT: ("Сбор информации", "Система", "Запрашиваем кредитную историю и налоговые данные."),
    S.SCORING: ("Оценка риска", "Система", "Оцениваем платёжеспособность по вашим данным."),
    S.MANUAL_REVIEW: ("Проверка специалистом", "Банк", "Заявку рассматривает кредитный аналитик."),
    S.OFFER_READY: ("Предложение готово", "Вы", "Изучите условия и примите предложение."),
    S.DECLINED: ("Отказ", "Вы", "Посмотрите причины и что можно улучшить; можно запросить пересмотр человеком."),
    S.ACCEPTED: ("Предложение принято", "Банк", "Оформляем выдачу."),
    S.DISBURSED: ("Деньги выданы", "—", "Кредит выдан."),
    S.WITHDRAWN: ("Заявка отозвана", "—", "Заявка закрыта."),
}

STEPS = [
    ("submitted", "Подана", {S.SUBMITTED}),
    ("validation", "Проверка данных", {S.VALIDATION, S.INFO_REQUIRED}),
    ("enrichment", "Сбор информации", {S.ENRICHMENT}),
    ("scoring", "Оценка риска", {S.SCORING}),
    ("decision", "Решение", {S.MANUAL_REVIEW, S.DECLINED}),
    ("offer", "Предложение", {S.OFFER_READY, S.ACCEPTED}),
    ("disbursed", "Выдача", {S.DISBURSED}),
]


class IllegalTransition(Exception):
    pass


def check_transition(src, dst):
    if dst not in TRANSITIONS[src]:
        raise IllegalTransition(f"{src.value} -> {dst.value} is not allowed")


def progress(status):
    current = next((i for i, (_, _, statuses) in enumerate(STEPS) if status in statuses), None)
    if status in (S.DRAFT, S.WITHDRAWN):
        current = -1
    elif status == S.DISBURSED:
        current = len(STEPS)

    result = []
    for i, (key, title, _) in enumerate(STEPS):
        if current is None or i > current:
            state = "pending"
        elif i == current:
            state = "current"
        else:
            state = "done"
        result.append({"key": key, "title": title, "state": state})
    return result
