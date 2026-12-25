import pytest
from graphql import GraphQLError, build_schema, print_ast, validate

from gql import Client
from gql.dsl import DSLFragment, DSLInlineFragment, DSLQuery, DSLSchema, dsl_gql

from .schema import StarWarsSchema


@pytest.fixture
def ds():
    return DSLSchema(StarWarsSchema)


def test_select_all_level_1(ds):
    query = dsl_gql(DSLQuery(ds.Query.hero.select_all()))

    assert print_ast(query.document) == """{
  hero {
    id
    name
    appearsIn
  }
}"""


def test_select_all_level_2(ds):
    query = dsl_gql(DSLQuery(ds.Query.hero.select_all(level=2)))

    assert print_ast(query.document) == """{
  hero {
    id
    name
    friends {
      id
      name
      appearsIn
    }
    appearsIn
  }
}"""


def test_select_all_execution(ds):
    """The generated query is valid and can be executed"""
    client = Client(schema=StarWarsSchema)

    query = dsl_gql(DSLQuery(ds.Query.hero.select_all(level=3)))
    result = client.execute(query)

    assert result["hero"]["name"] == "R2-D2"
    assert result["hero"]["friends"][0]["name"] == "Luke Skywalker"
    assert result["hero"]["friends"][0]["friends"][0]["name"] == "Han Solo"
    assert "friends" not in result["hero"]["friends"][0]["friends"][0]


def test_select_all_with_other_fields(ds):
    """select_all can be combined with select, here with arguments and an alias"""
    query = dsl_gql(
        DSLQuery(
            ds.Query.human(id="1000")
            .select_all()
            .select(best_friends=ds.Human.friends.select(ds.Character.name))
        )
    )

    assert print_ast(query.document) == """{
  human(id: "1000") {
    id
    name
    appearsIn
    homePlanet
    best_friends: friends {
      name
    }
  }
}"""


def test_select_all_fragment(ds):
    fragment = DSLFragment("HumanFields").on(ds.Human).select_all()
    query = dsl_gql(fragment, DSLQuery(ds.Query.human(id="1000").select(fragment)))

    assert print_ast(query.document) == """fragment HumanFields on Human {
  id
  name
  appearsIn
  homePlanet
}

{
  human(id: "1000") {
    ...HumanFields
  }
}"""


def test_select_all_inline_fragment(ds):
    query = dsl_gql(
        DSLQuery(
            ds.Query.hero.select(
                ds.Character.name,
                DSLInlineFragment().on(ds.Droid).select_all(),
            )
        )
    )

    assert print_ast(query.document) == """{
  hero {
    name
    ... on Droid {
      id
      name
      appearsIn
      primaryFunction
    }
  }
}"""


def test_select_all_fragment_without_type_condition():
    with pytest.raises(AttributeError, match="Missing type condition"):
        DSLFragment("Missing").select_all()

    with pytest.raises(AttributeError, match="Missing type condition"):
        DSLInlineFragment().select_all()


def test_select_all_on_leaf_field(ds):
    with pytest.raises(GraphQLError, match="has no children fields to select"):
        ds.Character.name.select_all()


@pytest.mark.parametrize("level", [0, -1])
def test_select_all_invalid_level(ds, level):
    with pytest.raises(ValueError, match="The level should be at least 1"):
        ds.Query.hero.select_all(level=level)


schema_with_union = build_schema("""
type Author {
  name: String!
  nickname: String @deprecated(reason: "Use name")
  books(first: Int!): [Book!]!
  topBook: Book
}

type Book {
  title: String!
  author: Author!
  related(first: Int!): [Book!]!
}

type Magazine {
  title: String!
  issue: Int!
  publisher: Author @deprecated
}

type OnlyArguments {
  search(text: String!): String
}

union SearchResult = Book | Magazine | OnlyArguments

type Query {
  search(text: String): [SearchResult!]!
  authors(limit: Int = 10): [Author!]!
  onlyArguments: OnlyArguments
}
""")


@pytest.fixture
def ds_union():
    return DSLSchema(schema_with_union)


def test_select_all_union(ds_union):
    """An inline fragment is selected for each possible type of a union.
    The type without any selectable field is ignored."""
    query = dsl_gql(DSLQuery(ds_union.Query.search.select_all(level=2)))

    assert print_ast(query.document) == """{
  search {
    ... on Book {
      title
      author {
        name
      }
    }
    ... on Magazine {
      title
      issue
    }
  }
}"""


