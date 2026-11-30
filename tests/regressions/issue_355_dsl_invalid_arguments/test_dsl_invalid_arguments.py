import pytest
from graphql import GraphQLError, build_schema, print_ast

from gql import gql
from gql.dsl import DSLQuery, DSLSchema, DSLVariableDefinitions, dsl_gql

SCHEMA = """
input StringQueryOperatorInput { eq: String }
input ContinentFilter { code: StringQueryOperatorInput }
type Continent { code: String! }
type Query {
    continents(filter: ContinentFilter, filters: [ContinentFilter!]): [Continent!]!
}
directive @select(filter: ContinentFilter) on FIELD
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
