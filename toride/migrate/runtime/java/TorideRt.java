// SPDX-License-Identifier: LGPL-3.0-or-later
//
// toride Java runtime: COBOL data semantics on a byte-array storage model.
// Ported function by function from GnuCOBOL 3.1.2 libcob (move.c, numeric.c,
// common.c, strings.c, termio.c, fileio.c) so that invalid data behaves the
// same way as in the cobc-built original. Java standard library only.
//
// Because it is derived from libcob, THIS FILE ONLY is licensed under the GNU Lesser
// General Public License, version 3 or (at your option) any later version. The rest of
// toride is MIT. This file is copied next to every Java program toride generates, so this
// notice travels with it. License texts: LICENSES/LGPL-3.0-or-later.txt and
// LICENSES/GPL-3.0-or-later.txt (https://www.gnu.org/licenses/).
//
// Portions derived from GnuCOBOL libcob:
//   Copyright (C) Free Software Foundation, Inc. and the GnuCOBOL contributors.
// Modifications (translation to Java): Copyright (C) 2026 yukijames25.
//
// This library is distributed in the hope that it will be useful, but WITHOUT ANY
// WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A
// PARTICULAR PURPOSE. See the GNU Lesser General Public License for more details.
//
// Plan (owner's decision, docs/DECISIONS.md): replace this file with a clean-room
// rewrite written from the COBOL standard and cobc's observed behaviour only, then
// return it to MIT once the differential tests pass.
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.PrintStream;
import java.math.BigDecimal;
import java.math.BigInteger;
import java.math.RoundingMode;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.ArrayList;
import java.util.Arrays;

public final class TorideRt {
    public static final int T_GROUP = 0x01, T_DISPLAY = 0x10, T_BINARY = 0x11, T_PACKED = 0x12,
            T_ALNUM = 0x21, T_ALL = 0x22, T_ALNUMED = 0x23, T_NUMED = 0x24;

    /** A window (buffer, offset, size) plus picture/usage attributes. */
    public static final class Field {
        public final byte[] b;
        public final int off, size, type, digits, scale;
        public final boolean sign, lead, sep, just, bwz;
        final char[] ps;
        final int[] pc;

        Field(byte[] b, int off, int size, int type, int digits, int scale, boolean sign, boolean lead,
              boolean sep, boolean just, boolean bwz, char[] ps, int[] pc) {
            this.b = b; this.off = off; this.size = size; this.type = type; this.digits = digits;
            this.scale = scale; this.sign = sign; this.lead = lead; this.sep = sep; this.just = just;
            this.bwz = bwz; this.ps = ps; this.pc = pc;
        }
        /** Same item, shifted by delta bytes (OCCURS addressing). */
        public Field at(long delta) {
            if (delta == 0) return this;
            return new Field(b, (int) (off + delta), size, type, digits, scale, sign, lead, sep, just, bwz, ps, pc);
        }
        /** Reference modification (start is 1-based). */
        public Field ref(long start, long len) {
            return new Field(b, (int) (off + start - 1), (int) len, T_ALNUM, 0, 0, false, false, false, false, false, null, null);
        }
        public Field ref(long start) { return ref(start, size - start + 1); }
        int dOff() { return off + ((sign && sep && lead) ? 1 : 0); }
        int dSize() { return size - ((sign && sep) ? 1 : 0); }
        boolean isNumeric() { return (type & 0x10) != 0 && type != T_GROUP; }
        public byte[] bytes() { return Arrays.copyOfRange(b, off, off + size); }
    }

    public static Field alnum(byte[] b, int off, int size, boolean just) {
        return new Field(b, off, size, T_ALNUM, 0, 0, false, false, false, just, false, null, null);
    }
    public static Field group(byte[] b, int off, int size) {
        return new Field(b, off, size, T_GROUP, 0, 0, false, false, false, false, false, null, null);
    }
    public static Field display(byte[] b, int off, int size, int digits, int scale, boolean sign, boolean lead, boolean sep, boolean bwz) {
        return new Field(b, off, size, T_DISPLAY, digits, scale, sign, lead, sep, false, bwz, null, null);
    }
    public static Field binary(byte[] b, int off, int size, int digits, int scale, boolean sign) {
        return new Field(b, off, size, T_BINARY, digits, scale, sign, false, false, false, false, null, null);
    }
    public static Field packed(byte[] b, int off, int size, int digits, int scale, boolean sign) {
        return new Field(b, off, size, T_PACKED, digits, scale, sign, false, false, false, false, null, null);
    }
    /** Edited item; pic is the expanded picture (CR/DB as two letters). */
    public static Field edited(byte[] b, int off, int size, boolean numeric, int digits, int scale, boolean sign, boolean just, boolean bwz, String pic) {
        String p = pic.replace("CR", "C").replace("DB", "D");
        char[] s = new char[p.length()];
        int[] c = new int[p.length()];
        int n = 0;
        for (int i = 0; i < p.length(); i++) {
            char ch = p.charAt(i);
            if (n > 0 && s[n - 1] == ch) c[n - 1]++;
            else { s[n] = ch; c[n] = 1; n++; }
        }
        return new Field(b, off, size, numeric ? T_NUMED : T_ALNUMED, digits, scale, false, false, false, just, bwz,
                Arrays.copyOf(s, n), Arrays.copyOf(c, n));
    }
    public static byte[] bytes(String s) {
        byte[] r = new byte[s.length()];
        for (int i = 0; i < r.length; i++) r[i] = (byte) s.charAt(i);
        return r;
    }
    /** Alphanumeric literal. */
    public static Field lit(String s) { byte[] b = bytes(s); return alnum(b, 0, b.length, false); }
    /** Numeric literal as cobc stores it: DISPLAY digits, sign overpunched. */
    public static Field numLit(String digits, int scale, int sign) {
        byte[] b = bytes(digits);
        Field f = display(b, 0, b.length, b.length, scale, sign != 0, false, false, false);
        if (sign < 0) b[b.length - 1] |= 0x40;
        return f;
    }
    /** Figurative constant / ALL literal. */
    public static Field all(String s) {
        byte[] b = bytes(s);
        return new Field(b, 0, b.length, T_ALL, 0, 0, false, false, false, false, false, null, null);
    }
    public static final int ZERO = '0', SPACE = ' ', HIGH = 255, LOW = 0, QUOTE = '"';

    // ------------------------------------------------------------------ run state
    public static final class Stop extends RuntimeException {
        private static final long serialVersionUID = 1L;
        public final int rc;
        Stop(int rc) { super(null, null, false, false); this.rc = rc; }
    }
    private final InputStream in;
    private final OutputStream out;
    private final Path workDir;
    private final ByteArrayOutputStream obuf = new ByteArrayOutputStream();
    /** Size-error / overflow flag of the current statement (cob_exception_code != 0). */
    public boolean err;
    private final ArrayList<FileH> files = new ArrayList<>();

    public TorideRt(InputStream stdin, PrintStream stdout, Path workDir) {
        this.in = stdin; this.out = stdout; this.workDir = workDir;
    }
    public Stop stop(long rc) { return new Stop((int) rc & 0xFF); }
    /** Flush stdout and close files (implicit CLOSE at STOP RUN). */
    public void finish() {
        for (FileH f : files) f.implicitClose();
        flush();
    }
    public void flush() {
        try { obuf.writeTo(out); obuf.reset(); out.flush(); } catch (java.io.IOException e) { /* ignore */ }
    }
    /** libcob fatal runtime error: message to stderr, exit code 1. */
    Stop fatal(String msg) {
        flush();
        System.err.println("libcob: error: " + msg);
        return new Stop(1);
    }

