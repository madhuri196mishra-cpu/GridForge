"""Safe IEC expression parsing for FBD variable references; syntax tree only."""
from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Any

from .fbd import FBDDocument, FBDModelError


class FBDExpressionError(ValueError):
    """Raised when an FBD IEC expression cannot be tokenized or parsed."""


@dataclass(frozen=True, slots=True)
class FBDExpression:
    def to_dict(self) -> dict[str, Any]:
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class FBDLiteral(FBDExpression):
    value: bool | int | float
    data_type: str

    def to_dict(self) -> dict[str, Any]:
        return {"kind": "literal", "value": self.value, "data_type": self.data_type}


@dataclass(frozen=True, slots=True)
class FBDVariableReference(FBDExpression):
    variable_id: str
    name: str
    data_type: str

    def to_dict(self) -> dict[str, Any]:
        return {"kind": "variable", "variable_id": self.variable_id,
                "name": self.name, "data_type": self.data_type}


@dataclass(frozen=True, slots=True)
class FBDUnaryExpression(FBDExpression):
    operator: str
    operand: FBDExpression

    def to_dict(self) -> dict[str, Any]:
        return {"kind": "unary", "operator": self.operator, "operand": self.operand.to_dict()}


@dataclass(frozen=True, slots=True)
class FBDBinaryExpression(FBDExpression):
    operator: str
    left: FBDExpression
    right: FBDExpression

    def to_dict(self) -> dict[str, Any]:
        return {"kind": "binary", "operator": self.operator,
                "left": self.left.to_dict(), "right": self.right.to_dict()}


_TOKEN = re.compile(
    r"\\s*(?:(?P<number>(?:\\d+\\.\\d*|\\.\\d+|\\d+)(?:[eE][+-]?\\d+)?)"
    r"|(?P<identifier>[A-Za-z_][A-Za-z0-9_]*)"
    r"|(?P<operator><=|>=|<>|:=|[()+*/=<>-]))"
)
_PRECEDENCE = {
    "OR": 1, "XOR": 2, "AND": 3,
    "=": 4, "<>": 4, "<": 4, "<=": 4, ">": 4, ">=": 4,
    "+": 5, "-": 5, "*": 6, "/": 6, "MOD": 6,
}


def _tokenize(source: str) -> tuple[tuple[str, str], ...]:
    if not isinstance(source, str) or not source.strip():
        raise FBDExpressionError("Expression source must be a non-empty string.")
    tokens: list[tuple[str, str]] = []
    offset = 0
    while offset < len(source):
        match = _TOKEN.match(source, offset)
        if match is None:
            if not source[offset:].strip():
                break
            raise FBDExpressionError(f"Unsupported expression token at offset {offset}.")
        kind = ("number" if match.group("number") is not None else
                "identifier" if match.group("identifier") is not None else "operator")
        value = match.group(kind)
        if kind == "identifier" and value.upper() in {
            "TRUE", "FALSE", "AND", "OR", "XOR", "NOT", "MOD"
        }:
            value = value.upper()
        if value == ":=":
            raise FBDExpressionError("Assignment is not permitted inside an FBD expression.")
        tokens.append((kind, value))
        offset = match.end()
    return tuple(tokens)


class _Parser:
    def __init__(self, tokens: tuple[tuple[str, str], ...], document: FBDDocument,
                 page_id: str, node_id: str) -> None:
        self.tokens, self.document = tokens, document
        self.page_id, self.node_id, self.index = page_id, node_id, 0

    def _peek(self) -> tuple[str, str] | None:
        return self.tokens[self.index] if self.index < len(self.tokens) else None

    def _take(self) -> tuple[str, str]:
        token = self._peek()
        if token is None:
            raise FBDExpressionError("Unexpected end of expression.")
        self.index += 1
        return token

    def parse(self) -> FBDExpression:
        result = self._binary(1)
        if self._peek() is not None:
            raise FBDExpressionError(f"Unexpected token {self._peek()[1]!r}.")
        return result

    def _binary(self, minimum: int) -> FBDExpression:
        left = self._prefix()
        while (token := self._peek()) is not None:
            operator = token[1].upper()
            precedence = _PRECEDENCE.get(operator, 0)
            if precedence < minimum:
                break
            self._take()
            left = FBDBinaryExpression(operator, left, self._binary(precedence + 1))
        return left

    def _prefix(self) -> FBDExpression:
        kind, value = self._take()
        if kind == "operator" and value in {"+", "-"}:
            return FBDUnaryExpression(value, self._prefix())
        if kind == "identifier" and value == "NOT":
            return FBDUnaryExpression("NOT", self._prefix())
        if kind == "operator" and value == "(":
            result = self._binary(1)
            if self._take() != ("operator", ")"):
                raise FBDExpressionError("Expected closing parenthesis.")
            return result
        if kind == "number":
            try:
                if any(char in value for char in ".eE"):
                    number = float(value)
                    if not math.isfinite(number):
                        raise ValueError
                    return FBDLiteral(number, "LREAL")
                return FBDLiteral(int(value), "DINT")
            except ValueError as exc:
                raise FBDExpressionError(f"Invalid numeric literal {value!r}.") from exc
        if kind == "identifier":
            if value == "TRUE":
                return FBDLiteral(True, "BOOL")
            if value == "FALSE":
                return FBDLiteral(False, "BOOL")
            try:
                variable = self.document.resolve_variable_reference(
                    value, page_id=self.page_id, node_id=self.node_id
                )
            except FBDModelError as exc:
                raise FBDExpressionError(str(exc)) from exc
            return FBDVariableReference(variable.variable_id, variable.name, variable.data_type)
        raise FBDExpressionError(f"Unexpected token {value!r} in expression.")


def parse_fbd_expression(source: str, document: FBDDocument, *,
                         page_id: str, node_id: str) -> FBDExpression:
    """Parse scalar IEC operators and bind names to declared scoped variables.

    Supports unary +, -, NOT; arithmetic +, -, *, /, MOD; comparisons;
    and Boolean AND, OR, XOR. Function calls, assignment, strings, temporal
    literals, implicit conversions and evaluation are deliberately excluded.
    """
    if not isinstance(document, FBDDocument):
        raise TypeError("document must be an FBDDocument.")
    return _Parser(_tokenize(source), document, page_id, node_id).parse()


__all__ = ["FBDExpressionError", "FBDExpression", "FBDLiteral",
           "FBDVariableReference", "FBDUnaryExpression", "FBDBinaryExpression",
           "parse_fbd_expression"]
