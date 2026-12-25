import asyncio
import logging
import time
import warnings
from concurrent.futures import Future
from queue import Queue
from threading import Event, Thread
from typing import (
    Any,
    AsyncGenerator,
    Callable,
    Dict,
    Generator,
    List,
    Literal,
    NoReturn,
    Optional,
    Tuple,
    TypeVar,
    Union,
    cast,
    overload,
)

from anyio import fail_after
from graphql import (
    ExecutionResult,
    GraphQLError,
    GraphQLSchema,
    IntrospectionQuery,
    build_ast_schema,
    get_operation_ast,
    parse,
    validate,
)
from graphql.execution.values import get_variable_values
from tenacity import (
    retry,
    retry_if_exception_type,
    retry_unless_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from .graphql_request import GraphQLRequest, support_deprecated_request
from .transport.async_transport import AsyncTransport
from .transport.exceptions import (
    TransportClosed,
    TransportConnectionFailed,
    TransportQueryError,
)
from .transport.local_schema import LocalSchemaTransport
from .transport.transport import Transport
from .utilities import build_client_schema, get_introspection_query_ast
from .utilities import parse_result as parse_result_fn
from .utils import str_first_element

log = logging.getLogger(__name__)


class Client:
    """The Client class is the main entrypoint to execute GraphQL requests
    on a GQL transport.

    It can take sync or async transports as argument and can either execute
    and subscribe to requests itself with the
    :func:`execute <gql.client.Client.execute>` and
    :func:`subscribe <gql.client.Client.subscribe>` methods
    OR can be used to get a sync or async session depending on the
    transport type.

    To connect to an :ref:`async transport <async_transports>` and get an
    :class:`async session <gql.client.AsyncClientSession>`,
    use :code:`async with client as session:`

    To connect to a :ref:`sync transport <sync_transports>` and get a
    :class:`sync session <gql.client.SyncClientSession>`,
    use :code:`with client as session:`
    """

    def __init__(
        self,
        *,
        schema: Optional[Union[str, GraphQLSchema]] = None,
        introspection: Optional[IntrospectionQuery] = None,
        transport: Optional[Union[Transport, AsyncTransport]] = None,
        fetch_schema_from_transport: bool = False,
        introspection_args: Optional[Dict] = None,
        execute_timeout: Optional[Union[int, float]] = 10,
        serialize_variables: bool = False,
        parse_results: bool = False,
        batch_interval: float = 0,
        batch_max: int = 10,
        check_variables: bool = True,
    ):
        """Initialize the client with the given parameters.

        :param schema: an optional GraphQL Schema for local validation
                See :ref:`schema_validation`
        :param transport: The provided :ref:`transport <Transports>`.
        :param fetch_schema_from_transport: Boolean to indicate that if we want to fetch
                the schema from the transport using an introspection query.
        :param introspection_args: arguments passed to the
                :meth:`gql.utilities.get_introspection_query_ast` method.
        :param execute_timeout: The maximum time in seconds for the execution of a
                request, or of a batch of requests, before a TimeoutError is raised.
                Only used for async transports.
                Passing None results in waiting forever for a response.
        :param serialize_variables: whether the variable values should be
            serialized. Used for custom scalars and/or enums. Default: False.
        :param parse_results: Whether gql will try to parse the serialized output
                sent by the backend. Can be used to deserialize custom scalars or enums.
        :param batch_interval: Time to wait in seconds for batching requests together.
                Batching is disabled (by default) if 0.
        :param batch_max: Maximum number of requests in a single batch.
        :param check_variables: With a schema, check the variable values of the
            selected operation before sending the request (enabled by default).
            See :meth:`validate_request`.
        """

        if introspection:
            assert (
                not schema
            ), "Cannot provide introspection and schema at the same time."
            schema = build_client_schema(introspection)

        if isinstance(schema, str):
            type_def_ast = parse(schema)
            schema = build_ast_schema(type_def_ast)

        if transport and fetch_schema_from_transport:
            assert (
                not schema
            ), "Cannot fetch the schema from transport if is already provided."

            assert not type(transport).__name__ == "AppSyncWebsocketsTransport", (
                "fetch_schema_from_transport=True is not allowed "
                "for AppSyncWebsocketsTransport "
                "because only subscriptions are allowed on the realtime endpoint."
            )

        if schema and not transport:
            transport = LocalSchemaTransport(schema)

        # GraphQL schema
        self.schema: Optional[GraphQLSchema] = schema

        # Answer of the introspection query
        self.introspection: Optional[IntrospectionQuery] = introspection

        # GraphQL transport chosen
        assert (
            transport is not None
        ), "You need to provide either a transport or a schema to the Client."
        self.transport: Union[Transport, AsyncTransport] = transport

        # Flag to indicate that we need to fetch the schema from the transport
        # On async transports, we fetch the schema before executing the first query
        self.fetch_schema_from_transport: bool = fetch_schema_from_transport
        self.introspection_args = (
            {} if introspection_args is None else introspection_args
        )

        # Enforced timeout of the execute function (only for async transports)
        self.execute_timeout = execute_timeout

        self.serialize_variables = serialize_variables
        self.parse_results = parse_results
        self.batch_interval = batch_interval
        self.batch_max = batch_max
        self.check_variables = check_variables

    @property
    def batching_enabled(self) -> bool:
        return self.batch_interval != 0

    def validate(self, request: GraphQLRequest) -> None:
        """:meta private:"""
        warnings.warn(
            "Client.validate is deprecated. "
            "Please use Client.validate_request instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        self.validate_request(request)

    def validate_request(self, request: GraphQLRequest) -> None:
        """Validate a request locally using the schema of the client.

        With :code:`check_variables=True`, also check the variable values of the
        selected operation: required variables must be provided and not null,
        the values must match the types of the variables, and all the provided
        variables must be defined by the operation.

        The variable values are checked as provided, before their conversion to JSON,
        so custom scalars and enums should already be serialized.

        :param request: the GraphQL request to validate
        :raises GraphQLError: if the request is not valid
        """
        self._validate_document(request)

        if self.check_variables:
            self._check_undefined_variables(request)
            self._check_variable_values(request)

    def _validate_document(self, request: GraphQLRequest) -> None:
        assert (
            self.schema
        ), "Cannot validate the document locally, you need to pass a schema."

        validation_errors = validate(self.schema, request.document)
        if validation_errors:
            raise validation_errors[0]

    def _check_undefined_variables(self, request: GraphQLRequest) -> None:
        """Raise an error if a provided variable is not defined by the operation.

        Needs to be done before the serialization of the variable values,
        which ignores those variables."""
        if not request.variable_values:
            return

        operation = get_operation_ast(request.document, request.operation_name)
        if operation is None:
            return

        defined = {
            definition.variable.name.value
            for definition in operation.variable_definitions or ()
        }
        for name in request.variable_values:
            if name not in defined:
                raise GraphQLError(
                    f"Variable '${name}' was provided "
                    "but is not defined by the operation."
                )

    def _check_variable_values(self, request: GraphQLRequest) -> None:
        """Check the variable values of the selected operation, as a server would.

        Needs to be done after the serialization of the variable values."""
        assert self.schema is not None

        operation = get_operation_ast(request.document, request.operation_name)
        if operation is None:
            return

        result = get_variable_values(
            self.schema,
            operation.variable_definitions or (),
            request.variable_values or {},
        )
        if isinstance(result, list):
            raise result[0]

    def _prepare_request(
        self,
        request: GraphQLRequest,
        serialize_variables: Optional[bool],
        validate_document: bool = True,
    ) -> GraphQLRequest:
        """Validate the request and serialize its variable values if requested.

        :param request: the GraphQL request
        :param serialize_variables: whether the variable values should be
            serialized. If None, use the serialize_variables argument of the client.
        :param validate_document: whether the request should be validated
        :returns: the request with serialized variable values if requested
        """
        assert self.schema is not None

        check_variables = validate_document and self.check_variables

        if validate_document:
            self._validate_document(request)

        if check_variables:
            self._check_undefined_variables(request)

        # Serialize variable values for custom scalars and enums if requested
        if request.variable_values:
            if serialize_variables or (
                serialize_variables is None and self.serialize_variables
            ):
                request = request.serialize_variable_values(self.schema)

        if check_variables:
            self._check_variable_values(request)

        return request

    def _build_schema_from_introspection(
        self, execution_result: ExecutionResult
    ) -> None:
        if execution_result.errors:
            raise TransportQueryError(
                (
                    "Error while fetching schema: "
                    f"{str_first_element(execution_result.errors)}\n"
                    "If you don't need the schema, you can try with: "
                    '"fetch_schema_from_transport=False"'
                ),
                errors=execution_result.errors,
                data=execution_result.data,
                extensions=execution_result.extensions,
            )

        self.introspection = cast(IntrospectionQuery, execution_result.data)
        self.schema = build_client_schema(self.introspection)

    @staticmethod
    def _get_event_loop() -> asyncio.AbstractEventLoop:
        """Get the current asyncio event loop.

        Or create a new event loop if there isn't one (in a new Thread).
        """
        try:
            with warnings.catch_warnings():
                warnings.filterwarnings(
                    "ignore", message="There is no current event loop"
                )
                loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

        return loop

    @overload
    def execute_sync(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: Literal[False] = ...,
        **kwargs: Any,
    ) -> Dict[str, Any]: ...  # pragma: no cover

    @overload
    def execute_sync(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: Literal[True],
        **kwargs: Any,
    ) -> ExecutionResult: ...  # pragma: no cover

    @overload
    def execute_sync(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: bool,
        **kwargs: Any,
    ) -> Union[Dict[str, Any], ExecutionResult]: ...  # pragma: no cover

    def execute_sync(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: bool = False,
        **kwargs: Any,
    ) -> Union[Dict[str, Any], ExecutionResult]:
        """:meta private:"""
        with self as session:
            return session.execute(
                request,
                serialize_variables=serialize_variables,
                parse_result=parse_result,
                get_execution_result=get_execution_result,
                **kwargs,
            )

    @overload
    def execute_batch_sync(
        self,
        requests: List[GraphQLRequest],
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: Literal[False] = ...,
        **kwargs: Any,
    ) -> List[Dict[str, Any]]: ...  # pragma: no cover

    @overload
    def execute_batch_sync(
        self,
        requests: List[GraphQLRequest],
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: Literal[True],
        **kwargs: Any,
    ) -> List[ExecutionResult]: ...  # pragma: no cover

    @overload
    def execute_batch_sync(
        self,
        requests: List[GraphQLRequest],
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: bool,
        **kwargs: Any,
    ) -> Union[List[Dict[str, Any]], List[ExecutionResult]]: ...  # pragma: no cover

    def execute_batch_sync(
        self,
        requests: List[GraphQLRequest],
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: bool = False,
        **kwargs: Any,
    ) -> Union[List[Dict[str, Any]], List[ExecutionResult]]:
        """:meta private:"""
        with self as session:
            return session.execute_batch(
                requests,
                serialize_variables=serialize_variables,
                parse_result=parse_result,
                get_execution_result=get_execution_result,
                **kwargs,
            )

    @overload
    async def execute_async(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: Literal[False] = ...,
        **kwargs: Any,
    ) -> Dict[str, Any]: ...  # pragma: no cover

    @overload
    async def execute_async(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: Literal[True],
        **kwargs: Any,
    ) -> ExecutionResult: ...  # pragma: no cover

    @overload
    async def execute_async(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: bool,
        **kwargs: Any,
    ) -> Union[Dict[str, Any], ExecutionResult]: ...  # pragma: no cover

    async def execute_async(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: bool = False,
        **kwargs: Any,
    ) -> Union[Dict[str, Any], ExecutionResult]:
        """:meta private:"""
        async with self as session:
            return await session.execute(
                request,
                serialize_variables=serialize_variables,
                parse_result=parse_result,
                get_execution_result=get_execution_result,
                **kwargs,
            )

    @overload
    async def execute_batch_async(
        self,
        requests: List[GraphQLRequest],
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: Literal[False] = ...,
        **kwargs: Any,
    ) -> List[Dict[str, Any]]: ...  # pragma: no cover

    @overload
    async def execute_batch_async(
        self,
        requests: List[GraphQLRequest],
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: Literal[True],
        **kwargs: Any,
    ) -> List[ExecutionResult]: ...  # pragma: no cover

    @overload
    async def execute_batch_async(
        self,
        requests: List[GraphQLRequest],
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: bool,
        **kwargs: Any,
    ) -> Union[List[Dict[str, Any]], List[ExecutionResult]]: ...  # pragma: no cover

    async def execute_batch_async(
        self,
        requests: List[GraphQLRequest],
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: bool = False,
        **kwargs: Any,
    ) -> Union[List[Dict[str, Any]], List[ExecutionResult]]:
        """:meta private:"""
        async with self as session:
            return await session.execute_batch(
                requests,
                serialize_variables=serialize_variables,
                parse_result=parse_result,
                get_execution_result=get_execution_result,
                **kwargs,
            )

    @overload
    def execute(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: Literal[False] = ...,
        **kwargs: Any,
    ) -> Dict[str, Any]: ...  # pragma: no cover

    @overload
    def execute(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: Literal[True],
        **kwargs: Any,
    ) -> ExecutionResult: ...  # pragma: no cover

    @overload
    def execute(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: bool,
        **kwargs: Any,
    ) -> Union[Dict[str, Any], ExecutionResult]: ...  # pragma: no cover

    def execute(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: bool = False,
        **kwargs: Any,
    ) -> Union[Dict[str, Any], ExecutionResult]:
        """Execute the provided request against the remote server using
        the transport provided during init.

        This function **WILL BLOCK** until the result is received from the server.

        Either the transport is sync and we execute the query synchronously directly
        OR the transport is async and we execute the query in the asyncio loop
        (blocking here until answer).

        This method will:

         - connect using the transport to get a session
         - execute the GraphQL request on the transport session
         - close the session and close the connection to the server

         If you have multiple requests to send, it is better to get your own session
         and execute the requests in your session.

         The extra arguments passed in the method will be passed to the transport
         execute method.
        """

        if isinstance(self.transport, AsyncTransport):
            loop = self._get_event_loop()

            assert not loop.is_running(), (
                "Cannot run client.execute(query) if an asyncio loop is running."
                " Use 'await client.execute_async(query)' instead."
            )

            data = loop.run_until_complete(
                self.execute_async(
                    request,
                    serialize_variables=serialize_variables,
                    parse_result=parse_result,
                    get_execution_result=get_execution_result,
                    **kwargs,
                )
            )

            return data

        else:  # Sync transports
            return self.execute_sync(
                request,
                serialize_variables=serialize_variables,
                parse_result=parse_result,
                get_execution_result=get_execution_result,
                **kwargs,
            )

    @overload
    def execute_batch(
        self,
        requests: List[GraphQLRequest],
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: Literal[False] = ...,
        **kwargs: Any,
    ) -> List[Dict[str, Any]]: ...  # pragma: no cover

    @overload
    def execute_batch(
        self,
        requests: List[GraphQLRequest],
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: Literal[True],
        **kwargs: Any,
    ) -> List[ExecutionResult]: ...  # pragma: no cover

    @overload
    def execute_batch(
        self,
        requests: List[GraphQLRequest],
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: bool,
        **kwargs: Any,
    ) -> Union[List[Dict[str, Any]], List[ExecutionResult]]: ...  # pragma: no cover

    def execute_batch(
        self,
        requests: List[GraphQLRequest],
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: bool = False,
        **kwargs: Any,
    ) -> Union[List[Dict[str, Any]], List[ExecutionResult]]:
        """Execute multiple GraphQL requests in a batch against the remote server using
        the transport provided during init.

        This function **WILL BLOCK** until the result is received from the server.

        Either the transport is sync and we execute the query synchronously directly
        OR the transport is async and we execute the query in the asyncio loop
        (blocking here until answer).

        This method will:

         - connect using the transport to get a session
         - execute the GraphQL requests on the transport session
         - close the session and close the connection to the server

         If you want to perform multiple executions, it is better to use
         the context manager to keep a session active.

         The extra arguments passed in the method will be passed to the transport
         execute method.
        """

        if isinstance(self.transport, AsyncTransport):
            loop = self._get_event_loop()

            assert not loop.is_running(), (
                "Cannot run client.execute_batch(query) if an asyncio loop is running."
                " Use 'await client.execute_batch(query)' instead."
            )

            data = loop.run_until_complete(
                self.execute_batch_async(
                    requests,
                    serialize_variables=serialize_variables,
                    parse_result=parse_result,
                    get_execution_result=get_execution_result,
                    **kwargs,
                )
            )

            return data

        else:  # Sync transports
            return self.execute_batch_sync(
                requests,
                serialize_variables=serialize_variables,
                parse_result=parse_result,
                get_execution_result=get_execution_result,
                **kwargs,
            )

    @overload
    def subscribe_async(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: Literal[False] = ...,
        **kwargs: Any,
    ) -> AsyncGenerator[Dict[str, Any], None]: ...  # pragma: no cover

    @overload
    def subscribe_async(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: Literal[True],
        **kwargs: Any,
    ) -> AsyncGenerator[ExecutionResult, None]: ...  # pragma: no cover

    @overload
    def subscribe_async(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: bool,
        **kwargs: Any,
    ) -> Union[
        AsyncGenerator[Dict[str, Any], None], AsyncGenerator[ExecutionResult, None]
    ]: ...  # pragma: no cover

    async def subscribe_async(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: bool = False,
        **kwargs: Any,
    ) -> Union[
        AsyncGenerator[Dict[str, Any], None], AsyncGenerator[ExecutionResult, None]
    ]:
        """:meta private:"""
        async with self as session:
            generator = session.subscribe(
                request,
                serialize_variables=serialize_variables,
                parse_result=parse_result,
                get_execution_result=get_execution_result,
                **kwargs,
            )

            async for result in generator:
                yield result

    @overload
    def subscribe(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: Literal[False] = ...,
        **kwargs: Any,
    ) -> Generator[Dict[str, Any], None, None]: ...  # pragma: no cover

    @overload
    def subscribe(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: Literal[True],
        **kwargs: Any,
    ) -> Generator[ExecutionResult, None, None]: ...  # pragma: no cover

    @overload
    def subscribe(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: bool,
        **kwargs: Any,
    ) -> Union[
        Generator[Dict[str, Any], None, None], Generator[ExecutionResult, None, None]
    ]: ...  # pragma: no cover

    def subscribe(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: bool = False,
        **kwargs: Any,
    ) -> Union[
        Generator[Dict[str, Any], None, None], Generator[ExecutionResult, None, None]
    ]:
        """Execute a GraphQL subscription with a python generator.

        We need an async transport for this functionality.
        """

        loop = self._get_event_loop()

        assert not loop.is_running(), (
            "Cannot run client.subscribe(query) if an asyncio loop is running."
            " Use 'await client.subscribe_async(query)' instead."
        )

        async_generator: Union[
            AsyncGenerator[Dict[str, Any], None], AsyncGenerator[ExecutionResult, None]
        ] = self.subscribe_async(
            request,
            serialize_variables=serialize_variables,
            parse_result=parse_result,
            get_execution_result=get_execution_result,
            **kwargs,
        )

        try:
            while True:
                # Note: we need to create a task here in order to be able to close
                # the async generator properly on python 3.8
                # See https://bugs.python.org/issue38559
                generator_task = asyncio.ensure_future(
                    async_generator.__anext__(), loop=loop
                )
                result = loop.run_until_complete(generator_task)
                assert isinstance(result, (dict, ExecutionResult))
                yield result

        except StopAsyncIteration:
            pass

        except (KeyboardInterrupt, Exception, GeneratorExit):
            # Graceful shutdown
            asyncio.ensure_future(async_generator.aclose(), loop=loop)

            generator_task.cancel()

            loop.run_until_complete(loop.shutdown_asyncgens())

            # Then reraise the exception
            raise

    async def connect_async(
        self, reconnecting: bool = False, **kwargs: Any
    ) -> "AsyncClientSession":
        r"""Connect asynchronously with the underlying async transport to
        produce a session.

        That session will be a permanent auto-reconnecting session
        if :code:`reconnecting=True`.

        If you call this method, you should call the
        :meth:`close_async <gql.client.Client.close_async>` method
        for cleanup.

        :param reconnecting: if True, create a permanent reconnecting session
        :param \**kwargs: additional arguments for the
            :meth:`ReconnectingAsyncClientSession init method
            <gql.client.ReconnectingAsyncClientSession.__init__>`.
        """

        assert isinstance(
            self.transport, AsyncTransport
        ), "Only a transport of type AsyncTransport can be used asynchronously"

        self.session: Union[AsyncClientSession, SyncClientSession]

        if reconnecting:
            self.session = ReconnectingAsyncClientSession(client=self, **kwargs)
        else:
            self.session = AsyncClientSession(client=self)

        await self.session.connect()

        # Get schema from transport if needed
        try:
            if self.fetch_schema_from_transport and not self.schema:
                await self.session.fetch_schema()
        except (Exception, asyncio.CancelledError):
            # we don't know what type of exception is thrown here because it
            # depends on the underlying transport; we just make sure that the
            # transport is closed and re-raise the exception
            await self.session.close()
            raise

        return self.session

    async def close_async(self) -> None:
        """Close the async transport and stop the optional reconnecting task."""
        assert isinstance(self.session, AsyncClientSession)

        await self.session.close()

    async def __aenter__(self) -> "AsyncClientSession":
        return await self.connect_async()

    async def __aexit__(self, *args: Any) -> None:
        await self.close_async()

    def connect_sync(self) -> "SyncClientSession":
        r"""Connect synchronously with the underlying sync transport to
        produce a session.

        If you call this method, you should call the
        :meth:`close_sync <gql.client.Client.close_sync>` method
        for cleanup.
        """

        assert not isinstance(self.transport, AsyncTransport), (
            "Only a sync transport can be used."
            " Use 'async with Client(...) as session:' instead"
        )

        if not hasattr(self, "session"):
            self.session = SyncClientSession(client=self)

        assert isinstance(self.session, SyncClientSession)

        self.session.connect()

        # Get schema from transport if needed
        try:
            if self.fetch_schema_from_transport and not self.schema:
                self.session.fetch_schema()
        except Exception:
            # we don't know what type of exception is thrown here because it
            # depends on the underlying transport; we just make sure that the
            # transport is closed and re-raise the exception
            self.session.close()
            raise

        return self.session

    def close_sync(self) -> None:
        """Close the sync session and the sync transport.

        If batching is enabled, this will block until the remaining queries in the
        batching queue have been processed.
        """
        assert isinstance(self.session, SyncClientSession)

        self.session.close()

    def __enter__(self) -> "SyncClientSession":
        return self.connect_sync()

    def __exit__(self, *args: Any) -> None:
        self.close_sync()


class SyncClientSession:
    """An instance of this class is created when using :code:`with` on the client.

    It contains the sync method execute to send queries
    on a sync transport using the same session.
    """

    def __init__(self, client: Client):
        """:param client: the :class:`client <gql.client.Client>` used"""
        self.client = client

    def _execute(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        **kwargs: Any,
    ) -> ExecutionResult:
        """Execute the provided request synchronously using
        the sync transport, returning an ExecutionResult object.

        :param request: GraphQL request as a
                        :class:`GraphQLRequest <gql.GraphQLRequest>` object.
        :param serialize_variables: whether the variable values should be
            serialized. Used for custom scalars and/or enums.
            By default use the serialize_variables argument of the client.
        :param parse_result: Whether gql will deserialize the result.
            By default use the parse_results argument of the client.

        The extra arguments are passed to the transport execute method."""

        # Still supporting for now old method of providing
        # variable_values and operation_name
        request = support_deprecated_request(request, kwargs)

        # Validate request
        if self.client.schema:
            request = self.client._prepare_request(request, serialize_variables)

        if self.client.batching_enabled:
            future_result = self._execute_future(request)
            result = future_result.result()

        else:
            result = self.transport.execute(
                request,
                **kwargs,
            )

        # Unserialize the result if requested
        if self.client.schema:
            if parse_result or (parse_result is None and self.client.parse_results):
                result.data = parse_result_fn(
                    self.client.schema,
                    request.document,
                    result.data,
                    operation_name=request.operation_name,
                )

        return result

    @overload
    def execute(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: Literal[False] = ...,
        **kwargs: Any,
    ) -> Dict[str, Any]: ...  # pragma: no cover

    @overload
    def execute(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: Literal[True],
        **kwargs: Any,
    ) -> ExecutionResult: ...  # pragma: no cover

    @overload
    def execute(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: bool,
        **kwargs: Any,
    ) -> Union[Dict[str, Any], ExecutionResult]: ...  # pragma: no cover

    def execute(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: bool = False,
        **kwargs: Any,
    ) -> Union[Dict[str, Any], ExecutionResult]:
        """Execute the provided request synchronously using
        the sync transport.

        Raises a TransportQueryError if an error has been returned in
            the ExecutionResult.

        :param request: GraphQL query as :class:`GraphQLRequest <gql.GraphQLRequest>`.
        :param serialize_variables: whether the variable values should be
            serialized. Used for custom scalars and/or enums.
            By default use the serialize_variables argument of the client.
        :param parse_result: Whether gql will deserialize the result.
            By default use the parse_results argument of the client.
        :param get_execution_result: return the full ExecutionResult instance instead of
            only the "data" field. Necessary if you want to get the "extensions" field.

        The extra arguments are passed to the transport execute method."""

        # Validate and execute on the transport
        result = self._execute(
            request,
            serialize_variables=serialize_variables,
            parse_result=parse_result,
            **kwargs,
        )

        # Raise an error if an error is returned in the ExecutionResult object
        if result.errors:
            raise TransportQueryError(
                str_first_element(result.errors),
                errors=result.errors,
                data=result.data,
                extensions=result.extensions,
            )

        assert (
            result.data is not None
        ), "Transport returned an ExecutionResult without data or errors"

        if get_execution_result:
            return result

        return result.data

    def _execute_batch(
        self,
        requests: List[GraphQLRequest],
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        validate_document: Optional[bool] = True,
        **kwargs: Any,
    ) -> List[ExecutionResult]:
        """Execute multiple GraphQL requests in a batch, using
        the sync transport, returning a list of ExecutionResult objects.

        :param requests: List of requests that will be executed.
        :param serialize_variables: whether the variable values should be
            serialized. Used for custom scalars and/or enums.
            By default use the serialize_variables argument of the client.
        :param parse_result: Whether gql will deserialize the result.
            By default use the parse_results argument of the client.
        :param validate_document: Whether we still need to validate the document.

        The extra arguments are passed to the transport execute method."""

        # Validate requests
        if self.client.schema:
            requests = [
                self.client._prepare_request(
                    req,
                    serialize_variables,
                    validate_document=bool(validate_document),
                )
                for req in requests
            ]

        results = self.transport.execute_batch(requests, **kwargs)

        # Unserialize the result if requested
        if self.client.schema:
            if parse_result or (parse_result is None and self.client.parse_results):
                for req, result in zip(requests, results):
                    result.data = parse_result_fn(
                        self.client.schema,
                        req.document,
                        result.data,
                        operation_name=req.operation_name,
                    )

        return results

    @overload
    def execute_batch(
        self,
        requests: List[GraphQLRequest],
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: Literal[False] = ...,
        **kwargs: Any,
    ) -> List[Dict[str, Any]]: ...  # pragma: no cover

    @overload
    def execute_batch(
        self,
        requests: List[GraphQLRequest],
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: Literal[True],
        **kwargs: Any,
    ) -> List[ExecutionResult]: ...  # pragma: no cover

    @overload
    def execute_batch(
        self,
        requests: List[GraphQLRequest],
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: bool,
        **kwargs: Any,
    ) -> Union[List[Dict[str, Any]], List[ExecutionResult]]: ...  # pragma: no cover

    def execute_batch(
        self,
        requests: List[GraphQLRequest],
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: bool = False,
        **kwargs: Any,
    ) -> Union[List[Dict[str, Any]], List[ExecutionResult]]:
        """Execute multiple GraphQL requests in a batch, using
        the sync transport. This method sends the requests to the server all at once.

        Raises a TransportQueryError if an error has been returned in any
          ExecutionResult.

        :param requests: List of requests that will be executed.
        :param serialize_variables: whether the variable values should be
            serialized. Used for custom scalars and/or enums.
            By default use the serialize_variables argument of the client.
        :param parse_result: Whether gql will deserialize the result.
            By default use the parse_results argument of the client.
        :param get_execution_result: return the full ExecutionResult instance instead of
            only the "data" field. Necessary if you want to get the "extensions" field.

        The extra arguments are passed to the transport execute method."""

        # Validate and execute on the transport
        results = self._execute_batch(
            requests,
            serialize_variables=serialize_variables,
            parse_result=parse_result,
            **kwargs,
        )

        for result in results:
            # Raise an error if an error is returned in the ExecutionResult object
            if result.errors:
                raise TransportQueryError(
                    str_first_element(result.errors),
                    errors=result.errors,
                    data=result.data,
                    extensions=result.extensions,
                )

            assert (
                result.data is not None
            ), "Transport returned an ExecutionResult without data or errors"

        if get_execution_result:
            return results

        return cast(List[Dict[str, Any]], [result.data for result in results])

    def _batch_loop(self) -> None:
        """main loop of the thread used to wait for requests
        to execute them in a batch"""

        stop_loop = False

        while not stop_loop:

            # First wait for a first request in from the batch queue
            requests_and_futures: List[Tuple[GraphQLRequest, Future]] = []
            request_and_future: Tuple[GraphQLRequest, Future] = self.batch_queue.get()
            if request_and_future is None:
                break
            requests_and_futures.append(request_and_future)

            # Then wait the requested batch interval except if we already
            # have the maximum number of requests in the queue
            if self.batch_queue.qsize() < self.client.batch_max - 1:
                time.sleep(self.client.batch_interval)

            # Then get the requests which had been made during that wait interval
            for _ in range(self.client.batch_max - 1):
                if self.batch_queue.empty():
                    break
                request_and_future = self.batch_queue.get()
                if request_and_future is None:
                    stop_loop = True
                    break
                requests_and_futures.append(request_and_future)

            requests = [request for request, _ in requests_and_futures]
            futures = [future for _, future in requests_and_futures]

            # Manually execute the requests in a batch
            try:
                results: List[ExecutionResult] = self._execute_batch(
                    requests,
                    serialize_variables=False,  # already done
                    parse_result=False,
                    validate_document=False,
                )
            except Exception as exc:
                for future in futures:
                    future.set_exception(exc)
                continue

            # Fill in the future results
            for result, future in zip(results, futures):
                future.set_result(result)

        # Indicate that the Thread has stopped
        self._batch_thread_stopped_event.set()

    def _execute_future(
        self,
        request: GraphQLRequest,
    ) -> Future:
        """If batching is enabled, this method will put a request in the batching queue
        instead of executing it directly so that the requests could be put in a batch.
        """

        assert hasattr(self, "batch_queue"), "Batching is not enabled"
        assert not self._batch_thread_stop_requested, "Batching thread has been stopped"

        future: Future = Future()
        self.batch_queue.put((request, future))

        return future

    def connect(self) -> None:
        """Connect the transport and initialize the batch threading loop if batching
        is enabled."""

        if self.client.batching_enabled:
            self.batch_queue: Queue = Queue()
            self._batch_thread_stop_requested = False
            self._batch_thread_stopped_event = Event()
            self._batch_thread = Thread(target=self._batch_loop, daemon=True)
            self._batch_thread.start()

        self.transport.connect()

    def close(self) -> None:
        """Close the transport and cleanup the batching thread if batching is enabled.

        Will wait until all the remaining requests in the batch processing queue
        have been executed.
        """
        if hasattr(self, "_batch_thread_stopped_event"):
            # Send a None in the queue to indicate that the batching Thread must stop
            # after having processed the remaining requests in the queue
            self._batch_thread_stop_requested = True
            self.batch_queue.put(None)

            # Wait for the Thread to stop
            self._batch_thread_stopped_event.wait()

        self.transport.close()

    def fetch_schema(self) -> None:
        """Fetch the GraphQL schema explicitly using introspection.

        Don't use this function and instead set the fetch_schema_from_transport
        attribute to True"""
        introspection_query = get_introspection_query_ast(
            **self.client.introspection_args
        )
        execution_result = self.transport.execute(GraphQLRequest(introspection_query))

        self.client._build_schema_from_introspection(execution_result)

    @property
    def transport(self) -> Transport:
        assert isinstance(self.client.transport, Transport)
        return self.client.transport


class AsyncClientSession:
    """An instance of this class is created when using :code:`async with` on a
    :class:`client <gql.client.Client>`.

    It contains the async methods (execute, subscribe) to send queries
    on an async transport using the same session.
    """

    def __init__(self, client: Client):
        """:param client: the :class:`client <gql.client.Client>` used"""
        self.client = client

    async def _subscribe(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        **kwargs: Any,
    ) -> AsyncGenerator[ExecutionResult, None]:
        """Coroutine to subscribe asynchronously to the provided request
        asynchronously using the async transport,
        returning an async generator producing ExecutionResult objects.

        * Validate the query with the schema if provided.
        * Serialize the variable_values if requested.

        :param request: GraphQL request as a
                        :class:`GraphQLRequest <gql.GraphQLRequest>` object.
        :param serialize_variables: whether the variable values should be
            serialized. Used for custom scalars and/or enums.
            By default use the serialize_variables argument of the client.
        :param parse_result: Whether gql will deserialize the result.
            By default use the parse_results argument of the client.

        The extra arguments are passed to the transport subscribe method."""

        # Still supporting for now old method of providing
        # variable_values and operation_name
        request = support_deprecated_request(request, kwargs)

        # Validate request
        if self.client.schema:
            request = self.client._prepare_request(request, serialize_variables)

        # Subscribe to the transport
        inner_generator: AsyncGenerator[ExecutionResult, None] = (
            self.transport.subscribe(
                request,
                **kwargs,
            )
        )

        # Keep a reference to the inner generator
        # This is only used for the tests to simulate a KeyboardInterrupt event
        self._generator = inner_generator

        try:
            async for result in inner_generator:
                if self.client.schema:
                    if parse_result or (
                        parse_result is None and self.client.parse_results
                    ):
                        result.data = parse_result_fn(
                            self.client.schema,
                            request.document,
                            result.data,
                            operation_name=request.operation_name,
                        )

                yield result

        finally:
            await inner_generator.aclose()

    @overload
    def subscribe(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: Literal[False] = ...,
        **kwargs: Any,
    ) -> AsyncGenerator[Dict[str, Any], None]: ...  # pragma: no cover

    @overload
    def subscribe(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: Literal[True],
        **kwargs: Any,
    ) -> AsyncGenerator[ExecutionResult, None]: ...  # pragma: no cover

    @overload
    def subscribe(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: bool,
        **kwargs: Any,
    ) -> Union[
        AsyncGenerator[Dict[str, Any], None], AsyncGenerator[ExecutionResult, None]
    ]: ...  # pragma: no cover

    async def subscribe(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: bool = False,
        **kwargs: Any,
    ) -> Union[
        AsyncGenerator[Dict[str, Any], None], AsyncGenerator[ExecutionResult, None]
    ]:
        """Coroutine to subscribe asynchronously to the provided request
        asynchronously using the async transport.

        Raises a TransportQueryError if an error has been returned in
            the ExecutionResult.

        :param request: GraphQL query as :class:`GraphQLRequest <gql.GraphQLRequest>`.
        :param serialize_variables: whether the variable values should be
            serialized. Used for custom scalars and/or enums.
            By default use the serialize_variables argument of the client.
        :param parse_result: Whether gql will deserialize the result.
            By default use the parse_results argument of the client.
        :param get_execution_result: yield the full ExecutionResult instance instead of
            only the "data" field. Necessary if you want to get the "extensions" field.

        The extra arguments are passed to the transport subscribe method."""

        inner_generator: AsyncGenerator[ExecutionResult, None] = self._subscribe(
            request,
            serialize_variables=serialize_variables,
            parse_result=parse_result,
            **kwargs,
        )

        try:
            # Validate and subscribe on the transport
            async for result in inner_generator:
                # Raise an error if an error is returned in the ExecutionResult object
                if result.errors:
                    raise TransportQueryError(
                        str_first_element(result.errors),
                        errors=result.errors,
                        data=result.data,
                        extensions=result.extensions,
                    )

                elif result.data is not None:
                    if get_execution_result:
                        yield result
                    else:
                        yield result.data
        finally:
            await inner_generator.aclose()

    async def _execute(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        **kwargs: Any,
    ) -> ExecutionResult:
        """Coroutine to execute the provided request asynchronously using
        the async transport, returning an ExecutionResult object.

        * Validate the query with the schema if provided.
        * Serialize the variable_values if requested.

        :param request: GraphQL request as a
                        :class:`GraphQLRequest <gql.GraphQLRequest>` object.
        :param serialize_variables: whether the variable values should be
            serialized. Used for custom scalars and/or enums.
            By default use the serialize_variables argument of the client.
        :param parse_result: Whether gql will deserialize the result.
            By default use the parse_results argument of the client.

        The extra arguments are passed to the transport execute method."""

        # Still supporting for now old method of providing
        # variable_values and operation_name
        request = support_deprecated_request(request, kwargs)

        # Validate request
        if self.client.schema:
            request = self.client._prepare_request(request, serialize_variables)

        # Check if batching is enabled
        if self.client.batching_enabled:
            future_result = await self._execute_future(request)
            result = await future_result
        else:
            # Execute the query with the transport with a timeout
            with fail_after(self.client.execute_timeout):
                result = await self.transport.execute(
                    request,
                    **kwargs,
                )

        # Unserialize the result if requested
        if self.client.schema:
            if parse_result or (parse_result is None and self.client.parse_results):
                result.data = parse_result_fn(
                    self.client.schema,
                    request.document,
                    result.data,
                    operation_name=request.operation_name,
                )

        return result

    @overload
    async def execute(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: Literal[False] = ...,
        **kwargs: Any,
    ) -> Dict[str, Any]: ...  # pragma: no cover

    @overload
    async def execute(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: Literal[True],
        **kwargs: Any,
    ) -> ExecutionResult: ...  # pragma: no cover

    @overload
    async def execute(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = ...,
        parse_result: Optional[bool] = ...,
        get_execution_result: bool,
        **kwargs: Any,
    ) -> Union[Dict[str, Any], ExecutionResult]: ...  # pragma: no cover

    async def execute(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: bool = False,
        **kwargs: Any,
    ) -> Union[Dict[str, Any], ExecutionResult]:
        """Coroutine to execute the provided request asynchronously using
        the async transport.

        Raises a TransportQueryError if an error has been returned in
            the ExecutionResult.

        :param request: GraphQL query as :class:`GraphQLRequest <gql.GraphQLRequest>`.
        :param serialize_variables: whether the variable values should be
            serialized. Used for custom scalars and/or enums.
            By default use the serialize_variables argument of the client.
        :param parse_result: Whether gql will deserialize the result.
            By default use the parse_results argument of the client.
        :param get_execution_result: return the full ExecutionResult instance instead of
            only the "data" field. Necessary if you want to get the "extensions" field.

        The extra arguments are passed to the transport execute method."""

        # Validate and execute on the transport
        result = await self._execute(
            request,
            serialize_variables=serialize_variables,
            parse_result=parse_result,
            **kwargs,
        )

        # Raise an error if an error is returned in the ExecutionResult object
        if result.errors:
            raise TransportQueryError(
                str_first_element(result.errors),
                errors=result.errors,
                data=result.data,
                extensions=result.extensions,
            )

        assert (
            result.data is not None
        ), "Transport returned an ExecutionResult without data or errors"

        if get_execution_result:
            return result

        return result.data

    async def _execute_batch(
        self,
        requests: List[GraphQLRequest],
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        validate_document: Optional[bool] = True,
        **kwargs: Any,
    ) -> List[ExecutionResult]:
        """Execute multiple GraphQL requests in a batch, using
        the async transport, returning a list of ExecutionResult objects.

        :param requests: List of requests that will be executed.
        :param serialize_variables: whether the variable values should be
            serialized. Used for custom scalars and/or enums.
            By default use the serialize_variables argument of the client.
        :param parse_result: Whether gql will deserialize the result.
            By default use the parse_results argument of the client.
        :param validate_document: Whether we still need to validate the document.

        The extra arguments are passed to the transport execute_batch method."""

        # Validate requests
        if self.client.schema:
            requests = [
                self.client._prepare_request(
                    req,
                    serialize_variables,
                    validate_document=bool(validate_document),
                )
                for req in requests
            ]

        # Execute the batch with the transport with a timeout
        with fail_after(self.client.execute_timeout):
            results = await self.transport.execute_batch(requests, **kwargs)

        # Unserialize the result if requested
        if self.client.schema:
            if parse_result or (parse_result is None and self.client.parse_results):
                for req, result in zip(requests, results):
                    result.data = parse_result_fn(
                        self.client.schema,
                        req.document,
                        result.data,
                        operation_name=req.operation_name,
                    )

        return results

    @overload
    async def execute_batch(
        self,
        requests: List[GraphQLRequest],
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: Literal[False] = ...,
        **kwargs: Any,
    ) -> List[Dict[str, Any]]: ...  # pragma: no cover

    @overload
    async def execute_batch(
        self,
        requests: List[GraphQLRequest],
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: Literal[True],
        **kwargs: Any,
    ) -> List[ExecutionResult]: ...  # pragma: no cover

    @overload
    async def execute_batch(
        self,
        requests: List[GraphQLRequest],
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: bool,
        **kwargs: Any,
    ) -> Union[List[Dict[str, Any]], List[ExecutionResult]]: ...  # pragma: no cover

    async def execute_batch(
        self,
        requests: List[GraphQLRequest],
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        get_execution_result: bool = False,
        **kwargs: Any,
    ) -> Union[List[Dict[str, Any]], List[ExecutionResult]]:
        """Execute multiple GraphQL requests in a batch, using
        the async transport. This method sends the requests to the server all at once.

        Raises a TransportQueryError if an error has been returned in any
          ExecutionResult.

        :param requests: List of requests that will be executed.
        :param serialize_variables: whether the variable values should be
            serialized. Used for custom scalars and/or enums.
            By default use the serialize_variables argument of the client.
        :param parse_result: Whether gql will deserialize the result.
            By default use the parse_results argument of the client.
        :param get_execution_result: return the full ExecutionResult instance instead of
            only the "data" field. Necessary if you want to get the "extensions" field.

        The extra arguments are passed to the transport execute method."""

        # Validate and execute on the transport
        results = await self._execute_batch(
            requests,
            serialize_variables=serialize_variables,
            parse_result=parse_result,
            **kwargs,
        )

        for result in results:
            # Raise an error if an error is returned in the ExecutionResult object
            if result.errors:
                raise TransportQueryError(
                    str_first_element(result.errors),
                    errors=result.errors,
                    data=result.data,
                    extensions=result.extensions,
                )

            assert (
                result.data is not None
            ), "Transport returned an ExecutionResult without data or errors"

        if get_execution_result:
            return results

        return cast(List[Dict[str, Any]], [result.data for result in results])

    async def _batch_loop(self) -> None:
        """Main loop of the task used to wait for requests
        to execute them in a batch"""

        stop_loop = False

        while not stop_loop:
            # First wait for a first request in from the batch queue
            requests_and_futures: List[Tuple[GraphQLRequest, asyncio.Future]] = []

            # Wait for the first request
            request_and_future: Optional[Tuple[GraphQLRequest, asyncio.Future]] = (
                await self.batch_queue.get()
            )

            if request_and_future is None:
                # None is our sentinel value to stop the loop
                break

            requests_and_futures.append(request_and_future)

            # Then wait the requested batch interval except if we already
            # have the maximum number of requests in the queue
            if self.batch_queue.qsize() < self.client.batch_max - 1:
                # Wait for the batch interval
                await asyncio.sleep(self.client.batch_interval)

            # Then get the requests which had been made during that wait interval
            for _ in range(self.client.batch_max - 1):
                try:
                    # Use get_nowait since we don't want to wait here
                    request_and_future = self.batch_queue.get_nowait()

                    if request_and_future is None:
                        # Sentinel value - stop after processing current batch
                        stop_loop = True
                        break

                    requests_and_futures.append(request_and_future)

                except asyncio.QueueEmpty:
                    # No more requests in queue, that's fine
                    break

            # Extract requests and futures
            requests = [request for request, _ in requests_and_futures]
            futures = [future for _, future in requests_and_futures]

            # Execute the batch
            try:
                results: List[ExecutionResult] = await self._execute_batch(
                    requests,
                    serialize_variables=False,  # already done
                    parse_result=False,  # will be done later
                    validate_document=False,  # already validated
                )

                # Set the result for each future
                for result, future in zip(results, futures):
                    if not future.cancelled():
                        future.set_result(result)

            except Exception as exc:
                # If batch execution fails, propagate the error to all futures
                for future in futures:
                    if not future.cancelled():
                        future.set_exception(exc)

        # Signal that the task has stopped
        self._batch_task_stopped_event.set()

    async def _execute_future(
        self,
        request: GraphQLRequest,
    ) -> asyncio.Future:
        """If batching is enabled, this method will put a request in the batching queue
        instead of executing it directly so that the requests could be put in a batch.
        """

        assert hasattr(self, "batch_queue"), "Batching is not enabled"
        assert not self._batch_task_stop_requested, "Batching task has been stopped"

        future: asyncio.Future = asyncio.Future()
        await self.batch_queue.put((request, future))

        return future

    async def _batch_init(self) -> None:
        """Initialize the batch task loop if batching is enabled."""
        if self.client.batching_enabled:
            self.batch_queue: asyncio.Queue = asyncio.Queue()
            self._batch_task_stop_requested = False
            stopped_event = asyncio.Event()
            self._batch_task_stopped_event = stopped_event
            self._batch_task = asyncio.create_task(self._batch_loop())
            # Also signal the end of the task if it is cancelled or crashed,
            # so that _batch_cleanup does not wait forever
            self._batch_task.add_done_callback(lambda _: stopped_event.set())

    async def _batch_cleanup(self) -> None:
        """Cleanup the batching task if batching is enabled."""
        if hasattr(self, "_batch_task_stopped_event"):
            # Send a None in the queue to indicate that the batching task must stop
            # after having processed the remaining requests in the queue
            self._batch_task_stop_requested = True
            await self.batch_queue.put(None)

            # Wait for the task to process remaining requests and stop
            await self._batch_task_stopped_event.wait()

    async def connect(self) -> None:
        """Connect the transport and initialize the batch task loop if batching
        is enabled."""

        await self._batch_init()

        try:
            await self.transport.connect()
        except (Exception, asyncio.CancelledError):
            # Note: __aexit__ is not called if the connection fails or is cancelled
            await self._batch_cleanup()
            await self.transport.close()
            raise

    async def close(self) -> None:
        """Close the transport and cleanup the batching task if batching is enabled.

        Will wait until all the remaining requests in the batch processing queue
        have been executed.
        """
        await self._batch_cleanup()

        await self.transport.close()

    async def fetch_schema(self) -> None:
        """Fetch the GraphQL schema explicitly using introspection.

        Don't use this function and instead set the fetch_schema_from_transport
        attribute to True"""
        introspection_query = get_introspection_query_ast(
            **self.client.introspection_args
        )
        execution_result = await self.transport.execute(
            GraphQLRequest(introspection_query)
        )

        self.client._build_schema_from_introspection(execution_result)

    @property
    def transport(self) -> AsyncTransport:
        assert isinstance(self.client.transport, AsyncTransport)
        return self.client.transport


_CallableT = TypeVar("_CallableT", bound=Callable[..., Any])
_Decorator = Callable[[_CallableT], _CallableT]


class ReconnectingAsyncClientSession(AsyncClientSession):
    """An instance of this class is created when using the
    :meth:`connect_async <gql.client.Client.connect_async>` method of the
    :class:`Client <gql.client.Client>` class with :code:`reconnecting=True`.

    It is used to provide a single session which will reconnect automatically if
    the connection fails.
    """

    def __init__(
        self,
        client: Client,
        *,
        retry_connect: Union[bool, _Decorator] = True,
        retry_execute: Union[bool, _Decorator] = True,
    ):
        """
        :param client: the :class:`client <gql.client.Client>` used.
        :param retry_connect: Either a Boolean to activate/deactivate the retries
            for the connection to the transport OR a retry decorator
            (e.g., from tenacity) to provide specific retries parameters
            for the connections.
        :param retry_execute: Either a Boolean to activate/deactivate the retries
            for the execute method OR a retry decorator (e.g., from tenacity)
            to provide specific retries parameters for this method.
        """
        self.client = client
        self._connect_task: Optional[asyncio.Task[Any]] = None
        self._stop_requested = False

        self._reconnect_request_event = asyncio.Event()
        self._connected_event = asyncio.Event()

        self.retry_connect: _Decorator
        if retry_connect is True:
            # By default, retry again and again, with maximum 60 seconds
            # between retries
            self.retry_connect = retry(
                retry=retry_if_exception_type(Exception),
                wait=wait_exponential(max=60),
            )
        elif retry_connect is False:
            self.retry_connect = lambda e: e
        else:
            assert callable(retry_connect)
            self.retry_connect = retry_connect

        self.retry_execute: _Decorator
        if retry_execute is True:
            # Don't retry if the server or the local validation refused the request
            self.retry_execute = retry(
                retry=retry_if_exception_type(Exception)
                & retry_unless_exception_type((TransportQueryError, GraphQLError)),
                stop=stop_after_attempt(5),
                wait=wait_exponential(),
            )
        elif retry_execute is False:
            self.retry_execute = lambda e: e
        else:
            assert callable(retry_execute)
            self.retry_execute = retry_execute

        # Creating the _execute_with_retries and _connect_with_retries  methods
        # using the provided retry decorators
        self._execute_with_retries = self.retry_execute(self._execute_once)
        self._connect_with_retries = self.retry_connect(self._connect_once)

    async def _connect_once(self) -> None:
        """Connect to the transport.

        A transport can lose a cancellation if the connection fails or succeeds
        at the same time (for example with asyncio.wait_for on Python < 3.12).
        If stop_connecting_task was called, raise CancelledError anyway to stop
        the connection loop, as it is not retried.
        """
        try:
            await self.transport.connect()
        finally:
            if self._stop_requested:
                raise asyncio.CancelledError()

    async def _connection_loop(self) -> NoReturn:
        """Coroutine used for the connection task.

        - try to connect to the transport with retries
        - send a connected event when the connection has been made
        - then wait for a reconnect request to try to connect again
        """

        connected_event = self._connected_event

        while True:
            # Connect to the transport with the retry decorator
            # By default it should keep retrying until it connect
            await self._connect_with_retries()

            # Once connected, set the connected event
            connected_event.set()

            # Then wait for the reconnect event
            self._reconnect_request_event.clear()
            await self._reconnect_request_event.wait()
            connected_event.clear()
            await self.transport.close()

    async def start_connecting_task(self) -> None:
        """Start the task responsible to restart the connection
        of the transport when requested by an event.
        """
        if self._connect_task:
            log.warning("connect task already started!")
        else:
            self._stop_requested = False
            connected_event = asyncio.Event()
            self._connected_event = connected_event
            connect_task = asyncio.ensure_future(self._connection_loop())
            self._connect_task = connect_task

            connected_wait = asyncio.ensure_future(connected_event.wait())
            try:
                await asyncio.wait(
                    {connected_wait, connect_task},
                    return_when=asyncio.FIRST_COMPLETED,
                )
            except asyncio.CancelledError:
                await self.stop_connecting_task()
                await self.transport.close()
                raise
            finally:
                connected_wait.cancel()

            if self._connect_task is not connect_task:
                raise TransportClosed("Transport closed by user")

            if connect_task.done():
                self._connect_task = None
                if not connect_task.cancelled():
                    # The connection failed: close the transport,
                    # like AsyncClientSession.connect does
                    await self.transport.close()
                connect_task.result()

    async def stop_connecting_task(self) -> None:
        """Stop the connecting task."""
        if self._connect_task is not None:
            connect_task = self._connect_task
            self._connect_task = None
            self._stop_requested = True
            connect_task.cancel()
            await asyncio.wait({connect_task})
            if not connect_task.cancelled():
                connect_task.exception()

    async def connect(self) -> None:
        """Start the connect task and initialize the batch task loop if batching
        is enabled."""

        await self._batch_init()

        try:
            await self.start_connecting_task()
        except BaseException:
            await self._batch_cleanup()
            raise

    async def close(self) -> None:
        """Stop the connect task and cleanup the batching task
        if batching is enabled."""
        await self._batch_cleanup()

        await self.stop_connecting_task()

        await self.transport.close()

    async def _execute_once(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        **kwargs: Any,
    ) -> ExecutionResult:
        """Same Coroutine as parent method _execute but requesting a
        reconnection if we receive a TransportConnectionFailed exception.
        """

        try:
            answer = await super()._execute(
                request,
                serialize_variables=serialize_variables,
                parse_result=parse_result,
                **kwargs,
            )
        except TransportConnectionFailed:
            self._reconnect_request_event.set()
            raise

        return answer

    async def _execute(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        **kwargs: Any,
    ) -> ExecutionResult:
        """Same Coroutine as parent, but with optional retries
        and requesting a reconnection if we receive a
        TransportConnectionFailed exception.
        """

        return await self._execute_with_retries(
            request,
            serialize_variables=serialize_variables,
            parse_result=parse_result,
            **kwargs,
        )

    async def _subscribe(
        self,
        request: GraphQLRequest,
        *,
        serialize_variables: Optional[bool] = None,
        parse_result: Optional[bool] = None,
        **kwargs: Any,
    ) -> AsyncGenerator[ExecutionResult, None]:
        """Same Async generator as parent method _subscribe but requesting a
        reconnection if we receive a TransportConnectionFailed exception.
        """

        inner_generator: AsyncGenerator[ExecutionResult, None] = super()._subscribe(
            request,
            serialize_variables=serialize_variables,
            parse_result=parse_result,
            **kwargs,
        )

        try:
            async for result in inner_generator:
                yield result

        except TransportConnectionFailed:
            self._reconnect_request_event.set()
            raise

        finally:
            await inner_generator.aclose()
