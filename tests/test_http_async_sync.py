import asyncio
import io
import os
from typing import Any
from unittest import mock

import pytest

from gql import Client, FileVar, gql
from gql.transport import AsyncTransport
from gql.transport.exceptions import TransportProtocolError, TransportServerError


@pytest.mark.aiohttp
@pytest.mark.online
@pytest.mark.asyncio
@pytest.mark.parametrize("fetch_schema_from_transport", [True, False])
async def test_async_client_async_transport(fetch_schema_from_transport):

    from gql.transport.aiohttp import AIOHTTPTransport

    # Create https url
    url = "https://countries.trevorblades.com/graphql"

    # Get async transport
    transport = AIOHTTPTransport(url=url)

    # Instantiate client
    async with Client(
        transport=transport,
        fetch_schema_from_transport=fetch_schema_from_transport,
    ) as session:

        query = gql("""
            query getContinents {
              continents {
                code
                name
              }
            }
        """)

        # Execute query
        result = await session.execute(query)

        continents = result["continents"]

        africa = continents[0]

        assert africa["code"] == "AF"

        if fetch_schema_from_transport:
            assert session.client.schema is not None


@pytest.mark.requests
@pytest.mark.online
@pytest.mark.asyncio
@pytest.mark.parametrize("fetch_schema_from_transport", [True, False])
async def test_async_client_sync_transport(fetch_schema_from_transport):

    from gql.transport.requests import RequestsHTTPTransport

    url = "http://countries.trevorblades.com/graphql"

    # Get sync transport
    transport = RequestsHTTPTransport(url=url, use_json=True)

    # Impossible to use a sync transport asynchronously
    with pytest.raises(AssertionError):
        async with Client(
            transport=transport,
            fetch_schema_from_transport=fetch_schema_from_transport,
        ):
            pass

    transport.close()


@pytest.mark.aiohttp
@pytest.mark.online
@pytest.mark.parametrize("fetch_schema_from_transport", [True, False])
def test_sync_client_async_transport(fetch_schema_from_transport):

    from gql.transport.aiohttp import AIOHTTPTransport

    # Create https url
    url = "https://countries.trevorblades.com/graphql"

    # Get async transport
    transport = AIOHTTPTransport(url=url)

    # Instanciate client
    client = Client(
        transport=transport,
        fetch_schema_from_transport=fetch_schema_from_transport,
    )

    query = gql("""
        query getContinents {
          continents {
            code
            name
          }
        }
    """)

    # Execute query synchronously
    result = client.execute(query)

    continents = result["continents"]

    africa = continents[0]

    assert africa["code"] == "AF"

    if fetch_schema_from_transport:
        assert client.schema is not None


@pytest.mark.requests
@pytest.mark.online
@pytest.mark.parametrize("fetch_schema_from_transport", [True, False])
def test_sync_client_sync_transport(fetch_schema_from_transport):

    from gql.transport.requests import RequestsHTTPTransport

    # Create https url
    url = "https://countries.trevorblades.com/graphql"

    # Get sync transport
    transport = RequestsHTTPTransport(url=url, use_json=True)

    # Instanciate client
    client = Client(
        transport=transport,
        fetch_schema_from_transport=fetch_schema_from_transport,
    )

    query = gql("""
        query getContinents {
          continents {
            code
            name
          }
        }
    """)

    # Execute query synchronously
    result = client.execute(query)

    continents = result["continents"]

    africa = continents[0]

    assert africa["code"] == "AF"

    if fetch_schema_from_transport:
        assert client.schema is not None


@pytest.mark.aiohttp
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "backend",
    [
        "aiohttp",
        pytest.param("requests", marks=pytest.mark.requests),
        pytest.param("httpx", marks=pytest.mark.httpx),
        pytest.param("httpx_async", marks=pytest.mark.httpx),
    ],
)
@pytest.mark.parametrize(
    "status, body, expected",
    [
        (503, "busy", TransportServerError),
        (200, "invalid", TransportProtocolError),
        (200, '{"data": {"saved": true}}', OSError),
    ],
)
async def test_upload_response_with_close_failure(
    aiohttp_server, tmp_path, backend, status, body, expected
):
    from aiohttp import web

    close_error = OSError("close failed")

    class BrokenClose(FileVar):
        def open_file(self, *args, **kwargs):
            super().open_file(*args, **kwargs)
            # close_file restores the path in self.f, so keep the opened file
            self.handle = self.f

        def close_file(self):
            super().close_file()
            raise close_error

    received = []

    async def handler(request):
        form = await request.post()
        received.append(form["0"].file.read())
        return web.Response(status=status, text=body, content_type="application/json")

    app = web.Application()
    app.router.add_post("/", handler)
    server = await aiohttp_server(app)
    url = str(server.make_url("/"))

    if backend == "aiohttp":
        from gql.transport.aiohttp import AIOHTTPTransport

        client = Client(transport=AIOHTTPTransport(url=url))
    elif backend == "requests":
        from gql.transport.requests import RequestsHTTPTransport

        client = Client(transport=RequestsHTTPTransport(url=url))
    else:
        from gql.transport.httpx import HTTPXAsyncTransport, HTTPXTransport

        cls = HTTPXTransport if backend == "httpx" else HTTPXAsyncTransport
        client = Client(transport=cls(url=url))

    path = tmp_path / "upload.txt"
    path.write_bytes(b"hello")
    file = BrokenClose(str(path))
    query = gql("mutation($file: Upload!) { saved(file: $file) }")
    query.variable_values = {"file": file}

    with pytest.raises(expected) as raised:
        if isinstance(client.transport, AsyncTransport):
            await client.execute_async(query, upload_files=True)
        else:
            await asyncio.to_thread(client.execute, query, upload_files=True)

    assert received == [b"hello"]
    assert file.handle.closed
    error = raised.value
    if expected is OSError:
        assert error is close_error
    else:
        assert error.__context__ is close_error
        if isinstance(error, TransportServerError):
            assert error.code == 503
        else:
            assert str(error).endswith("Not a JSON answer: invalid")


