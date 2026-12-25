import asyncio
import os
from contextlib import suppress
from typing import Any, AsyncGenerator
from unittest import mock

import pytest
from graphql import ExecutionResult, GraphQLError, build_ast_schema, build_schema, parse
from tenacity import RetryError, retry, stop_after_attempt

from gql import Client, GraphQLRequest, gql
from gql.client import ReconnectingAsyncClientSession
from gql.transport import AsyncTransport, Transport
from gql.transport.exceptions import TransportClosed, TransportQueryError

with suppress(ModuleNotFoundError):
    from urllib3.exceptions import NewConnectionError


@pytest.fixture
def http_transport_query():
    return gql("""
        query getContinents {
          continents {
            code
            name
          }
        }
        """)


def test_request_transport_not_implemented(http_transport_query):
    class RandomTransport(Transport):
        pass

    with pytest.raises(TypeError) as exc_info:
        RandomTransport()  # type: ignore

    assert "Can't instantiate abstract class RandomTransport" in str(exc_info.value)

    class RandomTransport2(Transport):
        def execute(
            self,
            request: GraphQLRequest,
            *args: Any,
            **kwargs: Any,
        ) -> ExecutionResult:
            return ExecutionResult()

    with pytest.raises(NotImplementedError) as exc_info2:
        RandomTransport2().execute_batch([])

    assert "This Transport has not implemented the execute_batch method" == str(
        exc_info2.value
    )


@pytest.mark.requests
@mock.patch("urllib3.connection.HTTPConnection._new_conn")
def test_retries_on_transport(execute_mock):
    """Testing retries on the transport level

    This forces us to override low-level APIs because the retry mechanism on the urllib3
    (which uses requests) is pretty low-level itself.
    """
    from gql.transport.requests import RequestsHTTPTransport

    expected_retries = 3
    execute_mock.side_effect = NewConnectionError(
        "Should be HTTPConnection", "Fake connection error"  # type: ignore
    )
    transport = RequestsHTTPTransport(
        url="http://127.0.0.1:8000/graphql",
        retries=expected_retries,
    )
    client = Client(transport=transport)

    query = gql("""
        {
          myFavoriteFilm: film(id:"RmlsbToz") {
            id
            title
            episodeId
          }
        }
        """)
    with client as session:  # We're using the client as context manager
        with pytest.raises(Exception):
            session.execute(query)

    # This might look strange compared to the previous test, but making 3 retries
    # means you're actually doing 4 calls.
    assert execute_mock.call_count == expected_retries + 1

    execute_mock.reset_mock()
    queries = [query, query, query]

    with client as session:  # We're using the client as context manager
        with pytest.raises(Exception):
            session.execute_batch(queries)

    # This might look strange compared to the previous test, but making 3 retries
    # means you're actually doing 4 calls.
    assert execute_mock.call_count == expected_retries + 1


def test_validate_is_deprecated():
    client = Client(schema="type Query { value(skip: Int!): Int }")

    with pytest.warns(DeprecationWarning, match="Client.validate_request"):
        client.validate(gql("{ value(skip: 0) }"))

    with pytest.warns(DeprecationWarning, match="Client.validate_request"):
        with pytest.raises(GraphQLError, match="Cannot query field 'unknown'"):
            client.validate(gql("{ unknown }"))


def test_no_schema_no_transport_exception():
    with pytest.raises(AssertionError) as exc_info:
        Client()
    assert "You need to provide either a transport or a schema to the Client." in str(
        exc_info.value
    )


@pytest.fixture
def client_with_mock_transport() -> tuple[Client, mock.Mock]:
    schema = build_schema("type Query { value(skip: Int!): Int }")
    transport = mock.create_autospec(Transport, instance=True)
    client = Client(schema=schema, transport=transport)
    client.check_variables = True
    return client, transport


def test_execute_rejects_missing_required_variable(client_with_mock_transport):
    client, transport = client_with_mock_transport
    transport.execute.return_value = ExecutionResult(data={"value": 1})
    request = gql("query ($skip: Int!) { value(skip: $skip) }")

    with pytest.raises(GraphQLError, match=r"Variable '\$skip'.*Int!.*provided"):
        client.execute(request)

    transport.execute.assert_not_called()


