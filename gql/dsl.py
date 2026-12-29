"""
.. image:: https://www.plantuml.com/plantuml/png/hLZXJkGs4FwVft1_NLXOfBR_Lcrrz3Wg93WA2rTL24Kc6LYtMITdErpf5QdFqaVharp6tincS8ZsLlTd8PxnpESltun7UMsTDAvPbichRzm2bY3gKYgT9Bfo8AGLfrNHb73KwDofIjjaCWahWfOca-J_V_yJXIsp-mzbEgbgCD9RziIazvHzL6wHQRc4dPdunSXwSNvo0HyQiCu7aDPbTwPQPW-oR23rltl2FTQGjHlEQWmYo-ltkFwkAk26xx9Wb2pLtr2405cZSM-HhWqlX05T23nkakIbj5OSpa_cUSk559yI8QRJzcStot9PbbcM8lwPiCxipD3nK1d8dNg0u7GFJZfdOh_B5ahoH1d20iKVtNgae2pONahg0-mMtMDMm1rHov0XI-Gs4sH30j1EAUC3JoP_VfJctWwS5vTViZF0xwLHyhQ4GxXJMdar1EWFAuD5JBcxjixizJVSR40GEQDRwvJvmwupfQtNPLENS1t3mFFlYVtz_Hl4As_Rc39tOgq3A25tbGbeBJxXjio2cubvzpW7Xu48wwSkq9DG5jMeYkmEtsBgVriyjrLLhYEc4x_kwoNy5sgbtIYHrmFzoE5n8U2HdYd18WdTiTdR3gSTXKfHKlglWynof1FwVnJbHLKvBsB6PiW_nizWi2CZxvUWtLU9zRL0OGnw3vnLQLq8CnDNMbNwsYSDR-9Obqf3TwAmHkUh3KZlrtjPracdyYU1AlVYW1L6ctOAYlH3wcSunqJ_zY_86-_5YxHVLBCNofgQ2NLQhEcRZQg7yGO40gNiAM0jvQoxLm96kcOoRFepGMRii-Z0u_KSU3E84vqtO1w7aeWVUPRzywkt5xzp4OsN4yjpsZWVQgDKfrUN1vV7P--spZPlRcrkLBrnnldLp_Ct5yU_RfsL14EweZRUtL0aD4JGKn02w2g1EuOGNTXEHgrEPLEwC0VuneIhpuAkhibZNJSE4wpBp5Ke4GyYxSQF3a8GCZVoEuZIfmm6Tzk2FEfyWRnUNubR1cStLZzj6H8_dj17IWDc7dx3MujlzVhIWQ-yqeNFo5qsPsIq__xM8ZX0035B-8UTqWDD_IzD4uEns6lWJJjAmysKRtFQU8fnyhZZwEqSUsyZGSGxokokNwCXr9jmkPO6T2YRxY9SkPpT_W6vhy0zGJNfmDp97Bgwt2ri-Rmfj738lF7uIdXmQS2skRnfnpZhvBJ5XG1EzWYdot_Phg_8Y2ZSkZFp8j-YnM3QSI9uZ2y0-KeSwmKOvQJEGHWe_Qra5wgsINz6_-6VwJGQws8FDk74PXfOnuF4asYIy8ayJZRWm2w5sCmRKfAmS16IP01LxCH2nkPaY01oew5W20gp9_qdRwTfQj140z2WbGqioV0PU8CRPuEx3WSSlWi6F6Dn9yERkKJHYRFCpMIdTMe9M1HlgcLTMNyRyA8GKt4Y7y68RyMgdWH-8H6cgjnEilwwCPt-H5yYPY8t81rORkTV6yXfi_JVYTJd3PiAKVasPJq4J8e9wBGCmU070-zDfYz6yxr86ollGIWjQDQrErp7F0dBZ_agxQJIbXVg44-D1TlNd_U9somTGJmeARgfAtaDkcYMvMS0  # noqa
    :alt: UML diagram - rename png to uml to edit
"""

import logging
import re
from abc import ABC, abstractmethod
from math import isfinite
from typing import (
    Any,
    Dict,
    Iterable,
    Iterator,
    List,
    Literal,
    Mapping,
    Optional,
    Self,
    Set,
    Tuple,
    Union,
    cast,
    overload,
)

from graphql import (
    ArgumentNode,
    BooleanValueNode,
    ConstDirectiveNode,
    DirectiveLocation,
    DirectiveNode,
    DocumentNode,
    EnumValueNode,
    FieldNode,
    FloatValueNode,
    FragmentDefinitionNode,
    FragmentSpreadNode,
    GraphQLArgument,
    GraphQLDirective,
    GraphQLEnumType,
    GraphQLError,
    GraphQLField,
    GraphQLID,
    GraphQLInputObjectType,
    GraphQLInputType,
    GraphQLInterfaceType,
    GraphQLList,
    GraphQLNamedType,
    GraphQLNonNull,
    GraphQLObjectType,
    GraphQLOutputType,
    GraphQLScalarType,
    GraphQLSchema,
    GraphQLString,
    GraphQLUnionType,
    GraphQLWrappingType,
    InlineFragmentNode,
    IntValueNode,
    ListTypeNode,
    ListValueNode,
    NamedTypeNode,
    NameNode,
    NonNullTypeNode,
    NullValueNode,
    ObjectFieldNode,
    ObjectValueNode,
    OperationDefinitionNode,
    OperationType,
    SelectionNode,
    SelectionSetNode,
    StringValueNode,
    TypeNode,
    Undefined,
    ValueNode,
    VariableDefinitionNode,
    VariableNode,
    get_named_type,
    introspection_types,
    is_enum_type,
    is_input_object_type,
    is_leaf_type,
    is_list_type,
    is_non_null_type,
    is_required_argument,
    is_required_input_field,
    is_wrapping_type,
    print_ast,
    specified_directives,
)
from graphql.pyutils import inspect, is_iterable

from .graphql_request import GraphQLRequest
from .utils import to_camel_case

log = logging.getLogger(__name__)

_re_integer_string = re.compile("^-?(?:0|[1-9][0-9]*)$")


def ast_from_serialized_value_untyped(serialized: Any) -> Optional[ValueNode]:
    """Given a serialized value, try our best to produce an AST.

    Anything ressembling an array (instance of Mapping) will be converted
    to an ObjectFieldNode.

    Anything ressembling a list (instance of Iterable - except str)
    will be converted to a ListNode.

    In some cases, a custom scalar can be serialized differently in the query
    than in the variables. In that case, this function will not work."""

    if serialized is None or serialized is Undefined:
        return NullValueNode()

    if isinstance(serialized, Mapping):
        field_items = (
            (key, ast_from_serialized_value_untyped(value))
            for key, value in serialized.items()
        )
        field_nodes = tuple(
            ObjectFieldNode(name=NameNode(value=field_name), value=field_value)
            for field_name, field_value in field_items
            if field_value
        )
        return ObjectValueNode(fields=field_nodes)

    if isinstance(serialized, Iterable) and not isinstance(serialized, str):
        maybe_nodes = (ast_from_serialized_value_untyped(item) for item in serialized)
        nodes = tuple(node for node in maybe_nodes if node)
        return ListValueNode(values=nodes)

    if isinstance(serialized, bool):
        return BooleanValueNode(value=serialized)

    if isinstance(serialized, int):
        return IntValueNode(value=str(serialized))

    if isinstance(serialized, float) and isfinite(serialized):
        value = str(serialized)
        if value.endswith(".0"):
            value = value[:-2]
        return FloatValueNode(value=value)

    if isinstance(serialized, str):
        return StringValueNode(value=serialized)

    raise TypeError(f"Cannot convert value to AST: {inspect(serialized)}.")