    // ------------------------------------------------------------------ signs (common.c)
    int getSign(Field f) {
        if (!f.sign) return 0;
        if (f.type == T_DISPLAY) {
            int p = f.lead ? f.off : f.off + f.size - 1;
            int c = f.b[p] & 0xFF;
            if (f.sep) return c == '-' ? -1 : 1;
            if (c >= '0' && c <= '9') return 1;
            if (c == ' ') return 1;
            if (c >= 'p' && c <= 'y') { f.b[p] = (byte) (c & ~64); return -1; }
            f.b[p] = '0';
            return 1;
        }
        if (f.type == T_PACKED) return ((f.b[f.off + f.size - 1] & 0x0F) == 0x0D) ? -1 : 1;
        return 0;
    }
    void putSign(Field f, int sign) {
        if (!f.sign) return;
        if (f.type == T_DISPLAY) {
            int p = f.lead ? f.off : f.off + f.size - 1;
            if (f.sep) f.b[p] = (byte) (sign < 0 ? '-' : '+');
            else if (sign < 0) f.b[p] |= 64;
        } else if (f.type == T_PACKED) {
            int p = f.off + f.size - 1;
            f.b[p] = (byte) ((f.b[p] & 0xF0) | (sign < 0 ? 0x0D : 0x0C));
        }
    }

    // ------------------------------------------------------------------ binary helpers
    static long binGet(Field f) {
        long v = f.sign ? (f.b[f.off] < 0 ? -1L : 0L) : 0L;
        for (int i = 0; i < f.size; i++) v = (v << 8) | (f.b[f.off + i] & 0xFF);
        return v;
    }
    static void binSet(Field f, long v) {
        for (int i = f.size - 1; i >= 0; i--) { f.b[f.off + i] = (byte) v; v >>= 8; }
    }
    static final long[] E10 = new long[19];
    static final BigInteger[] BE10 = new BigInteger[80];
    static {
        long x = 1;
        for (int i = 0; i < 19; i++) { E10[i] = x; x *= 10; }
        for (int i = 0; i < 80; i++) BE10[i] = BigInteger.TEN.pow(i);
    }

    // ------------------------------------------------------------------ MOVE (move.c)
    private void storeCommon(Field f, byte[] data, int dOff, int size, int scale) {
        int lf1 = -scale, lf2 = -f.scale, hf1 = size + lf1, hf2 = f.dSize() + lf2;
        int lcf = Math.max(lf1, lf2), gcf = Math.min(hf1, hf2);
        int fo = f.dOff();
        Arrays.fill(f.b, fo, fo + f.dSize(), (byte) '0');
        if (gcf > lcf) {
            int csize = gcf - lcf, p = dOff + hf1 - gcf, q = fo + hf2 - gcf;
            for (int i = 0; i < csize; i++, p++, q++) {
                byte c = data[p];
                f.b[q] = (c == ' ' || c == 0) ? (byte) '0' : c;
            }
        }
    }
    private static boolean isSpace(int c) { return c == ' ' || (c >= 9 && c <= 13); }
    private static boolean isDigit(int c) { return c >= '0' && c <= '9'; }

