from pydantic import BaseModel
from product_class import Product

class PredictionRequest(BaseModel):
    count: int
    page: int
    page_count: int
    page_size: int
    products: list[Product]