@pytest.mark.aiohttp
@pytest.mark.asyncio
@pytest.mark.parametrize("transport_name", ["aiohttp", "httpx", "requests"])
@pytest.mark.parametrize("answer", ["null", "3", '"data"', '["errors"]'])
@pytest.mark.parametrize(
    "status, expected_exception",
    [(200, TransportProtocolError), (500, TransportServerError)],
)
async def test_http_json_answer_is_not_an_object(
    aiohttp_server,
    run_sync_test,
    transport_name,
    answer,
    status,
    expected_exception,
):
    """A valid JSON answer which is not an object should raise a transport error"""

    from aiohttp import web

    async def handler(request):
        return web.Response(text=answer, content_type="application/json", status=status)

    app = web.Application()
    app.router.add_route("POST", "/", handler)
    server = await aiohttp_server(app)

    url = str(server.make_url("/"))
    query = gql("{ hello }")

    transport: Any

    if transport_name == "aiohttp":
        from gql.transport.aiohttp import AIOHTTPTransport

        transport = AIOHTTPTransport(url=url)
    elif transport_name == "httpx":
        pytest.importorskip("httpx2")
        from gql.transport.httpx import HTTPXTransport

        transport = HTTPXTransport(url=url)
    else:
        pytest.importorskip("requests")
        from gql.transport.requests import RequestsHTTPTransport

        transport = RequestsHTTPTransport(url=url)

    client = Client(transport=transport)

    if transport_name == "aiohttp":
        with pytest.raises(expected_exception):
            await client.execute_async(query)
    else:

        def test_code():
            with pytest.raises(expected_exception):
                client.execute_sync(query)

        await run_sync_test(server, test_code)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "transport_name, streaming",
    [
        pytest.param("aiohttp", False, marks=pytest.mark.aiohttp),
        pytest.param("aiohttp", True, marks=pytest.mark.aiohttp),
        pytest.param(
            "requests", False, marks=[pytest.mark.requests, pytest.mark.aiohttp]
        ),
        pytest.param("httpx", False, marks=[pytest.mark.httpx, pytest.mark.aiohttp]),
        pytest.param(
            "httpx_async", False, marks=[pytest.mark.httpx, pytest.mark.aiohttp]
        ),
    ],
)
async def test_same_file_used_for_multiple_variables(
    aiohttp_server, tmp_path, transport_name, streaming
):
    """A FileVar used multiple times in the variables should be sent only once"""
    import json

    from aiohttp import web

    received = {}

    async def handler(request):
        form = await request.post()
        for name, field in form.items():
            is_file = isinstance(field, web.FileField)
            received[name] = field.file.read() if is_file else field
        return web.json_response({"data": {"success": True}})

    app = web.Application()
    app.router.add_post("/", handler)
    server = await aiohttp_server(app)
    url = str(server.make_url("/"))

    transport: Any
    if transport_name == "aiohttp":
        from gql.transport.aiohttp import AIOHTTPTransport

        transport = AIOHTTPTransport(url=url)
    elif transport_name == "requests":
        from gql.transport.requests import RequestsHTTPTransport

        transport = RequestsHTTPTransport(url=url)
    elif transport_name == "httpx":
        from gql.transport.httpx import HTTPXTransport

        transport = HTTPXTransport(url=url)
    else:
        from gql.transport.httpx import HTTPXAsyncTransport

        transport = HTTPXAsyncTransport(url=url)

    for name in ("same", "other"):
        (tmp_path / name).write_text(f"{name} content")

    same = FileVar(str(tmp_path / "same"), streaming=streaming)
    other = FileVar(str(tmp_path / "other"), streaming=streaming)

    query = gql("mutation ($a: Upload!, $b: [Upload!]!) { upload(a: $a, b: $b) }")
    query.variable_values = {"a": same, "b": [other, same]}

    client = Client(transport=transport)

    if isinstance(transport, AsyncTransport):
        result = await client.execute_async(query, upload_files=True)
    else:
        result = await asyncio.to_thread(client.execute, query, upload_files=True)

    assert result == {"success": True}

    operations = json.loads(received.pop("operations"))
    assert operations["variables"] == {"a": None, "b": [None, None]}
    assert json.loads(received.pop("map")) == {
        "0": ["variables.a", "variables.b.1"],
        "1": ["variables.b.0"],
    }
    assert received == {"0": b"same content", "1": b"other content"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "transport_name, kind",
    [
        pytest.param("aiohttp", "file", marks=pytest.mark.aiohttp),
        pytest.param("aiohttp", "stream_reader", marks=pytest.mark.aiohttp),
        pytest.param("aiohttp", "async_generator", marks=pytest.mark.aiohttp),
        pytest.param("requests", "file", marks=pytest.mark.requests),
        pytest.param("httpx", "file", marks=pytest.mark.httpx),
        pytest.param("httpx_async", "file", marks=pytest.mark.httpx),
    ],
)
async def test_file_upload_requires_filevar(transport_name, kind):
    """A file which is not inside a FileVar should be refused with a clear error"""

    url = "http://127.0.0.1:1/"

    transport: Any
    if transport_name == "aiohttp":
        from gql.transport.aiohttp import AIOHTTPTransport

        transport = AIOHTTPTransport(url=url)
    elif transport_name == "requests":
        from gql.transport.requests import RequestsHTTPTransport

        transport = RequestsHTTPTransport(url=url)
    elif transport_name == "httpx":
        from gql.transport.httpx import HTTPXTransport

        transport = HTTPXTransport(url=url)
    else:
        from gql.transport.httpx import HTTPXAsyncTransport

        transport = HTTPXAsyncTransport(url=url)

    file: Any
    if kind == "file":
        file = io.BytesIO(b"content")
    elif kind == "stream_reader":
        from aiohttp import StreamReader

        file = StreamReader(mock.Mock(), limit=1, loop=asyncio.get_running_loop())
    else:

        async def generator():
            yield b"content"  # pragma: no cover

        file = generator()

    query = gql("mutation ($files: [Upload!]!) { upload(files: $files) }")
    query.variable_values = {"files": [FileVar("not_opened"), file]}

    client = Client(transport=transport)

    match = f"variables.files.1 should be inside a FileVar.*{type(file).__name__}"

    with pytest.raises(TypeError, match=match):
        if isinstance(transport, AsyncTransport):
            await client.execute_async(query, upload_files=True)
        else:
            client.execute(query, upload_files=True)