@pytest.mark.parametrize(
    "variable_definition",
    ["$skip: Int!", "$skip: Int! = 1"],
    ids=["no-default", "default"],
)
def test_execute_rejects_null_required_variable(
    client_with_mock_transport, variable_definition
):
    client, transport = client_with_mock_transport
    request = GraphQLRequest(
        f"query ({variable_definition}) {{ value(skip: $skip) }}",
        variable_values={"skip": None},
    )

    with pytest.raises(GraphQLError, match=r"Variable '\$skip'.*Int!.*(null|None)"):
        client.execute(request)

    transport.execute.assert_not_called()


@pytest.mark.parametrize(
    "variable_values", [None, {"skip": None}], ids=["missing", "null"]
)
def test_execute_accepts_missing_or_null_optional_variable(variable_values):
    transport = mock.create_autospec(Transport, instance=True)
    transport.execute.return_value = ExecutionResult(data={"value": 1})
    client = Client(
        schema="type Query { value(skip: Int): Int }",
        transport=transport,
        check_variables=True,
    )
    request = GraphQLRequest(
        "query ($skip: Int) { value(skip: $skip) }",
        variable_values=variable_values,
    )

    assert client.execute(request) == {"value": 1}
    transport.execute.assert_called_once_with(request)


def test_execute_batch_rejects_missing_required_variable(client_with_mock_transport):
    client, transport = client_with_mock_transport
    transport.execute_batch.return_value = [ExecutionResult(data={"value": 1})] * 2
    request = gql("query ($skip: Int!) { value(skip: $skip) }")
    valid_request = gql("{ value(skip: 0) }")

    with pytest.raises(GraphQLError, match=r"Variable '\$skip'.*Int!.*provided"):
        client.execute_batch([valid_request, request])

    transport.execute_batch.assert_not_called()


def test_execute_batch_validates_variables_for_selected_operation(
    client_with_mock_transport,
):
    client, transport = client_with_mock_transport
    transport.execute_batch.return_value = [
        ExecutionResult(data={"value": 1}),
        ExecutionResult(data={"value": 0}),
    ]
    document = gql("""
        query WithValue($skip: Int!) { value(skip: $skip) }
        query WithDefault($skip: Int! = 1) { value(skip: $skip) }
        """)
    with_default = GraphQLRequest(document, operation_name="WithDefault")
    with_value = GraphQLRequest(
        document, operation_name="WithValue", variable_values={"skip": 0}
    )
    requests = [with_default, with_value]

    assert client.execute_batch(requests) == [{"value": 1}, {"value": 0}]
    transport.execute_batch.assert_called_once_with(requests)


def test_required_variable_check_without_schema():
    transport = mock.create_autospec(Transport, instance=True)
    transport.execute.return_value = ExecutionResult(data={"value": 1})
    client = Client(transport=transport, check_variables=True)
    request = gql("query ($skip: Int!) { value(skip: $skip) }")

    assert client.execute(request) == {"value": 1}
    transport.execute.assert_called_once_with(request)


def test_required_variable_check_before_serializing_an_empty_dict():
    transport = mock.create_autospec(Transport, instance=True)
    client = Client(
        schema="type Query { value(skip: Int!): Int }",
        transport=transport,
        check_variables=True,
        serialize_variables=True,
    )
    request = GraphQLRequest(
        "query ($skip: Int!) { value(skip: $skip) }", variable_values={}
    )

    with pytest.raises(GraphQLError, match=r"Variable '\$skip'.*Int!.*provided"):
        client.execute(request)
    transport.execute.assert_not_called()


values_schema = """
enum Color { RED GREEN }
input Filter { name: String!, color: Color, tags: [String!] }
type Query { value(n: Int!, filter: Filter, colors: [Color!]): Int }
"""

values_query = """
query ($n: Int!, $filter: Filter, $colors: [Color!]) {
  value(n: $n, filter: $filter, colors: $colors)
}
"""


@pytest.fixture
def values_client() -> tuple[Client, mock.Mock]:
    transport = mock.create_autospec(Transport, instance=True)
    transport.execute.return_value = ExecutionResult(data={"value": 1})
    transport.execute_batch.return_value = [ExecutionResult(data={"value": 1})] * 2
    client = Client(schema=values_schema, transport=transport, check_variables=True)
    return client, transport


