from pydantic import BaseModel
from Models.product_class import Product

class PredictionRequest(BaseModel):
    count: int
    page: int
    page_count: int
    page_size: int
    hits: list[Product]