    private void a2disp(Field f1, Field f2) {
        byte[] s = f1.b;
        int s1 = f1.off, e1 = s1 + f1.size, s2 = f2.dOff(), e2 = s2 + f2.dSize();
        Arrays.fill(f2.b, f2.off, f2.off + f2.size, (byte) '0');
        for (; s1 < e1; ++s1) if (!isSpace(s[s1] & 0xFF)) break;
        int sign = 0;
        if (s1 != e1 && (s[s1] == '+' || s[s1] == '-')) sign = (s[s1++] == '+') ? 1 : -1;
        int count = 0;
        for (int p = s1; p < e1 && s[p] != '.'; ++p) if (isDigit(s[p] & 0xFF)) ++count;
        int size = f2.dSize() - f2.scale;
        if (count < size) s2 += size - count;
        else while (count-- > size) { while (!isDigit(s[s1++] & 0xFF)) { } }
        count = 0;
        boolean error = false;
        for (; s1 < e1 && s2 < e2; ++s1) {
            int c = s[s1] & 0xFF;
            if (isDigit(c)) f2.b[s2++] = (byte) c;
            else if (c == '.') { if (count++ > 0) { error = true; break; } }
            else if (!(isSpace(c) || c == ',')) { error = true; break; }
        }
        if (error) { Arrays.fill(f2.b, f2.off, f2.off + f2.size, (byte) '0'); putSign(f2, 0); }
        else putSign(f2, sign);
    }
    private void d2d(Field f1, Field f2) {
        int sign = getSign(f1);
        storeCommon(f2, f1.b, f1.dOff(), f1.dSize(), f1.scale);
        putSign(f1, sign);
        putSign(f2, sign);
    }
    private void d2a(Field f1, Field f2) {
        int d1 = f1.dOff(), size1 = f1.dSize(), sign = getSign(f1), d2 = f2.off, size2 = f2.size;
        if (f2.just) {
            int diff = size2 - size1;
            if (diff > 0) { Arrays.fill(f2.b, d2, d2 + diff, (byte) ' '); d2 += diff; size2 -= diff; }
            System.arraycopy(f1.b, d1 + size1 - size2, f2.b, d2, size2);
        } else {
            int diff = size2 - size1;
            if (diff < 0) System.arraycopy(f1.b, d1, f2.b, d2, size2);
            else {
                System.arraycopy(f1.b, d1, f2.b, d2, size1);
                Arrays.fill(f2.b, d2 + size1, d2 + size2, (byte) ' ');
            }
        }
        putSign(f1, sign);
    }
    private void a2a(Field f1, Field f2) {
        int size1 = f1.size, size2 = f2.size;
        if (size1 >= size2) {
            System.arraycopy(f1.b, f2.just ? f1.off + size1 - size2 : f1.off, f2.b, f2.off, size2);
        } else if (f2.just) {
            System.arraycopy(f1.b, f1.off, f2.b, f2.off + size2 - size1, size1);
            Arrays.fill(f2.b, f2.off, f2.off + size2 - size1, (byte) ' ');
        } else {
            System.arraycopy(f1.b, f1.off, f2.b, f2.off, size1);
            Arrays.fill(f2.b, f2.off + size1, f2.off + size2, (byte) ' ');
        }
    }
    private void d2p(Field f1, Field f2) {
        int sign = getSign(f1), data1 = f1.dOff(), digits1 = f1.digits, digits2 = f2.digits;
        Arrays.fill(f2.b, f2.off, f2.off + f2.size, (byte) 0);
        int offset = 1 - (digits2 % 2);
        int p = data1 + (digits1 - f1.scale) - (digits2 - f2.scale);
        for (int i = offset; i < digits2 + offset; ++i, ++p) {
            int n = (data1 <= p && p < data1 + digits1 && f1.b[p] != ' ') ? ((f1.b[p] & 0xFF) - '0') & 0xFF : 0;
            if (i % 2 == 0) f2.b[f2.off + i / 2] = (byte) (n << 4);
            else f2.b[f2.off + i / 2] |= (byte) n;
        }
        putSign(f1, sign);
        int q = f2.off + f2.size - 1;
        f2.b[q] = (byte) ((f2.b[q] & 0xF0) | (!f2.sign ? 0x0F : sign < 0 ? 0x0D : 0x0C));
    }
    private void p2d(Field f1, Field f2) {
        int offset = 1 - (f1.digits % 2);
        int sign = f1.sign ? (((f1.b[f1.off + f1.size - 1] & 0x0F) == 0x0D) ? -1 : 1) : 0;
        byte[] buff = new byte[f1.digits];
        for (int i = offset; i < f1.digits + offset; ++i) {
            int x = f1.b[f1.off + i / 2] & 0xFF;
            buff[i - offset] = (byte) ((i % 2 == 0 ? x >> 4 : x & 0x0F) + '0');
        }
        storeCommon(f2, buff, 0, f1.digits, f1.scale);
        putSign(f2, sign);
    }
    private void b2b(Field f1, Field f2) {
        long v = binGet(f1);
        boolean neg = false;
        if (f1.sign) { neg = v < 0; v %= E10[f2.digits]; }
        else v = Long.remainderUnsigned(v, E10[f2.digits]);
        if (f2.sign) binSet(f2, v);
        else binSet(f2, neg ? -v : v);
    }
    private void d2b(Field f1, Field f2) {
        int size1 = f1.dSize(), data1 = f1.dOff(), sign = getSign(f1);
        long val = 0;
        int size = size1 - f1.scale + f2.scale;
        for (int i = 0; i < size; ++i) {
            val *= 10;
            if (i < size1) val += (f1.b[data1 + i] & 0xFF) - '0';
        }
        val = Long.remainderUnsigned(val, E10[f2.digits]);
        if (f2.sign) binSet(f2, sign < 0 ? -val : val);
        else binSet(f2, val);
        putSign(f1, sign);
    }
    private void b2d(Field f1, Field f2) {
        int sign = 1;
        long val = binGet(f1);
        if (f1.sign && val < 0) { sign = -1; val = -val; }
        byte[] buff = val == 0 ? new byte[0] : bytes(Long.toUnsignedString(val));
        storeCommon(f2, buff, 0, buff.length, f1.scale);
        putSign(f2, sign);
    }
    private void d2e(Field f1, Field f2) {
        final byte[] sb = f1.b;
        final int min = f1.dOff(), max = min + f1.dSize();
        final int base = 2;
        byte[] o = new byte[f2.size + 8];
        int dst = base, end = base + f2.size, decimalPoint = -1;
        int sign = getSign(f1);
        boolean neg = sign < 0;
        int count = 0;
        boolean countSign = true, countCurr = true, trailingSign = false, trailingCurr = false;
        boolean isZero = true, suppressZero = true, floating = false;
        int signFirst = 0;
        int pad = ' ', signSymbol = 0, currSymbol = 0;
        final char currency = '$';
        int lastFixedPos = -1;
        char lastFixedChar = 0;
        for (int k = 0; k < f2.ps.length; k++) {
            char c = f2.ps[k];
            int repeat = f2.pc[k];
            if (c == '9' || c == 'Z' || c == '*') { count += repeat; countSign = false; countCurr = false; }
            else if (countCurr && c == currency) count += repeat;
            else if (countSign && (c == '+' || c == '-')) count += repeat;
            else if (c == 'V' || c == '.') break;
        }
        int src = max - f1.scale - count;
        for (int k = 0; k < f2.ps.length; k++) {
            char c = f2.ps[k];
            for (int n = f2.pc[k]; n > 0; n--, ++dst) {
                int x;
                switch (c) {
                case '0': case '/': o[dst] = (byte) c; break;
                case 'B': o[dst] = (byte) (suppressZero ? pad : 'B'); break;
                case '9':
                    o[dst] = (min <= src && src < max) ? sb[src] : (byte) '0'; src++;
                    if (o[dst] != '0') { isZero = false; }
                    suppressZero = false; trailingSign = true; trailingCurr = true;
                    break;
                case 'V': --dst; decimalPoint = dst; break;
                case '.': o[dst] = '.'; decimalPoint = dst; break;
                case ',': o[dst] = (byte) (suppressZero ? pad : ','); break;
                case 'C': case 'D':
                    end = dst;
                    if (neg && !isZero) { o[dst] = (byte) (c == 'C' ? 'C' : 'D'); o[dst + 1] = (byte) (c == 'C' ? 'R' : 'B'); }
                    else { o[dst] = ' '; o[dst + 1] = ' '; }
                    dst++;
                    break;
                case 'Z': case '*':
                    x = (min <= src && src < max) ? (sb[src] & 0xFF) : '0'; src++;
                    if (x != '0') { isZero = false; suppressZero = false; }
                    pad = (c == '*') ? '*' : ' ';
                    o[dst] = (byte) (suppressZero ? pad : x);
                    trailingSign = true; trailingCurr = true;
                    break;
                case '+': case '-':
                    x = (min <= src && src < max) ? (sb[src] & 0xFF) : '0'; src++;
                    if (x != '0') { isZero = false; suppressZero = false; }
                    if (trailingSign) {
                        o[dst] = (byte) ((neg && !isZero) ? '-' : (c == '+') ? '+' : ' ');
                        --end;
                    } else if (dst == base || suppressZero) {
                        o[dst] = (byte) pad; signSymbol = c;
                        if (currSymbol == 0) ++signFirst;
                    } else o[dst] = (byte) x;
                    if (n > 1 || lastFixedChar == c) floating = true;
                    else if (!trailingSign) {
                        if (lastFixedPos >= 0) o[lastFixedPos] = (byte) lastFixedChar;
                        lastFixedPos = dst; lastFixedChar = c;
                    }
                    break;
                default:
                    if (c == currency) {
                        x = (min <= src && src < max) ? (sb[src] & 0xFF) : '0'; src++;
                        if (x != '0') { isZero = false; suppressZero = false; }
                        if (trailingCurr) { o[dst] = (byte) currency; --end; }
                        else if (dst == base || suppressZero) { o[dst] = (byte) pad; currSymbol = currency; }
                        else o[dst] = (byte) x;
                        if (n > 1 || lastFixedChar == c) floating = true;
                        else if (!trailingCurr) {
                            if (lastFixedPos >= 0) o[lastFixedPos] = (byte) lastFixedChar;
                            lastFixedPos = dst; lastFixedChar = c;
                        }
                        break;
                    }
                    o[dst] = '?';
                }
            }
        }
        if (signSymbol != 0) {
            if (neg && !isZero) signSymbol = '-';
            else if (signSymbol != '+') signSymbol = ' ';
        }
        if (suppressZero || (isZero && f2.bwz)) {
            if (pad == ' ' || f2.bwz) Arrays.fill(o, base, base + f2.size, (byte) ' ');
            else for (int d = base; d < base + f2.size; ++d) if (o[d] != '.') o[d] = (byte) pad;
        } else {
            if (decimalPoint >= 0) {
                for (int d = decimalPoint + 1; d < end; ++d) {
                    int ch = o[d] & 0xFF;
                    if (!(isDigit(ch) || ch == ',' || ch == '+' || ch == '-' || ch == '/' || ch == 'B')) o[d] = '0';
                }
            }
            if (signSymbol != 0 || currSymbol != 0) {
                if (floating) {
                    int d;
                    for (d = end - 1; d > base; --d) if (o[d] == ' ') break;
                    if (signSymbol != 0 && currSymbol != 0) o[d] = (byte) (signFirst != 0 ? currSymbol : signSymbol);
                    else if (signSymbol != 0) o[d] = (byte) signSymbol;
                    else o[d] = (byte) currSymbol;
                } else if (lastFixedPos >= 0) {
                    o[lastFixedPos] = (byte) (lastFixedChar == currency ? currSymbol : signSymbol);
                }
            }
            count = 0;
            for (int d = base; d < end; ++d) {
                if (o[d] == 'B') o[d] = (byte) (count == 0 ? pad : ' ');
                else ++count;
            }
        }
        System.arraycopy(o, base, f2.b, f2.off, f2.size);
        putSign(f1, sign);
    }
    private void e2d(Field f1, Field f2) {
        byte[] buff = new byte[f1.size];
        int p = 0, sign = 0, scale = 0, count = 0;
        boolean havePoint = false;
        for (int i = 0; i < f1.size; ++i) {
            int cp = f1.b[f1.off + i] & 0xFF;
            if (isDigit(cp)) { buff[p++] = (byte) cp; if (havePoint) ++scale; }
            else if (cp == '.') havePoint = true;
            else if (cp == '-' || cp == 'C') sign = -1;
        }
        if (scale == 0 && f1.ps != null) {
            for (int k = 0; k < f1.ps.length; k++) {
                char c = f1.ps[k];
                if (c == '9' || c == '0' || c == 'Z' || c == '*') { if (havePoint) scale += f1.pc[k]; else count += f1.pc[k]; }
                else if (c == 'V') havePoint = true;
            }
        }
        storeCommon(f2, buff, 0, p, scale);
        putSign(f2, sign);
    }
    private void a2e(Field f1, Field f2) {
        int sign = getSign(f1), src = f1.dOff(), max = src + f1.dSize(), dst = f2.off;
        for (int k = 0; k < f2.ps.length; k++) {
            char c = f2.ps[k];
            for (int n = f2.pc[k]; n > 0; --n) {
                switch (c) {
                case 'A': case 'X': case '9': f2.b[dst++] = (src < max) ? f1.b[src++] : (byte) ' '; break;
                case '0': case '/': f2.b[dst++] = (byte) c; break;
                case 'B': f2.b[dst++] = ' '; break;
                default: f2.b[dst++] = '?';
                }
            }
        }
        putSign(f1, sign);
    }
    private Field tmpDisplay(int size, int scale) {
        return display(new byte[size], 0, size, size, scale, true, false, false, false);
    }
    private void moveAll(Field src, Field dst) {
        if (dst.type == T_ALNUM) {
            for (int i = 0; i < dst.size; ++i) dst.b[dst.off + i] = src.b[src.off + i % src.size];
            return;
        }
        Field temp;
        if (!dst.isNumeric()) {
            byte[] p = new byte[dst.size];
            for (int i = 0; i < p.length; i++) p[i] = src.b[src.off + i % src.size];
            temp = alnum(p, 0, p.length, false);
        } else {
            byte[] p = new byte[38];
            for (int i = 0; i < 38; i++) p[i] = src.b[src.off + i % src.size];
            temp = display(p, 0, 38, 38, 0, false, false, false, false);
        }
        cobMove(temp, dst);
    }
    private static final Field SPACE1 = lit(" ");