@pytest.mark.parametrize(
    "variable_values, error",
    [
        ({"n": "1"}, r"Variable '\$n'.*Int cannot represent non-integer value: '1'"),
        ({"n": 1.5}, r"Variable '\$n'.*Int cannot represent non-integer value: 1.5"),
        ({"n": 1, "colors": ["BLUE"]}, r"Value 'BLUE' does not exist in 'Color' enum"),
        (
            {"n": 1, "filter": {"name": "a", "nmae": "b"}},
            r"Variable '\$filter'.*'nmae'",
        ),
        (
            {"n": 1, "filter": {"color": "RED"}},
            r"Variable '\$filter'.*'name'",
        ),
        (
            {"n": 1, "filter": {"name": "a", "tags": ["t", 3]}},
            r"Variable '\$filter'.*tags\[1\]",
        ),
    ],
    ids=[
        "string-for-int",
        "float-for-int",
        "unknown-enum-value",
        "unknown-input-field",
        "missing-input-field",
        "invalid-list-item",
    ],
)
def test_execute_rejects_invalid_variable_value(values_client, variable_values, error):
    client, transport = values_client
    request = GraphQLRequest(values_query, variable_values=variable_values)

    with pytest.raises(GraphQLError, match=error):
        client.execute(request)

    transport.execute.assert_not_called()


@pytest.mark.parametrize("serialize_variables", [False, True])
def test_execute_rejects_undefined_variable(values_client, serialize_variables):
    """A provided variable which is not defined by the operation is refused,
    even if the serialization of the variable values would ignore it."""
    client, transport = values_client
    request = GraphQLRequest(values_query, variable_values={"n": 1, "colours": []})

    with pytest.raises(
        GraphQLError, match=r"Variable '\$colours' was provided but is not defined"
    ):
        client.execute(request, serialize_variables=serialize_variables)

    transport.execute.assert_not_called()


def test_execute_accepts_valid_variable_values(values_client):
    client, transport = values_client
    request = GraphQLRequest(
        values_query,
        variable_values={
            "n": 1,
            "filter": {"name": "a", "color": "RED", "tags": ["t"]},
            "colors": "GREEN",
        },
    )

    assert client.execute(request) == {"value": 1}
    transport.execute.assert_called_once_with(request)


def test_execute_batch_rejects_invalid_variable_value(values_client):
    client, transport = values_client
    valid_request = GraphQLRequest(values_query, variable_values={"n": 1})
    invalid_request = GraphQLRequest(values_query, variable_values={"n": "1"})

    with pytest.raises(GraphQLError, match=r"Variable '\$n'"):
        client.execute_batch([valid_request, invalid_request])

    transport.execute_batch.assert_not_called()


def test_validate_request_checks_variable_values(values_client):
    client, _ = values_client

    with pytest.raises(GraphQLError, match=r"Variable '\$n'"):
        client.validate_request(GraphQLRequest(values_query, variable_values={}))

    client.validate_request(GraphQLRequest(values_query, variable_values={"n": 1}))


def test_variable_values_checked_by_default():
    transport = mock.create_autospec(Transport, instance=True)
    client = Client(schema=values_schema, transport=transport)
    assert client.check_variables is True

    request = GraphQLRequest(values_query, variable_values={"n": "1"})
    with pytest.raises(GraphQLError, match=r"Variable '\$n'"):
        client.execute(request)

    transport.execute.assert_not_called()


def test_variable_values_not_checked_without_check_variables(values_client):
    client, transport = values_client
    client.check_variables = False
    request = GraphQLRequest(values_query, variable_values={"n": "1", "other": 2})

    assert client.execute(request) == {"value": 1}
    transport.execute.assert_called_once_with(request)


@pytest.mark.parametrize("variable_values", [None, {"skip": 1}])
def test_required_variable_check_without_selected_operation(
    client_with_mock_transport, variable_values
):
    """Without a selected operation, let the backend return the error"""
    client, transport = client_with_mock_transport
    request = gql("""
        query First($skip: Int!) { value(skip: $skip) }
        query Second { value(skip: 1) }
        """)
    request.variable_values = variable_values
    transport.execute.return_value = ExecutionResult(
        errors=[GraphQLError("Must provide operation name")]
    )

    with pytest.raises(TransportQueryError, match="Must provide operation name"):
        client.execute(request)
    transport.execute.assert_called_once_with(request)


