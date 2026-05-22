# Task Service

REST API для управления задачами команды.

## Стек

- Python 3.11
- FastAPI
- Docker / Docker Compose
- Redis (кэш списка задач)

## Быстрый запуск

```bash
docker compose up --build
```

Сервис доступен по адресам:

- API: `http://localhost:8000`
- Swagger: `http://localhost:8000/docs`
- Healthcheck: `http://localhost:8000/health`

## API

- `POST /tasks` — создать задачу
- `GET /tasks` — получить список задач
- `GET /tasks/{task_id}` — получить задачу по ID
- `PATCH /tasks/{task_id}/status` — изменить статус задачи
- `DELETE /tasks/{task_id}` — удалить задачу

### Фильтрация списка

`GET /tasks` поддерживает query-параметры:

- `status` (`todo`, `in_progress`, `review`, `done`)
- `assignee`

### Правила статусов

Допустимые переходы:

- `todo -> in_progress -> review -> done`

Откат из `done` запрещен (`409 Conflict`).

## Модель задачи

Обязательные поля из задания:

- `title`
- `description`
- `assignee`

Дополнительно:

- `id` (`UUID`) — идентификатор задачи
- `status` — текущий статус
- `created_at`, `updated_at` (UTC) — время создания и последнего изменения

## Формат ошибок

Для бизнес- и валидационных ошибок используется единый формат:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Request validation failed",
    "details": []
  }
}
```

Примеры кодов:

- `not_found`
- `conflict`
- `validation_error`

## Кэширование (бонус)

- Кэшируется `GET /tasks` с учетом фильтров `status` и `assignee`.
- Инвалидация кэша выполняется при:
  - `POST /tasks`
  - `PATCH /tasks/{task_id}/status`
  - `DELETE /tasks/{task_id}`
- TTL кэша: `30` секунд (`TASK_LIST_CACHE_TTL_SECONDS=30`).

## Тесты

Запуск тестов:

```bash
docker compose exec api pytest -q
```

Покрыты ключевые сценарии:

- создание задачи
- получение по ID
- фильтрация списка
- смена статусов и бизнес-ограничения
- удаление
- формат ошибок
- cache hit/miss и инвалидация

## CI (бонус)

Настроен workflow GitHub Actions:

- [`.github/workflows/ci.yml`](.github/workflows/ci.yml)

На `push`, `pull_request`, `workflow_dispatch` запускается установка зависимостей и `pytest -q`.
