from fastapi import FastAPI

app = FastAPI(title="Trace Nexus")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