@pytest.mark.online
@pytest.mark.requests
def test_execute_result_error():

    from gql.transport.requests import RequestsHTTPTransport

    client = Client(
        transport=RequestsHTTPTransport(url="https://countries.trevorblades.com/"),
    )

    failing_query = gql("""
        query getContinents {
          continents {
            code
            name
            id
          }
        }
        """)

    with pytest.raises(TransportQueryError) as exc_info:
        client.execute(failing_query)
    assert 'Cannot query field "id" on type "Continent".' in str(exc_info.value)

    """
    Batching is not supported anymore on countries backend

    with pytest.raises(TransportQueryError) as exc_info:
        client.execute_batch([GraphQLRequest(failing_query)])
    assert 'Cannot query field "id" on type "Continent".' in str(exc_info.value)
    """


@pytest.mark.online
@pytest.mark.requests
def test_http_transport_verify_error(http_transport_query):
    from gql.transport.requests import RequestsHTTPTransport

    with Client(
        transport=RequestsHTTPTransport(
            url="https://countries.trevorblades.com/",
            verify=False,
        )
    ) as client:
        with pytest.warns(Warning) as record:
            client.execute(http_transport_query)

        assert len(record) == 1
        assert "Unverified HTTPS request is being made to host" in str(
            record[0].message
        )

        """
        Batching is not supported anymore on countries backend

        with pytest.warns(Warning) as record:
            client.execute_batch([GraphQLRequest(http_transport_query)])

        assert len(record) == 1
        assert "Unverified HTTPS request is being made to host" in str(
            record[0].message
        )
        """


@pytest.mark.online
@pytest.mark.requests
def test_http_transport_specify_method_valid(http_transport_query):
    from gql.transport.requests import RequestsHTTPTransport

    with Client(
        transport=RequestsHTTPTransport(
            url="https://countries.trevorblades.com/",
            method="POST",
        )
    ) as client:
        result = client.execute(http_transport_query)
        assert result is not None

        """
        Batching is not supported anymore on countries backend

        result = client.execute_batch([GraphQLRequest(http_transport_query)])
        assert result is not None
        """


def test_gql():
    sample_path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "fixtures",
        "graphql",
        "sample.graphql",
    )
    with open(sample_path) as source:
        document = parse(source.read())

    schema = build_ast_schema(document)

    query = gql("""
        query getUser {
          user(id: "1000") {
            id
            username
          }
        }
        """)

    client = Client(schema=schema)
    result = client.execute(query)
    assert result["user"] is None


@pytest.mark.requests
def test_sync_transport_close_on_schema_retrieval_failure():
    """
    Ensure that the transport session is closed if an error occurs when
    entering the context manager (e.g., because schema retrieval fails)
    """

    from gql.transport.requests import RequestsHTTPTransport

    transport = RequestsHTTPTransport(url="http://localhost/")
    client = Client(transport=transport, fetch_schema_from_transport=True)

    try:
        with client:
            pass
    except Exception:
        # we don't care what exception is thrown, we just want to check if the
        # transport is closed afterwards
        pass

    assert isinstance(client.transport, RequestsHTTPTransport)
    assert client.transport.session is None


@pytest.mark.aiohttp
@pytest.mark.asyncio
async def test_async_transport_close_on_schema_retrieval_failure():
    """
    Ensure that the transport session is closed if an error occurs when
    entering the context manager (e.g., because schema retrieval fails)
    """

    from gql.transport.aiohttp import AIOHTTPTransport

    transport = AIOHTTPTransport(url="http://localhost/")
    client = Client(transport=transport, fetch_schema_from_transport=True)

    try:
        async with client:
            pass
    except Exception:
        # we don't care what exception is thrown, we just want to check if the
        # transport is closed afterwards
        pass

    assert isinstance(client.transport, AIOHTTPTransport)
    assert client.transport.session is None

    await asyncio.sleep(1)


class _DummyAsyncTransport(AsyncTransport):
    def __init__(self) -> None:
        self.connect_calls = 0
        self.close_calls = 0
        self.events: list[str] = []

    async def connect(self) -> None:
        self.connect_calls += 1
        self.events.append("connect")

    async def close(self) -> None:
        self.close_calls += 1
        self.events.append("close")

    async def execute(
        self,
        request: GraphQLRequest,
        *args: Any,
        **kwargs: Any,
    ) -> ExecutionResult:
        return ExecutionResult(data={})

    async def subscribe(
        self,
        request: GraphQLRequest,
        *args: Any,
        **kwargs: Any,
    ) -> AsyncGenerator[ExecutionResult, None]:
        if False:  # pragma: no cover
            yield ExecutionResult(data={})


