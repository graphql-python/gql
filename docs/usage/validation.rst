.. _schema_validation:

Schema validation
=================

If a GraphQL schema is provided, gql will validate the queries locally before sending them to the backend.
If no schema is provided, gql will send the query to the backend without local validation.

With a schema, gql also checks the variable values of the selected operation
before sending the request:

- the required variables must be provided and not null. For example, an
  operation declaring ``$skip: Int!`` needs a ``skip`` key in
  ``request.variable_values``. You can omit the key if the operation declares
  a default, such as ``$skip: Int! = 0``.
- the values must match the types of the variables: scalars, enums,
  lists and input objects (no unknown or missing required fields).
- all the provided variables must be defined by the operation. This is stricter
  than many backends, which ignore unknown variables, in order to detect typos.

The values are checked after their serialization (see :ref:`custom_scalars`)
if ``serialize_variables`` is enabled, but before their conversion to JSON.
Python values which are only supported by a custom ``json_serialize`` function
of the transport (for example a ``Decimal`` for a ``Float`` or a ``UUID`` for an ``ID``)
are therefore refused: convert them first, or disable the check.

You can disable this check with ``check_variables=False`` in ``Client``.

You can also validate a request locally without sending it, using
:meth:`Client.validate_request <gql.client.Client.validate_request>`.

You can either provide a schema yourself, or you can request gql to get the schema
from the backend using `introspection`_.

Using a provided schema
-----------------------

The schema can be provided as a String (which is usually stored in a .graphql file):

.. code-block:: python

    with open('path/to/schema.graphql') as f:
        schema_str = f.read()

    client = Client(schema=schema_str)

.. note::
    You can download a schema from a server by using :ref:`gql-cli <gql_cli>`

    :code:`$ gql-cli https://SERVER_URL/graphql --print-schema > schema.graphql`

OR can be created using python classes:

.. code-block:: python

    from .someSchema import SampleSchema
    # SampleSchema is an instance of GraphQLSchema

    client = Client(schema=SampleSchema)

See `tests/starwars/schema.py`_ for an example of such a schema.

Using introspection
-------------------

In order to get the schema directly from the GraphQL Server API using the transport, you need
to set the `fetch_schema_from_transport` argument of Client to True, and the client will
fetch the schema directly after the first connection to the backend.

.. _introspection: https://graphql.org/learn/introspection
.. _tests/starwars/schema.py: https://github.com/graphql-python/gql/blob/master/tests/starwars/schema.py
