from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Response
from pydantic import Field

import guard
import monitor
import store


@asynccontextmanager
async def life(app):
    app.state.keys = guard.keys()
    store.init()
    yield


app = FastAPI(lifespan=life, docs_url=None, redoc_url=None, openapi_url=None)
guard.install(app)


class Batch(guard.Strict):
    files: list[guard.Upload] = Field(min_length=1, max_length=8)
    expected: int = Field(ge=0)


@app.post("/api/import")
def ingest(body: Batch):
    try:
        return store.refresh([(x.name, x.decode()) for x in body.files], body.expected)
    except (OSError, ArithmeticError):
        raise HTTPException(503, "Could not reconcile or publish batch") from None


@app.get("/api/relay")
def relay():
    with store.db() as db:
        return monitor.status(store.latest(db))


@app.get("/api/dashboard")
def summary(run: int = 0, region: str = "", channel: str = "", month: str = ""):
    return store.dashboard(run, region, channel, month)


@app.get("/api/report/{run}")
def report(run: int):
    with store.db() as c:
        row = c.execute("SELECT workbook FROM runs WHERE id=?", (run,)).fetchone()
    if not row:
        raise HTTPException(404, "Unknown report")
    return Response(
        row[0],
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="sales-{run}.xlsx"'},
    )