@pytest.mark.websockets
@pytest.mark.asyncio
async def test_reconnecting_close_while_connecting_websockets():
    """Closing a reconnecting client while connecting unblocks connect_async."""
    import socket

    from gql.transport.websockets import WebsocketsTransport

    # Reserve and immediately close a localhost port so connection is refused cleanly
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        unused_port = sock.getsockname()[1]

    attempted = asyncio.Event()
    transport = WebsocketsTransport(url=f"ws://127.0.0.1:{unused_port}/graphql")
    orig_connect = transport.connect

    async def tracked_connect() -> None:
        attempted.set()
        await orig_connect()

    transport.connect = tracked_connect  # type: ignore[method-assign]
    client = Client(transport=transport)
    connecting = asyncio.create_task(client.connect_async(reconnecting=True))

    await asyncio.wait_for(attempted.wait(), timeout=2)
    await client.close_async()

    with pytest.raises(TransportClosed):
        await asyncio.wait_for(connecting, timeout=2)

    assert isinstance(client.session, ReconnectingAsyncClientSession)
    assert client.session._connect_task is None
    assert not client.session._connected_event.is_set()


@pytest.mark.asyncio
async def test_reconnecting_close_while_connecting_awaits_task_before_close():
    """close_async() stops and awaits the connect task before closing the transport."""
    entered_connect = asyncio.Event()
    execute_calls = 0

    class HangingConnectTransport(_DummyAsyncTransport):
        async def connect(self) -> None:
            self.connect_calls += 1
            entered_connect.set()
            try:
                await asyncio.Future()
            except asyncio.CancelledError:
                self.events.append("connect_cancelled")
                raise

        async def execute(
            self,
            request: GraphQLRequest,
            *args: Any,
            **kwargs: Any,
        ) -> ExecutionResult:
            nonlocal execute_calls
            execute_calls += 1
            return ExecutionResult(data={})

    transport = HangingConnectTransport()
    client = Client(
        transport=transport,
        fetch_schema_from_transport=True,
        batch_interval=0.01,
    )

    connecting = asyncio.create_task(client.connect_async(reconnecting=True))
    await asyncio.wait_for(entered_connect.wait(), timeout=2)

    await client.close_async()

    with pytest.raises(TransportClosed):
        await asyncio.wait_for(connecting, timeout=2)

    assert transport.events == ["connect_cancelled", "close"]
    assert execute_calls == 0
    assert isinstance(client.session, ReconnectingAsyncClientSession)
    assert client.session._connect_task is None
    assert not client.session._connected_event.is_set()
    assert client.session._batch_task.done()


@pytest.mark.asyncio
async def test_reconnecting_close_same_tick_after_connect_succeeds():
    """If close_async() runs before connect_async() resumes, raise TransportClosed."""
    connected = asyncio.Event()

    class SignalingConnectTransport(_DummyAsyncTransport):
        async def connect(self) -> None:
            self.connect_calls += 1
            connected.set()

    transport = SignalingConnectTransport()
    client = Client(transport=transport)

    connecting = asyncio.create_task(client.connect_async(reconnecting=True))
    await connected.wait()

    # Preconditions: _connection_loop has already connected and set _connected_event,
    # while connecting has not yet resumed from asyncio.wait().
    assert transport.connect_calls == 1
    assert isinstance(client.session, ReconnectingAsyncClientSession)
    assert client.session._connected_event.is_set()
    assert not connecting.done()

    await client.close_async()

    with pytest.raises(TransportClosed):
        await asyncio.wait_for(connecting, timeout=2)

    assert client.session._connect_task is None
    assert transport.close_calls == 1