    /** libcob cob_move. */
    public void cobMove(Field src, Field dst) {
        if (dst.size == 0) return;
        if (src.size == 0) src = SPACE1;
        if (src.type == T_ALL) { moveAll(src, dst); return; }
        if (src.type == T_GROUP || dst.type == T_GROUP) { a2a(src, dst); return; }
        Field t;
        switch (src.type) {
        case T_DISPLAY:
            switch (dst.type) {
            case T_DISPLAY: d2d(src, dst); return;
            case T_PACKED: d2p(src, dst); return;
            case T_BINARY: d2b(src, dst); return;
            case T_NUMED: d2e(src, dst); return;
            case T_ALNUMED:
                if (src.scale < 0 || src.scale > src.digits) {
                    t = tmpDisplay(Math.max(src.digits, src.scale), Math.max(0, src.scale));
                    d2d(src, t); cobMove(t, dst);
                } else a2e(src, dst);
                return;
            default: d2a(src, dst); return;
            }
        case T_PACKED:
            switch (dst.type) {
            case T_DISPLAY: p2d(src, dst); return;
            case T_BINARY: case T_PACKED: store(num(src), dst, false, false); return;
            default: t = tmpDisplay(src.digits, src.scale); p2d(src, t); cobMove(t, dst); return;
            }
        case T_BINARY:
            switch (dst.type) {
            case T_BINARY:
                if (src.scale == dst.scale) b2b(src, dst); else store(num(src), dst, false, false);
                return;
            case T_DISPLAY: b2d(src, dst); return;
            case T_PACKED: store(num(src), dst, false, false); return;
            case T_NUMED: t = tmpDisplay(38, src.scale); b2d(src, t); cobMove(t, dst); return;
            default: t = tmpDisplay(src.digits, src.scale); b2d(src, t); cobMove(t, dst); return;
            }
        case T_NUMED:
            switch (dst.type) {
            case T_DISPLAY: e2d(src, dst); return;
            case T_PACKED: case T_BINARY: case T_NUMED: t = tmpDisplay(76, 38); e2d(src, t); cobMove(t, dst); return;
            case T_ALNUMED: a2e(src, dst); return;
            default: a2a(src, dst); return;
            }
        default:
            switch (dst.type) {
            case T_DISPLAY: a2disp(src, dst); return;
            case T_PACKED: case T_BINARY: case T_NUMED: t = tmpDisplay(76, 38); a2disp(src, t); cobMove(t, dst); return;
            case T_ALNUMED: a2e(src, dst); return;
            default: a2a(src, dst); return;
            }
        }
    }

    /** MOVE field TO field as cobc compiles it (cb_build_move_field). */
    public void move(Field s, Field d) {
        if (s.size > 0 && d.size > 0 && s.size >= d.size) {
            boolean sa = s.type == T_ALNUM || s.type == T_GROUP, da = d.type == T_ALNUM || d.type == T_GROUP;
            if (sa && da && !d.just) { System.arraycopy(s.b, s.off, d.b, d.off, d.size); return; }
            if (s.isNumeric() && d.isNumeric() && s.type == d.type && s.size == d.size && s.digits == d.digits
                    && s.scale == d.scale && s.sign == d.sign && s.lead == d.lead && s.sep == d.sep) {
                System.arraycopy(s.b, s.off, d.b, d.off, d.size); return;
            }
            if (s.type == T_DISPLAY && !s.sign && d.type == T_ALNUM && !d.just) {
                System.arraycopy(s.b, s.off, d.b, d.off, d.size); return;
            }
        }
        cobMove(s, d);
    }
    /** MOVE literal TO field. */
    public void moveLit(Field s, Field d) {
        if (s.type == T_ALNUM && s.size > 0 && s.b[s.off + s.size - 1] == ' ') {
            boolean allSp = true;
            for (int i = 0; i < s.size; i++) if (s.b[s.off + i] != ' ') { allSp = false; break; }
            if (allSp) { moveFig(SPACE, d); return; }
        }
        cobMove(s, d);
    }
    /** MOVE ZERO/SPACE/HIGH-VALUE/LOW-VALUE/QUOTE TO field (cb_build_move_*). */
    public void moveFig(int fig, Field d) {
        boolean plain = d.type == T_ALNUM || d.type == T_GROUP || d.isNumeric();
        if (fig == ZERO) {
            if (d.isNumeric()) {
                if (d.bwz) { fill(d, ' '); return; }
                if (d.type == T_DISPLAY && !d.sep) { fill(d, '0'); return; }
                if (d.type == T_BINARY) { fill(d, 0); return; }
                if (d.type == T_PACKED) { fill(d, 0); d.b[d.off + d.size - 1] = (byte) (d.sign ? 0x0C : 0x0F); return; }
            } else if (plain) { fill(d, '0'); return; }
        } else if (plain) { fill(d, fig); return; }
        cobMove(new Field(new byte[] {(byte) fig}, 0, 1, T_ALL, 0, 0, false, false, false, false, false, null, null), d);
    }
    /**
     * MOVE literal TO an unsigned/trailing-sign DISPLAY item of the same scale, as cobc
     * folds it at compile time (cb_build_move_literal): the literal's characters are
     * copied right-aligned, whatever they are.
     */
    public void moveLitDisplay(Field lit, int sign, Field d) {
        int diff = d.size - lit.size;
        boolean nonZero = false;
        for (int i = 0; i < d.size; i++) {
            int k = i - diff;
            byte c = k >= 0 ? lit.b[lit.off + k] : (byte) '0';
            if (c != '0') nonZero = true;
            d.b[d.off + i] = c;
        }
        if (d.sign && nonZero && sign < 0) d.b[d.off + d.size - 1] += 0x40;
    }
    /** MOVE ALL "lit" TO field (cb_build_move_literal, the ALL branch). */
    public void moveAllLit(Field s, Field d) {
        if (d.isNumeric() || d.type == T_NUMED) { cobMove(s, d); return; }
        boolean same = true;
        for (int i = 1; i < s.size; i++) if (s.b[s.off + i] != s.b[s.off]) { same = false; break; }
        if (same || d.size <= 128) {
            for (int i = 0; i < d.size; i++) d.b[d.off + i] = s.b[s.off + i % s.size];
            return;
        }
        cobMove(s, d);
    }
    static void fill(Field d, int c) { Arrays.fill(d.b, d.off, d.off + d.size, (byte) c); }

