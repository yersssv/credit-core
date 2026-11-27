# 05. API и интеграция

Интерактивная документация OpenAPI: `http://localhost:8000/docs`.

## Эндпоинты

| Метод и путь | Роль | Назначение |
|---|---|---|
| `POST /api/advisor` | любая | Советник: платёж, DSCR в стресс-сценарии, безопасная сумма, окупаемость, ранжированные продукты, текстовое объяснение |
| `POST /api/applications` | клиент | Создать черновик (лишние поля отбрасываются) |
| `GET /api/applications` | клиент / аналитик | Клиент видит свои заявки, аналитик все |
| `GET /api/applications/{id}` | владелец / аналитик | Статус, прогресс, история; аналитику ещё скоринг, причины и аудит |
| `PUT /api/applications/{id}` | клиент | Сохранить данные (только `DRAFT` и `INFO_REQUIRED`) |
| `POST /api/applications/{id}/statement` | клиент | Загрузить выписку CSV (`date`, `amount`; ≥ 3 месяцев, ≤ 5 МБ) |
| `POST /api/applications/{id}/submit` | клиент | Отправить: запускается фоновая обработка |
| `POST /api/applications/{id}/accept` | клиент | Принять предложение |
| `POST /api/applications/{id}/withdraw` | клиент | Отозвать |
| `POST /api/applications/{id}/request-review` | клиент | Запросить пересмотр человеком после автоотказа |
| `GET /api/analyst/queue` | аналитик | Заявки на проверке |
| `POST /api/applications/{id}/review` | аналитик | Решение: `approve`/`decline`, обязательный комментарий, опционально сумма и ставка |
| `GET /api/config`, `GET /api/model` | любая | Лимиты и пороги политики; метаданные и метрики модели |
| `GET /health` | — | Проверка живости |

Коды ошибок: `401` нет входа, `403` не та роль, `404` чужая или несуществующая заявка, `409` действие недопустимо в текущем статусе, `422` неверные данные.

## События и вебхуки

Каждое изменение статуса публикуется в шину событий. Если задан `SCP_WEBHOOK_URL`, событие уходит `POST`-ом в JSON:

```json
{"type": "status_changed", "application_id": "a1b2c3d4e5f6", "from": "SCORING", "to": "OFFER_READY",
 "actor": "system", "message": "Автоматическое решение: предложение сформировано", "ts": "2026-11-10T10:15:00+00:00"}
```

Если задан `SCP_WEBHOOK_SECRET`, заголовок `X-SCP-Signature: sha256=<HMAC тела>` позволяет проверить подлинность:

```python
import hmac, hashlib
expected = "sha256=" + hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
assert hmac.compare_digest(expected, request.headers["X-SCP-Signature"])
```

Доставка в прототипе «лучшее усилие»; для продакшена нужны outbox-таблица и повторные попытки.

## Чек-лист интеграции в банк

| Задача | Где менять | Сложность |
|---|---|---|
| Подключить кредитное бюро и налоговые данные | реализовать `BureauAdapter`, `TaxAdapter` (`adapters/base.py`), указать `SCP_ADAPTERS_FACTORY=package.module:function` | средняя |
| Заменить демо-вход на SSO | `api/deps.py::current_user` (сейчас сессия с выбором роли) | низкая |
| Реальный каталог продуктов и политика | `config/products.yaml`, `config/policy.yaml` | низкая |
| Заменить модель | см. `docs/04_model_card.md` | средняя |
| СУБД | `SCP_DATABASE_URL=postgresql+psycopg://...` и миграции (Alembic) | низкая |
| Уведомления и CRM | подписка на вебхуки / `events.subscribe` | низкая |
| Источник выписки | сейчас CSV; заменить на загрузку из банка-источника | средняя |
| Выдача и погашение | `_disburse` в `pipeline/engine.py` — заглушка | высокая |

## Конфигурация (переменные окружения)

| Переменная | По умолчанию | Смысл |
|---|---|---|
| `SCP_DATABASE_URL` | SQLite в `data/` | Строка подключения |
| `SCP_SECRET_KEY` | `dev-only-change-me` | Ключ подписи сессий (**сменить**) |
| `SCP_STEP_DELAY` | `1.0` | Пауза между автоматическими этапами, сек. (для наглядного трекера) |
| `SCP_WEBHOOK_URL`, `SCP_WEBHOOK_SECRET` | — | Доставка событий |
| `SCP_ADAPTERS_FACTORY` | моки | Фабрика реальных адаптеров |
| `SCP_MODEL_DIR`, `SCP_CONFIG_DIR`, `SCP_DATA_DIR` | в репозитории | Расположение артефактов |
| `ANTHROPIC_API_KEY`, `SCP_LLM_MODEL` | — | Опционально: языковая модель объясняет результаты советника |