@pytest.mark.asyncio
async def test_reconnecting_stop_connecting_task_propagates_caller_cancel():
    """Cancelling a task waiting in stop_connecting_task() must not swallow cancel."""
    entered_connect = asyncio.Event()
    in_cleanup = asyncio.Event()
    release_cleanup = asyncio.Event()

    class SlowCleanupTransport(_DummyAsyncTransport):
        async def connect(self) -> None:
            self.connect_calls += 1
            entered_connect.set()
            try:
                await asyncio.Future()
            except asyncio.CancelledError:
                in_cleanup.set()
                await release_cleanup.wait()
                raise

    transport = SlowCleanupTransport()
    client = Client(transport=transport)

    connecting = asyncio.create_task(client.connect_async(reconnecting=True))
    await asyncio.wait_for(entered_connect.wait(), timeout=2)

    closing = asyncio.create_task(client.close_async())
    await asyncio.wait_for(in_cleanup.wait(), timeout=2)

    closing.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(closing, timeout=2)

    # Let the cancelled connect task finish cleanup; connecting must raise
    # TransportClosed rather than hang.
    release_cleanup.set()
    with pytest.raises(TransportClosed):
        await asyncio.wait_for(connecting, timeout=2)

    assert isinstance(client.session, ReconnectingAsyncClientSession)
    assert client.session._connect_task is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "retry_connect,expected_exc",
    [
        (False, ConnectionRefusedError),
        (retry(stop=stop_after_attempt(2)), RetryError),
    ],
)
async def test_reconnecting_connect_failure_propagates(retry_connect, expected_exc):
    """If retry_connect stops retrying, connect_async propagates the error."""

    class FailingConnectTransport(_DummyAsyncTransport):
        async def connect(self) -> None:
            self.connect_calls += 1
            raise ConnectionRefusedError("backend unreachable")

    transport = FailingConnectTransport()
    client = Client(transport=transport, batch_interval=0.01)

    with pytest.raises(expected_exc):
        await asyncio.wait_for(
            client.connect_async(reconnecting=True, retry_connect=retry_connect),
            timeout=2,
        )

    assert isinstance(client.session, ReconnectingAsyncClientSession)
    assert client.session._connect_task is None
    assert client.session._batch_task.done()
    assert transport.close_calls == 1


@pytest.mark.asyncio
async def test_reconnecting_connect_cancelled_cleans_up():
    """Cancelling connect_async(reconnecting=True) cleans up task and transport."""
    entered_connect = asyncio.Event()

    class BlockingConnectTransport(_DummyAsyncTransport):
        async def connect(self) -> None:
            self.connect_calls += 1
            entered_connect.set()
            try:
                await asyncio.Future()
            except asyncio.CancelledError:
                self.events.append("connect_cancelled")
                raise

    transport = BlockingConnectTransport()
    client = Client(transport=transport, batch_interval=0.01)

    connecting = asyncio.create_task(client.connect_async(reconnecting=True))
    await asyncio.wait_for(entered_connect.wait(), timeout=2)

    connecting.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(connecting, timeout=2)

    assert transport.events == ["connect_cancelled", "close"]
    assert isinstance(client.session, ReconnectingAsyncClientSession)
    assert client.session._connect_task is None
    assert client.session._batch_task.done()


@pytest.mark.asyncio
async def test_reconnecting_connect_cancelled_with_batch_task_cancelled():
    """connect_async must not hang if the batch task is cancelled at the same time,
    as when asyncio.run or a TaskGroup cancels all the remaining tasks."""
    entered_connect = asyncio.Event()

    class BlockingConnectTransport(_DummyAsyncTransport):
        async def connect(self) -> None:
            entered_connect.set()
            await asyncio.Future()

    client = Client(transport=BlockingConnectTransport(), batch_interval=0.01)

    connecting = asyncio.create_task(client.connect_async(reconnecting=True))
    await asyncio.wait_for(entered_connect.wait(), timeout=2)

    assert isinstance(client.session, ReconnectingAsyncClientSession)
    batch_task = client.session._batch_task
    connecting.cancel()
    batch_task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(connecting, timeout=2)

    assert batch_task.cancelled()


