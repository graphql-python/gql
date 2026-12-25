from typing import Any

import pytest

from gql import Client, gql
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