def ast_from_value(value: Any, type_: GraphQLInputType) -> Optional[ValueNode]:
    """
    This is a partial copy paste of the ast_from_value function in
    graphql-core utilities/ast_from_value.py

    Overwrite the if blocks that use recursion and add a new case to return a
    VariableNode when value is a DSLVariable

    Produce a GraphQL Value AST given a Python object.

    :raises graphql.error.GraphQLError: if the value is Undefined, null for a
        Non-Null type, or an invalid input object.
    """
    if isinstance(value, DSLVariable):
        return value.set_type(type_).ast_variable_name

    if is_non_null_type(type_):
        type_ = cast(GraphQLNonNull, type_)
        inner_type = type_.of_type
        ast_value = ast_from_value(value, inner_type)
        if isinstance(ast_value, NullValueNode):
            raise GraphQLError(
                "Received Null value for a Non-Null type " f"{inspect(inner_type)}."
            )
        return ast_value

    # only explicit None, not Undefined or NaN
    if value is None:
        return NullValueNode()

    # undefined
    if value is Undefined:
        raise GraphQLError(f"Received Undefined value for type {inspect(type_)}.")

    # Convert Python list to GraphQL list. If the GraphQLType is a list, but the value
    # is not a list, convert the value using the list's item type.
    if is_list_type(type_):
        type_ = cast(GraphQLList, type_)
        item_type = type_.of_type
        if is_input_object_type(get_named_type(item_type)):
            is_list_value = is_iterable(value)
        else:
            is_list_value = isinstance(value, Iterable) and not isinstance(value, str)
        if is_list_value:
            maybe_value_nodes = (ast_from_value(item, item_type) for item in value)
            value_nodes = tuple(node for node in maybe_value_nodes if node)
            return ListValueNode(values=value_nodes)
        return ast_from_value(value, item_type)

    # Populate the fields of the input object by creating ASTs from each value in the
    # Python dict according to the fields in the input type.
    if is_input_object_type(type_):
        if not isinstance(value, Mapping):
            raise GraphQLError(
                f"Expected value of type '{type_}' to be an object, "
                f"found: {inspect(value)}."
            )
        type_ = cast(GraphQLInputObjectType, type_)
        fields = type_.fields
        for name in value:
            if name not in fields:
                raise GraphQLError(
                    f"Field {inspect(name)} is not defined by type '{type_}'."
                )
        for field_name, field in fields.items():
            if field_name not in value and is_required_input_field(field):
                raise GraphQLError(
                    f"Field '{type_}.{field_name}' of required type '{field.type}' "
                    "was not provided."
                )
        field_items = (
            (field_name, ast_from_value(value[field_name], field.type))
            for field_name, field in fields.items()
            if field_name in value
        )
        field_nodes = tuple(
            ObjectFieldNode(name=NameNode(value=field_name), value=field_value)
            for field_name, field_value in field_items
            if field_value
        )
        return ObjectValueNode(fields=field_nodes)

    if is_leaf_type(type_):
        # Since value is an internally represented value, it must be serialized to an
        # externally represented value before converting into an AST.
        serialized = type_.serialize(value)  # type: ignore

        # if the serialized value is a string, then we should use the
        # type to determine if it is an enum, an ID or a normal string
        if isinstance(serialized, str):
            # Enum types use Enum literals.
            if is_enum_type(type_):
                return EnumValueNode(value=serialized)

            # ID types can use Int literals.
            if type_ is GraphQLID and _re_integer_string.match(serialized):
                return IntValueNode(value=serialized)

            return StringValueNode(value=serialized)

        # Some custom scalars will serialize to dicts or lists
        # Providing here a default conversion to AST using our best judgment
        # until graphql-js issue #1817 is solved
        # https://github.com/graphql/graphql-js/issues/1817
        return ast_from_serialized_value_untyped(serialized)

    # Not reachable. All possible input types have been considered.
    raise TypeError(f"Unexpected input type: {inspect(type_)}.")


class DSLSchema:
    """The DSLSchema is the root of the DSL code.

    Attributes of the DSLSchema class are generated automatically
    with the `__getattr__` dunder method in order to generate
    instances of :class:`DSLType`

    .. automethod:: __call__
    .. automethod:: __getattr__
    """

    def __init__(self, schema: GraphQLSchema):
        """Initialize the DSLSchema with the given schema.

        :param schema: a GraphQL Schema provided locally or fetched using
                       an introspection query. Usually `client.schema`
        :type schema: GraphQLSchema

        :raises TypeError: if the argument is not an instance of :class:`GraphQLSchema`
        """

        if not isinstance(schema, GraphQLSchema):
            raise TypeError(
                f"DSLSchema needs a schema as parameter. Received: {type(schema)}"
            )

        self._schema: GraphQLSchema = schema

    @overload
    def __call__(
        self, shortcut: Literal["__typename", "__schema", "__type"]
    ) -> "DSLMetaField": ...  # pragma: no cover

    @overload
    def __call__(
        self, shortcut: Literal["..."]
    ) -> "DSLInlineFragment": ...  # pragma: no cover

    @overload
    def __call__(self, shortcut: Any) -> "DSLDirective": ...  # pragma: no cover

    def __call__(
        self, shortcut: str
    ) -> Union["DSLMetaField", "DSLInlineFragment", "DSLDirective"]:
        """Factory method for creating DSL objects from a shortcut string.

        The shortcut determines which DSL object is created:

          * "__typename", "__schema", "__type" -> :class:`DSLMetaField`
          * "..." -> :class:`DSLInlineFragment`
          * "@<name>" -> :class:`DSLDirective`

        :param shortcut: The shortcut string identifying the DSL object.
        :type shortcut: str

        :return: A DSL object corresponding to the given shortcut.
        :rtype: DSLMetaField | DSLInlineFragment | DSLDirective

        :raises ValueError: If the shortcut is not recognized.
        """

        if shortcut in ("__typename", "__schema", "__type"):
            return DSLMetaField(name=shortcut)
        if shortcut == "...":
            return DSLInlineFragment()
        if shortcut.startswith("@"):
            return DSLDirective(name=shortcut[1:], dsl_schema=self)

        raise ValueError(f"Unsupported shortcut: {shortcut}")

    def __getattr__(self, name: str) -> "DSLType":
        """Attributes of the DSLSchema class are generated automatically
        with this dunder method in order to generate
        instances of :class:`DSLType`

        :return: :class:`DSLType` instance
        :raises AttributeError: if the name is not valid
        """

        type_def: Optional[GraphQLNamedType] = self._schema.get_type(name)

        if type_def is None:
            raise AttributeError(f"Type '{name}' not found in the schema!")

        if not isinstance(type_def, (GraphQLObjectType, GraphQLInterfaceType)):
            raise AttributeError(
                f'Type "{name} ({type_def!r})" is not valid as an attribute of'
                " DSLSchema. Only Object types or Interface types are accepted."
            )

        return DSLType(type_def, self)


