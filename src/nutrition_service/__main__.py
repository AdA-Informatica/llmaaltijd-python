import uvicorn


def main() -> None:
    """Run the production HTTP service."""
    uvicorn.run("nutrition_service.app:app", host="0.0.0.0", port=5678)


if __name__ == "__main__":
    main()
