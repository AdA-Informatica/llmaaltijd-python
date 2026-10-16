from fastapi import FastAPI
from .category_prediction.router import router as category_predict_router
from .nova_prediction.router import router as nova_predict_router


app = FastAPI(title="LiveList ML", version="0.1.0")

app.include_router(category_predict_router)
app.include_router(nova_predict_router)