    // ------------------------------------------------------------------ numeric values (numeric.c)
    private static final BigInteger U64 = BigInteger.ONE.shiftLeft(64);
    private static BigInteger u64(long v) {
        BigInteger r = BigInteger.valueOf(v);
        return v < 0 ? r.add(U64) : r;
    }
    /** cob_decimal_set_field: the numeric value of a field (never fails). */
    public BigDecimal num(Field f) {
        switch (f.type) {
        case T_BINARY: {
            long v = binGet(f);
            return new BigDecimal(f.sign ? BigInteger.valueOf(v) : u64(v), f.scale);
        }
        case T_PACKED: {
            int p = f.off, endp = f.off + f.size - 1;
            BigInteger v = BigInteger.ZERO;
            if (f.digits % 2 == 0) { v = BigInteger.valueOf(f.b[p] & 0x0F); p++; }
            for (; p < endp; p++) {
                int x = f.b[p] & 0xFF;
                v = v.multiply(BigInteger.valueOf(100)).add(BigInteger.valueOf((x >> 4) * 10 + (x & 0x0F)));
            }
            v = v.multiply(BigInteger.TEN).add(BigInteger.valueOf((f.b[p] & 0xFF) >> 4));
            if (f.sign && (f.b[p] & 0x0F) == 0x0D) v = v.negate();
            return new BigDecimal(v, f.scale);
        }
        default: {
            int data = f.dOff(), size = f.dSize();
            if (size <= 0) return BigDecimal.ZERO;
            int first = f.b[data] & 0xFF;
            if (first == 255) return new BigDecimal(BigInteger.TEN.pow(size), f.scale);
            if (first == 0) return new BigDecimal(BigInteger.TEN.pow(size).negate(), f.scale);
            int sign = (f.type == T_DISPLAY) ? getSign(f) : 0;
            while (size > 1 && (f.b[data] & 0x0F) == 0) { size--; data++; }
            BigInteger v;
            if (size < 20) {
                long n = 0;
                while (size-- > 0) { n = n * 10 + ((f.b[data] & 0xFF) - '0'); data++; }
                v = u64(n);
            } else {
                StringBuilder sb = new StringBuilder();
                for (int i = 0; i < size; i++) sb.append((char) ((f.b[data + i] & 0x0F) + '0'));
                v = new BigInteger(sb.toString());
            }
            if (sign < 0) v = v.negate();
            if (f.type == T_DISPLAY) putSign(f, sign);
            return new BigDecimal(v, f.scale);
        }
        }
    }
    /**
     * cob_decimal_get_field: store a value. d == null is "not a number"
     * (division by zero). keep = the statement has [NOT] ON SIZE ERROR.
     * Returns true (and sets err) when a size error must be reported.
     */
    public boolean store(BigDecimal d, Field f, boolean rounded, boolean keep) {
        if (d == null) { err = true; return true; }
        if (rounded && d.scale() > f.scale) d = d.setScale(f.scale, RoundingMode.HALF_UP);
        BigInteger v = d.setScale(f.scale, RoundingMode.DOWN).unscaledValue();
        boolean r;
        switch (f.type) {
        case T_BINARY: r = getBinary(v, f, keep); break;
        case T_DISPLAY: r = getDisplay(v, f, keep); break;
        case T_PACKED: r = getPacked(v, f, keep); break;
        default: {
            Field t = tmpDisplay(f.digits, f.scale);
            r = getDisplay(v, t, keep);
            if (!r) cobMove(t, f);
        }
        }
        if (r) err = true;
        return r;
    }
    private boolean getBinary(BigInteger v, Field f, boolean keep) {
        if (v.signum() == 0) { fill(f, 0); return false; }
        if (!f.sign && v.signum() < 0) v = v.abs();
        int bitnum = f.size * 8 - (f.sign ? 1 : 0);
        if (v.abs().bitLength() > bitnum || v.abs().compareTo(BE10[f.digits]) >= 0) {
            if (keep) return true;
            v = v.remainder(BE10[f.digits]);
        }
        binSet(f, v.longValue());
        return false;
    }
    private boolean getDisplay(BigInteger v, Field f, boolean keep) {
        int data = f.dOff(), fsize = f.dSize(), sign = v.signum();
        if (sign == 0) { Arrays.fill(f.b, data, data + fsize, (byte) '0'); putSign(f, 0); return false; }
        String p = v.abs().toString();
        int diff = fsize - p.length();
        if (diff < 0) {
            if (keep) return true;
            for (int i = 0; i < fsize; i++) f.b[data + i] = (byte) p.charAt(i - diff);
        } else {
            Arrays.fill(f.b, data, data + diff, (byte) '0');
            for (int i = 0; i < p.length(); i++) f.b[data + diff + i] = (byte) p.charAt(i);
        }
        putSign(f, sign);
        return false;
    }
    private boolean getPacked(BigInteger v, Field f, boolean keep) {
        int sign = v.signum();
        int last = f.off + f.size - 1;
        if (sign == 0) { fill(f, 0); f.b[last] = (byte) (f.sign ? 0x0C : 0x0F); return false; }
        String q = v.abs().toString();
        int size = q.length(), digits = f.digits, qo = 0;
        if (digits - size < 0) {
            if (keep) return true;
            qo = size - digits; size = digits;
        }
        fill(f, 0);
        int p = f.off + digits / 2 - size / 2, diff = 1 - size % 2;
        for (int i = diff, n = 0; i < size + diff; i++, n++) {
            int x = q.charAt(qo + n) - '0';
            if (i % 2 == 0) f.b[p] = (byte) (x << 4);
            else f.b[p++] |= (byte) x;
        }
        f.b[last] = (byte) ((f.b[last] & 0xF0) | (!f.sign ? 0x0F : sign < 0 ? 0x0D : 0x0C));
        return false;
    }

    // decimal arithmetic (cob_decimal_*); null = NaN
    public static BigDecimal add(BigDecimal a, BigDecimal b) { return a == null || b == null ? null : a.add(b); }
    public static BigDecimal sub(BigDecimal a, BigDecimal b) { return a == null || b == null ? null : a.subtract(b); }
    public static BigDecimal mul(BigDecimal a, BigDecimal b) { return a == null || b == null ? null : a.multiply(b); }
    public static BigDecimal neg(BigDecimal a) { return a == null ? null : a.negate(); }
    public BigDecimal div(BigDecimal a, BigDecimal b) {
        if (a == null || b == null) return null;
        if (b.signum() == 0) { err = true; return null; }
        if (a.signum() == 0) return BigDecimal.ZERO;
        int scale = a.scale() - b.scale();
        int shift = 38 + (scale < 0 ? -scale : 0);
        BigInteger q = a.unscaledValue().multiply(BigInteger.TEN.pow(shift)).divide(b.unscaledValue());
        return new BigDecimal(q, scale + shift);
    }
    private static BigDecimal trim(BigDecimal d) {
        if (d.signum() == 0) return d;
        BigInteger v = d.unscaledValue();
        int s = d.scale();
        while (s > 0) {
            BigInteger[] qr = v.divideAndRemainder(BigInteger.TEN);
            if (qr[1].signum() != 0) break;
            v = qr[0]; s--;
        }
        return new BigDecimal(v, s);
    }
    /** cob_decimal_pow for integer exponents (the translator rejects others). */
    public BigDecimal pow(BigDecimal a, BigDecimal b) {
        if (a == null || b == null) return null;
        if (b.signum() == 0) { if (a.signum() == 0) err = true; return BigDecimal.ONE; }
        if (a.signum() == 0) return BigDecimal.ZERO;
        b = trim(b);
        a = trim(a);
        if (b.scale() != 0) throw new IllegalStateException("toride: fractional exponent is not supported");
        BigInteger e = b.unscaledValue();
        if (e.equals(BigInteger.ONE)) return a;
        if (e.abs().bitLength() > 20) throw new IllegalStateException("toride: exponent too large");
        int n = e.abs().intValue();
        BigDecimal r = new BigDecimal(a.unscaledValue().pow(n), a.scale() * n);
        if (a.scale() != 0) r = trim(r);
        if (e.signum() < 0) { r = div(BigDecimal.ONE, r); if (r != null) r = trim(r); }
        return r;
    }
    public static int ncmp(BigDecimal a, BigDecimal b) {
        return (a == null ? BigDecimal.ZERO : a).compareTo(b == null ? BigDecimal.ZERO : b);
    }
    public static BigDecimal dec(long v) { return BigDecimal.valueOf(v); }
    /** cob_get_int. */
    public int toInt(Field f) {
        if (f.type == T_DISPLAY) {
            int size = f.dSize(), data = f.dOff(), sign = getSign(f), val = 0, i = 0;
            for (; i < size; ++i) if (((f.b[data + i] & 0xFF) - '0') != 0) break;
            size -= f.scale;
            for (; i < size; ++i) val = val * 10 + ((f.b[data + i] & 0xFF) - '0');
            if (sign < 0) val = -val;
            putSign(f, sign);
            return val;
        }
        if (f.type == T_BINARY) {
            long val = binGet(f);
            for (int n = f.scale; n > 0 && val != 0; --n) val /= 10;
            return (int) val;
        }
        if (f.type == T_PACKED) return num(f).setScale(0, RoundingMode.DOWN).intValue();
        Field t = binary(new byte[4], 0, 4, 9, 0, true);
        cobMove(f, t);
        return (int) binGet(t);
    }
    public static int toInt(BigDecimal d) { return d == null ? 0 : d.setScale(0, RoundingMode.DOWN).intValue(); }
    /** cob_set_int. */
    public void setInt(Field f, int n) {
        Field t = binary(new byte[4], 0, 4, 9, 0, true);
        binSet(t, n);
        cobMove(t, f);
    }
    /** cob_add_int (opt 0). */
    public void addInt(Field f, int n) {
        if (n == 0) return;
        BigDecimal d = num(f);
        BigInteger v = d.unscaledValue().add(BigInteger.valueOf(n).multiply(BigInteger.TEN.pow(Math.max(0, f.scale))));
        store(new BigDecimal(v, d.scale()), f, false, false);
    }

