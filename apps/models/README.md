# Модели

FastAPI загружает модель Isolation Forest из `apps/models/isolation_forest/isolation_forest_hdfs_v1_inference.pkl`. Если у вас уже есть этот файл от команды, положите его по указанному пути. Загружайте только файлы, созданные вами или полученные из доверенного источника: формат Pickle может выполнять код при чтении.

## Как получить модель из исходных данных

Из корня репозитория (нужны Python 3.12 и `uv`):

```bash
uv run --no-project --python 3.12 python scripts/download_hdfs_v1.py
uv run --project apps/backend --python 3.12 --with 'pandas>=3,<4' \
  python notebooks/IsolationForest/export_inference.py
```

Если `HDFS.log` и `preprocessed/anomaly_label.csv` уже лежат в `data/loghub/HDFS_v1/`, скачивание можно пропустить. Для другого расположения укажите `--log-path` и `--data-dir` (каталог с `anomaly_label.csv`). Экспорт обрабатывает весь лог, обучает модель по схеме из ноутбука Isolation Forest и сохраняет модель вместе с шаблонами Drain3 для обработки сырых строк. Существующий файл не перезаписывается; для повторного экспорта укажите `--output`.

Docker Compose монтирует папку `apps/models/` в `/app/models` для чтения. После замены файла перезапустите backend.
