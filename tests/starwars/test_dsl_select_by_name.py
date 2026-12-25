import pytest
from graphql import GraphQLError, print_ast

from gql import Client
from gql.dsl import (
    DSLFragment,
    DSLInlineFragment,
    DSLQuery,
    DSLSchema,
    DSLSubscription,
    dsl_gql,
)

from .schema import StarWarsSchema


@pytest.fixture
def ds():
    return DSLSchema(StarWarsSchema)


def test_select_by_name(ds):
    """Fields can be selected by name, also in snake_case"""
    query = dsl_gql(DSLQuery(ds.Query.hero.select("name", "appears_in")))

    assert print_ast(query.document) == """{
  hero {
    name
    appearsIn
  }
}"""


def test_select_by_name_equivalent_to_fields(ds):
    query_by_name = dsl_gql(
        DSLQuery(ds.Query.hero.select("id", ds.Character.friends.select("name")))
    )
    query_with_fields = dsl_gql(
        DSLQuery(
            ds.Query.hero.select(
                ds.Character.id, ds.Character.friends.select(ds.Character.name)
            )
        )
    )

    assert print_ast(query_by_name.document) == print_ast(query_with_fields.document)


def test_select_by_name_execution(ds):
    client = Client(schema=StarWarsSchema)

    query = dsl_gql(
        DSLQuery(
            ds.Query.human(id="1000").select(
                "name", "home_planet", ds.Human.friends.select("name")
            )
        )
    )
    result = client.execute(query)

    assert result == {
        "human": {
            "name": "Luke Skywalker",
            "homePlanet": "Tatooine",
            "friends": [
                {"name": "Han Solo"},
                {"name": "Leia Organa"},
                {"name": "C-3PO"},
                {"name": "R2-D2"},
            ],
        }
    }


def test_select_by_name_with_alias(ds):
    query = dsl_gql(DSLQuery(ds.Query.hero.select("name", hero_id="id")))

    assert print_ast(query.document) == """{
  hero {
    name
    hero_id: id
  }
}"""


def test_select_by_name_typename(ds):
    query = dsl_gql(DSLQuery(ds.Query.hero.select("__typename", "name")))

    assert print_ast(query.document) == """{
  hero {
    __typename
    name
  }
}"""


def test_select_by_name_fragments(ds):
    fragment = DSLFragment("HumanFields").on(ds.Human).select("home_planet")
    query = dsl_gql(
        fragment,
        DSLQuery(
            ds.Query.hero.select(
                "name",
                fragment,
                DSLInlineFragment().on(ds.Droid).select("primary_function"),
            )
        ),
    )

    assert print_ast(query.document) == """fragment HumanFields on Human {
  homePlanet
}

{
  hero {
    name
    ...HumanFields
    ... on Droid {
      primaryFunction
    }
  }
}"""


def test_select_by_name_invalid_field(ds):
    with pytest.raises(GraphQLError, match="Field nope does not exist in type"):
        ds.Query.hero.select("nope")

    # The field exists only in an implementation of the interface
    with pytest.raises(GraphQLError, match="Field homePlanet does not exist in type"):
        ds.Query.hero.select("homePlanet")


def test_select_by_name_on_leaf_field(ds):
    with pytest.raises(GraphQLError, match="Fields cannot be selected by name"):
        ds.Character.name.select("id")


def test_select_by_name_in_operation(ds):
    """The operations have no reference to the schema"""
    with pytest.raises(TypeError, match="Fields cannot be selected by name"):
        DSLQuery("hero")


def test_select_typename_by_name_in_operation(ds):
    query = dsl_gql(DSLQuery("__typename"))

    assert print_ast(query.document) == """{
  __typename
}"""

    with pytest.raises(GraphQLError, match="Invalid field for <DSLSubscription>"):
        DSLSubscription("__typename")


def test_select_by_name_without_type_condition():
    with pytest.raises(AttributeError, match="Missing type condition"):
        DSLInlineFragment("name")

    with pytest.raises(AttributeError, match="Missing type condition"):
        DSLFragment("Missing").select("name")