    // ------------------------------------------------------------------ comparisons (common.c)
    private static int cmpc(byte[] s, int o, int c, int size) {
        for (int i = 0; i < size; ++i) { int r = (s[o + i] & 0xFF) - c; if (r != 0) return r; }
        return 0;
    }
    private static int cmps(byte[] a, int ao, byte[] b, int bo, int size) {
        for (int i = 0; i < size; ++i) { int r = (a[ao + i] & 0xFF) - (b[bo + i] & 0xFF); if (r != 0) return r; }
        return 0;
    }
    private int cmpAll(Field f1, Field f2) {
        int size = f1.size, data = f1.off, sign = getSign(f1), ret = 0;
        if (f2.size == 1) ret = cmpc(f1.b, data, f2.b[f2.off] & 0xFF, size);
        else {
            while (size >= f2.size) {
                if ((ret = cmps(f1.b, data, f2.b, f2.off, f2.size)) != 0) break;
                size -= f2.size; data += f2.size;
            }
            if (ret == 0 && size > 0) ret = cmps(f1.b, data, f2.b, f2.off, size);
        }
        if (f1.type != T_PACKED) putSign(f1, sign);
        return ret;
    }
    private int cmpAlnum(Field f1, Field f2) {
        int sign1 = getSign(f1), sign2 = getSign(f2);
        int min = Math.min(f1.size, f2.size);
        int ret = cmps(f1.b, f1.off, f2.b, f2.off, min);
        if (ret == 0) {
            if (f1.size > f2.size) ret = cmpc(f1.b, f1.off + min, ' ', f1.size - min);
            else if (f1.size < f2.size) ret = -cmpc(f2.b, f2.off + min, ' ', f2.size - min);
        }
        if (f1.type != T_PACKED) putSign(f1, sign1);
        if (f2.type != T_PACKED) putSign(f2, sign2);
        return ret;
    }
    private Field asUnsignedDisplay(Field f) {
        Field t = display(new byte[f.digits], 0, f.digits, f.digits, f.scale, false, false, false, false);
        cobMove(f, t);
        return t;
    }
    /** libcob cob_cmp. */
    public int cmp(Field f1, Field f2) {
        if (f1.isNumeric() && f2.isNumeric()) return num(f1).compareTo(num(f2));
        if (f2.type == T_ALL) {
            if (f2.size == 1 && f2.b[f2.off] == '0' && f1.isNumeric()) return num(f1).signum();
            return cmpAll(f1, f2);
        }
        if (f1.type == T_ALL) {
            if (f1.size == 1 && f1.b[f1.off] == '0' && f2.isNumeric()) return -num(f2).signum();
            return -cmpAll(f2, f1);
        }
        if (f1.isNumeric() && f1.type != T_DISPLAY) f1 = asUnsignedDisplay(f1);
        if (f2.isNumeric() && f2.type != T_DISPLAY) f2 = asUnsignedDisplay(f2);
        return cmpAlnum(f1, f2);
    }
    public boolean isNumeric(Field f) {
        switch (f.type) {
        case T_BINARY: return true;
        case T_PACKED: {
            int i;
            for (i = 0; i < f.size - 1; ++i) {
                int x = f.b[f.off + i] & 0xFF;
                if ((x & 0xF0) > 0x90 || (x & 0x0F) > 0x09) return false;
            }
            int x = f.b[f.off + i] & 0xFF;
            if ((x & 0xF0) > 0x90) return false;
            int s = x & 0x0F;
            return f.sign ? (s == 0x0C || s == 0x0D) : s == 0x0F;
        }
        case T_DISPLAY: {
            int size = f.size, data = f.off;
            if (f.sign) {
                size--;
                int p;
                if (f.lead) { p = f.off; data = p + 1; } else p = f.off + f.size - 1;
                int c = f.b[p] & 0xFF;
                if (f.sep) { if (c != '+' && c != '-') return false; }
                else if (!(isDigit(c) || (c >= 'p' && c <= 'y'))) return false;
            }
            for (int i = 0; i < size; ++i) if (!isDigit(f.b[data + i] & 0xFF)) return false;
            return true;
        }
        default:
            for (int i = 0; i < f.size; ++i) if (!isDigit(f.b[f.off + i] & 0xFF)) return false;
            return true;
        }
    }
    public boolean isAlpha(Field f, int mode) {
        for (int i = 0; i < f.size; ++i) {
            int c = f.b[f.off + i] & 0xFF;
            boolean up = c >= 'A' && c <= 'Z', lo = c >= 'a' && c <= 'z';
            boolean ok = mode == 0 ? (up || lo) : mode == 1 ? up : lo;
            if (!ok && c != ' ') return false;
        }
        return true;
    }

    // ------------------------------------------------------------------ DISPLAY / ACCEPT (termio.c)
    private void put(Field f, ByteArrayOutputStream o) {
        if (f.size == 0) return;
        if (f.type == T_ALL) { o.write(f.b, f.off, f.size); return; }
        if (f.isNumeric()) {
            int size = f.digits + (f.sign ? 1 : 0) + (f.scale != 0 ? 1 : 0);
            StringBuilder pic = new StringBuilder();
            boolean trail = f.sign && f.sep && !f.lead;
            if (f.sign && !trail) pic.append('+');
            if (f.scale > 0) {
                for (int i = 0; i < f.digits - f.scale; i++) pic.append('9');
                pic.append('.');
                for (int i = 0; i < f.scale; i++) pic.append('9');
            } else for (int i = 0; i < f.digits; i++) pic.append('9');
            if (trail) pic.append('+');
            Field t = edited(new byte[size], 0, size, true, f.digits, f.scale, false, false, false, pic.toString());
            cobMove(f, t);
            for (int i = 0; i < size; i++) if (t.b[i] != 0) o.write(t.b[i]);
            return;
        }
        o.write(f.b, f.off, f.size);
    }
    public void display(boolean newline, boolean toStderr, Field... items) {
        ByteArrayOutputStream o = toStderr ? new ByteArrayOutputStream() : obuf;
        for (Field f : items) put(f, o);
        if (newline) o.write('\n');
        if (toStderr) { System.err.write(o.toByteArray(), 0, o.size()); System.err.flush(); }
        else if (obuf.size() > 1 << 16) flush();
    }
    public void accept(Field f) {
        byte[] p = new byte[8192];
        int size = 0;
        try {
            while (size < 8191) {
                int c = in.read();
                if (c < 0) { if (size == 0) { size = 1; p[0] = ' '; } break; }
                if (c == 3) { flush(); throw new Stop(2); }
                if (c == '\n') break;
                p[size++] = (byte) c;
            }
        } catch (java.io.IOException e) {
            if (size == 0) { size = 1; p[0] = ' '; }
        }
        if (f.type == T_DISPLAY && size > f.size) size = f.size;
        cobMove(alnum(p, 0, size, false), f);
    }

