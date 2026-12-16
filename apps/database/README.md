# PostgreSQL

При обычном запуске `docker compose up --build` сервис `migrate` выполняет `alembic upgrade head` до старта API. Конфигурация и ревизии лежат в `alembic/`. SQL-миграция Flyway в `migrations/` оставлена для сверки старых локальных баз.

## Если база уже создана Flyway

Если нужно сохранить историю, сделайте резервную копию и проверьте, что Flyway успешно применил `V1` и схема `prediction_history` соответствует `migrations/V1__create_prediction_history.sql`. Только после этого выполните из `apps/`:

```bash
docker compose build migrate
docker compose run --rm migrate alembic -c /migrations/alembic.ini stamp 0001_prediction_history
docker compose up --build
```

`stamp` отмечает существующую схему как примененную; таблицу и данные не меняет. Для чистой базы этот шаг не нужен.