class DSLDirective:
    """The DSLDirective represents a GraphQL directive for the DSL code.

    Directives provide a way to describe alternate runtime execution and type validation
    behavior in a GraphQL document.
    """

    def __init__(self, name: str, dsl_schema: DSLSchema):
        r"""Initialize the DSLDirective with the given name and arguments.

        :param name: the name of the directive
        :param dsl_schema: DSLSchema for directive validation and definition lookup

        :raises graphql.error.GraphQLError: if directive not found or not executable
        """
        self._dsl_schema = dsl_schema

        # Find directive definition in schema or built-ins
        directive_def = self._dsl_schema._schema.get_directive(name)

        if directive_def is None:
            # Try to find in built-in directives using specified_directives
            builtins = {builtin.name: builtin for builtin in specified_directives}
            directive_def = builtins.get(name)

        if directive_def is None:
            available: Set[str] = set()
            available.update(f"@{d.name}" for d in self._dsl_schema._schema.directives)
            available.update(f"@{d.name}" for d in specified_directives)
            raise GraphQLError(
                f"Directive '@{name}' not found in schema or built-ins. "
                f"Available directives: {', '.join(sorted(available))}"
            )

        # Check directive has at least one executable location
        executable_locations = {
            DirectiveLocation.QUERY,
            DirectiveLocation.MUTATION,
            DirectiveLocation.SUBSCRIPTION,
            DirectiveLocation.FIELD,
            DirectiveLocation.FRAGMENT_DEFINITION,
            DirectiveLocation.FRAGMENT_SPREAD,
            DirectiveLocation.INLINE_FRAGMENT,
            DirectiveLocation.VARIABLE_DEFINITION,
        }

        if not any(loc in executable_locations for loc in directive_def.locations):
            raise GraphQLError(
                f"Directive '@{name}' is not a valid request executable directive. "
                f"It can only be used in type system locations, not in requests."
            )

        self.directive_def: GraphQLDirective = directive_def
        self.ast_directive = DirectiveNode(name=NameNode(value=name), arguments=())

    @property
    def name(self) -> str:
        """Get the directive name."""
        return self.ast_directive.name.value

    def __call__(self, **kwargs: Any) -> Self:
        """Add arguments by calling the directive like a function.

        :param kwargs: directive arguments
        :return: itself
        """
        return self.args(**kwargs)

    def args(self, **kwargs: Any) -> Self:
        r"""Set the arguments of a directive

        The arguments are parsed to be stored in the AST of this field.

        .. note::
            You can also call the field directly with your arguments.
            :code:`ds("@someDirective").args(value="foo")` is equivalent to:
            :code:`ds("@someDirective")(value="foo")`

        :param \**kwargs: the arguments (keyword=value)

        :return: itself

        :raises AttributeError: if arguments already set for this directive
        :raises graphql.error.GraphQLError:
                if argument doesn't exist in directive definition
        """
        if self.ast_directive.arguments and len(self.ast_directive.arguments) > 0:
            raise AttributeError(f"Arguments for directive @{self.name} already set.")

        errs = []
        for key, value in kwargs.items():
            if key not in self.directive_def.args:
                errs.append(
                    f"Argument '{key}' does not exist in directive '@{self.name}'"
                )
        if errs:
            raise GraphQLError("\n".join(errs))

        # Update AST directive with arguments
        self.ast_directive = DirectiveNode(
            name=NameNode(value=self.name),
            arguments=tuple(
                ArgumentNode(
                    name=NameNode(value=key),
                    value=cast(
                        ValueNode,
                        ast_from_value(value, self.directive_def.args[key].type),
                    ),
                )
                for key, value in kwargs.items()
            ),
        )

        return self

    def __repr__(self) -> str:
        return f"<DSLDirective {print_ast(self.ast_directive)}>"


class DSLDirectable(ABC):
    """Mixin class for DSL elements that can have directives.

    Provides the directives() method for adding GraphQL directives to DSL elements.
    Classes that need immediate AST updates should override the directives() method.
    """

    _directives: Tuple[DSLDirective, ...]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._directives = ()

    @abstractmethod
    def is_valid_directive(self, directive: DSLDirective) -> bool:
        """Check if a directive is valid for this DSL element.

        :param directive: The DSLDirective to validate
        :return: True if the directive can be used at this location
        """
        raise NotImplementedError(
            "Any DSLDirectable concrete class must have an is_valid_directive method"
        )  # pragma: no cover

    def directives(self, *directives: DSLDirective) -> Self:
        r"""Add directives to this DSL element.

        :param \*directives: DSLDirective instances to add
        :return: itself

        :raises graphql.error.GraphQLError: if directive location is invalid
        :raises TypeError: if argument is not a DSLDirective

        Usage:

        .. code-block:: python

            # Using new factory method
            element.directives(ds("@include")(**{"if": var.show}))
            element.directives(ds("@skip")(**{"if": var.hide}))
        """
        validated_directives = []

        for directive in directives:
            if not isinstance(directive, DSLDirective):
                raise TypeError(
                    f"Expected DSLDirective, got {type(directive)}. "
                    f"Use ds('@directiveName') to create directive instances."
                )

            # Validate directive location using the abstract method
            if not self.is_valid_directive(directive):
                # Get valid locations for error message
                valid_locations = [
                    loc.name
                    for loc in directive.directive_def.locations
                    if loc
                    in {
                        DirectiveLocation.QUERY,
                        DirectiveLocation.MUTATION,
                        DirectiveLocation.SUBSCRIPTION,
                        DirectiveLocation.FIELD,
                        DirectiveLocation.FRAGMENT_DEFINITION,
                        DirectiveLocation.FRAGMENT_SPREAD,
                        DirectiveLocation.INLINE_FRAGMENT,
                        DirectiveLocation.VARIABLE_DEFINITION,
                    }
                ]
                raise GraphQLError(
                    f"Invalid directive location: '@{directive.name}' "
                    f"cannot be used on {self.__class__.__name__}. "
                    f"Valid locations for this directive: {', '.join(valid_locations)}"
                )

            validated_directives.append(directive)

        # Update stored directives
        self._directives = self._directives + tuple(validated_directives)

        log.debug(
            f"Added directives {[d.name for d in validated_directives]} to {self!r}"
        )

        return self

    @property
    def directives_ast(self) -> Tuple[DirectiveNode, ...]:
        """Get AST directive nodes for this element."""
        return tuple(directive.ast_directive for directive in self._directives)


class DSLSelectable(DSLDirectable):
    """DSLSelectable is an abstract class which indicates that
    the subclasses can be used as arguments of the
    :meth:`select <gql.dsl.DSLSelector.select>` method.

    Inherited by
    :class:`DSLField <gql.dsl.DSLField>`,
    :class:`DSLFragment <gql.dsl.DSLFragment>`
    :class:`DSLInlineFragment <gql.dsl.DSLInlineFragment>`
    """

    ast_field: Union[FieldNode, InlineFragmentNode, FragmentSpreadNode]

    @staticmethod
    def get_aliased_fields(
        fields: Iterable["DSLSelectable"],
        fields_with_alias: Dict[str, "DSLSelectableWithAlias"],
    ) -> Tuple["DSLSelectable", ...]:
        """
        :meta private:

        Concatenate all the fields (with or without alias) in a Tuple.

        Set the requested alias for the fields with alias.
        """

        return (
            *fields,
            *(field.alias(alias) for alias, field in fields_with_alias.items()),
        )

    def __str__(self) -> str:
        return print_ast(self.ast_field)


class DSLSelectableWithAlias(DSLSelectable):
    """DSLSelectableWithAlias is an abstract class which indicates that
    the subclasses can be selected with an alias.
    """

    ast_field: FieldNode

    def alias(self, alias: str) -> Self:
        """Set an alias

        .. note::
            You can also pass the alias directly at the
            :meth:`select <gql.dsl.DSLSelector.select>` method.
            :code:`ds.Query.human.select(my_name=ds.Character.name)` is equivalent to:
            :code:`ds.Query.human.select(ds.Character.name.alias("my_name"))`

        :param alias: the alias
        :type alias: str
        :return: itself
        """

        self.ast_field = FieldNode(
            name=self.ast_field.name,
            alias=NameNode(value=alias),
            arguments=self.ast_field.arguments,
            directives=self.ast_field.directives,
            selection_set=self.ast_field.selection_set,
        )
        return self