    // ------------------------------------------------------------------ INSPECT / STRING / UNSTRING (strings.c)
    private Field insVar;
    private byte[] insB, insRep, insMark;
    private int insData, insSize, insStart, insEnd, insSign;
    private boolean insReplacing;

    public void inspectInit(Field var, boolean replacing) {
        if (var.type == T_DISPLAY) { insVar = var; insSign = getSign(var); } else insVar = null;
        insSize = var.dSize(); insData = var.dOff(); insB = var.b; insReplacing = replacing;
        insStart = insEnd = -1;
        insRep = new byte[insSize]; insMark = new byte[insSize];
        err = false;
    }
    public void inspectStart() { insStart = insData; insEnd = insData + insSize; }
    private static boolean eq(byte[] a, int ao, Field s) {
        for (int i = 0; i < s.size; i++) if (a[ao + i] != s.b[s.off + i]) return false;
        return true;
    }
    public void inspectBefore(Field s) {
        int endp = insEnd - s.size + 1;
        for (int p = insStart; p < endp; ++p) if (eq(insB, p, s)) { insEnd = p; return; }
    }
    public void inspectAfter(Field s) {
        int endp = insEnd - s.size + 1;
        for (int p = insStart; p < endp; ++p) if (eq(insB, p, s)) { insStart = p + s.size; return; }
        insStart = insEnd;
    }
    public void inspectCharacters(Field f1) {
        int init = insStart - insData, len = insEnd - insStart;
        if (insReplacing) {
            for (int i = 0; i < len; ++i) if (insMark[init + i] == 0) insRep[init + i] = f1.b[f1.off];
        } else {
            int n = 0;
            for (int i = 0; i < len; ++i) if (insMark[init + i] == 0) n++;
            if (n > 0) addInt(f1, n);
        }
        for (int i = 0; i < len; i++) insMark[init + i] = 1;
    }
    private Field figurative(Field f1, int size2) {
        byte[] s = new byte[size2];
        for (int n = 0; n < size2; n++) s[n] = f1.b[f1.off + n % f1.size];
        return alnum(s, 0, size2, false);
    }
    /** type: 0 ALL, 1 LEADING, 2 FIRST, 3 TRAILING. f1 = counter (tallying) or replacement. */
    public void inspect(int type, Field f1, Field f2) {
        if (insReplacing && f1.size != f2.size) {
            if (f1.type == T_ALL) f1 = figurative(f1, f2.size);
            else { err = true; return; }
        }
        int len = insEnd - insStart;
        if (f2.size > len) return;
        int init = insStart - insData, n = 0;
        if (type == 3) {
            for (int i = len - f2.size; ; --i) {
                if (eq(insB, insStart + i, f2)) {
                    int j;
                    for (j = 0; j < f2.size; ++j) if (insMark[init + i + j] != 0) break;
                    if (j == f2.size) {
                        if (insReplacing) System.arraycopy(f1.b, f1.off, insRep, init + i, f2.size);
                        for (j = 0; j < f2.size; ++j) insMark[init + i + j] = 1;
                        i -= f2.size - 1;
                        n++;
                    }
                    if (i <= 0) break;
                } else break;
            }
        } else {
            int imax = len - f2.size + 1;
            for (int i = 0; i < imax; ++i) {
                if (eq(insB, insStart + i, f2)) {
                    int j;
                    for (j = 0; j < f2.size; ++j) if (insMark[init + i + j] != 0) break;
                    if (j == f2.size) {
                        if (insReplacing) System.arraycopy(f1.b, f1.off, insRep, init + i, f2.size);
                        for (j = 0; j < f2.size; ++j) insMark[init + i + j] = 1;
                        i += f2.size - 1;
                        n++;
                        if (type == 2) break;
                    }
                } else if (type == 1) break;
            }
        }
        if (n > 0 && !insReplacing) addInt(f1, n);
    }
    public void inspectConverting(Field f1, Field f2) {
        if (f1.size != f2.size) {
            if (f2.type == T_ALL) f2 = figurative(f2, f1.size);
            else { err = true; return; }
        }
        int len = insEnd - insStart;
        for (int j = 0; j < f1.size; ++j) {
            for (int i = 0; i < len; ++i) {
                if (insMark[i] == 0 && insB[insStart + i] == f1.b[f1.off + j]) {
                    insB[insStart + i] = f2.b[f2.off + j];
                    insMark[i] = 1;
                }
            }
        }
    }
    public void inspectFinish() {
        if (insReplacing) for (int i = 0; i < insSize; ++i) if (insMark[i] != 0) insB[insData + i] = insRep[i];
        if (insVar != null) putSign(insVar, insSign);
    }

    private Field strDst, strPtr, strDlm;
    private int strOff;
    public void stringInit(Field dst, Field ptr) {
        strDst = dst; strPtr = ptr; strOff = 0; err = false;
        if (ptr != null) {
            strOff = toInt(ptr) - 1;
            if (strOff < 0 || strOff >= dst.size) err = true;
        }
    }
    public void stringDelimited(Field dlm) { strDlm = dlm; }
    public void stringAppend(Field src) {
        if (err) return;
        int srcSize = src.size;
        if (srcSize == 0) return;
        if (strDlm != null) {
            int size = srcSize - strDlm.size + 1;
            for (int i = 0; i < size; ++i) if (eq(src.b, src.off + i, strDlm)) { srcSize = i; break; }
        }
        if (srcSize <= strDst.size - strOff) {
            System.arraycopy(src.b, src.off, strDst.b, strDst.off + strOff, srcSize);
            strOff += srcSize;
        } else {
            int size = strDst.size - strOff;
            System.arraycopy(src.b, src.off, strDst.b, strDst.off + strOff, size);
            strOff += size;
            err = true;
        }
    }
    public void stringFinish() { if (strPtr != null) setInt(strPtr, strOff + 1); }

