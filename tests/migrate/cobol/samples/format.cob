000100 IDENTIFICATION DIVISION.                                         FMT00010
000200 program-id. format.                                              FMT00020
000300* a comment line
000400/ a page-eject comment line
000500 data division.
000600 working-storage section.
000700 01  long-text      pic x(80) value "This literal is continued ont
000800-    "o the next line and keeps every character".
000900 01  w-val          pic 9(4) value 12.  *> inline comment
001000 01  w-continued-na
001100-    me             pic x(3) value "abc".
001200D01  debug-item     pic x.
001300 01  Mixed-Case     Pic S9(3)v99 Value -1.5.
001400 01  w-edit         pic zz9.99.
001500
001600 procedure division.
001700 main-para.
001800     display long-text.
001900D    display "debug only".
002000     move 1 to w-val move 2 to w-val
002100     if w-val = 2 display "two" else display "other".
002200     Display Mixed-Case " " w-continued-name
002300         " " w-val.
002400     compute w-edit = w-val * 1.5.
002500     add 1 to w-val; display w-val, w-edit.
002600     display 'single ''quoted'' "text"'.
002700     display "tail"
002800     .
002900     stop run.
