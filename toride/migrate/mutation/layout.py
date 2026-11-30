"""Layout helpers for data-item mutants: picture rebuilding, re-layout and the
"layout-safe" rule that decides where the byte length of an item may change.

A length-changing mutant must model *one* mistake on *one* item, not a shifted
record.  So the length of an item may change only when

``same``    the new byte length equals the old one (COMP / COMP-3 buckets), or
``free``    the item lives in a WORKING-STORAGE record that is not an I/O record
            area, neither it nor any ancestor takes part in a REDEFINES, and no
            group above it is ever used as a whole (referenced, VALUE, 88) - the
            bytes of the enclosing groups are then unobservable, or
``filler``  (PIC X only) the next sibling is a blank FILLER that absorbs the
            difference, so every other item keeps its position.
"""
from __future__ import annotations

from toride.migrate.cobol import ir, picture


def numeric_pic(digits: int, scale: int, signed: bool) -> str:
    ip = digits - scale
    s = "S" if signed else ""
    if ip > 0:
        s += "9(%d)" % ip
    if scale > 0:
        s += "V9(%d)" % scale
    return s


def numeric_length(digits: int, signed: bool, usage: str, sign_separate: bool) -> int:
    info = {"category": "numeric", "digits": digits, "size": digits, "signed": signed}
    return picture.storage_size(info, usage, sign_separate)


def set_numeric(it: ir.DataItem, digits: int, scale: int, signed: bool) -> None:
    """Give a numeric item a new shape (picture, digits, scale, sign, byte length)."""
    if not signed:
        it.sign_leading = False
        it.sign_separate = False
    it.digits, it.scale, it.signed = digits, scale, signed
    it.pic = numeric_pic(digits, scale, signed)
    it.pic_expanded = picture.expand(it.pic)
    it.length = numeric_length(digits, signed, it.usage, it.sign_separate)


def set_alnum_length(it: ir.DataItem, length: int) -> None:
    ch = "A" if it.category == "alphabetic" else "X"
    it.pic = "%s(%d)" % (ch, length)
    it.pic_expanded = ch * length
    it.length = length


def relayout(prog: ir.Program) -> None:
    """Recompute group lengths, offsets, OCCURS strides and buffer sizes from the
    (possibly changed) lengths of the elementary items - same rules as the parser."""
    items = prog.items

    def compute_length(it):
        if it.children:
            total = 0
            for ch in it.children:
                child = items[ch]
                n = compute_length(child) * max(child.occurs, 1)
                if child.redefines is None:
                    total += n
            it.length = total
        return it.length

    def assign_offsets(it, dims):
        if it.occurs:
            dims = dims + [ir.Dim(count=it.occurs, stride=it.length, item=it.id)]
        it.dims = [ir.Dim(d.count, d.stride, d.item) for d in dims]
        off = it.offset
        for ch in it.children:
            child = items[ch]
            if child.redefines is not None:
                child.offset = items[child.redefines].offset
            else:
                child.offset = off
                off += child.length * max(child.occurs, 1)
            assign_offsets(child, dims)

    roots = [it for it in items if it.parent is None]
    for it in roots:
        compute_length(it)
    for it in roots:
        it.offset = 0
        assign_offsets(it, [])
    for rid in prog.records:
        items[rid].storage_length = 0
    for it in roots:
        r = items[it.record]
        r.storage_length = max(r.storage_length, it.length * max(it.occurs, 1))
    for fd in prog.files:
        if fd.records:
            fd.record_length = max(items[r].length for r in fd.records)


def ancestors(prog: ir.Program, it: ir.DataItem):
    p = it.parent
    while p is not None:
        a = prog.items[p]
        yield a
        p = a.parent


def is_blank_filler(prog: ir.Program, it: ir.DataItem, redefine_targets: set) -> bool:
    v = it.value
    return (it.is_filler and it.category == "alphanumeric" and not it.children
            and bool(it.pic_expanded) and set(it.pic_expanded) == {"X"}
            and it.occurs == 0 and it.redefines is None and it.id not in redefine_targets
            and not it.conditions and not it.justified_right
            and (v is None or (isinstance(v, ir.Figurative) and v.name == "SPACE")))
