from log_anomaly_service.service.models.stub import StubModel


class Model2(StubModel):
    name = "model_2"


load_model = Model2.load_model
