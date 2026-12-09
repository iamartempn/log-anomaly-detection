CREATE TABLE prediction_history
(
    id            SERIAL PRIMARY KEY,
    requested_at  TIMESTAMPTZ      NOT NULL,
    duration_ms   DOUBLE PRECISION NOT NULL,
    is_anomaly    BOOLEAN,
    model_results JSONB            NOT NULL
);

COMMENT ON TABLE prediction_history IS 'Одна запись на каждый успешный вызов POST /forward.';
COMMENT ON COLUMN prediction_history.id IS 'Уникальный идентификатор записи.';
COMMENT ON COLUMN prediction_history.requested_at IS 'Момент начала анализа логов.';
COMMENT ON COLUMN prediction_history.duration_ms IS 'Длительность анализа в миллисекундах без учёта записи результата в БД.';
COMMENT ON COLUMN prediction_history.is_anomaly IS 'Итог анализа: true — аномалия, false — норма, NULL — ни одна модель не дала решения.';
COMMENT ON COLUMN prediction_history.model_results IS 'Массив ответов моделей в порядке вызова. Поля каждого ответа: model, is_anomaly и score.';