schema_with_conflicts = build_schema("""
type Author {
  name: String!
}

type Company {
  name: String
}

type Shop {
  name: String!
  address: String
}

type Book {
  id: ID!
  title: String
  rating: Int
  tags: [String]
  creator: Author
  seller: Shop
  related: Related
}

type Magazine {
  id: ID
  title: String
  rating: String
  tags: String
  creator: Company
  seller: Author
  related: Related
}

type Film {
  id: ID!
  title: String
  rating: String
  tags: [String]
  related: Author
}

union Related = Author | Company

union SearchResult = Book | Magazine | Film

type Query {
  search: [SearchResult]
}
""")


def test_select_all_union_with_conflicting_fields():
    """Fields with the same name but conflicting types in the possible types
    of a union are selected with an alias, including if only the children conflict.
    """
    ds = DSLSchema(schema_with_conflicts)

    query = dsl_gql(
        DSLQuery(ds.Query.search.select_all(level=3, include_typename=True))
    )

    assert validate(schema_with_conflicts, query.document) == []

    assert print_ast(query.document) == """{
  search {
    ... on Book {
      id
      title
      rating
      tags
      creator {
        name
        __typename
      }
      seller {
        name
        address
        __typename
      }
      related {
        ... on Author {
          name
        }
        ... on Company {
          name_Company: name
        }
        __typename
      }
    }
    ... on Magazine {
      id_Magazine: id
      title
      rating_Magazine: rating
      tags_Magazine: tags
      creator_Magazine: creator {
        name
        __typename
      }
      seller {
        name
        __typename
      }
      related {
        ... on Author {
          name
        }
        ... on Company {
          name_Company: name
        }
        __typename
      }
    }
    ... on Film {
      id
      title
      rating_Film: rating
      tags
      related {
        name
        __typename
      }
    }
    __typename
  }
}"""


def test_select_all_skips_fields_with_required_arguments(ds_union):
    """Fields with required arguments are skipped (books, related),
    and object fields are only selected if a level remains for their children"""
    query = dsl_gql(DSLQuery(ds_union.Query.authors.select_all(level=2)))

    assert print_ast(query.document) == """{
  authors {
    name
    topBook {
      title
    }
  }
}"""

    query = dsl_gql(DSLQuery(ds_union.Query.authors.select_all(level=3)))

    assert print_ast(query.document) == """{
  authors {
    name
    topBook {
      title
      author {
        name
      }
    }
  }
}"""


def test_select_all_no_selectable_field(ds_union):
    with pytest.raises(GraphQLError, match="No field can be selected"):
        ds_union.Query.onlyArguments.select_all()


def test_select_all_include_deprecated(ds_union):
    """Deprecated fields are only selected with include_deprecated=True"""
    query = dsl_gql(DSLQuery(ds_union.Query.authors.select_all()))

    assert print_ast(query.document) == """{
  authors {
    name
  }
}"""

    query = dsl_gql(
        DSLQuery(ds_union.Query.search.select_all(level=2, include_deprecated=True))
    )

    assert print_ast(query.document) == """{
  search {
    ... on Book {
      title
      author {
        name
        nickname
      }
    }
    ... on Magazine {
      title
      issue
      publisher {
        name
        nickname
      }
    }
  }
}"""


def test_select_all_include_typename(ds_union):
    """__typename is added in each selection with include_typename=True"""
    query = dsl_gql(
        DSLQuery(ds_union.Query.search.select_all(level=2, include_typename=True))
    )

    assert print_ast(query.document) == """{
  search {
    ... on Book {
      title
      author {
        name
        __typename
      }
    }
    ... on Magazine {
      title
      issue
    }
    __typename
  }
}"""


def test_select_all_fragments_options(ds):
    """The options are also available for fragments and inline fragments"""
    fragment = (
        DSLFragment("HumanFields")
        .on(ds.Human)
        .select_all(include_deprecated=True, include_typename=True)
    )
    inline_fragment = DSLInlineFragment().on(ds.Droid).select_all(include_typename=True)

    query = dsl_gql(fragment, DSLQuery(ds.Query.hero.select(fragment, inline_fragment)))

    assert print_ast(query.document) == """fragment HumanFields on Human {
  id
  name
  appearsIn
  homePlanet
  __typename
}

{
  hero {
    ...HumanFields
    ... on Droid {
      id
      name
      appearsIn
      primaryFunction
      __typename
    }
  }
}"""