class DSLSelector(ABC):
    """DSLSelector is an abstract class which defines the
    :meth:`select <gql.dsl.DSLSelector.select>` method to select
    children fields in the query.

    Inherited by
    :class:`DSLRootFieldSelector <gql.dsl.DSLRootFieldSelector>`,
    :class:`DSLFieldSelector <gql.dsl.DSLFieldSelector>`
    :class:`DSLFragmentSelector <gql.dsl.DSLFragmentSelector>`
    """

    selection_set: SelectionSetNode

    def __init__(
        self,
        *fields: Union[DSLSelectable, str],
        **fields_with_alias: Union[DSLSelectableWithAlias, str],
    ):
        """:meta private:"""
        self.selection_set = SelectionSetNode(selections=())

        if fields or fields_with_alias:
            self.select(*fields, **fields_with_alias)

    @abstractmethod
    def is_valid_field(self, field: DSLSelectable) -> bool:
        raise NotImplementedError(
            "Any DSLSelector subclass must have a is_valid_field method"
        )  # pragma: no cover

    def _selection_type(self) -> Union[GraphQLObjectType, GraphQLInterfaceType]:
        """Return the GraphQL type in which the fields are selected,
        to find the fields selected by name.

        :meta private:
        """
        raise TypeError(
            f"Fields cannot be selected by name in {self!r}. "
            "Please provide DSLField instances instead."
        )

    def _field_from_name(self, name: str) -> DSLSelectable:
        """Return the field to select from its name.

        :meta private:
        """
        if name == "__typename":
            return DSLMetaField("__typename")

        type_ = self._selection_type()

        field_def = _get_field_definition(type_, name)

        if field_def is None:
            raise GraphQLError(f"Field {name} does not exist in type {type_.name}.")

        formatted_name, field = field_def

        return DSLField(formatted_name, type_, field)

    def select(
        self,
        *fields: Union[DSLSelectable, str],
        **fields_with_alias: Union[DSLSelectableWithAlias, str],
    ) -> Any:
        r"""Select the fields which should be added.

        The fields can also be provided by name as strings, for fields which
        don't need any argument or children field: :code:`select("name")`
        is equivalent to :code:`select(ds.Character.name)`.

        :param \*fields: fields or fragments, or field names
        :type \*fields: DSLSelectable | str
        :param \**fields_with_alias: fields or field names with alias as key
        :type \**fields_with_alias: DSLSelectableWithAlias | str

        :raises TypeError: if an argument is not an instance of :class:`DSLSelectable`
            or a field name, or if fields cannot be selected by name
        :raises graphql.error.GraphQLError: if an argument is not a valid field
        """
        # Get the fields provided by name
        selected_fields: Tuple[DSLSelectable, ...] = tuple(
            self._field_from_name(field) if isinstance(field, str) else field
            for field in fields
        )
        selected_fields_with_alias: Dict[str, DSLSelectableWithAlias] = {
            alias: (
                cast(DSLSelectableWithAlias, self._field_from_name(field))
                if isinstance(field, str)
                else field
            )
            for alias, field in fields_with_alias.items()
        }

        # Concatenate fields without and with alias
        added_fields: Tuple[DSLSelectable, ...] = DSLField.get_aliased_fields(
            selected_fields, selected_fields_with_alias
        )

        # Check that each field is valid
        for field in added_fields:
            if not isinstance(field, DSLSelectable):
                raise TypeError(
                    "Fields should be instances of DSLSelectable. "
                    f"Received: {type(field)}"
                )

            if not self.is_valid_field(field):
                raise GraphQLError(f"Invalid field for {self!r}: {field!r}")

        # Get a list of AST Nodes for each added field
        added_selections: Tuple[
            Union[FieldNode, InlineFragmentNode, FragmentSpreadNode], ...
        ] = tuple(field.ast_field for field in added_fields)

        # Update the current selection list with new selections
        self.selection_set = SelectionSetNode(
            selections=self.selection_set.selections + added_selections
        )

        log.debug(f"Added fields: {added_fields} in {self!r}")


class DSLExecutable(DSLSelector, DSLDirectable):
    """Interface for the root elements which can be executed
    in the :func:`dsl_gql <gql.dsl.dsl_gql>` function

    Inherited by
    :class:`DSLOperation <gql.dsl.DSLOperation>` and
    :class:`DSLFragment <gql.dsl.DSLFragment>`
    """

    variable_definitions: "DSLVariableDefinitions"
    name: Optional[str]
    selection_set: SelectionSetNode

    @property
    @abstractmethod
    def executable_ast(self):
        """Generates the ast for :func:`dsl_gql <gql.dsl.dsl_gql>`."""
        raise NotImplementedError(
            "Any DSLExecutable subclass must have executable_ast property"
        )  # pragma: no cover

    def __init__(
        self,
        *fields: Union[DSLSelectable, str],
        **fields_with_alias: Union[DSLSelectableWithAlias, str],
    ):
        r"""Given arguments of type :class:`DSLSelectable` containing GraphQL requests,
        generate an operation which can be converted to a Document
        using the :func:`dsl_gql <gql.dsl.dsl_gql>`.

        The fields arguments should be either be fragments or
        fields of root GraphQL types
        (Query, Mutation or Subscription) and correspond to the
        operation_type of this operation.

        :param \*fields: root fields or fragments
        :type \*fields: DSLSelectable
        :param \**fields_with_alias: root fields or fragments with alias as key
        :type \**fields_with_alias: DSLSelectable

        :raises TypeError: if an argument is not an instance of :class:`DSLSelectable`
        :raises AssertionError: if an argument is not a field which correspond
                                to the operation type
        """

        self.name = None
        self.variable_definitions = DSLVariableDefinitions()

        DSLSelector.__init__(self, *fields, **fields_with_alias)
        DSLDirectable.__init__(self)


class DSLRootFieldSelector(DSLSelector):
    """Class used to define the
    :meth:`is_valid_field <gql.dsl.DSLRootFieldSelector.is_valid_field>` method
    for root fields for the :meth:`select <gql.dsl.DSLSelector.select>` method.

    Inherited by
    :class:`DSLOperation <gql.dsl.DSLOperation>`
    """

    def is_valid_field(self, field: DSLSelectable) -> bool:
        """Check that a field is valid for a root field.

        For operations, the fields arguments should be fields of root GraphQL types
        (Query, Mutation or Subscription) and correspond to the
        operation_type of this operation.

        the :code:`__typename` field can only be added to Query or Mutation.
        the :code:`__schema` and :code:`__type` field can only be added to Query.
        """

        assert isinstance(self, DSLOperation)

        operation_name = self.operation_type.name

        if isinstance(field, DSLMetaField):
            if field.name in ["__schema", "__type"]:
                return operation_name == "QUERY"
            if field.name == "__typename":
                return operation_name != "SUBSCRIPTION"

        elif isinstance(field, DSLField):

            assert field.dsl_type is not None

            schema = field.dsl_type._dsl_schema._schema

            root_type = None

            if operation_name == "QUERY":
                root_type = schema.query_type
            elif operation_name == "MUTATION":
                root_type = schema.mutation_type
            elif operation_name == "SUBSCRIPTION":
                root_type = schema.subscription_type

            if root_type is None:
                log.error(
                    f"Root type of type {operation_name} not found in the schema!"
                )
                return False

            return field.parent_type.name == root_type.name

        return False


class DSLOperation(DSLExecutable, DSLRootFieldSelector):
    """Interface for GraphQL operations.

    Inherited by
    :class:`DSLQuery <gql.dsl.DSLQuery>`,
    :class:`DSLMutation <gql.dsl.DSLMutation>` and
    :class:`DSLSubscription <gql.dsl.DSLSubscription>`
    """

    operation_type: OperationType

    @property
    def executable_ast(self) -> OperationDefinitionNode:
        """Generates the ast for :func:`dsl_gql <gql.dsl.dsl_gql>`."""

        return OperationDefinitionNode(
            operation=OperationType(self.operation_type),
            selection_set=self.selection_set,
            variable_definitions=self.variable_definitions.get_ast_definitions(),
            name=NameNode(value=self.name) if self.name else None,
            directives=self.directives_ast,
        )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}>"


class DSLQuery(DSLOperation):
    operation_type = OperationType.QUERY

    def is_valid_directive(self, directive: DSLDirective) -> bool:
        """Check if directive is valid for Query operations."""
        return DirectiveLocation.QUERY in directive.directive_def.locations


class DSLMutation(DSLOperation):
    operation_type = OperationType.MUTATION

    def is_valid_directive(self, directive: DSLDirective) -> bool:
        """Check if directive is valid for Mutation operations."""
        return DirectiveLocation.MUTATION in directive.directive_def.locations


class DSLSubscription(DSLOperation):
    operation_type = OperationType.SUBSCRIPTION

    def is_valid_directive(self, directive: DSLDirective) -> bool:
        """Check if directive is valid for Subscription operations."""
        return DirectiveLocation.SUBSCRIPTION in directive.directive_def.locations


def _get_strictest_type(
    first: GraphQLInputType, second: GraphQLInputType
) -> Optional[GraphQLInputType]:
    """Return the type of a variable which can be used for both types,
    or None if the types are incompatible."""

    if isinstance(first, GraphQLNonNull) or isinstance(second, GraphQLNonNull):
        nullable_type = _get_strictest_type(
            first.of_type if isinstance(first, GraphQLNonNull) else first,
            second.of_type if isinstance(second, GraphQLNonNull) else second,
        )
        return (
            None if nullable_type is None else GraphQLNonNull(cast(Any, nullable_type))
        )

    if isinstance(first, GraphQLList) and isinstance(second, GraphQLList):
        item_type = _get_strictest_type(first.of_type, second.of_type)
        return None if item_type is None else GraphQLList(item_type)

    return first if first is second else None


