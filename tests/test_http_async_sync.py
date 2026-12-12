import asyncio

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
    assert file.f.closed
    error = raised.value
    if expected is OSError:
        assert error is close_error
    else:
        assert error.__context__ is close_error
        if isinstance(error, TransportServerError):
            assert error.code == 503
        else:
            assert str(error).endswith("Not a JSON answer: invalid")
