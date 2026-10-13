import uvicorn

def main() -> None:
    uvicorn.run("llmaaltijd_python.api:app", host="127.0.0.1", port=8100, reload=True)

