import hashlib
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch
import joblib
import pandas as pd
import pytest
from fastapi import HTTPException
from sklearn.tree import DecisionTreeClassifier
from app.models import Experiment, Dataset
from app.services.dataset_sql import query_dataset
from app.services.ml_pipeline import build_pipeline
from app.services.model_artifacts import load_verified_model

@pytest.mark.parametrize("query", ["DROP TABLE data", "ATTACH DATABASE 'other.db' AS other", "SELECT * FROM sqlite_master", "SELECT load_extension('x')", "SELECT * FROM read_csv('/etc/passwd')", "SELECT * FROM data; DELETE FROM data"])
def test_sql_blocks_external_access(query):
    with pytest.raises(Exception):
        query_dataset(pd.DataFrame({"x": [1]}), query)

def test_sql_reads_data():
    result = query_dataset(pd.DataFrame({"x": [1, 2]}), "SELECT sum(x) AS total FROM data")
    assert result.iloc[0].total == 3

def test_pipeline_roundtrip():
    frame = pd.DataFrame({"x": [1., 2., float("nan"), 4.], "kind": ["a", "b", "a", "b"]})
    model = build_pipeline(DecisionTreeClassifier(random_state=42)).fit(frame, ["yes", "no", "yes", "no"])
    buffer = BytesIO(); joblib.dump(model, buffer); content = buffer.getvalue()
    experiment = SimpleNamespace(artifact_sha256=hashlib.sha256(content).hexdigest())
    assert set(load_verified_model(experiment, content).predict(frame)) == {"yes", "no"}
    with pytest.raises(HTTPException):
        load_verified_model(experiment, content + b"tampered")
    experiment.artifact_sha256 = None
    with pytest.raises(HTTPException):
        load_verified_model(experiment, content)

@pytest.mark.parametrize("route", ["/v1/predict/1", "/v1/predict_catalog/1/1", "/save_to_catalog"])
def test_auth_required(client, route):
    client.cookies.clear()
    assert client.post(route, json={}).status_code == 401

def test_cross_user_and_legacy_models(client, session):
    session.add(Experiment(id=1, user_id=2, name="private", model_artifact_path="private"))
    session.add(Experiment(id=2, user_id=1, name="legacy", model_artifact_path="old"))
    session.commit()
    assert client.post("/v1/predict/1", json={"x": 1}).status_code == 404
    assert client.post("/save_to_catalog", json={"experiment_id": 1, "custom_name": "stolen"}).status_code == 404
    with patch("app.routers.prediction.get_s3_client") as s3:
        s3.return_value.get_object.return_value = {"Body": BytesIO(b"not a pickle")}
        assert client.post("/v1/predict/2", json={"x": 1}).status_code == 409

def test_deploy_verified_model(client, session):
    model = build_pipeline(DecisionTreeClassifier()).fit(pd.DataFrame({"x": [1, 2]}), ["a", "b"])
    buffer = BytesIO(); joblib.dump(model, buffer); content = buffer.getvalue()
    session.add(Experiment(id=1, user_id=1, name="trained", model_artifact_path="model",
                           artifact_sha256=hashlib.sha256(content).hexdigest()))
    session.commit()
    with patch("app.routers.deploy.get_s3_client") as s3:
        s3.return_value.get_object.return_value = {"Body": BytesIO(content)}
        response = client.post("/deploy_model", json={"model_id": 1})
    assert response.status_code == 200
    assert response.json()["endpoint"] == "http://testserver/v1/predict/1"

def test_migration_is_repeatable(monkeypatch):
    from sqlalchemy import create_engine, inspect
    from app import migrate
    engine = create_engine("sqlite://")
    monkeypatch.setattr(migrate, "engine", engine)
    migrate.migrate(); migrate.migrate()
    assert "artifact_sha256" in {c["name"] for c in inspect(engine).get_columns("experiments")}


def test_training_to_prediction(client, session):
    frame = pd.DataFrame({"x": list(range(60)), "category": ["a", "b"] * 30,
                          "label": ["yes", "no"] * 30})
    frame.loc[0, "x"] = float("nan")
    session.add(Dataset(id=1, user_id=1, filename="data.csv", s3_key="data", s3_bucket="test-bucket", file_size=100))
    session.add(Experiment(id=1, user_id=1, algorithm="DecisionTree", hyperparameters="{}"))
    session.commit()
    stored = {}
    def save(**kwargs):
        stored["content"] = kwargs["Body"]
    with patch("app.routers.training.load_dataset_as_dataframe", return_value=frame), patch("app.services.s3_operations.get_s3_client") as s3:
        s3.return_value.put_object.side_effect = save
        response = client.post("/final_train", json={"experiment_id": 1, "dataset_id": 1, "target_column": "label"})
    assert response.status_code == 200, response.text
    assert stored["content"]
    assert session.get(Experiment, 1).artifact_sha256
    with patch("app.routers.prediction.get_s3_client") as s3:
        s3.return_value.get_object.return_value = {"Body": BytesIO(stored["content"])}
        response = client.post("/v1/predict/1", json={"x": 2, "category": "a"})
    assert response.status_code == 200, response.text
    assert response.json()["predictions"][0] in {"yes", "no"}


def test_migrate_existing_table(monkeypatch):
    from sqlalchemy import create_engine, inspect, text
    from app import migrate
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE experiments (id INTEGER PRIMARY KEY)"))
    monkeypatch.setattr(migrate, "engine", engine)
    migrate.migrate(); migrate.migrate()
    assert "artifact_sha256" in {c["name"] for c in inspect(engine).get_columns("experiments")}


@pytest.mark.parametrize("grid", [{"max_depth": [2]}, [{"max_depth": [2]}, {"max_depth": [3]}]])
def test_tuning_pipeline(client, session, grid):
    frame = pd.DataFrame({"x": list(range(60)), "kind": ["a", "b"] * 30, "label": ["yes", "no"] * 30})
    session.add(Dataset(id=1, user_id=1, filename="data.csv", s3_key="data", s3_bucket="test-bucket", file_size=100))
    session.commit()
    with patch("app.services.s3_operations.load_dataset_as_dataframe", return_value=frame), patch("app.routers.training.get_grid_search_params", return_value=grid):
        response = client.post("/auto_tune", json={"model_name": "DecisionTree", "dataset_id": 1, "target_column": "label"})
    assert response.status_code == 200, response.text
    assert "max_depth" in response.json()["best_params"]
