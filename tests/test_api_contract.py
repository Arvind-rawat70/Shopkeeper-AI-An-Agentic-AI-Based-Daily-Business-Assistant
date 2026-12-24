import pandas as pd
import pytest
from fastapi.testclient import TestClient

from ml import api as ml_api


class _FeatureAwareModel:
    def predict(self, X):
        assert list(X.columns) == [
            "item_id",
            "lag_1",
            "rolling_mean_4",
            "rolling_mean_8",
            "nonzero_rate_8",
            "month",
            "week_of_year",
            "year",
        ]
        return pd.Series([float(X.iloc[0]["lag_1"]) + 12.5])


def test_resolve_model_path_prefers_legacy_model_name_when_present(monkeypatch, tmp_path):
    model_dir = tmp_path / "models"
    model_dir.mkdir()
    legacy_model = model_dir / "demand_forecast_model.joblib"
    synthetic_model = model_dir / "demand_forecast_synthetic.joblib"
    legacy_model.write_bytes(b"legacy-model")
    synthetic_model.write_bytes(b"synthetic-model")

    monkeypatch.setattr(ml_api, "base_dir", tmp_path, raising=False)
    monkeypatch.setattr(ml_api, "project_root", tmp_path.parent, raising=False)

    assert ml_api.resolve_model_path() == legacy_model


def test_predict_item_demand_uses_saved_model_feature_metadata(monkeypatch):
    history = pd.DataFrame([
        {"item_id": "PRODUCT_7", "week": pd.Timestamp("2026-07-06"), "sales": 8.0, "sell_price": 20.0},
        {"item_id": "PRODUCT_7", "week": pd.Timestamp("2026-07-13"), "sales": 9.0, "sell_price": 21.0},
        {"item_id": "PRODUCT_7", "week": pd.Timestamp("2026-07-20"), "sales": 10.0, "sell_price": 22.0},
        {"item_id": "PRODUCT_7", "week": pd.Timestamp("2026-07-27"), "sales": 11.0, "sell_price": 23.0},
        {"item_id": "PRODUCT_7", "week": pd.Timestamp("2026-08-03"), "sales": 13.0, "sell_price": 24.0},
        {"item_id": "PRODUCT_7", "week": pd.Timestamp("2026-08-10"), "sales": 14.0, "sell_price": 25.0},
        {"item_id": "PRODUCT_7", "week": pd.Timestamp("2026-08-17"), "sales": 16.0, "sell_price": 26.0},
        {"item_id": "PRODUCT_7", "week": pd.Timestamp("2026-08-24"), "sales": 18.0, "sell_price": 27.0},
        {"item_id": "PRODUCT_7", "week": pd.Timestamp("2026-08-31"), "sales": 19.0, "sell_price": 28.0},
        {"item_id": "PRODUCT_7", "week": pd.Timestamp("2026-09-07"), "sales": 22.0, "sell_price": 29.0},
        {"item_id": "PRODUCT_7", "week": pd.Timestamp("2026-09-14"), "sales": 21.0, "sell_price": 30.0},
    ])
    monkeypatch.setattr(ml_api, "model", {
        "model": _FeatureAwareModel(),
        "features": [
            "item_id",
            "lag_1",
            "rolling_mean_4",
            "rolling_mean_8",
            "nonzero_rate_8",
            "month",
            "week_of_year",
            "year",
        ],
        "name": "custom",
    })
    monkeypatch.setattr(ml_api, "get_weekly_history_from_db", lambda *args, **kwargs: history)

    predicted = ml_api.predict_item_demand("PRODUCT_7", pd.Timestamp("2026-09-21").date(), 99.5)

    assert predicted == pytest.approx(33.5)


