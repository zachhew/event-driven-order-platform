import uvicorn


def main() -> None:
    uvicorn.run("order_platform.api.app:create_app", host="0.0.0.0", port=8000, factory=True)


if __name__ == "__main__":
    main()
