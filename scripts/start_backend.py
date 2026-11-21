import asyncio


def run(port: int) -> None:
    import uvicorn

    config = uvicorn.Config(
        "app.main:app", host="127.0.0.1", port=port, loop="none",
    )
    server = uvicorn.Server(config)
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        runner.run(server.serve())


if __name__ == "__main__":
    run(8000)
