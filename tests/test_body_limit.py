"""The request body limit and the limit on the number of GPX files in one upload."""

import asyncio
import io

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient
from starlette.datastructures import FormData, UploadFile

from move.web.body_limit import BodySizeLimitMiddleware
from move.web.plan_uploads import FILE_FIELD, MAX_GPX_FILES, uploaded_files

LIMIT_BYTES = 100


def limited_client() -> TestClient:
    """An app that echoes the body length, behind a 100-byte limit."""
    app = FastAPI()
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=LIMIT_BYTES)

    @app.post("/echo")
    async def echo(request: Request) -> dict:
        return {"length": len(await request.body())}

    return TestClient(app)


def test_a_body_within_the_limit_passes() -> None:
    response = limited_client().post("/echo", content=b"x" * LIMIT_BYTES)
    assert response.json() == {"length": LIMIT_BYTES}


def test_a_declared_length_over_the_limit_is_refused() -> None:
    response = limited_client().post("/echo", content=b"x" * (LIMIT_BYTES + 1))
    assert response.status_code == 413
    assert "te groot" in response.text


def test_a_streamed_body_without_length_is_counted() -> None:
    chunks = iter([b"x" * 60, b"x" * 60])
    response = limited_client().post("/echo", content=chunks)
    assert response.status_code == 413


def test_too_many_gpx_files_are_refused() -> None:
    files = [
        (FILE_FIELD, UploadFile(io.BytesIO(b"<gpx/>"), filename=f"{n}.gpx"))
        for n in range(MAX_GPX_FILES + 1)
    ]
    with pytest.raises(HTTPException) as refused:
        asyncio.run(uploaded_files(FormData(files)))
    assert refused.value.status_code == 400
