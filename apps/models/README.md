## Модели

Перед запуском backend положите файл обученной модели в `apps/models/isolation_forest/isolation_forest_hdfs_v1_inference.pkl` от корня репозитория. Docker Compose монтирует папку `apps/models/` в `/app/models` для чтения. После замены файла перезапустите backend, чтобы он загрузил новую модель.

Папки `apps/models/model_2/`, `apps/models/model_3/` и `apps/models/model_4/` зарезервированы под одноимённые заглушки анализатора.