@pytest.mark.asyncio
@pytest.mark.aiohttp
@pytest.mark.parametrize(
    "transport_name",
    [
        "aiohttp",
        pytest.param("requests", marks=pytest.mark.requests),
        pytest.param("httpx", marks=pytest.mark.httpx),
        pytest.param("httpx_async", marks=pytest.mark.httpx),
    ],
)
@pytest.mark.parametrize(
    "kind, expected",
    [
        ("path", "test.txt"),
        ("streaming", "test.txt"),
        ("opened", "test.txt"),
        ("opened_with_filename", "other.txt"),
        ("file_descriptor", "0"),
        ("bytes_io", "0"),
    ],
)
async def test_file_upload_default_filename(
    aiohttp_server, tmp_path, transport_name, kind, expected
):
    from aiohttp import web

    if kind == "streaming" and transport_name != "aiohttp":
        pytest.skip("streaming is only supported with aiohttp")

    received = []

    async def handler(request):
        field = (await request.post())["0"]
        received.append((field.filename, field.file.read()))
        return web.json_response({"data": {"success": True}})

    app = web.Application()
    app.router.add_post("/", handler)
    server = await aiohttp_server(app)
    url = str(server.make_url("/"))

    transport: Any
    if transport_name == "aiohttp":
        from gql.transport.aiohttp import AIOHTTPTransport

        transport = AIOHTTPTransport(url=url)
    elif transport_name == "requests":
        from gql.transport.requests import RequestsHTTPTransport

        transport = RequestsHTTPTransport(url=url)
    elif transport_name == "httpx":
        from gql.transport.httpx import HTTPXTransport

        transport = HTTPXTransport(url=url)
    else:
        from gql.transport.httpx import HTTPXAsyncTransport

        transport = HTTPXAsyncTransport(url=url)

    path = str(tmp_path / "test.txt")

    with open(path, "wb") as f:
        f.write(b"content")

    query = gql("mutation ($file: Upload!) { upload(file: $file) }")

    fd = os.open(path, os.O_RDONLY)

    # The name of a file opened from a file descriptor is an integer
    with open(path, "rb") as opened, open(fd, "rb") as from_descriptor:
        assert isinstance(from_descriptor.name, int)

        file_var = {
            "path": FileVar(path),
            "streaming": FileVar(path, streaming=True),
            "opened": FileVar(opened),
            "opened_with_filename": FileVar(opened, filename="other.txt"),
            "file_descriptor": FileVar(from_descriptor),
            "bytes_io": FileVar(io.BytesIO(b"content")),
        }[kind]

        query.variable_values = {"file": file_var}

        client = Client(transport=transport)

        if isinstance(transport, AsyncTransport):
            await client.execute_async(query, upload_files=True)
        else:
            await asyncio.to_thread(client.execute, query, upload_files=True)

    assert received == [(expected, b"content")]
