"""IR for the COBOL front end. This module is the single definition (contract 4).

Every node is a dataclass deriving from :class:`Node`.  ``to_dict`` gives a
JSON-serialisable dict with a ``"kind"`` key (the class name); ``from_dict``
rebuilds the tree.  Field meanings are documented in docs/IR.md.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Any, Optional

IR_VERSION = 1

_REGISTRY: dict[str, type] = {}


def _to(v: Any) -> Any:
    if isinstance(v, Node):
        return v.to_dict()
    if isinstance(v, list):
        return [_to(x) for x in v]
    return v


def _from(v: Any) -> Any:
    if isinstance(v, dict) and "kind" in v:
        return from_dict(v)
    if isinstance(v, list):
        return [_from(x) for x in v]
    return v


def from_dict(d: dict) -> "Node":
    cls = _REGISTRY[d["kind"]]
    return cls(**{k: _from(v) for k, v in d.items() if k != "kind"})


@dataclass
class Node:
    def __init_subclass__(cls, **kw):
        super().__init_subclass__(**kw)
        _REGISTRY[cls.__name__] = cls

    @property
    def kind(self) -> str:
        return type(self).__name__

    def to_dict(self) -> dict:
        d: dict[str, Any] = {"kind": type(self).__name__}
        for f in dataclasses.fields(self):
            d[f.name] = _to(getattr(self, f.name))
        return d


# --------------------------------------------------------------------------
# Expressions
# --------------------------------------------------------------------------

@dataclass
class NumLit(Node):
    """Numeric literal. ``value`` is the exact decimal text, e.g. "-12.50"."""
    value: str
    digits: int = 0     # total digit count (integer + fraction)
    scale: int = 0      # digits after the decimal point
    signed: bool = False  # an explicit + or - was written


@dataclass
class StrLit(Node):
    """Alphanumeric literal. One ``str`` character == one byte (latin-1)."""
    value: str


@dataclass
class Figurative(Node):
    """ZERO | SPACE | HIGH-VALUE | LOW-VALUE | QUOTE | ALL (with ``literal``)."""
    name: str
    literal: Optional[str] = None  # only for name == "ALL": the repeated string


@dataclass
class Ref(Node):
    """Reference to a data item (qualification already resolved)."""
    item: int                      # DataItem.id
    name: str                      # item name, for readability only
    subscripts: list = field(default_factory=list)   # list[Expr], outermost first
    refmod_start: Optional[Node] = None              # Expr, 1-based
    refmod_length: Optional[Node] = None             # Expr or None (= to end)
    line: int = 0


@dataclass
class IndexRef(Node):
    """Reference to an index-name declared by OCCURS ... INDEXED BY."""
    name: str
    table: int = -1   # DataItem.id of the item carrying the OCCURS


@dataclass
class BinOp(Node):
    op: str            # "+", "-", "*", "/", "**"
    left: Node = None
    right: Node = None


@dataclass
class UnaryOp(Node):
    op: str            # "-" (unary plus is dropped)
    operand: Node = None


@dataclass
class FuncCall(Node):
    """FUNCTION name(args). ``name`` upper case. See IR.md for per-function notes."""
    name: str
    args: list = field(default_factory=list)
    line: int = 0


# --------------------------------------------------------------------------
# Conditions
# --------------------------------------------------------------------------

@dataclass
class Relation(Node):
    op: str            # "=", "<>", "<", ">", "<=", ">="   (NOT already folded in)
    left: Node = None
    right: Node = None


@dataclass
class ClassCond(Node):
    operand: Node
    cls: str           # NUMERIC | ALPHABETIC | ALPHABETIC-LOWER | ALPHABETIC-UPPER
    negated: bool = False


@dataclass
class SignCond(Node):
    operand: Node
    sign: str          # POSITIVE | NEGATIVE | ZERO
    negated: bool = False


@dataclass
class CondNameRef(Node):
    """Use of an 88-level name. True iff the parent item equals one of its values."""
    item: int                      # DataItem.id of the conditional variable (parent)
    index: int                     # index into DataItem.conditions
    name: str = ""
    subscripts: list = field(default_factory=list)   # for the parent item
    line: int = 0


@dataclass
class And(Node):
    operands: list = field(default_factory=list)


@dataclass
class Or(Node):
    operands: list = field(default_factory=list)


@dataclass
class Not(Node):
    operand: Node = None


# --------------------------------------------------------------------------
# Data division
# --------------------------------------------------------------------------

@dataclass
class ValueRange(Node):
    """One entry of an 88-level VALUE list: a single value or low THRU high."""
    low: Node
    high: Optional[Node] = None


@dataclass
class ConditionName(Node):
    name: str
    values: list = field(default_factory=list)   # list[ValueRange]
    line: int = 0


@dataclass
class Dim(Node):
    """One OCCURS level that applies to an item (its own or an ancestor's)."""
    count: int
    stride: int        # bytes between consecutive occurrences at this level
    item: int          # DataItem.id of the item carrying this OCCURS


@dataclass
class SortKey(Node):
    item: int
    name: str
    ascending: bool = True


@dataclass
class DataItem(Node):
    id: int
    level: int
    name: str                       # upper case; "FILLER" for unnamed items
    is_filler: bool = False
    section: str = "WORKING-STORAGE"  # WORKING-STORAGE | FILE | SPECIAL
    parent: Optional[int] = None
    children: list = field(default_factory=list)     # list[int] ids, source order
    record: int = -1                # id of the 01/77 item whose buffer holds this item
    category: str = "group"         # group | numeric | alphanumeric | alphabetic |
                                    # numeric-edited | alphanumeric-edited
    pic: Optional[str] = None       # PICTURE as written (upper case)
    pic_expanded: Optional[str] = None  # repetitions expanded: "S9(3)V99" -> "S999V99"
    digits: int = 0
    scale: int = 0
    signed: bool = False
    sign_leading: bool = False
    sign_separate: bool = False
    usage: str = "DISPLAY"          # DISPLAY | COMP | COMP-3
    offset: int = 0                 # bytes from start of the record buffer (1st occurrence)
    length: int = 0                 # bytes of ONE occurrence
    occurs: int = 0                 # 0 = no OCCURS on this item
    dims: list = field(default_factory=list)         # list[Dim], outermost first
    indexes: list = field(default_factory=list)      # INDEXED BY names
    keys: list = field(default_factory=list)         # list[SortKey] (for SEARCH ALL)
    redefines: Optional[int] = None  # DataItem.id
    value: Optional[Node] = None     # NumLit | StrLit | Figurative
    justified_right: bool = False
    blank_when_zero: bool = False
    conditions: list = field(default_factory=list)   # list[ConditionName]
    storage_length: int = 0         # roots only: size of the bytearray to allocate
    file: Optional[str] = None      # roots in FILE SECTION: owning file name
    line: int = 0


@dataclass
class FileDef(Node):
    name: str
    assign: str = ""                # external file name ("NAME.DAT")
    assign_item: Optional[int] = None  # if ASSIGN TO a data item (dynamic name)
    organization: str = "SEQUENTIAL"   # LINE SEQUENTIAL | SEQUENTIAL
    optional: bool = False
    status: Optional[Ref] = None    # FILE STATUS item
    records: list = field(default_factory=list)      # list[int] ids of 01 records
    record_length: int = 0          # max length over the records
    line: int = 0


# --------------------------------------------------------------------------
# Statements (every statement has ``line``)
# --------------------------------------------------------------------------

@dataclass
class Move(Node):
    source: Node = None
    targets: list = field(default_factory=list)      # list[Ref]
    line: int = 0


@dataclass
class Initialize(Node):
    targets: list = field(default_factory=list)      # list[Ref]
    line: int = 0


@dataclass
class SetCondition(Node):
    """SET cond-name ... TO TRUE: move the first VALUE of each 88 to its parent."""
    conditions: list = field(default_factory=list)   # list[CondNameRef]
    line: int = 0


@dataclass
class SetIndex(Node):
    """SET targets TO value | UP BY value | DOWN BY value."""
    targets: list = field(default_factory=list)      # list[IndexRef | Ref]
    op: str = "TO"                                   # TO | UP | DOWN
    value: Node = None
    line: int = 0


@dataclass
class ArithTarget(Node):
    ref: Ref
    rounded: bool = False


@dataclass
class Add(Node):
    operands: list = field(default_factory=list)     # list[Expr]
    targets: list = field(default_factory=list)      # list[ArithTarget]
    giving: bool = False
    on_size_error: Optional[list] = None
    not_on_size_error: Optional[list] = None
    line: int = 0


@dataclass
class Subtract(Node):
    operands: list = field(default_factory=list)     # subtrahends
    minuend: Optional[Node] = None                   # only when giving
    targets: list = field(default_factory=list)
    giving: bool = False
    on_size_error: Optional[list] = None
    not_on_size_error: Optional[list] = None
    line: int = 0


@dataclass
class Multiply(Node):
    left: Node = None
    right: Optional[Node] = None                     # only when giving
    targets: list = field(default_factory=list)
    giving: bool = False
    on_size_error: Optional[list] = None
    not_on_size_error: Optional[list] = None
    line: int = 0


@dataclass
class Divide(Node):
    dividend: Optional[Node] = None                  # only when giving
    divisor: Node = None
    targets: list = field(default_factory=list)
    giving: bool = False
    remainder: Optional[Ref] = None
    on_size_error: Optional[list] = None
    not_on_size_error: Optional[list] = None
    line: int = 0


@dataclass
class Compute(Node):
    targets: list = field(default_factory=list)      # list[ArithTarget]
    expr: Node = None
    on_size_error: Optional[list] = None
    not_on_size_error: Optional[list] = None
    line: int = 0


@dataclass
class If(Node):
    cond: Node = None
    then: list = field(default_factory=list)
    else_: Optional[list] = None
    line: int = 0


@dataclass
class EvalSubject(Node):
    mode: str                 # "expr" | "cond" | "true" | "false"
    value: Optional[Node] = None


@dataclass
class WhenObject(Node):
    mode: str                 # "any" | "true" | "false" | "cond" | "value"
    value: Optional[Node] = None     # cond (mode=cond) or low value (mode=value)
    high: Optional[Node] = None      # THRU upper bound (mode=value)
    negated: bool = False            # NOT before a value / range


@dataclass
class WhenClause(Node):
    """Several stacked WHENs sharing one body. ``alternatives[i][j]`` is the
    object for subject j in the i-th WHEN; the body runs if any alternative
    matches all subjects."""
    alternatives: list = field(default_factory=list)  # list[list[WhenObject]]
    body: list = field(default_factory=list)
    line: int = 0


@dataclass
class Evaluate(Node):
    subjects: list = field(default_factory=list)     # list[EvalSubject]
    whens: list = field(default_factory=list)        # list[WhenClause]
    other: Optional[list] = None
    line: int = 0


@dataclass
class ProcRef(Node):
    name: str
    is_section: bool = False
    section: Optional[str] = None    # for a paragraph: its section name (or None)


@dataclass
class VaryClause(Node):
    var: Node = None          # Ref | IndexRef
    start: Node = None        # FROM
    step: Node = None         # BY
    until: Node = None        # condition


@dataclass
class Perform(Node):
    """Out-of-line when ``target`` is set, inline when ``body`` is not None."""
    target: Optional[ProcRef] = None
    thru: Optional[ProcRef] = None
    body: Optional[list] = None
    times: Optional[Node] = None
    until: Optional[Node] = None
    test_after: bool = False
    varying: list = field(default_factory=list)      # list[VaryClause]; [0] outermost
    line: int = 0


@dataclass
class GoTo(Node):
    target: ProcRef = None
    line: int = 0


@dataclass
class Exit(Node):
    what: str = "EXIT"        # EXIT | PARAGRAPH | SECTION | PERFORM | PERFORM CYCLE | PROGRAM
    line: int = 0


@dataclass
class Continue(Node):
    line: int = 0


@dataclass
class NextSentence(Node):
    line: int = 0


@dataclass
class StopRun(Node):
    returning: Optional[Node] = None   # STOP RUN RETURNING/GIVING x
    line: int = 0


@dataclass
class Display(Node):
    items: list = field(default_factory=list)
    no_advancing: bool = False
    upon: str = "STDOUT"      # STDOUT | STDERR
    line: int = 0


@dataclass
class Accept(Node):
    target: Ref = None
    line: int = 0


@dataclass
class StringSource(Node):
    value: Node = None
    delimiter: Optional[Node] = None   # None = DELIMITED BY SIZE


@dataclass
class StringStmt(Node):
    sources: list = field(default_factory=list)
    into: Ref = None
    pointer: Optional[Ref] = None
    on_overflow: Optional[list] = None
    not_on_overflow: Optional[list] = None
    line: int = 0


@dataclass
class UnstringDelim(Node):
    value: Node = None
    all: bool = False


@dataclass
class UnstringInto(Node):
    target: Ref = None
    delimiter_in: Optional[Ref] = None
    count_in: Optional[Ref] = None


@dataclass
class Unstring(Node):
    source: Ref = None
    delimiters: list = field(default_factory=list)   # empty = no DELIMITED BY
    intos: list = field(default_factory=list)
    pointer: Optional[Ref] = None
    tallying: Optional[Ref] = None
    on_overflow: Optional[list] = None
    not_on_overflow: Optional[list] = None
    line: int = 0


@dataclass
class InspectBound(Node):
    """BEFORE/AFTER [INITIAL] phrases; either may be None."""
    before: Optional[Node] = None
    after: Optional[Node] = None


@dataclass
class InspectTally(Node):
    counter: Ref = None
    mode: str = "ALL"         # CHARACTERS | ALL | LEADING | TRAILING
    value: Optional[Node] = None
    bound: InspectBound = None


@dataclass
class InspectReplace(Node):
    mode: str = "ALL"         # CHARACTERS | ALL | LEADING | FIRST | TRAILING
    value: Optional[Node] = None
    by: Node = None
    bound: InspectBound = None


@dataclass
class InspectConvert(Node):
    source: Node = None
    to: Node = None
    bound: InspectBound = None


@dataclass
class Inspect(Node):
    target: Ref = None
    tallying: list = field(default_factory=list)
    replacing: list = field(default_factory=list)
    converting: Optional[InspectConvert] = None
    line: int = 0


@dataclass
class OpenSpec(Node):
    mode: str                 # INPUT | OUTPUT | EXTEND
    file: str = ""


@dataclass
class Open(Node):
    files: list = field(default_factory=list)        # list[OpenSpec], source order
    line: int = 0


@dataclass
class Read(Node):
    file: str = ""
    into: Optional[Ref] = None
    at_end: Optional[list] = None
    not_at_end: Optional[list] = None
    line: int = 0


@dataclass
class Write(Node):
    file: str = ""
    record: Ref = None
    from_: Optional[Node] = None
    line: int = 0


@dataclass
class Close(Node):
    files: list = field(default_factory=list)        # list[str]
    line: int = 0


@dataclass
class SearchWhen(Node):
    cond: Node = None
    body: list = field(default_factory=list)   # may contain NextSentence


@dataclass
class Search(Node):
    """Serial SEARCH (all=False) or binary SEARCH ALL (all=True, one WHEN)."""
    table: Ref = None
    all: bool = False
    varying: Optional[Node] = None
    at_end: Optional[list] = None
    whens: list = field(default_factory=list)
    line: int = 0


# --------------------------------------------------------------------------
# Procedure division structure / program
# --------------------------------------------------------------------------

@dataclass
class Sentence(Node):
    """Statements up to a period. NEXT SENTENCE jumps to the following Sentence."""
    statements: list = field(default_factory=list)
    line: int = 0


@dataclass
class Paragraph(Node):
    name: Optional[str] = None     # None = statements before the first paragraph name
    sentences: list = field(default_factory=list)
    line: int = 0

    @property
    def statements(self) -> list:
        return [s for sen in self.sentences for s in sen.statements]


@dataclass
class Section(Node):
    name: Optional[str] = None     # None = paragraphs outside any SECTION
    paragraphs: list = field(default_factory=list)
    line: int = 0


@dataclass
class Program(Node):
    program_id: str = ""
    source_name: str = ""
    files: list = field(default_factory=list)        # list[FileDef]
    items: list = field(default_factory=list)        # list[DataItem]; items[i].id == i
    records: list = field(default_factory=list)      # ids of 01/77 buffers to allocate
    return_code: int = -1                            # id of the RETURN-CODE item
    sections: list = field(default_factory=list)     # list[Section], source order
    ir_version: int = IR_VERSION

    def item(self, item_id: int) -> DataItem:
        return self.items[item_id]

    def file(self, name: str) -> FileDef:
        for f in self.files:
            if f.name == name:
                return f
        raise KeyError(name)

    def to_json(self, indent: Optional[int] = 2) -> str:
        import json
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=True)

    @staticmethod
    def from_json(text: str) -> "Program":
        import json
        return from_dict(json.loads(text))


def walk(node: Any):
    """Yield every Node under ``node`` (pre-order), including itself."""
    if isinstance(node, Node):
        yield node
        for f in dataclasses.fields(node):
            yield from walk(getattr(node, f.name))
    elif isinstance(node, list):
        for x in node:
            yield from walk(x)