    private Field unsSrc, unsPtr;
    private int unsOff, unsCount;
    private final ArrayList<Field> unsDlm = new ArrayList<>();
    private final ArrayList<Boolean> unsAll = new ArrayList<>();
    public void unstringInit(Field src, Field ptr) {
        unsSrc = src; unsPtr = ptr; unsOff = 0; unsCount = 0; unsDlm.clear(); unsAll.clear(); err = false;
        if (ptr != null) {
            unsOff = toInt(ptr) - 1;
            if (unsOff < 0 || unsOff >= src.size) err = true;
        }
    }
    public void unstringDelimited(Field dlm, boolean all) { unsDlm.add(dlm); unsAll.add(all); }
    private void strMemcpy(Field dst, byte[] b, int off, int size) { cobMove(alnum(b, off, size, false), dst); }
    public void unstringInto(Field dst, Field dlm, Field cnt) {
        if (err) return;
        if (unsOff >= unsSrc.size) return;
        byte[] sb = unsSrc.b;
        int start = unsSrc.off + unsOff, matchSize = 0;
        Field dlmData = null;
        if (unsDlm.isEmpty()) {
            matchSize = Math.min(dst.dSize(), unsSrc.size - unsOff);
            strMemcpy(dst, sb, start, matchSize);
            unsOff += matchSize;
        } else {
            boolean brk = false;
            int s = unsSrc.off + unsSrc.size;
            for (int p = start; p < s && !brk; ++p) {
                for (int i = 0; i < unsDlm.size(); ++i) {
                    Field d = unsDlm.get(i);
                    int dl = d.size;
                    if (p + dl > s) continue;
                    if (eq(sb, p, d)) {
                        matchSize = p - start;
                        strMemcpy(dst, sb, start, matchSize);
                        unsOff += matchSize + dl;
                        dlmData = d;
                        if (unsAll.get(i)) {
                            for (int q = p + dl; q < s; q += dl) {
                                if (q + dl > s) break;
                                if (!eq(sb, q, d)) break;
                                unsOff += dl;
                            }
                        }
                        brk = true;
                        break;
                    }
                }
            }
            if (!brk) {
                matchSize = unsSrc.size - unsOff;
                strMemcpy(dst, sb, start, matchSize);
                unsOff = unsSrc.size;
                dlmData = null;
            }
        }
        unsCount++;
        if (dlm != null) {
            if (dlmData != null) strMemcpy(dlm, dlmData.b, dlmData.off, dlmData.size);
            else if (dlm.isNumeric()) setInt(dlm, 0);
            else fill(dlm, ' ');
        }
        if (cnt != null) setInt(cnt, matchSize);
    }
    public void unstringTallying(Field f) { addInt(f, unsCount); }
    public void unstringFinish() {
        if (unsOff < unsSrc.size) err = true;
        if (unsPtr != null) setInt(unsPtr, unsOff + 1);
    }

    // ------------------------------------------------------------------ intrinsic functions
    public Field fnUpper(Field f) {
        byte[] r = f.bytes();
        for (int i = 0; i < r.length; i++) if (r[i] >= 'a' && r[i] <= 'z') r[i] -= 32;
        return alnum(r, 0, r.length, false);
    }
    public Field fnLower(Field f) {
        byte[] r = f.bytes();
        for (int i = 0; i < r.length; i++) if (r[i] >= 'A' && r[i] <= 'Z') r[i] += 32;
        return alnum(r, 0, r.length, false);
    }
    public Field fnReverse(Field f) {
        byte[] r = new byte[f.size];
        for (int i = 0; i < r.length; i++) r[i] = f.b[f.off + f.size - 1 - i];
        return alnum(r, 0, r.length, false);
    }
    /** dir: 0 both, 1 leading, 2 trailing. */
    public Field fnTrim(Field f, int dir) {
        int b = f.off, e = f.off + f.size - 1;
        boolean allSp = true;
        for (int i = b; i <= e; i++) if (f.b[i] != ' ') { allSp = false; break; }
        if (allSp) return alnum(new byte[] {' '}, 0, 0, false);
        if (dir != 2) while (f.b[b] == ' ') b++;
        if (dir != 1) while (f.b[e] == ' ') e--;
        return alnum(Arrays.copyOfRange(f.b, b, e + 1), 0, e + 1 - b, false);
    }
    public BigDecimal fnMod(BigDecimal a, BigDecimal b) {
        if (a == null || b == null || b.signum() == 0) return BigDecimal.ZERO;
        BigDecimal q = a.divide(b, 0, RoundingMode.FLOOR);
        return a.subtract(b.multiply(q));
    }
    public BigDecimal fnRem(BigDecimal a, BigDecimal b) {
        if (a == null || b == null || b.signum() == 0) return BigDecimal.ZERO;
        BigDecimal q = a.divide(b, 0, RoundingMode.DOWN);
        return a.subtract(b.multiply(q));
    }
    public static BigDecimal fnInteger(BigDecimal a) { return a == null ? null : a.setScale(0, RoundingMode.FLOOR); }
    public static BigDecimal fnIntegerPart(BigDecimal a) { return a == null ? null : a.setScale(0, RoundingMode.DOWN); }
    public static BigDecimal fnAbs(BigDecimal a) { return a == null ? null : a.abs(); }

    // ------------------------------------------------------------------ LINE SEQUENTIAL files (fileio.c)
    public final class FileH {
        final String name, assign;
        final Field record, status;
        final int recMax;
        int mode; // 0 closed, 1 input, 2 output/extend
        boolean eof;
        java.io.InputStream is;
        java.io.OutputStream os;

        FileH(String name, String assign, Field record, Field status) {
            this.name = name; this.assign = assign; this.record = record; this.status = status;
            this.recMax = record.size;
        }
        private boolean st(int code, boolean handled) {
            if (status != null) { status.b[status.off] = (byte) ('0' + code / 10); status.b[status.off + 1] = (byte) ('0' + code % 10); }
            err = code != 0;
            if (code != 0 && status == null && !handled) {
                String m;
                switch (code) {
                case 10: m = "end of file"; break;
                case 30: m = "permanent file error"; break;
                case 35: m = "file does not exist"; break;
                case 37: m = "permission denied"; break;
                case 41: m = "file already open"; break;
                case 42: m = "file not open"; break;
                case 46: m = "READ after unsuccessful READ/START"; break;
                case 47: m = "READ/START not allowed, file not open for input"; break;
                case 48: m = "WRITE not allowed, file not open for output"; break;
                default: m = "file error"; break;
                }
                finishOnFatal();
                throw fatal(m + " (status = " + code + ") for file " + name + " ('" + assign + "')");
            }
            return code == 0;
        }
        /** mode: 1 INPUT, 2 OUTPUT, 3 EXTEND. */
        public void open(int m) {
            if (mode != 0) { st(41, false); return; }
            Path p = workDir.resolve(assign);
            try {
                if (m == 1) {
                    if (Files.isDirectory(p)) { st(37, false); return; }
                    if (!Files.exists(p)) { st(35, false); return; }
                    is = new java.io.BufferedInputStream(Files.newInputStream(p));
                    mode = 1; eof = false;
                } else {
                    if (m == 2) os = new java.io.BufferedOutputStream(Files.newOutputStream(p));
                    else os = new java.io.BufferedOutputStream(Files.newOutputStream(p, StandardOpenOption.CREATE, StandardOpenOption.APPEND));
                    mode = 2;
                }
            } catch (java.io.IOException | RuntimeException e) {
                st(Files.exists(p) ? 37 : 30, false); return;
            }
            st(0, false);
        }
        /** READ; 0 = success, 1 = at end, 2 = other error. atEndHandled = the statement has AT END. */
        public int read(boolean atEndHandled) {
            if (mode != 1) { st(47, false); return 2; }
            if (eof) { st(46, false); return 2; }
            int i = 0;
            try {
                for (;;) {
                    int n = is.read();
                    if (n < 0) {
                        if (i == 0) { eof = true; st(10, atEndHandled); return 1; }
                        break;
                    }
                    if (n == '\r') continue;
                    if (n == '\n') break;
                    if (i < recMax) record.b[record.off + i++] = (byte) n;
                }
            } catch (java.io.IOException e) { st(30, false); return 2; }
            if (i < recMax) Arrays.fill(record.b, record.off + i, record.off + recMax, (byte) ' ');
            st(0, false);
            return 0;
        }
        public void write(Field rec) {
            if (mode != 2) { st(48, false); return; }
            int size = rec.size;
            while (size > 0 && rec.b[rec.off + size - 1] == ' ') size--;
            try { os.write(rec.b, rec.off, size); os.write('\n'); }
            catch (java.io.IOException e) { st(30, false); return; }
            st(0, false);
        }
        public void close() {
            if (mode == 0) { st(42, false); return; }
            implicitClose();
            st(0, false);
        }
        void implicitClose() {
            try { if (is != null) is.close(); if (os != null) os.close(); } catch (java.io.IOException e) { /* ignore */ }
            is = null; os = null; mode = 0;
        }
    }
    void finishOnFatal() { for (FileH f : files) f.implicitClose(); }
    public FileH file(String name, String assign, Field record, Field status) {
        FileH f = new FileH(name, assign, record, status);
        files.add(f);
        return f;
    }
}
