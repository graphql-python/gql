from types import MappingProxyType

import pytest
from graphql import GraphQLError, build_schema, print_ast, value_from_ast_untyped

from gql import Client, gql
from gql.dsl import DSLQuery, DSLSchema, DSLVariableDefinitions, ast_from_value, dsl_gql

SCHEMA = """
input StringQueryOperatorInput { eq: String }
input ContinentFilter { code: StringQueryOperatorInput }
input RequiredContinentFilter { code: String!, limit: Int! = 3 }
type Continent { code: String! }
type Query {
    continents(filter: ContinentFilter, filters: [ContinentFilter!]): [Continent!]!
    matching(
        filter: RequiredContinentFilter, filters: [RequiredContinentFilter!]
    ): [Continent!]!
}
directive @select(filter: ContinentFilter) on FIELD
directive @match(filter: RequiredContinentFilter) on FIELD
"""


@pytest.fixture
def schema() -> DSLSchema:
    return DSLSchema(build_schema(SCHEMA))


@pytest.mark.parametrize(
    ("arguments", "input_type"),
    [
        ({"filter": "AN"}, "ContinentFilter"),
        ({"filter": {"code": "AN"}}, "StringQueryOperatorInput"),
        ({"filters": [{"code": {"eq": "AN"}}, "AN"]}, "ContinentFilter"),
        ({"filters": b""}, "ContinentFilter"),
        ({"filters": bytearray()}, "ContinentFilter"),
        ({"filters": memoryview(b"")}, "ContinentFilter"),
    ],
)
def test_dsl_rejects_non_object_input(
    schema: DSLSchema, arguments: dict[str, object], input_type: str
) -> None:
    with pytest.raises(
        GraphQLError, match=f"Expected value of type '{input_type}' to be an object"
    ):
        schema.Query.continents(**arguments)


@pytest.mark.parametrize(
    ("arguments", "field_name", "input_type"),
    [
        ({"filter": {"cdoe": {"eq": "AN"}}}, "cdoe", "ContinentFilter"),
        (
            {"filter": {"code": {"eq": "AN", "qe": "AF"}}},
            "qe",
            "StringQueryOperatorInput",
        ),
        ({"filters": [{"code": {"qe": "AN"}}]}, "qe", "StringQueryOperatorInput"),
    ],
)
def test_dsl_rejects_unknown_input_fields(
    schema: DSLSchema, arguments: dict[str, object], field_name: str, input_type: str
) -> None:
    with pytest.raises(
        GraphQLError,
        match=f"Field '{field_name}' is not defined by type '{input_type}'",
    ):
        schema.Query.continents(**arguments)


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("AN", "Expected value of type 'ContinentFilter' to be an object"),
        (
            {"cdoe": {"eq": "AN"}},
            "Field 'cdoe' is not defined by type 'ContinentFilter'",
        ),
    ],
)
def test_dsl_rejects_invalid_directive_input(
    schema: DSLSchema, value: object, message: str
) -> None:
    with pytest.raises(GraphQLError, match=message):
        schema("@select")(filter=value)


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("AN", "Expected value of type 'ContinentFilter' to be an object"),
        (
            {"code": "AN"},
            "Expected value of type 'StringQueryOperatorInput' to be an object",
        ),
        (
            {"code": {"qe": "AN"}},
            "Field 'qe' is not defined by type 'StringQueryOperatorInput'",
        ),
    ],
)
def test_dsl_rejects_invalid_variable_default(
    schema: DSLSchema, value: object, message: str
) -> None:
    variables = DSLVariableDefinitions()
    query = DSLQuery(
        schema.Query.continents(filter=variables.filter.default(value)).select(
            schema.Continent.code
        )
    )
    query.variable_definitions = variables

    with pytest.raises(GraphQLError, match=message):
        dsl_gql(query)


def test_dsl_list_accepts_a_single_input_object(schema: DSLSchema) -> None:
    query = dsl_gql(
        DSLQuery(
            schema.Query.continents(filters={"code": {"eq": "AN"}}).select(
                schema.Continent.code
            )
        )
    )
    expected = gql('{ continents(filters: {code: {eq: "AN"}}) { code } }')

    assert print_ast(query.document) == print_ast(expected.document)


@pytest.mark.parametrize(
    "arguments", [{"filter": {}}, {"filters": [{"code": "AN"}, {}]}]
)
def test_dsl_rejects_missing_required_input_fields(
    schema: DSLSchema, arguments: dict[str, object]
) -> None:
    with pytest.raises(GraphQLError, match=r"RequiredContinentFilter\.code"):
        schema.Query.matching(**arguments)


def test_dsl_directive_rejects_missing_required_input_fields(schema: DSLSchema) -> None:
    with pytest.raises(GraphQLError, match=r"RequiredContinentFilter\.code"):
        schema("@match")(filter={})


def test_dsl_variable_default_requires_mandatory_input_fields(
    schema: DSLSchema,
) -> None:
    variables = DSLVariableDefinitions()
    query = DSLQuery(
        schema.Query.matching(filter=variables.filter.default({})).select(
            schema.Continent.code
        )
    )
    query.variable_definitions = variables

    with pytest.raises(GraphQLError, match=r"RequiredContinentFilter\.code"):
        dsl_gql(query)


def test_dsl_keeps_input_field_defaults_and_variable_references(
    schema: DSLSchema,
) -> None:
    variables = DSLVariableDefinitions()
    query = DSLQuery(
        schema.Query.matching(filter={"code": variables.code}).select(
            schema.Continent.code
        )
    )
    query.variable_definitions = variables

    document = dsl_gql(query).document
    expected = gql(
        "query ($code: String!) { matching(filter: {code: $code}) { code } }"
    )

    assert print_ast(document) == print_ast(expected.document)


@pytest.mark.parametrize(
    ("item_type", "value", "expected"),
    [
        ("Int", b"\x01\x02", [1, 2]),
        ("Int", bytearray([1, 2]), [1, 2]),
        ("Int", memoryview(b"\x01\x02"), [1, 2]),
        ("Int", b"", []),
        ("String", {"AN": True, "EU": False}, ["AN", "EU"]),
        ("String", MappingProxyType({"AN": True, "EU": False}), ["AN", "EU"]),
    ],
)
def test_scalar_lists_keep_iterable_values(
    item_type: str, value: object, expected: list[object]
) -> None:
    graphql_schema = build_schema(
        f"type Query {{ values(items: [{item_type}!]): [{item_type}!]! }}"
    )
    assert graphql_schema.query_type is not None
    field = graphql_schema.query_type.fields["values"]
    field.resolve = lambda root, info, items: items
    schema = DSLSchema(graphql_schema)

    node = ast_from_value(value, field.args["items"].type)
    assert node is not None
    assert value_from_ast_untyped(node) == expected

    query = dsl_gql(DSLQuery(schema.Query.values(items=value)))
    assert Client(schema=graphql_schema).execute(query) == {"values": expected}