@pytest.mark.asyncio
async def test_reconnecting_close_while_connecting_lost_cancellation():
    """close_async() must not hang if the transport connect loses the cancellation,
    as asyncio.wait_for can do on Python < 3.12 if the connection fails at the
    same time. The default retry_connect would otherwise retry forever."""
    entered_connect = asyncio.Event()

    class LosingCancelTransport(_DummyAsyncTransport):
        async def connect(self) -> None:
            self.connect_calls += 1
            entered_connect.set()
            try:
                await asyncio.Future()
            except asyncio.CancelledError:
                raise ConnectionRefusedError("connection failed")

    transport = LosingCancelTransport()
    client = Client(transport=transport)

    connecting = asyncio.create_task(client.connect_async(reconnecting=True))
    await asyncio.wait_for(entered_connect.wait(), timeout=2)

    closing = asyncio.create_task(client.close_async())
    done, _ = await asyncio.wait({closing, connecting}, timeout=2)
    assert done == {closing, connecting}, "close_async or connect_async is hanging"

    closing.result()
    with pytest.raises(TransportClosed):
        connecting.result()
    assert transport.connect_calls == 1


@pytest.mark.asyncio
async def test_reconnecting_close_after_background_reconnect_failure():
    """close_async() succeeds cleanly even if a background reconnect task failed."""

    class FailSecondConnectTransport(_DummyAsyncTransport):
        async def connect(self) -> None:
            self.connect_calls += 1
            if self.connect_calls >= 2:
                raise ConnectionRefusedError("reconnect failed")

    transport = FailSecondConnectTransport()
    client = Client(transport=transport)

    session = await asyncio.wait_for(
        client.connect_async(reconnecting=True, retry_connect=False),
        timeout=2,
    )
    assert isinstance(session, ReconnectingAsyncClientSession)
    connect_task = session._connect_task
    assert connect_task is not None

    # Trigger background reconnect, which fails with ConnectionRefusedError
    session._reconnect_request_event.set()
    while not connect_task.done():
        await asyncio.sleep(0)

    await client.close_async()
    assert session._connect_task is None
    assert transport.close_calls >= 2


@pytest.mark.asyncio
async def test_reconnecting_immediate_connect_and_restart_no_crosstalk():
    """Synchronous-completing connect() wakes without deadlock and survives restart."""
    transport = _DummyAsyncTransport()
    client = Client(transport=transport)

    session = await asyncio.wait_for(
        client.connect_async(reconnecting=True),
        timeout=2,
    )
    assert isinstance(session, ReconnectingAsyncClientSession)
    assert transport.connect_calls == 1

    # Stop and restart immediately on the same session: the previous generation's
    # connected event must not prematurely wake the new generation.
    await session.stop_connecting_task()
    gate = asyncio.Event()

    async def gated_connect() -> None:
        transport.connect_calls += 1
        await gate.wait()

    session._connect_with_retries = gated_connect  # type: ignore[method-assign]
    restarting = asyncio.create_task(session.start_connecting_task())
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    assert not restarting.done()

    gate.set()
    await asyncio.wait_for(restarting, timeout=2)
    assert transport.connect_calls == 2

    await client.close_async()


@pytest.mark.asyncio
@pytest.mark.parametrize("batch_interval", [0, 0.01, 0.3])
async def test_execute_timeout_with_batch(batch_interval):
    """execute_timeout applies to manual (batch_interval=0) and automatic batches,
    and the session can still be used afterwards.

    The batch interval is not included in the timeout, so requests should succeed
    even if the interval (0.3) is longer than the timeout (0.1)."""

    class SlowTransport(_DummyAsyncTransport):
        delay: float = 10

        async def execute_batch(self, reqs, *args, **kwargs):
            await asyncio.sleep(self.delay)
            return [ExecutionResult(data={"value": 1}) for _ in reqs]

    transport = SlowTransport()
    request = gql("{ value }")

    async with Client(
        transport=transport, execute_timeout=0.1, batch_interval=batch_interval
    ) as session:

        async def run():
            if batch_interval:
                return await asyncio.gather(
                    session.execute(request),
                    session.execute(request),
                    return_exceptions=True,
                )
            try:
                return await session.execute_batch([request, request])
            except TimeoutError as e:
                return [e, e]

        results = await asyncio.wait_for(run(), timeout=5)
        assert [type(result) for result in results] == [TimeoutError, TimeoutError]

        transport.delay = 0
        assert await run() == [{"value": 1}, {"value": 1}]


