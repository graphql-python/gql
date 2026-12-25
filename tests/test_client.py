import os
from contextlib import suppress
from typing import Any
from unittest import mock

import pytest
from graphql import ExecutionResult, GraphQLError, build_ast_schema, build_schema, parse

from gql import Client, GraphQLRequest, gql
from gql.transport import Transport
from gql.transport.exceptions import TransportQueryError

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

    with pytest.raises(GraphQLError, match=r"Variable '\$skip'.*was not provided"):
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

    with pytest.raises(GraphQLError, match=r"Variable '\$skip'.*must not be null"):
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

    with pytest.raises(GraphQLError, match=r"Variable '\$skip'.*was not provided"):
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

    with pytest.raises(GraphQLError, match=r"Variable '\$skip'.*was not provided"):
        client.execute(request)
    transport.execute.assert_not_called()


def test_required_variable_check_without_selected_operation(client_with_mock_transport):
    client, transport = client_with_mock_transport
    request = gql("""
        query First($skip: Int!) { value(skip: $skip) }
        query Second { value(skip: 1) }
        """)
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

    import asyncio

    await asyncio.sleep(1)