class DSLVariable(DSLDirectable):
    """The DSLVariable represents a single variable defined in a GraphQL operation

    Instances of this class are generated for you automatically as attributes
    of the :class:`DSLVariableDefinitions`

    The type of the variable is set by the :class:`DSLField` instance that receives it
    in the :meth:`args <gql.dsl.DSLField.args>` method.
    """

    def __init__(self, name: str):
        """:meta private:"""
        self.name = name
        self.ast_variable_type: Optional[TypeNode] = None
        self.ast_variable_name = VariableNode(name=NameNode(value=self.name))
        self.default_value = None
        self.type: Optional[GraphQLInputType] = None

        DSLDirectable.__init__(self)

    def to_ast_type(self, type_: GraphQLInputType) -> TypeNode:
        if is_wrapping_type(type_):
            if isinstance(type_, GraphQLList):
                return ListTypeNode(type=self.to_ast_type(type_.of_type))

            elif isinstance(type_, GraphQLNonNull):
                return NonNullTypeNode(
                    type=cast(
                        Union[NamedTypeNode, ListTypeNode],
                        self.to_ast_type(type_.of_type),
                    )
                )

        assert isinstance(
            type_, (GraphQLScalarType, GraphQLEnumType, GraphQLInputObjectType)
        )

        return NamedTypeNode(name=NameNode(value=type_.name))

    def set_type(self, type_: GraphQLInputType) -> Self:
        """Set the type of the variable from the argument which receives it.

        If the variable is used multiple times, keep the strictest type
        (:code:`ID!` if it is used both for :code:`ID!` and :code:`ID`).
        If the types are incompatible, the last one is used.
        """
        if self.type is not None:
            type_ = _get_strictest_type(self.type, type_) or type_

        self.type = type_
        self.ast_variable_type = self.to_ast_type(type_)
        return self

    def default(self, default_value: Any) -> Self:
        self.default_value = default_value
        return self

    def is_valid_directive(self, directive: DSLDirective) -> bool:
        """Check if directive is valid for Variable definitions."""
        for arg in directive.ast_directive.arguments or ():
            # Variables are not allowed in constant locations, including
            # nested inside list or object argument values.
            values: List[ValueNode] = [arg.value]
            while values:
                value = values.pop()
                if isinstance(value, VariableNode):
                    raise GraphQLError(
                        f"Directive @{directive.name} argument value has "
                        f"unexpected variable '${value.name.value}' "
                        "in constant location."
                    )
                elif isinstance(value, ListValueNode):
                    values.extend(reversed(value.values))
                elif isinstance(value, ObjectValueNode):
                    values.extend(field.value for field in reversed(value.fields))
        return (
            DirectiveLocation.VARIABLE_DEFINITION in directive.directive_def.locations
        )


class DSLVariableDefinitions:
    """The DSLVariableDefinitions represents variable definitions in a GraphQL operation

    Instances of this class have to be created and set as the `variable_definitions`
    attribute of a DSLOperation instance

    Attributes of the DSLVariableDefinitions class are generated automatically
    with the `__getattr__` dunder method in order to generate
    instances of :class:`DSLVariable`, that can then be used as values
    in the :meth:`args <gql.dsl.DSLField.args>` method.

    .. automethod:: __getattr__
    """

    def __init__(self):
        """:meta private:"""
        self.variables: Dict[str, DSLVariable] = {}

    def __getattr__(self, name: str) -> DSLVariable:
        """Attributes of the DSLVariableDefinitions class are generated automatically
        with this dunder method in order to generate
        instances of :class:`DSLVariable`

        :return: :class:`DSLVariable` instance
        """
        if name not in self.variables:
            self.variables[name] = DSLVariable(name)
        return self.variables[name]

    def get_ast_definitions(self) -> Tuple[VariableDefinitionNode, ...]:
        """
        :meta private:

        Return a list of VariableDefinitionNodes for each variable with a type
        """
        return tuple(
            VariableDefinitionNode(
                type=cast(TypeNode, var.ast_variable_type),
                variable=var.ast_variable_name,
                default_value=(
                    None
                    if var.default_value is None
                    else ast_from_value(var.default_value, var.type)
                ),
                directives=cast(Tuple[ConstDirectiveNode, ...], var.directives_ast),
            )
            for var in self.variables.values()
            if var.type is not None  # only variables used
        )


def _get_field_definition(
    type_: Union[GraphQLObjectType, GraphQLInterfaceType], name: str
) -> Optional[Tuple[str, GraphQLField]]:
    """Return the name and the definition of a field of a type,
    with the name also accepted in snake_case, or None if not found."""

    camel_cased_name = to_camel_case(name)

    if name in type_.fields:
        return name, type_.fields[name]
    elif camel_cased_name in type_.fields:
        return camel_cased_name, type_.fields[camel_cased_name]

    return None


class DSLType:
    """The DSLType represents a GraphQL type for the DSL code.

    It can be a root type (Query, Mutation or Subscription).
    Or it can be any other object type (Human in the StarWars schema).
    Or it can be an interface type (Character in the StarWars schema).

    Instances of this class are generated for you automatically as attributes
    of the :class:`DSLSchema`

    Attributes of the DSLType class are generated automatically
    with the `__getattr__` dunder method in order to generate
    instances of :class:`DSLField`

    .. automethod:: __getattr__
    """

    def __init__(
        self,
        graphql_type: Union[GraphQLObjectType, GraphQLInterfaceType],
        dsl_schema: DSLSchema,
    ):
        """Initialize the DSLType with the GraphQL type.

        .. warning::
            Don't instantiate this class yourself.
            Use attributes of the :class:`DSLSchema` instead.

        :param graphql_type: the GraphQL type definition from the schema
        :param dsl_schema: reference to the DSLSchema which created this type
        """
        self._type: Union[GraphQLObjectType, GraphQLInterfaceType] = graphql_type
        self._dsl_schema = dsl_schema
        log.debug(f"Creating {self!r})")

    def __getattr__(self, name: str) -> "DSLField":
        """Attributes of the DSLType class are generated automatically
        with this dunder method in order to generate
        instances of :class:`DSLField`

        :return: :class:`DSLField` instance
        :raises AttributeError: if the field name does not exist in the type
        """
        field_def = _get_field_definition(self._type, name)

        if field_def is None:
            raise AttributeError(
                f"Field {name} does not exist in type {self._type.name}."
            )

        formatted_name, field = field_def

        return DSLField(formatted_name, self._type, field, self)

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} {self._type!r}>"


class DSLFragmentSelector(DSLSelector):
    """Class used to define the
    :meth:`is_valid_field <gql.dsl.DSLFragmentSelector.is_valid_field>` method
    for fragments for the :meth:`select <gql.dsl.DSLSelector.select>` method.

    Inherited by
    :class:`DSLFragment <gql.dsl.DSLFragment>`,
    :class:`DSLInlineFragment <gql.dsl.DSLInlineFragment>`
    """

    def is_valid_field(self, field: DSLSelectable) -> bool:
        """Check that a field is valid."""

        assert isinstance(self, (DSLFragment, DSLInlineFragment))

        if isinstance(field, (DSLFragment, DSLFragmentSpread, DSLInlineFragment)):
            return True

        assert isinstance(field, DSLField)

        if isinstance(field, DSLMetaField):
            return field.name == "__typename"

        fragment_type = self._type

        assert fragment_type is not None

        if field.name in fragment_type.fields.keys():
            return fragment_type.fields[field.name].type == field.field.type

        return False

    def _selection_type(self) -> Union[GraphQLObjectType, GraphQLInterfaceType]:
        """:meta private:"""
        fragment_type = getattr(self, "_type", None)

        if fragment_type is None:
            raise AttributeError(
                "Missing type condition. Please use .on(type_condition) method"
            )

        return fragment_type


