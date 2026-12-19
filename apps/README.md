# Сервис анализа логов

1. В `apps/` создайте `.env` на основе `.env.example`. Заполните `DB_PASSWORD`, `APP_ADMIN_PASSWORD` и `APP_JWT_SECRET`. Для каждого значения отдельно выполните `openssl rand -hex 32`. Если база уже настроена, сохраните существующие параметры подключения к ней.
2. Подготовьте обученную модель по [инструкции](models/README.md): экспортируйте ее из HDFS_v1 или используйте готовый файл команды.
3. Из `apps/` запустите `docker compose up --build`. Если база уже создана через Flyway, сначала выполните [переход на Alembic](database/README.md#если-база-уже-создана-flyway).

Интерфейс: <http://127.0.0.1:8000/ui/>. Документация API: <http://127.0.0.1:8000/docs>.

- **Проверка логов** отправляет строки одного блока HDFS в `POST /forward` и показывает общий результат и ответы моделей.
- **Анализ** показывает сохраненные результаты из [ноутбука кластеризации](../notebooks/clustering/EDA_clustering.ipynb). Графики не пересчитываются при запуске сервиса.

## Примеры запросов

```bash
curl --fail-with-body http://127.0.0.1:8000/info
curl --fail-with-body http://127.0.0.1:8000/forward \
  -H 'Content-Type: application/json' \
  --data-binary '{"logs":["081109 203615 148 INFO dfs.DataNode$DataXceiver: Receiving block blk_-1608999687919862906 src: /10.0.0.1:50010 dest: /10.0.0.2:50010"]}'
curl --fail-with-body 'http://127.0.0.1:8000/history?is_anomaly=true&limit=20&offset=0'
curl --fail-with-body http://127.0.0.1:8000/stats
```

`GET /stats` считает успешные вызовы `POST /forward` и `POST /predict/isolation_forest` по всей сохраненной истории: всего, с аномалией, без аномалии и без решения. `p50_ms`, `p95_ms` и `p99_ms` - процентили времени анализа без учета записи в базу и сетевой задержки. После удаления истории счетчики обнуляются, а процентили возвращаются как `null`.

В истории хранятся результаты, а не исходные логи. Чтобы открыть следующую страницу, увеличьте `offset` на `limit`, если API вернул `has_more: true`.

`DELETE /history` удаляет всю историю и требует токен. Получить его можно через `POST /token` (`curl --fail-with-body -X POST -u admin http://127.0.0.1:8000/token`, пароль вводится по запросу). Передайте `access_token` через `Authorization: Bearer`. В Swagger UI для получения токена используется схема `HTTPBasic`, для удаления истории - `HTTPBearer`. Токен действует 15 минут.

## Тесты

Из `apps/backend/`:

```bash
uv sync --python 3.12
uv run pytest
uv run ruff check src tests
uv run mypy src tests ../database/alembic
```

Тесты применяют миграции к временной SQLite и используют тестовую модель. PostgreSQL и файл обученной модели для них не нужны.