def test_predict_demand_uses_predicted_demand_field(monkeypatch):
    monkeypatch.setattr(ml_api, "predict_item_demand", lambda *args, **kwargs: 59.21)
    monkeypatch.setattr(ml_api, "write_api_log", lambda *args, **kwargs: None)

    client = TestClient(ml_api.app)
    response = client.post(
        "/predict-demand",
        json={
            "item_id": "HOBBIES_1_001",
            "target_week": "2026-09-21",
            "current_sell_price": 99.5,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["predicted_demand"] == 59.21
    assert "predicted_demand_accuracy" not in payload


def test_reorder_recommendation_uses_predicted_demand_field(monkeypatch):
    monkeypatch.setattr(ml_api, "predict_item_demand", lambda *args, **kwargs: 59.21)
    monkeypatch.setattr(ml_api, "write_api_log", lambda *args, **kwargs: None)

    client = TestClient(ml_api.app)
    response = client.post(
        "/reorder-recommendation",
        json={
            "item_id": "HOBBIES_1_001",
            "target_week": "2026-09-21",
            "current_sell_price": 99.5,
            "safe_stock": 10,
            "current_stock": 5,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["predicted_demand"] == 59.21
    assert "predicted_demand_accuracy" not in payload


def test_get_weekly_history_prefers_mysql_when_forecast_table_is_configured(monkeypatch):
    mysql_df = pd.DataFrame([
        {"item_id": "SKU-1", "week": "2026-09-01", "sales": 10, "sell_price": 20.0},
        {"item_id": "SKU-1", "week": "2026-09-08", "sales": 12, "sell_price": 21.0},
    ])
    monkeypatch.setenv("FORECAST_HISTORY_TABLE", "forecast_history")
    monkeypatch.setenv("FORECAST_HISTORY_ITEM_ID_COL", "item_id")
    monkeypatch.setenv("FORECAST_HISTORY_WEEK_COL", "week")
    monkeypatch.setenv("FORECAST_HISTORY_SALES_COL", "sales")
    monkeypatch.setenv("FORECAST_HISTORY_PRICE_COL", "sell_price")
    monkeypatch.setattr(ml_api, "load_forecast_history_from_mysql", lambda *args, **kwargs: mysql_df)

    result = ml_api.get_weekly_history_from_db("SKU-1", weeks_back=2)

    assert len(result) == 2
    assert list(result["item_id"]) == ["SKU-1", "SKU-1"]
    assert list(result["sales"]) == [10, 12]


def test_get_weekly_history_supports_ml_feature_table_item_aliases(monkeypatch):
    mysql_df = pd.DataFrame([
        {
            "item_id": "PRODUCT_7",
            "product_id": 7,
            "week": "2026-09-01",
            "sales": 10,
            "sell_price": 20.0,
            "lag_1": 9.0,
            "lag_2": 8.0,
            "lag_4": 7.0,
            "lag_8": 6.0,
            "rolling_mean_4": 8.0,
            "rolling_std_4": 1.0,
            "rolling_mean_8": 7.5,
            "rolling_std_8": 1.2,
            "month": 9,
            "week_of_year": 36,
            "year": 2026,
            "price_change": 0.0,
            "price_lag_1": 20.0,
        },
        {
            "item_id": "PRODUCT_7",
            "product_id": 7,
            "week": "2026-09-08",
            "sales": 12,
            "sell_price": 21.0,
            "lag_1": 10.0,
            "lag_2": 9.0,
            "lag_4": 8.0,
            "lag_8": 7.0,
            "rolling_mean_4": 9.0,
            "rolling_std_4": 1.1,
            "rolling_mean_8": 8.0,
            "rolling_std_8": 1.3,
            "month": 9,
            "week_of_year": 37,
            "year": 2026,
            "price_change": 1.0,
            "price_lag_1": 20.0,
        },
    ])
    monkeypatch.setenv("FORECAST_HISTORY_TABLE", "ml_feature_table")
    monkeypatch.setenv("FORECAST_HISTORY_ITEM_ID_COL", "item_id")
    monkeypatch.setenv("FORECAST_HISTORY_WEEK_COL", "week")
    monkeypatch.setenv("FORECAST_HISTORY_SALES_COL", "sales")
    monkeypatch.setenv("FORECAST_HISTORY_PRICE_COL", "sell_price")
    monkeypatch.setattr(ml_api, "load_forecast_history_from_mysql", lambda *args, **kwargs: mysql_df)

    result = ml_api.get_weekly_history_from_db("PRODUCT_7", weeks_back=2)

    assert len(result) == 2
    assert list(result["item_id"]) == ["PRODUCT_7", "PRODUCT_7"]
    assert list(result["product_id"]) == [7, 7]


def test_get_weekly_history_rejects_blank_item_id():
    with pytest.raises(ValueError, match="item_id"):
        ml_api.get_weekly_history_from_db("")