class DSLFieldSelector(DSLSelector):
    """Class used to define the
    :meth:`is_valid_field <gql.dsl.DSLFieldSelector.is_valid_field>` method
    for fields for the :meth:`select <gql.dsl.DSLSelector.select>` method.

    Inherited by
    :class:`DSLField <gql.dsl.DSLField>`,
    """

    def is_valid_field(self, field: DSLSelectable) -> bool:
        """Check that a field is valid."""

        assert isinstance(self, DSLField)

        if isinstance(field, (DSLFragment, DSLFragmentSpread, DSLInlineFragment)):
            return True

        assert isinstance(field, DSLField)

        if isinstance(field, DSLMetaField):
            return field.name == "__typename"

        parent_type = get_named_type(self.field.type)

        if not isinstance(parent_type, (GraphQLInterfaceType, GraphQLObjectType)):
            return False

        if field.name in parent_type.fields.keys():
            return parent_type.fields[field.name].type == field.field.type

        return False

    def _selection_type(self) -> Union[GraphQLObjectType, GraphQLInterfaceType]:
        """:meta private:"""
        assert isinstance(self, DSLField)

        field_type = get_named_type(self.field.type)

        if not isinstance(field_type, (GraphQLObjectType, GraphQLInterfaceType)):
            raise GraphQLError(f"Fields cannot be selected by name in {self!r}.")

        return field_type


class DSLField(DSLSelectableWithAlias, DSLFieldSelector):
    """The DSLField represents a GraphQL field for the DSL code.

    Instances of this class are generated for you automatically as attributes
    of the :class:`DSLType`

    If this field contains children fields, then you need to select which ones
    you want in the request using the :meth:`select <gql.dsl.DSLField.select>`
    method.
    """

    _type: Union[GraphQLObjectType, GraphQLInterfaceType]
    ast_field: FieldNode
    field: GraphQLField

    def __init__(
        self,
        name: str,
        parent_type: Union[GraphQLObjectType, GraphQLInterfaceType],
        field: GraphQLField,
        dsl_type: Optional[DSLType] = None,
    ):
        """Initialize the DSLField.

        .. warning::
            Don't instantiate this class yourself.
            Use attributes of the :class:`DSLType` instead.

        :param name: the name of the field
        :param parent_type: the GraphQL type definition from the schema of the
                            parent type of the field
        :param field: the GraphQL field definition from the schema
        :param dsl_type: reference of the DSLType instance which created this field
        """
        self.parent_type = parent_type
        self.field = field
        self.ast_field = FieldNode(
            name=NameNode(value=name),
            arguments=(),
            directives=(),
        )
        self.dsl_type = dsl_type

        log.debug(f"Creating {self!r}")

        DSLSelector.__init__(self)
        DSLDirectable.__init__(self)

    @property
    def name(self):
        """:meta private:"""
        return self.ast_field.name.value

    def __call__(self, **kwargs: Any) -> Self:
        return self.args(**kwargs)

    def args(self, **kwargs: Any) -> Self:
        r"""Set the arguments of a field

        The arguments are parsed to be stored in the AST of this field.

        .. note::
            You can also call the field directly with your arguments.
            :code:`ds.Query.human(id=1000)` is equivalent to:
            :code:`ds.Query.human.args(id=1000)`

        :param \**kwargs: the arguments (keyword=value)
        :return: itself

        :raises KeyError: if any of the provided arguments does not exist
                          for this field.
        """

        assert self.ast_field.arguments is not None

        new_arguments = self.ast_field.arguments + tuple(
            ArgumentNode(
                name=NameNode(value=name),
                value=cast(
                    ValueNode,
                    ast_from_value(value, self._get_argument(name).type),
                ),
            )
            for name, value in kwargs.items()
        )
        self.ast_field = FieldNode(
            name=self.ast_field.name,
            alias=self.ast_field.alias,
            arguments=new_arguments,
            directives=self.ast_field.directives,
            selection_set=self.ast_field.selection_set,
        )

        log.debug(f"Added arguments {kwargs} in field {self!r})")

        return self

    def _get_argument(self, name: str) -> GraphQLArgument:
        """Method used to return the GraphQLArgument definition
        of an argument from its name.

        :raises KeyError: if the provided argument does not exist
                          for this field.
        """
        arg = self.field.args.get(name)

        if arg is None:
            raise KeyError(f"Argument {name} does not exist in {self.field}.")

        return arg

    def select(
        self,
        *fields: Union[DSLSelectable, str],
        **fields_with_alias: Union[DSLSelectableWithAlias, str],
    ) -> Self:
        """Calling :meth:`select <gql.dsl.DSLSelector.select>` method with
        corrected typing hints
        """

        super().select(*fields, **fields_with_alias)
        self.ast_field = FieldNode(
            name=self.ast_field.name,
            alias=self.ast_field.alias,
            arguments=self.ast_field.arguments,
            directives=self.ast_field.directives,
            selection_set=self.selection_set,
        )

        return self

    def select_all(
        self,
        level: int = 1,
        *,
        include_deprecated: bool = False,
        include_typename: bool = False,
    ) -> Self:
        """Select all the possible children fields of this field,
        up to the provided nesting level.

        With :code:`level=1`, only the leaf fields (scalars and enums) are selected.
        With :code:`level=2`, the object fields are also selected,
        with their own leaf fields, and so on.

        - Fields with required arguments are not selected,
          as no argument is provided.
        - Object fields without any selectable children field
          at the last level are not selected.
        - For union types, an inline fragment is selected for each possible type.
          If a field has a type which conflicts with the field of the same name
          of a previous possible type, it is selected with an alias made of
          the field name and the type name (:code:`rating_Magazine`).
        - For interface types, only the fields of the interface are selected.

        .. warning::
            The size of the query, and of the result, can grow very fast
            with the nesting level.

        :param level: number of nested levels of fields to select (Default: 1)
        :param include_deprecated: also select the deprecated fields
            (Default: False)
        :param include_typename: also select the :code:`__typename` meta-field
            in each selection (Default: False)
        :raises ValueError: if the level is lower than 1
        :raises graphql.error.GraphQLError: if this field has no children fields,
            or if no field can be selected
        """
        field_type = get_named_type(self.field.type)

        if not isinstance(
            field_type, (GraphQLObjectType, GraphQLInterfaceType, GraphQLUnionType)
        ):
            raise GraphQLError(f"{self!r} has no children fields to select.")

        return self.select(
            *_select_all_fields(
                field_type,
                level,
                include_deprecated=include_deprecated,
                include_typename=include_typename,
            )
        )

    def directives(self, *directives: DSLDirective) -> Self:
        """Add directives to this field."""
        super().directives(*directives)
        self.ast_field = FieldNode(
            name=self.ast_field.name,
            alias=self.ast_field.alias,
            arguments=self.ast_field.arguments,
            directives=self.directives_ast,
            selection_set=self.ast_field.selection_set,
        )

        return self

    def is_valid_directive(self, directive: DSLDirective) -> bool:
        """Check if directive is valid for Field locations."""
        return DirectiveLocation.FIELD in directive.directive_def.locations

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} {self.parent_type.name}" f"::{self.name}>"


class DSLMetaField(DSLField):
    """DSLMetaField represents a GraphQL meta-field for the DSL code.

    meta-fields are reserved field in the GraphQL type system prefixed with
    "__" two underscores and used for introspection.
    """

    meta_type = GraphQLObjectType(
        "meta_field",
        fields={
            "__typename": GraphQLField(GraphQLString),
            "__schema": GraphQLField(
                cast(GraphQLObjectType, introspection_types["__Schema"])
            ),
            "__type": GraphQLField(
                cast(GraphQLObjectType, introspection_types["__Type"]),
                args={"name": GraphQLArgument(type_=GraphQLNonNull(GraphQLString))},
            ),
        },
    )

    def __init__(self, name: str):
        """Initialize the meta-field.

        :param name: the name between __typename, __schema or __type
        """

        try:
            field = self.meta_type.fields[name]
        except KeyError:
            raise GraphQLError(f'Invalid meta-field "{name}"')

        super().__init__(name, self.meta_type, field)

    def is_valid_directive(self, directive: DSLDirective) -> bool:
        """Check if directive is valid for MetaField locations (same as Field)."""
        return DirectiveLocation.FIELD in directive.directive_def.locations


