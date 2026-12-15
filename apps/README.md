# Сервис анализа логов

FastAPI принимает строки одной сессии HDFS, возвращает итог и ответы моделей. Успешные предсказания сохраняются в PostgreSQL. Исходные логи в историю не записываются.

## Запуск

1. Из корня репозитория подготовьте настройки: `cp -n apps/.env.example apps/.env`.
2. Заполните в `apps/.env` поля `DB_PASSWORD`, `APP_ADMIN_PASSWORD` и `APP_JWT_SECRET`. Для каждого значения отдельно выполните `openssl rand -hex 32`. Имя администратора по умолчанию - `admin`.
3. Подготовьте модель по инструкции ниже либо укажите в `MODEL_ARTIFACT` путь к совместимому артефакту команды относительно `apps/`. Не загружайте `.pkl` из непроверенных источников.
4. Запустите сервис из корня репозитория:

```bash
cd apps
docker compose up --build
```

Compose запускает PostgreSQL, применяет миграции Alembic и поднимает API. Интерфейс: <http://127.0.0.1:8000/ui/>. Swagger UI: <http://127.0.0.1:8000/docs>. Порт задается в `BACKEND_PORT`.

## Модель для демонстрации

В каталоге `data/loghub/HDFS_v1/preprocessed/` нужны три файла LogHub HDFS_v1: `HDFS.log_templates.csv`, `Event_occurrence_matrix.csv` и `anomaly_label.csv`. Если датасет еще не скачан, используйте `python3 scripts/download_hdfs_v1.py` из корня.

```bash
cd apps/backend
uv sync --python 3.12
uv run python scripts/train_loghub_baseline.py \
  --data-dir ../../data/loghub/HDFS_v1/preprocessed \
  --output ../../data/models/isolation_forest_loghub.pkl
```

Скрипт обучает Isolation Forest на относительных частотах 29 штатных шаблонов LogHub и длине сессии. Порог подбирается на валидационной выборке. На отложенной выборке из 115 013 сессий полнота составила 94,3%, доля ложных срабатываний среди нормальных сессий - 5,4%. Эти метрики рассчитаны по матрице событий, а не по произвольным сырым логам. Модель не заменяет эксперимент команды на шаблонах Drain3.

Артефакт остается вне Git. Образец `.env` уже указывает на этот файл. Если `apps/.env` создан ранее, добавьте `MODEL_ARTIFACT='../data/models/isolation_forest_loghub.pkl'` или сохраните свой путь к модели.

## Запросы

```bash
curl --fail-with-body http://127.0.0.1:8000/health
curl --fail-with-body http://127.0.0.1:8000/info
```

Пример формата входа. Для проверки модели можно подставить реальные строки одного блока HDFS:

```bash
curl --fail-with-body http://127.0.0.1:8000/forward \
  -H 'Content-Type: application/json' \
  --data-binary '{"logs":["081109 203615 148 INFO dfs.DataNode$DataXceiver: Receiving block blk_-1608999687919862906 src: /10.0.0.1:50010 dest: /10.0.0.2:50010"]}'
```

`is_anomaly: null` означает, что модели не дали решения. Поле `score` содержит оценку на шкале конкретной модели, а не вероятность. В демонстрационной конфигурации предсказание выдает `isolation_forest`; остальные слоты возвращают `null` до подключения моделей команды.

История отсортирована от новых записей к старым. Для следующей страницы увеличьте `offset` на `limit`, если в ответе `has_more: true`.

```bash
curl --fail-with-body 'http://127.0.0.1:8000/history?is_anomaly=true&limit=20&offset=0'
```

`POST /token` принимает логин и пароль через HTTP Basic и выдает JWT на 15 минут. В Swagger нажмите **Authorize**, заполните `HTTPBasic`, вызовите `POST /token`, затем вставьте `access_token` в `HTTPBearer`. Токен нужен для `DELETE /history`, который удаляет всю историю. Без действующего токена операция возвращает `401`.

```bash
curl --fail-with-body -X POST -u admin http://127.0.0.1:8000/token
```

При запуске вне localhost передавайте учетные данные и токены только через HTTPS.

## Проверки

Из корня репозитория:

```bash
cd apps/backend
uv sync --python 3.12
uv run pytest
uv run ruff check --config pyproject.toml src scripts tests ../database/alembic
uv run mypy src scripts tests ../database/alembic
```

Тесты применяют миграцию к временной SQLite и используют тестовую модель. Модель проекта и PostgreSQL для этого прогона не нужны. Переход с Flyway описан в [инструкции по БД](database/README.md).
