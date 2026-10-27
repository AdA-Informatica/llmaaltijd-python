# Setup instructions
1. make sure the terminal is positioned in this folder 
2. run `pip install -r requirements.txt`

# Run API
1. make sure the terminal is positioned in this folder 
2. run `uvicorn api:app --reload`
3. press `ctrl+C` to stop the API

# Use API
for barcode scanning: `http://127.0.0.1:8000/barcode?barcode=1234567890123`

for named searches: `http://127.0.0.1:8000/search?search_terms=chocolate`