@pytest.mark.asyncio
@pytest.mark.parametrize("cancelled", [False, True])
async def test_connect_cleanup_if_not_connected(cancelled):
    """If the connection fails or is cancelled, the transport should be closed
    and the batching task should be stopped."""

    class FailingTransport(_DummyAsyncTransport):
        async def connect(self) -> None:
            await super().connect()
            if cancelled:
                await asyncio.sleep(10)
            raise ValueError("connection failed")

    transport = FailingTransport()
    client = Client(transport=transport, batch_interval=0.01)
    tasks_before = asyncio.all_tasks()

    with pytest.raises(asyncio.TimeoutError if cancelled else ValueError):
        await asyncio.wait_for(client.connect_async(), timeout=0.1)

    assert transport.events == ["connect", "close"]
    assert asyncio.all_tasks() == tasks_before


@pytest.mark.asyncio
async def test_connect_cleanup_if_cancelled_while_fetching_schema():
    class SlowTransport(_DummyAsyncTransport):
        async def execute(self, request, *args, **kwargs):
            await asyncio.sleep(10)

    transport = SlowTransport()
    client = Client(transport=transport, fetch_schema_from_transport=True)

    with pytest.raises(asyncio.TimeoutError):
        await asyncio.wait_for(client.connect_async(), timeout=0.1)

    assert transport.events == ["connect", "close"]


@pytest.mark.asyncio
@pytest.mark.parametrize("step", ["serialize", "parse"])
async def test_reconnecting_no_retry_on_local_errors(step):
    """Errors in the serialization of the variables or in the parsing of the result
    should be raised directly, without sending the request again."""

    def fail(value):
        raise ValueError("invalid money")

    schema = build_schema("""
        scalar Money
        type Query { balance: Money }
        type Mutation { pay(amount: Money): Money }
        """)
    money = schema.type_map["Money"]
    setattr(money, "serialize" if step == "serialize" else "parse_value", fail)

    class PaymentTransport(_DummyAsyncTransport):
        async def execute(self, request, *args, **kwargs):
            self.events.append("execute")
            return ExecutionResult(data={"pay": "100"})

    transport = PaymentTransport()
    client = Client(schema=schema, transport=transport, check_variables=False)
    session = await client.connect_async(reconnecting=True)

    request = GraphQLRequest(
        "mutation ($amount: Money) { pay(amount: $amount) }",
        variable_values={"amount": 100},
    )

    with pytest.raises(ValueError, match="invalid money"):
        await asyncio.wait_for(
            session.execute(
                request, serialize_variables=step == "serialize", parse_result=True
            ),
            timeout=0.5,
        )

    assert transport.events.count("execute") == (0 if step == "serialize" else 1)

    await client.close_async()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "kwargs", [{"variable_values": {"x": 1}}, {"operation_name": "test"}]
)
async def test_removed_execute_arguments(kwargs):
    """The removed arguments should not be silently ignored"""

    class UnusedTransport(Transport):
        def execute(self, request, **kwargs):
            raise AssertionError("not reached")  # pragma: no cover

    query = gql("query test($x: Int) { a(x: $x) }")
    match = f"The {next(iter(kwargs))} argument .* has been removed"

    with Client(transport=UnusedTransport(), batch_interval=0.01) as sync_session:
        with pytest.raises(TypeError, match=match):
            sync_session.execute(query, **kwargs)

    schema = build_schema("type Query { a(x: Int): Int }")

    async with Client(schema=schema) as session:
        with pytest.raises(TypeError, match=match):
            await session.execute(query, **kwargs)

        with pytest.raises(TypeError, match=match):
            async for _ in session.subscribe(query, **kwargs):
                pass  # pragma: no cover


@pytest.mark.asyncio
async def test_execute_requires_a_graphql_request():
    """A DocumentNode or a string should be converted to a GraphQLRequest"""

    class UnusedTransport(Transport):
        def execute(self, request, **kwargs):
            raise AssertionError("not reached")  # pragma: no cover

    schema = build_schema("type Query { a: Int }")

    for request in (parse("{ a }"), "{ a }"):
        match = f"should be a GraphQLRequest object, not {type(request).__name__}"

        with Client(transport=UnusedTransport()) as sync_session:
            with pytest.raises(TypeError, match=match):
                sync_session.execute(request)  # type: ignore

        async with Client(schema=schema) as session:
            with pytest.raises(TypeError, match=match):
                await session.execute(request)  # type: ignore

            with pytest.raises(TypeError, match=match):
                async for _ in session.subscribe(request):  # type: ignore
                    pass  # pragma: no cover
