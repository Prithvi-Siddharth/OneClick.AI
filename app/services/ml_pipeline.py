from sklearn.compose import ColumnTransformer, make_column_selector
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


def build_pipeline(model):
    return Pipeline([
        ("preprocessor", ColumnTransformer([
            ("num", Pipeline([("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
                              ("scaler", StandardScaler())]), make_column_selector(dtype_include="number")),
            ("cat", Pipeline([("imputer", SimpleImputer(strategy="most_frequent", keep_empty_features=True)),
                              ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False))]),
             make_column_selector(dtype_exclude="number")),
        ], sparse_threshold=0)),
        ("model", model),
    ])