class DSLInlineFragment(DSLSelectable, DSLFragmentSelector):
    """DSLInlineFragment represents an inline fragment for the DSL code."""

    _type: Union[GraphQLObjectType, GraphQLInterfaceType]
    ast_field: InlineFragmentNode

    def __init__(
        self,
        *fields: Union[DSLSelectable, str],
        **fields_with_alias: Union[DSLSelectableWithAlias, str],
    ):
        r"""Initialize the DSLInlineFragment.

        :param \*fields: new children fields
        :type \*fields: DSLSelectable (DSLField, DSLFragment or DSLInlineFragment)
        :param \**fields_with_alias: new children fields with alias as key
        :type \**fields_with_alias: DSLField
        """

        log.debug(f"Creating {self!r}")

        self.ast_field = InlineFragmentNode(
            selection_set=SelectionSetNode(selections=()),
            directives=(),
        )

        DSLSelector.__init__(self, *fields, **fields_with_alias)
        DSLDirectable.__init__(self)

    def select(
        self,
        *fields: Union[DSLSelectable, str],
        **fields_with_alias: Union[DSLSelectableWithAlias, str],
    ) -> Self:
        """Calling :meth:`select <gql.dsl.DSLSelector.select>` method with
        corrected typing hints
        """
        super().select(*fields, **fields_with_alias)
        self.ast_field = InlineFragmentNode(
            selection_set=self.selection_set,
            type_condition=self.ast_field.type_condition,
            directives=self.ast_field.directives,
        )

        return self

    def on(self, type_condition: DSLType) -> Self:
        """Provides the GraphQL type of this inline fragment."""
        return self._on_type(type_condition._type)

    def _on_type(self, type_: Union[GraphQLObjectType, GraphQLInterfaceType]) -> Self:
        self._type = type_
        self.ast_field = InlineFragmentNode(
            selection_set=self.ast_field.selection_set,
            type_condition=NamedTypeNode(name=NameNode(value=self._type.name)),
            directives=self.ast_field.directives,
        )
        return self

    def select_all(
        self,
        level: int = 1,
        *,
        include_deprecated: bool = False,
        include_typename: bool = False,
    ) -> Self:
        """Select all the possible fields of the type of this inline fragment,
        up to the provided nesting level.

        See :meth:`DSLField.select_all <gql.dsl.DSLField.select_all>`.

        :param level: number of nested levels of fields to select (Default: 1)
        :param include_deprecated: also select the deprecated fields
            (Default: False)
        :param include_typename: also select the :code:`__typename` meta-field
            in each selection (Default: False)
        :raises ValueError: if the level is lower than 1
        :raises AttributeError: if a type has not been provided
        :raises graphql.error.GraphQLError: if no field can be selected
        """
        if not hasattr(self, "_type"):
            raise AttributeError(
                "Missing type condition. Please use .on(type_condition) method"
            )

        return self.select(
            *_select_all_fields(
                self._type,
                level,
                include_deprecated=include_deprecated,
                include_typename=include_typename,
            )
        )

    def directives(self, *directives: DSLDirective) -> Self:
        """Add directives to this inline fragment.

        Inline fragments support all directive types through auto-validation.
        """
        super().directives(*directives)
        self.ast_field = InlineFragmentNode(
            selection_set=self.ast_field.selection_set,
            type_condition=self.ast_field.type_condition,
            directives=self.directives_ast,
        )
        return self

    def __repr__(self) -> str:
        type_info = ""

        try:
            type_info += f" on {self._type.name}"
        except AttributeError:
            pass

        return f"<{self.__class__.__name__}{type_info}>"

    def is_valid_directive(self, directive: DSLDirective) -> bool:
        """Check if directive is valid for Inline Fragment locations."""
        return DirectiveLocation.INLINE_FRAGMENT in directive.directive_def.locations


class DSLFragmentSpread(DSLSelectable):
    """Represents a fragment spread (usage) with its own directives.

    This class is created by calling .spread() on a DSLFragment and allows
    adding directives specific to the FRAGMENT_SPREAD location.
    """

    ast_field: FragmentSpreadNode
    _fragment: "DSLFragment"

    def __init__(self, fragment: "DSLFragment"):
        """Initialize a fragment spread from a fragment definition.

        :param fragment: The DSLFragment to create a spread from
        """
        self._fragment = fragment
        self.ast_field = FragmentSpreadNode(
            name=NameNode(value=fragment.name), directives=()
        )

        log.debug(f"Creating fragment spread for {fragment.name}")

        DSLDirectable.__init__(self)

    @property
    def name(self) -> str:
        """:meta private:"""
        return self.ast_field.name.value

    def directives(self, *directives: DSLDirective) -> Self:
        """Add directives to this fragment spread.

        Fragment spreads support all directive types through auto-validation.
        """
        super().directives(*directives)
        self.ast_field = FragmentSpreadNode(
            name=self.ast_field.name,
            directives=self.directives_ast,
        )
        return self

    def is_valid_directive(self, directive: DSLDirective) -> bool:
        """Check if directive is valid for Fragment Spread locations."""
        return DirectiveLocation.FRAGMENT_SPREAD in directive.directive_def.locations

    def __repr__(self) -> str:
        return f"<DSLFragmentSpread {self.name}>"


class DSLFragment(DSLSelectable, DSLFragmentSelector, DSLExecutable):
    """DSLFragment represents a named GraphQL fragment for the DSL code."""

    _type: Optional[Union[GraphQLObjectType, GraphQLInterfaceType]]
    ast_field: FragmentSpreadNode

    def __init__(
        self,
        name: str,
    ):
        r"""Initialize the DSLFragment.

        :param name: the name of the fragment
        :type name: str
        """

        DSLExecutable.__init__(self)

        self.ast_field = FragmentSpreadNode(name=NameNode(value=name), directives=())

        self._type = None

        log.debug(f"Creating {self!r}")

    @property
    def name(self) -> str:
        """:meta private:"""
        return self.ast_field.name.value

    @name.setter
    def name(self, value: str) -> None:
        """:meta private:"""
        if hasattr(self, "ast_field"):
            self.ast_field = FragmentSpreadNode(
                name=NameNode(value=value),
                directives=self.ast_field.directives,
            )

    def spread(self) -> DSLFragmentSpread:
        """Create a fragment spread that can have its own directives.

        This allows adding directives specific to the FRAGMENT_SPREAD location,
        separate from directives on the fragment definition itself.

        :return: DSLFragmentSpread instance for this fragment
        """
        return DSLFragmentSpread(self)

    def select(
        self,
        *fields: Union[DSLSelectable, str],
        **fields_with_alias: Union[DSLSelectableWithAlias, str],
    ) -> Self:
        """Calling :meth:`select <gql.dsl.DSLSelector.select>` method with
        corrected typing hints
        """
        if self._type is None:
            raise AttributeError(
                "Missing type condition. Please use .on(type_condition) method"
            )

        super().select(*fields, **fields_with_alias)

        return self

    def select_all(
        self,
        level: int = 1,
        *,
        include_deprecated: bool = False,
        include_typename: bool = False,
    ) -> Self:
        """Select all the possible fields of the type of this fragment,
        up to the provided nesting level.

        See :meth:`DSLField.select_all <gql.dsl.DSLField.select_all>`.

        :param level: number of nested levels of fields to select (Default: 1)
        :param include_deprecated: also select the deprecated fields
            (Default: False)
        :param include_typename: also select the :code:`__typename` meta-field
            in each selection (Default: False)
        :raises ValueError: if the level is lower than 1
        :raises AttributeError: if a type has not been provided
        :raises graphql.error.GraphQLError: if no field can be selected
        """
        if self._type is None:
            raise AttributeError(
                "Missing type condition. Please use .on(type_condition) method"
            )

        return self.select(
            *_select_all_fields(
                self._type,
                level,
                include_deprecated=include_deprecated,
                include_typename=include_typename,
            )
        )

    def on(self, type_condition: DSLType) -> Self:
        """Provides the GraphQL type of this fragment.

        :param type_condition: the provided type
        :type type_condition: DSLType
        """

        self._type = type_condition._type

        return self

    @property
    def executable_ast(self) -> FragmentDefinitionNode:
        """Generates the ast for :func:`dsl_gql <gql.dsl.dsl_gql>`.

        :raises AttributeError: if a type has not been provided
        """
        assert self.name is not None

        if self._type is None:
            raise AttributeError(
                "Missing type condition. Please use .on(type_condition) method"
            )

        fragment_variable_definitions = self.variable_definitions.get_ast_definitions()

        variable_definition_kwargs: Dict[str, Any]

        if len(fragment_variable_definitions) == 0:
            """Fragment variable definitions are obsolete and only supported on
            graphql-core if the Parser is initialized with:
            allow_legacy_fragment_variables=True.

            We will not provide variable_definitions instead of providing an empty
            tuple to be coherent with how it works by default on graphql-core.
            """
            variable_definition_kwargs = {}
        else:
            variable_definition_kwargs = {
                "variable_definitions": fragment_variable_definitions
            }

        return FragmentDefinitionNode(
            type_condition=NamedTypeNode(name=NameNode(value=self._type.name)),
            selection_set=self.selection_set,
            name=NameNode(value=self.name),
            directives=self.directives_ast,
            **variable_definition_kwargs,
        )

    def is_valid_directive(self, directive: DSLDirective) -> bool:
        """Check if directive is valid for Fragment Definition locations."""
        return (
            DirectiveLocation.FRAGMENT_DEFINITION in directive.directive_def.locations
        )

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} {self.name!s}>"


