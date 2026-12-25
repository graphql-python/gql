HTTP Headers
============

If you want to add additional http headers for your connection, you can specify these in your transport:

.. code-block:: python

    transport = AIOHTTPTransport(url='YOUR_URL', headers={'Authorization': 'token'})

After the connection, the latest response headers can be found in :code:`transport.response_headers`

The headers are read during the connection: modifying :code:`transport.headers` afterwards
has no effect on the current session. To change a header while connected (for example to refresh
a token) with the :ref:`RequestsHTTPTransport <requests_transport>`, modify the headers
of its session:

.. code-block:: python

    with Client(transport=transport) as session:
        transport.session.headers["Authorization"] = "new token"
