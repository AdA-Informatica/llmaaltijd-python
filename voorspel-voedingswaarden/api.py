import math
from request_class import PredictionRequest
from product_class import Product

from typing import Any

from fastapi import FastAPI
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline

from pydantic import BaseModel


app = FastAPI()

@app.post("/predict")
def predict(prediction_request: PredictionRequest):
    return prediction_request.model_dump()