def dsl_gql(
    *operations: DSLExecutable, **operations_with_name: DSLExecutable
) -> GraphQLRequest:
    r"""Given arguments instances of :class:`DSLExecutable`
    containing GraphQL operations or fragments,
    generate a Document which can be executed later in a
    gql client or a gql session.

    Similar to the :func:`gql.gql` function but instead of parsing a python
    string to describe the request, we are using operations which have been generated
    dynamically using instances of :class:`DSLField`, generated
    by instances of :class:`DSLType` which themselves originated from
    a :class:`DSLSchema` class.

    :param \*operations: the GraphQL operations and fragments
    :type \*operations: DSLQuery, DSLMutation, DSLSubscription, DSLFragment
    :param \**operations_with_name: the GraphQL operations with an operation name
    :type \**operations_with_name: DSLQuery, DSLMutation, DSLSubscription

    :return: a :class:`GraphQLRequest <gql.GraphQLRequest>`
        which can be later executed or subscribed by a
        :class:`Client <gql.client.Client>`, by an
        :class:`async session <gql.client.AsyncClientSession>` or by a
        :class:`sync session <gql.client.SyncClientSession>`

    :raises TypeError: if an argument is not an instance of :class:`DSLExecutable`
    :raises AttributeError: if a type has not been provided in a :class:`DSLFragment`
    """

    # Concatenate operations without and with name
    all_operations: Tuple[DSLExecutable, ...] = (
        *operations,
        *(operation for operation in operations_with_name.values()),
    )

    # Set the operation name
    for name, operation in operations_with_name.items():
        operation.name = name

    # Check the type
    for operation in all_operations:
        if not isinstance(operation, DSLExecutable):
            raise TypeError(
                "Operations should be instances of DSLExecutable "
                "(DSLQuery, DSLMutation, DSLSubscription or DSLFragment).\n"
                f"Received: {type(operation)}."
            )

    document = DocumentNode(
        definitions=tuple(operation.executable_ast for operation in all_operations)
    )

    return GraphQLRequest(document)


_SelectionShape = Tuple[GraphQLOutputType, Tuple[SelectionNode, ...]]


def _have_same_shape(first: DSLField, second: DSLField) -> bool:
    """Check if two fields selected by select_all in different types can be
    returned with the same name in the response.

    See `SameResponseShape
    <https://spec.graphql.org/draft/#SameResponseShape()>`_ in the GraphQL spec.
    """

    def get_children(
        type_: GraphQLOutputType, selections: Iterable[SelectionNode]
    ) -> Iterator[Tuple[str, _SelectionShape]]:
        """Generate the name in the response and the shape of each child field."""
        for node in selections:
            if isinstance(node, InlineFragmentNode):
                # select_all only generates inline fragments for union types
                assert isinstance(type_, GraphQLUnionType)
                assert node.type_condition is not None
                type_name = node.type_condition.name.value
                possible_type = next(t for t in type_.types if t.name == type_name)
                yield from get_children(possible_type, node.selection_set.selections)
            else:
                assert isinstance(node, FieldNode)
                if node.name.value == "__typename":
                    # Always has the same type
                    continue
                assert isinstance(type_, (GraphQLObjectType, GraphQLInterfaceType))
                name = node.alias.value if node.alias else node.name.value
                children = node.selection_set.selections if node.selection_set else ()
                yield name, (type_.fields[node.name.value].type, children)

    def same_shape(first: _SelectionShape, second: _SelectionShape) -> bool:
        first_type, first_selections = first
        second_type, second_selections = second

        # The lists and non-null wrappers should be identical
        while is_wrapping_type(first_type) or is_wrapping_type(second_type):
            if type(first_type) is not type(second_type):
                return False
            first_type = cast(GraphQLWrappingType, first_type).of_type
            second_type = cast(GraphQLWrappingType, second_type).of_type

        if is_leaf_type(first_type) or is_leaf_type(second_type):
            return first_type is second_type

        # The children fields are merged, so they should also have the same shape
        first_children: Dict[str, List[_SelectionShape]] = {}
        for name, shape in get_children(first_type, first_selections):
            first_children.setdefault(name, []).append(shape)

        return all(
            same_shape(first_shape, shape)
            for name, shape in get_children(second_type, second_selections)
            for first_shape in first_children.get(name, ())
        )

    return same_shape(
        (first.field.type, first.selection_set.selections),
        (second.field.type, second.selection_set.selections),
    )


def _select_all_fields(
    type_: Union[GraphQLObjectType, GraphQLInterfaceType, GraphQLUnionType],
    level: int,
    *,
    include_deprecated: bool,
    include_typename: bool,
) -> List[DSLSelectable]:
    """Generate the selection of all the possible fields of a type,
    up to the provided nesting level.

    See :meth:`DSLField.select_all <gql.dsl.DSLField.select_all>`.

    :raises ValueError: if the level is lower than 1
    :raises graphql.error.GraphQLError: if no field can be selected
    """
    if level < 1:
        raise ValueError(f"The level should be at least 1. Received: {level}")

    def select_fields(
        type_: Union[GraphQLObjectType, GraphQLInterfaceType, GraphQLUnionType],
        level: int,
    ) -> List[DSLSelectable]:

        selections: List[DSLSelectable] = []

        if isinstance(type_, GraphQLUnionType):
            # An inline fragment for each possible type, on the same level
            fields_by_name: Dict[str, List[DSLField]] = {}
            for possible_type in type_.types:
                possible_type_fields = select_fields_of_type(possible_type, level)
                for field in possible_type_fields:
                    # Fields with the same name in different possible types
                    # should have the same shape, or else we need an alias
                    same_name_fields = fields_by_name.setdefault(field.name, [])
                    if all(_have_same_shape(field, f) for f in same_name_fields):
                        same_name_fields.append(field)
                    else:
                        field.alias(f"{field.name}_{possible_type.name}")
                if possible_type_fields:
                    selections.append(
                        DSLInlineFragment()
                        ._on_type(possible_type)
                        .select(*possible_type_fields)
                    )
        else:
            selections.extend(select_fields_of_type(type_, level))

        if include_typename:
            selections.append(DSLMetaField("__typename"))

        return selections

    def select_fields_of_type(
        type_: Union[GraphQLObjectType, GraphQLInterfaceType],
        level: int,
    ) -> List[DSLField]:

        selections: List[DSLField] = []

        for name, field in type_.fields.items():

            if field.deprecation_reason is not None and not include_deprecated:
                continue

            # We cannot select a field with required arguments without providing them
            if any(is_required_argument(arg) for arg in field.args.values()):
                continue

            field_type = get_named_type(field.type)

            if is_leaf_type(field_type):
                selections.append(DSLField(name, type_, field))

            elif level > 1:
                assert isinstance(
                    field_type,
                    (GraphQLObjectType, GraphQLInterfaceType, GraphQLUnionType),
                )
                children = select_fields(field_type, level - 1)
                if children:
                    selections.append(DSLField(name, type_, field).select(*children))

        return selections

    selections = select_fields(type_, level)

    if not selections:
        raise GraphQLError(f"No field can be selected in type {type_.name}.")

    return selections
