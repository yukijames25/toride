// SPDX-License-Identifier: MIT
// Copyright (c) 2026 toride contributors
//
// TorideRt - run-time library for COBOL programs translated to Java by toride.
//
// Clean-room implementation (see docs/CLEANROOM_SPEC.md): written from the COBOL standard,
// the GnuCOBOL user documentation and observations of programs built with cobc 3.1.2
// (stdout / exit code / files of small probe programs).  It does not contain or derive from
// GnuCOBOL / libcob source code.  The rules follow the Python run-time toride_rt.py of the
// same clean-room rewrite; comments marked "observed" describe cobc behaviour found by probes.
//
// The generated class keeps COBOL storage as byte[] records and describes every data item by
// a Field (buffer, offset, size, type and picture attributes).

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.PrintStream;
import java.math.BigDecimal;
import java.math.BigInteger;
import java.math.RoundingMode;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;

public final class TorideRt {
    public static final int T_GROUP = 1;
    public static final int T_DISPLAY = 16;
    public static final int T_BINARY = 17;
    public static final int T_PACKED = 18;
    public static final int T_ALNUM = 33;
    public static final int T_ALL = 34;
    public static final int T_ALNUMED = 35;
    public static final int T_NUMED = 36;

    public static final int ZERO = 48;
    public static final int SPACE = 32;
    public static final int HIGH = 255;
    public static final int LOW = 0;
    public static final int QUOTE = 34;

    /** Size error / overflow condition of the last arithmetic, STRING or UNSTRING statement. */
    public boolean err;

    private final InputStream in;
    private final PrintStream out;
    private final Path dir;
    private final List<FileH> files = new ArrayList<>();
    private boolean eof;

    private static final BigInteger MASK64 = BigInteger.ONE.shiftLeft(64).subtract(BigInteger.ONE);
    private static final BigInteger[] P10 = new BigInteger[90];

    static {
        P10[0] = BigInteger.ONE;
        for (int i = 1; i < P10.length; i++) P10[i] = P10[i - 1].multiply(BigInteger.TEN);
    }

    private static BigInteger p10(int n) {
        return n < P10.length ? P10[n] : BigInteger.TEN.pow(n);
    }

    // ===================================================================== fields

    /** A view of {@code size} bytes of {@code b} at {@code off} with COBOL attributes. */
    public static final class Field {
        public final byte[] b;
        public final int off;
        public final int size;
        public final int type;
        public final int digits;
        public final int scale;
        public final boolean sign;
        public final boolean lead;
        public final boolean sep;
        public final boolean just;
        public final boolean bwz;
        final String pic;          // numeric-edited / alphanumeric-edited picture (expanded)
        final BigDecimal litVal;   // numeric literal: exact value
        final byte[] litText;      // numeric literal: text shown by DISPLAY
        EditInfo edit;             // parsed numeric-edited picture (cache)

        Field(byte[] b, int off, int size, int type, int digits, int scale, boolean sign, boolean lead,
              boolean sep, boolean just, boolean bwz, String pic, BigDecimal litVal, byte[] litText) {
            this.b = b;
            this.off = off;
            this.size = size;
            this.type = type;
            this.digits = digits;
            this.scale = scale;
            this.sign = sign;
            this.lead = lead;
            this.sep = sep;
            this.just = just;
            this.bwz = bwz;
            this.pic = pic;
            this.litVal = litVal;
            this.litText = litText;
        }

        private Field moved(int newOff) {
            Field f = new Field(b, newOff, size, type, digits, scale, sign, lead, sep, just, bwz, pic, litVal, litText);
            f.edit = edit;
            return f;
        }

        /** The same item {@code delta} bytes further on (table element). */
        public Field at(long delta) {
            return delta == 0 ? this : moved(off + (int) delta);
        }

        /** Reference modification (start:len), an alphanumeric view. */
        public Field ref(long start, long len) {
            return new Field(b, off + (int) start - 1, (int) len, T_ALNUM, 0, 0, false, false, false, false, false,
                             null, null, null);
        }

        public Field ref(long start) {
            return ref(start, size - start + 1);
        }

        public byte[] bytes() {
            byte[] r = new byte[size];
            System.arraycopy(b, off, r, 0, size);
            return r;
        }

        boolean isNum() {
            return type == T_DISPLAY || type == T_BINARY || type == T_PACKED;
        }

        int u(int i) {
            return b[off + i] & 0xFF;
        }
    }

    public static Field alnum(byte[] b, int off, int size, boolean just) {
        return new Field(b, off, size, T_ALNUM, 0, 0, false, false, false, just, false, null, null, null);
    }

    public static Field group(byte[] b, int off, int size) {
        return new Field(b, off, size, T_GROUP, 0, 0, false, false, false, false, false, null, null, null);
    }

    public static Field display(byte[] b, int off, int size, int digits, int scale, boolean signed, boolean lead,
                                boolean sep, boolean bwz) {
        if (bwz && !signed) {
            // BLANK WHEN ZERO on a numeric item: behaves like the edited picture 9(n)V9(m)
            StringBuilder p = new StringBuilder();
            for (int i = 0; i < digits - scale; i++) p.append('9');
            if (scale > 0) {
                p.append('V');
                for (int i = 0; i < scale; i++) p.append('9');
            }
            return new Field(b, off, size, T_NUMED, digits, scale, false, false, false, false, true, p.toString(),
                             null, null);
        }
        return new Field(b, off, size, T_DISPLAY, digits, scale, signed, lead, sep, false, bwz, null, null, null);
    }

    public static Field binary(byte[] b, int off, int size, int digits, int scale, boolean signed) {
        return new Field(b, off, size, T_BINARY, digits, scale, signed, false, false, false, false, null, null, null);
    }

    public static Field packed(byte[] b, int off, int size, int digits, int scale, boolean signed) {
        return new Field(b, off, size, T_PACKED, digits, scale, signed, false, false, false, false, null, null, null);
    }

    public static Field edited(byte[] b, int off, int size, boolean numeric, int digits, int scale, boolean signed,
                               boolean just, boolean bwz, String pic) {
        return new Field(b, off, size, numeric ? T_NUMED : T_ALNUMED, digits, scale, signed, false, false, just, bwz,
                         pic, null, null);
    }

    /** Latin-1 bytes of a Java string (one char = one byte). */
    public static byte[] bytes(String s) {
        return s.getBytes(StandardCharsets.ISO_8859_1);
    }

    /** Alphanumeric literal. */
    public static Field lit(String s) {
        byte[] d = bytes(s);
        return new Field(d, 0, d.length, T_ALNUM, 0, 0, false, false, false, false, false, null, null, null);
    }

    /** Numeric literal: its digits (no point), scale and sign (-1, 0 = none written, +1). */
    public static Field numLit(String digits, int scale, int sign) {
        if (digits.isEmpty()) digits = "0";
        byte[] d = bytes(digits);
        BigDecimal v = new BigDecimal(new BigInteger(digits), scale);
        if (sign < 0) v = v.negate();
        StringBuilder t = new StringBuilder();
        if (sign < 0) t.append('-');
        else if (sign > 0) t.append('+');
        int ni = digits.length() - scale;
        t.append(digits, 0, Math.max(ni, 0));
        if (scale > 0) {
            t.append('.');
            if (ni < 0) for (int i = ni; i < 0; i++) t.append('0');
            t.append(digits.substring(Math.max(ni, 0)));
        }
        return new Field(d, 0, d.length, T_DISPLAY, d.length, scale, sign != 0, false, false, false, false, null, v,
                         bytes(t.toString()));
    }

    /** ALL literal or figurative constant used as an operand: the pattern repeats as needed. */
    public static Field all(String s) {
        byte[] d = bytes(s);
        return new Field(d, 0, d.length, T_ALL, 0, 0, false, false, false, false, false, null, null, null);
    }

    // ===================================================================== run unit

    public TorideRt(InputStream stdin, PrintStream stdout, Path workDir) {
        this.in = stdin;
        this.out = stdout;
        this.dir = workDir;
    }

    /** STOP RUN with this RETURN-CODE value (the exit status keeps its low 8 bits). */
    public Stop stop(long rc) {
        return new Stop((int) (rc & 0xFF));
    }

    /** Thrown to end the run; {@code rc} is the exit status. */
    public static final class Stop extends RuntimeException {
        private static final long serialVersionUID = 1L;
        public final int rc;

        Stop(int rc) {
            super(null, null, false, false);
            this.rc = rc;
        }
    }

    public void finish() {
        for (FileH f : files) f.shutdown();
        flush();
    }

    public void flush() {
        out.flush();
    }

    private Stop abort(int rc, String message) {
        finish();
        try {
            System.err.println("toride: " + message);
        } catch (RuntimeException e) {
            // ignore
        }
        return new Stop(rc);
    }

    // ===================================================================== numbers

    private static boolean isLitNum(Field f) {
        return f.litVal != null;
    }

    private static final class Parts {
        boolean neg;
        int[] ip;
        int[] fp;

        Parts(boolean neg, int[] ip, int[] fp) {
            this.neg = neg;
            this.ip = ip;
            this.fp = fp;
        }
    }

    /** Embedded sign byte -> {digit byte, negative, changed}. */
    private static int[] unpunch(int c) {
        if (c >= 0x30 && c <= 0x39) return new int[] {c, 0, 0};
        if (c >= 0x70 && c <= 0x79) return new int[] {c - 0x40, 1, 0};
        if (c == 0x20) return new int[] {c, 0, 0};
        return new int[] {0x30, 0, 1};
    }

    /** Digit codes plus sign. */
    private static final class Digs {
        final int[] d;
        final boolean neg;

        Digs(int[] d, boolean neg) {
            this.d = d;
            this.neg = neg;
        }
    }

    /** DISPLAY numeric item -> digit codes (byte - '0', not validated) and sign. */
    private static Digs dispDigits(Field f, boolean fix) {
        int n = f.size;
        if (f.sign && f.sep) {
            int k = f.lead ? f.off : f.off + n - 1;
            boolean neg = (f.b[k] & 0xFF) == 0x2D;
            if (fix && !neg) f.b[k] = 0x2B;
            int[] d = new int[n - 1];
            int s = f.lead ? f.off + 1 : f.off;
            for (int i = 0; i < n - 1; i++) d[i] = (f.b[s + i] & 0xFF) - 0x30;
            return new Digs(d, neg);
        }
        int[] d = new int[n];
        for (int i = 0; i < n; i++) d[i] = (f.b[f.off + i] & 0xFF) - 0x30;
        boolean neg = false;
        if (f.sign) {
            int k = f.lead ? 0 : n - 1;
            int[] r = unpunch(f.b[f.off + k] & 0xFF);
            d[k] = r[0] - 0x30;
            neg = r[1] == 1;
            if (r[2] == 1 && fix) f.b[f.off + k] = (byte) r[0];
        }
        return new Digs(d, neg);
    }

    /** COMP-3 item -> nibbles (digits) and sign. */
    private static Digs packDigits(Field f) {
        int[] nib = new int[f.size * 2];
        for (int i = 0; i < f.size; i++) {
            int c = f.b[f.off + i] & 0xFF;
            nib[2 * i] = c >> 4;
            nib[2 * i + 1] = c & 15;
        }
        int sign = nib[nib.length - 1];
        int nd = nib.length - 1;
        int from = nd > f.digits ? nd - f.digits : 0;
        int[] d = new int[nd - from];
        System.arraycopy(nib, from, d, 0, d.length);
        return new Digs(d, sign == 0x0D);
    }

    private static BigInteger binValue(Field f) {
        byte[] r = f.bytes();
        return f.sign ? new BigInteger(r) : new BigInteger(1, r);
    }

    private static BigInteger digitsValue(int[] d, int from) {
        long v = 0;
        boolean small = d.length - from <= 17;
        if (small) {
            for (int i = from; i < d.length; i++) v = v * 10 + d[i];
            return BigInteger.valueOf(v);
        }
        BigInteger r = BigInteger.ZERO;
        for (int i = from; i < d.length; i++) r = r.multiply(BigInteger.TEN).add(BigInteger.valueOf(d[i]));
        return r;
    }

    /** Numeric value of an operand (null: not a number). */
    public BigDecimal num(Field f) {
        return value(f);
    }

    static BigDecimal value(Field f) {
        if (f.litVal != null) return f.litVal;
        switch (f.type) {
            case T_DISPLAY:
                return dispDec(f);
            case T_BINARY:
                return new BigDecimal(binValue(f), f.scale);
            case T_PACKED: {
                Digs pd = packDigits(f);
                boolean neg = pd.neg && f.sign;
                BigInteger v = digitsValue(pd.d, 0);
                return new BigDecimal(neg ? v.negate() : v, f.scale);
            }
            case T_NUMED:
                return deedit(f);
            case T_ALL:
                return BigDecimal.ZERO;
            default:
                return alnumToDec(f.bytes(), f.size, 0);
        }
    }

    /** Observed value of a DISPLAY numeric item for arithmetic: leading bytes with a zero low
     *  half-byte count as leading zeros (not the last one), a first significant NUL gives
     *  -10**n and 0xFF gives 10**n, other bytes count as (byte - '0'); a negative total wraps
     *  around modulo 2**64. */
    private static BigDecimal dispDec(Field f) {
        Digs dg = dispDigits(f, false);
        int[] d = dg.d;
        boolean neg = dg.neg;
        int n = d.length;
        int k = 0;
        while (k < n) {
            int c = d[k];
            if (c == -48) return new BigDecimal(p10(n).negate(), f.scale);
            if (c == 0xCF) return new BigDecimal(p10(n), f.scale);
            if (k < n - 1 && ((c + 0x30) & 0x0F) == 0) {
                k++;
                continue;
            }
            break;
        }
        BigInteger v = digitsValue(d, k);
        if (v.signum() < 0 && n <= 18) v = v.and(MASK64);
        if (f.sign) dispDigits(f, true);
        return new BigDecimal(neg ? v.negate() : v, f.scale);
    }

    /** Integer as read for subscripts and loop counts: (byte - '0') per digit, no wrap. */
    static long intValue(Field f) {
        if (f.type != T_DISPLAY || f.litVal != null) {
            BigDecimal v = value(f);
            return v == null ? 0 : v.setScale(0, RoundingMode.DOWN).longValue();
        }
        Digs dg = dispDigits(f, false);
        int[] d = dg.d;
        boolean neg = dg.neg;
        long v = 0;
        for (int x : d) v = v * 10 + x;
        if (neg) v = -v;
        for (int i = 0; i < f.scale; i++) v /= 10;
        return v;
    }

    public int toInt(Field f) {
        return (int) intValue(f);
    }

    public static int toInt(BigDecimal v) {
        if (v == null) return 0;
        return v.setScale(0, RoundingMode.DOWN).intValue();
    }

    public static BigDecimal dec(long v) {
        return BigDecimal.valueOf(v);
    }

    public static BigDecimal add(BigDecimal a, BigDecimal b) {
        return a == null || b == null ? null : a.add(b);
    }

    public static BigDecimal sub(BigDecimal a, BigDecimal b) {
        return a == null || b == null ? null : a.subtract(b);
    }

    public static BigDecimal mul(BigDecimal a, BigDecimal b) {
        return a == null || b == null ? null : a.multiply(b);
    }

    public static BigDecimal neg(BigDecimal a) {
        return a == null ? null : a.negate();
    }

    /** Division (null on a zero divisor).  Observed: the quotient keeps 38 more decimal places
     *  than the dividend has beyond the divisor, truncated. */
    public BigDecimal div(BigDecimal a, BigDecimal b) {
        return divide(a, b);
    }

    private static BigDecimal divide(BigDecimal a, BigDecimal b) {
        if (a == null || b == null || b.signum() == 0) return null;
        int sa = a.scale(), sb = b.scale();
        int extra = 38 + Math.max(0, sb - sa);
        BigInteger x = a.unscaledValue().multiply(p10(extra));
        BigInteger q = x.divide(b.unscaledValue());   // truncates toward zero
        return new BigDecimal(q, sa + extra - sb);
    }

    /** Exponentiation by an integer; 0 ** 0 is 1 and raises the size error condition. */
    public BigDecimal pow(BigDecimal a, BigDecimal b) {
        if (a == null || b == null) return null;
        long e = b.setScale(0, RoundingMode.DOWN).longValue();
        if (e == 0) {
            if (a.signum() == 0) err = true;
            return BigDecimal.ONE;
        }
        if (e > 0) return new BigDecimal(a.unscaledValue().pow((int) e), a.scale() * (int) e);
        if (a.signum() == 0) return BigDecimal.ZERO;
        BigDecimal p = new BigDecimal(a.unscaledValue().pow((int) -e), a.scale() * (int) -e);
        return divide(BigDecimal.ONE, p);
    }

    public static int ncmp(BigDecimal a, BigDecimal b) {
        if (a == null || b == null) return 0;
        return a.compareTo(b);
    }

    private static BigInteger scaleTo(BigDecimal d, int scale, boolean rounded) {
        int diff = d.scale() - scale;
        BigInteger v = d.unscaledValue();
        if (diff <= 0) return v.multiply(p10(-diff));
        BigInteger[] qr = v.abs().divideAndRemainder(p10(diff));
        BigInteger q = qr[0];
        if (rounded && qr[1].shiftLeft(1).compareTo(p10(diff)) >= 0) q = q.add(BigInteger.ONE);
        return v.signum() < 0 ? q.negate() : q;
    }

    /** Store a value into a numeric or numeric-edited item.  Returns the size error condition
     *  (also set in {@link #err}); with {@code keep} the item is unchanged on a size error,
     *  otherwise the high-order digits are lost. */
    public boolean store(BigDecimal d, Field f, boolean rounded, boolean keep) {
        boolean se = storeValue(d, f, rounded, keep);
        if (se) err = true;
        return se;
    }

    private static boolean storeValue(BigDecimal d, Field f, boolean rounded, boolean keep) {
        if (d == null) return true;
        if (f.type == T_NUMED) {
            EditInfo ei = editInfo(f);
            BigInteger v = scaleTo(d, ei.nfrac, rounded);
            boolean se = v.abs().compareTo(p10(ei.nint + ei.nfrac)) >= 0;
            if (se && keep) return true;
            editStore(f, v.signum() < 0, v.abs());
            return se;
        }
        if (!f.isNum()) {
            moveAny(tmpNum(d), f);
            return false;
        }
        BigInteger v = scaleTo(d, f.scale, rounded);
        BigInteger lim = p10(f.digits);
        boolean se = v.abs().compareTo(lim) >= 0;
        boolean nz = false;
        if (se) {
            if (keep) return true;
            nz = v.signum() < 0;
            BigInteger m = v.abs().mod(lim);
            v = nz ? m.negate() : m;
        }
        putValue(f, v, nz);
        return se;
    }

    public void setInt(Field f, int n) {
        store(BigDecimal.valueOf(n), f, false, false);
    }

    public void addInt(Field f, int n) {
        store(add(num(f), BigDecimal.valueOf(n)), f, false, false);
    }

    private static Field tmpNum(BigDecimal d) {
        int s = Math.max(d.scale(), 0);
        BigInteger v = s == d.scale() ? d.unscaledValue().abs() : d.unscaledValue().abs().multiply(p10(-d.scale()));
        return numLit(v.toString(), s, d.signum() < 0 ? -1 : 0);
    }

    // ===================================================================== storing digits

    private static int ndigits(Field f) {
        return f.sign && f.sep ? f.size - 1 : f.size;
    }

    /** Write digit codes (one per digit position) and the sign into a DISPLAY item. */
    private static void putDispDigits(Field f, boolean neg, int[] digs) {
        int o = f.off;
        int n = digs.length;
        if (f.sign && f.sep) {
            byte sc = (byte) (neg ? 0x2D : 0x2B);
            if (f.lead) {
                f.b[o] = sc;
                for (int i = 0; i < n; i++) f.b[o + 1 + i] = (byte) (0x30 + digs[i]);
            } else {
                for (int i = 0; i < n; i++) f.b[o + i] = (byte) (0x30 + digs[i]);
                f.b[o + n] = sc;
            }
            return;
        }
        for (int i = 0; i < n; i++) f.b[o + i] = (byte) (0x30 + digs[i]);
        if (f.sign && neg && n > 0) {
            int k = f.lead ? 0 : n - 1;
            int c = f.b[o + k] & 0xFF;
            if (c >= 0x30 && c <= 0x39) f.b[o + k] = (byte) (c + 0x40);
        }
    }

    /** Store an integer (already scaled and reduced) into a numeric item. */
    private static void putValue(Field f, BigInteger v, boolean negzero) {
        boolean neg = v.signum() < 0 || negzero;
        if (!f.sign) {
            neg = false;
            v = v.abs();
        }
        if (f.type == T_DISPLAY) {
            int nd = ndigits(f);
            int[] d = digitsOf(v.abs(), nd);
            putDispDigits(f, neg && (v.signum() != 0 || negzero), d);
        } else if (f.type == T_BINARY) {
            BigInteger x = v.and(BigInteger.ONE.shiftLeft(8 * f.size).subtract(BigInteger.ONE));
            byte[] r = x.toByteArray();
            for (int i = 0; i < f.size; i++) {
                int k = r.length - f.size + i;
                f.b[f.off + i] = k >= 0 ? r[k] : 0;
            }
        } else {
            int nd = 2 * f.size - 1;
            int[] d = digitsOf(v.abs(), nd);
            int sign = f.sign ? (neg && (v.signum() != 0 || negzero) ? 0x0D : 0x0C) : 0x0F;
            packInto(f, d, sign, false);
        }
    }

    private static int[] digitsOf(BigInteger v, int n) {
        String s = v.toString();
        int[] d = new int[n];
        for (int i = 0; i < n; i++) {
            int k = s.length() - n + i;
            d[i] = k >= 0 ? s.charAt(k) - '0' : 0;
        }
        return d;
    }

    private static void packInto(Field f, int[] digs, int sign, boolean raw) {
        int n = f.size;
        int[] nib = new int[2 * n];
        for (int i = 0; i < 2 * n - 1; i++) {
            int d = digs[i];
            nib[i] = raw ? (d == -16 ? 0 : d & 0xFF) : d;
        }
        nib[2 * n - 1] = sign;
        for (int i = 0; i < n; i++) f.b[f.off + i] = (byte) (((nib[2 * i] << 4) | nib[2 * i + 1]) & 0xFF);
    }

    // ===================================================================== alphanumeric data as a number

    private static boolean isDig(int c) {
        return c >= 0x30 && c <= 0x39;
    }

    private static boolean isSkip(int c) {
        return c == 0x20 || c == 0x2C;
    }

    /** Observed rules for alphanumeric data moved to a numeric item with nint integer and nfrac
     *  fraction digits (see toride_rt.py _parse_alnum_number).  Returns {neg, ints, fracs} or
     *  null (the item receives zero). */
    private static Object[] parseAlnum(byte[] s, int nint, int nfrac, boolean strict) {
        int n = s.length;
        int i = 0;
        while (i < n && (s[i] & 0xFF) == 0x20) i++;
        boolean neg = false;
        if (i < n && ((s[i] & 0xFF) == 0x2B || (s[i] & 0xFF) == 0x2D)) {
            neg = (s[i] & 0xFF) == 0x2D;
            i++;
        }
        int bs = i;
        int dp = -1;
        for (int k = bs; k < n; k++) if ((s[k] & 0xFF) == 0x2E) { dp = k; break; }
        int ipEnd = dp < 0 ? n : dp;
        int fpStart = dp < 0 ? n : dp + 1;
        if (strict) {
            StringBuilder ints = new StringBuilder();
            StringBuilder fr = new StringBuilder();
            for (int k = bs; k < ipEnd; k++) {
                int c = s[k] & 0xFF;
                if (isDig(c)) ints.append((char) c);
                else if (!isSkip(c)) return null;
            }
            for (int k = fpStart; k < n; k++) {
                int c = s[k] & 0xFF;
                if (isDig(c)) fr.append((char) c);
                else if (!isSkip(c)) return null;
            }
            String is = nint > 0 ? (ints.length() > nint ? ints.substring(ints.length() - nint) : ints.toString()) : "";
            String fs = fr.length() > nfrac ? fr.substring(0, nfrac) : fr.toString();
            return new Object[] {neg, is, fs};
        }
        int e = ipEnd;
        while (e > bs && !isDig(s[e - 1] & 0xFF)) e--;
        StringBuilder got = new StringBuilder();
        int k = e - 1;
        while (k >= bs && got.length() < nint) {
            int c = s[k] & 0xFF;
            if (isDig(c)) got.append((char) c);
            else if (!isSkip(c)) return null;
            k--;
        }
        if (got.length() == nint) {
            while (k >= bs && isSkip(s[k] & 0xFF)) k--;
            if (k >= bs && !isDig(s[k] & 0xFF)) return null;
        }
        String ints = got.reverse().toString();
        String fr = "";
        if (nfrac > 0) {
            for (int q = e; q < ipEnd; q++) if (!isSkip(s[q] & 0xFF)) return null;
            if (dp >= 0) {
                StringBuilder g = new StringBuilder();
                for (int q = fpStart; q < n; q++) {
                    if (g.length() >= nfrac) break;
                    int c = s[q] & 0xFF;
                    if (isDig(c)) g.append((char) c);
                    else if (!isSkip(c)) return null;
                }
                fr = g.toString();
            }
        }
        return new Object[] {neg, ints, fr};
    }

    private static BigDecimal alnumToDec(byte[] data, int nint, int nfrac) {
        Object[] r = parseAlnum(data, nint, nfrac, false);
        if (r == null) return BigDecimal.ZERO.setScale(nfrac);
        StringBuilder fr = new StringBuilder((String) r[2]);
        while (fr.length() < nfrac) fr.append('0');
        String all = ((String) r[1]) + fr;
        BigInteger v = all.isEmpty() ? BigInteger.ZERO : new BigInteger(all);
        if ((Boolean) r[0]) v = v.negate();
        return new BigDecimal(v, nfrac);
    }

    // ===================================================================== MOVE

    /** Numeric source -> sign + integer / fraction digit codes. */
    private static Parts numParts(Field f) {
        if (f.litVal != null) {
            String t = new String(f.b, StandardCharsets.ISO_8859_1);
            int ni = t.length() - f.scale;
            int[] ip = new int[Math.max(ni, 0)];
            int[] fp = new int[f.scale];
            for (int i = 0; i < ip.length; i++) ip[i] = t.charAt(i) - '0';
            for (int i = 0; i < f.scale; i++) {
                int k = ni + i;
                fp[i] = k >= 0 ? t.charAt(k) - '0' : 0;
            }
            return new Parts(f.litVal.signum() < 0, ip, fp);
        }
        int[] d;
        boolean neg;
        if (f.type == T_DISPLAY) {
            Digs dg = dispDigits(f, true);
            d = dg.d;
            neg = dg.neg;
        } else if (f.type == T_PACKED) {
            Digs dg = packDigits(f);
            d = dg.d;
            neg = dg.neg && f.sign;
        } else {
            BigInteger v = binValue(f);
            neg = v.signum() < 0;
            d = digitsOf(v.abs(), f.digits);
        }
        int s = f.scale;
        int ni = d.length - s;
        if (ni < 0) {
            int[] fp = new int[-ni + d.length];
            System.arraycopy(d, 0, fp, -ni, d.length);
            return new Parts(neg, new int[0], fp);
        }
        int[] ip = new int[ni];
        int[] fp = new int[s];
        System.arraycopy(d, 0, ip, 0, ni);
        System.arraycopy(d, ni, fp, 0, s);
        return new Parts(neg, ip, fp);
    }

    private static int[] align(int[] ip, int[] fp, int nint, int nfrac) {
        int[] r = new int[Math.max(nint, 0) + Math.max(nfrac, 0)];
        for (int i = 0; i < nint; i++) {
            int k = ip.length - nint + i;
            r[i] = k >= 0 ? ip[k] : 0;
        }
        for (int i = 0; i < nfrac; i++) r[Math.max(nint, 0) + i] = i < fp.length ? fp[i] : 0;
        return r;
    }

    private static boolean anyNonZero(int[] d) {
        for (int x : d) if (x != 0) return true;
        return false;
    }

    /** Numeric to numeric MOVE: digits move one by one aligned on the point (see toride_rt.py). */
    private static void numToNum(Field src, Field dst) {
        Parts p = numParts(src);
        boolean neg = p.neg;
        int nint = dst.digits - dst.scale;
        int nfrac = dst.scale;
        if (!dst.sign) neg = false;
        else if (neg && dst.type == T_PACKED && src.type == T_PACKED && src.litVal == null
                 && !anyNonZero(align(p.ip, p.fp, nint, nfrac))) neg = false;
        if (dst.type == T_DISPLAY) {
            int[] digs = align(p.ip, p.fp, nint, nfrac);
            int nd = ndigits(dst);
            int[] d = new int[nd];
            for (int i = 0; i < nd; i++) {
                int k = digs.length - nd + i;
                int x = k >= 0 ? digs[k] : 0;
                d[i] = (x == -48 || x == -16) ? 0 : x;
            }
            putDispDigits(dst, neg, d);
            return;
        }
        if (dst.type == T_PACKED) {
            int nd = 2 * dst.size - 1;
            int[] digs = align(p.ip, p.fp, nint, nfrac);
            int[] d = new int[nd];
            for (int i = 0; i < nd; i++) {
                int k = digs.length - nd + i;
                d[i] = k >= 0 ? digs[k] : 0;
            }
            packInto(dst, d, dst.sign ? (neg ? 0x0D : 0x0C) : 0x0F, true);
            return;
        }
        int[] all = new int[p.ip.length + p.fp.length];
        System.arraycopy(p.ip, 0, all, 0, p.ip.length);
        System.arraycopy(p.fp, 0, all, p.ip.length, p.fp.length);
        BigInteger v = scaleTo(new BigDecimal(digitsValue(all, 0), p.fp.length), dst.scale, false);
        if (v.signum() < 0) v = v.and(MASK64);
        v = v.mod(p10(dst.digits));
        putValue(dst, neg ? v.negate() : v, false);
    }

    /** Alphanumeric MOVE (padding with spaces, JUSTIFIED RIGHT honoured). */
    static void putAlnum(Field f, byte[] data) {
        int n = f.size;
        int m = data.length;
        if (f.just) {
            if (m >= n) System.arraycopy(data, m - n, f.b, f.off, n);
            else {
                for (int i = 0; i < n - m; i++) f.b[f.off + i] = 0x20;
                System.arraycopy(data, 0, f.b, f.off + n - m, m);
            }
        } else {
            if (m >= n) System.arraycopy(data, 0, f.b, f.off, n);
            else {
                System.arraycopy(data, 0, f.b, f.off, m);
                for (int i = m; i < n; i++) f.b[f.off + i] = 0x20;
            }
        }
    }

    /** MOVE into an alphanumeric-edited item: data goes to the X / A / 9 positions. */
    private static void alnumEdit(Field f, byte[] data) {
        String pic = f.pic == null ? "" : f.pic;
        byte[] o = new byte[f.size];
        int k = 0;
        int j = 0;
        for (int i = 0; i < pic.length() && j < f.size; i++) {
            char c = pic.charAt(i);
            if (c == 'X' || c == 'A' || c == '9') o[j++] = k < data.length ? data[k++] : 0x20;
            else if (c == 'B') o[j++] = 0x20;
            else if (c == '0') o[j++] = 0x30;
            else if (c == '/') o[j++] = 0x2F;
            else o[j++] = (byte) c;
        }
        while (j < f.size) o[j++] = 0x20;
        System.arraycopy(o, 0, f.b, f.off, f.size);
    }

    /** Bytes of a numeric sending item used as alphanumeric (digits, no sign). */
    private static byte[] alnumView(Field src) {
        if (src.litVal != null) return src.bytes();
        if (src.type == T_DISPLAY) {
            int[] d = dispDigits(src, true).d;
            byte[] r = new byte[d.length];
            for (int i = 0; i < d.length; i++) r[i] = (byte) (0x30 + d[i]);
            return r;
        }
        Parts p = numParts(src);
        byte[] r = new byte[p.ip.length + p.fp.length];
        for (int i = 0; i < p.ip.length; i++) r[i] = (byte) (0x30 + p.ip[i]);
        for (int i = 0; i < p.fp.length; i++) r[p.ip.length + i] = (byte) (0x30 + p.fp[i]);
        return r;
    }

    private static byte[] repeat(byte[] pat, int n) {
        byte[] r = new byte[n];
        if (pat.length == 0) {
            for (int i = 0; i < n; i++) r[i] = 0x20;
            return r;
        }
        for (int i = 0; i < n; i++) r[i] = pat[i % pat.length];
        return r;
    }

    /** MOVE src TO dst (any categories). */
    static void moveAny(Field src, Field dst) {
        int dc = dst.type;
        int sc = src.type;
        if (sc == T_ALL) {
            moveAll(src.bytes(), dst);
            return;
        }
        if (sc == T_GROUP || dc == T_GROUP) {
            putAlnum(dst, src.litVal != null ? alnumView(src) : src.bytes());
            return;
        }
        if (dc == T_ALNUM) {
            putAlnum(dst, src.isNum() ? alnumView(src) : src.bytes());
            return;
        }
        if (dc == T_ALNUMED) {
            alnumEdit(dst, src.isNum() ? alnumView(src) : src.bytes());
            return;
        }
        if (dst.isNum()) {
            if (src.isNum()) numToNum(src, dst);
            else if (sc == T_NUMED) numToNum(tmpNum(deedit(src)), dst);
            else alnumToNum(src.bytes(), dst);
            return;
        }
        if (dc == T_NUMED) {
            if (src.isNum()) numToEdit(src, dst);
            else if (sc == T_NUMED) numToEdit(tmpNum(deedit(src)), dst);
            else {
                EditInfo ei = editInfo(dst);
                Object[] r = parseAlnum(src.bytes(), ei.nint + 1, ei.nfrac + 1, true);
                if (r == null) editParts(dst, false, new int[0], new int[0]);
                else editParts(dst, (Boolean) r[0], codes((String) r[1]), codes((String) r[2]));
            }
            return;
        }
        putAlnum(dst, src.bytes());
    }

    private static int[] codes(String s) {
        int[] r = new int[s.length()];
        for (int i = 0; i < r.length; i++) r[i] = s.charAt(i) - '0';
        return r;
    }

    private static void alnumToNum(byte[] data, Field dst) {
        boolean strict = dst.type != T_DISPLAY;
        int nint = dst.digits - dst.scale;
        int nfrac = dst.scale;
        Object[] r = parseAlnum(data, Math.max(nint, 0), Math.max(nfrac, 0), strict);
        boolean neg = false;
        String ints = "", fr = "";
        if (r != null) {
            neg = (Boolean) r[0];
            ints = (String) r[1];
            fr = (String) r[2];
        }
        StringBuilder sb = new StringBuilder(ints.isEmpty() ? "0" : ints);
        if (nfrac > 0) {
            sb.append(fr);
            for (int i = fr.length(); i < nfrac; i++) sb.append('0');
        }
        BigInteger v = new BigInteger(sb.toString()).mod(p10(dst.digits));
        if (!dst.sign) neg = false;
        putValue(dst, neg ? v.negate() : v, neg && v.signum() == 0);
    }

    private static void moveFigure(int fig, Field dst) {
        int dc = dst.type;
        if (fig == ZERO) {
            if (dst.isNum()) {
                putValue(dst, BigInteger.ZERO, false);
                return;
            }
            if (dc == T_NUMED) {
                editStore(dst, false, BigInteger.ZERO);
                return;
            }
        }
        if (dc == T_ALNUMED) {
            alnumEdit(dst, repeat(new byte[] {(byte) fig}, dst.size));
            return;
        }
        if (dc == T_NUMED && fig != SPACE) {
            editStore(dst, false, BigInteger.ZERO);     // observed: edited like zero
            return;
        }
        for (int i = 0; i < dst.size; i++) dst.b[dst.off + i] = (byte) fig;
    }

    private static void moveAll(byte[] pat, Field dst) {
        byte[] data = repeat(pat, dst.size);
        if (dst.type == T_BINARY) {
            boolean spaces = true;
            for (byte c : pat) if (c != 0x20) spaces = false;
            if (spaces) {
                System.arraycopy(data, 0, dst.b, dst.off, dst.size);
                return;
            }
            // observed: the literal is read as 38 digits (byte - '0'), modulo 2**64
            BigInteger v = BigInteger.ZERO;
            for (int i = 0; i < 38; i++) {
                v = v.multiply(BigInteger.TEN).add(BigInteger.valueOf((pat[i % pat.length] & 0xFF) - 0x30)).and(MASK64);
            }
            v = v.multiply(p10(dst.scale)).and(MASK64).mod(p10(dst.digits));
            putValue(dst, v, false);
            return;
        }
        if (dst.type == T_PACKED) {
            alnumToNum(repeat(pat, dst.digits), dst);
            return;
        }
        if (dst.isNum()) {
            alnumToNum(data, dst);
            return;
        }
        if (dst.type == T_NUMED) {
            moveAny(lit(new String(data, StandardCharsets.ISO_8859_1)), dst);
            return;
        }
        System.arraycopy(data, 0, dst.b, dst.off, dst.size);
    }

    public void cobMove(Field src, Field dst) {
        moveAny(src, dst);
    }

    public void move(Field src, Field dst) {
        moveAny(src, dst);
    }

    public void moveLit(Field src, Field dst) {
        moveAny(src, dst);
    }

    public void moveFig(int fig, Field dst) {
        moveFigure(fig, dst);
    }

    /** A literal's digits (as written) into a DISPLAY item of the same scale. */
    public void moveLitDisplay(Field digits, int sign, Field dst) {
        byte[] s = digits.bytes();
        int nd = ndigits(dst);
        int[] d = new int[nd];
        for (int i = 0; i < nd; i++) {
            int k = s.length - nd + i;
            d[i] = k >= 0 ? (s[k] & 0xFF) - 0x30 : 0;
        }
        boolean zero = true;
        for (int x : d) if (x != 0) zero = false;
        putDispDigits(dst, dst.sign && sign < 0 && !zero, d);
    }

    public void moveAllLit(Field all, Field dst) {
        moveAll(all.bytes(), dst);
    }

    // ===================================================================== numeric editing

    static final class EditInfo {
        String[] syms;
        char[] kinds;   // d digit, f floating digit, F first floating, p point, v implied point,
                        // i insertion, s sign, c currency
        int nint;
        int nfrac;
        char floatSym;
    }

    static EditInfo editInfo(Field f) {
        if (f.edit != null) return f.edit;
        String pic = f.pic == null ? "" : f.pic.toUpperCase();
        List<String> syms = new ArrayList<>();
        for (int i = 0; i < pic.length(); i++) {
            char c = pic.charAt(i);
            if ((c == 'C' || c == 'D') && i + 1 < pic.length()
                && (pic.startsWith("CR", i) || pic.startsWith("DB", i))) {
                syms.add(pic.substring(i, i + 2));
                i++;
                continue;
            }
            if (c == '(') {
                int j = pic.indexOf(')', i);
                int cnt = Integer.parseInt(pic.substring(i + 1, j));
                String last = syms.get(syms.size() - 1);
                for (int k = 1; k < cnt; k++) syms.add(last);
                i = j;
                continue;
            }
            syms.add(String.valueOf(c));
        }
        char fsym = 0;
        int first = -1;
        for (int k = 0; k < syms.size(); k++) {
            String c = syms.get(k);
            if (c.equals("$") || c.equals("+") || c.equals("-")) {
                int cnt = 0;
                for (String x : syms) if (x.equals(c)) cnt++;
                if (cnt > 1) {
                    fsym = c.charAt(0);
                    first = k;
                    break;
                }
            }
        }
        if (first > 0) {
            String p = syms.get(first - 1);
            if (p.equals("$") || p.equals("+") || p.equals("-")) first = -2;   // "$--9": all digits
        }
        EditInfo ei = new EditInfo();
        ei.syms = syms.toArray(new String[0]);
        ei.kinds = new char[ei.syms.length];
        boolean after = false;
        for (int k = 0; k < ei.syms.length; k++) {
            String c = ei.syms[k];
            char kind;
            if (c.equals("9") || c.equals("Z") || c.equals("*")) kind = 'd';
            else if (fsym != 0 && c.charAt(0) == fsym && c.length() == 1) kind = k == first ? 'F' : 'f';
            else if (c.equals(".")) kind = 'p';
            else if (c.equals("V")) kind = 'v';
            else if (c.equals(",") || c.equals("B") || c.equals("0") || c.equals("/")) kind = 'i';
            else if (c.equals("+") || c.equals("-") || c.equals("CR") || c.equals("DB")) kind = 's';
            else if (c.equals("$")) kind = 'c';
            else if (c.equals("P")) kind = 'P';
            else kind = 'i';
            if (kind == 'p' || kind == 'v') after = true;
            if (kind == 'd' || kind == 'f') {
                if (after) ei.nfrac++;
                else ei.nint++;
            }
            ei.kinds[k] = kind;
        }
        ei.floatSym = fsym;
        f.edit = ei;
        return ei;
    }

    private static void editStore(Field f, boolean neg, BigInteger v) {
        EditInfo ei = editInfo(f);
        BigDecimal d = new BigDecimal(v, ei.nfrac);
        String t = v.toString();
        while (t.length() < ei.nfrac + 1) t = "0" + t;
        int[] ip = codes(t.substring(0, t.length() - ei.nfrac));
        int[] fp = codes(t.substring(t.length() - ei.nfrac));
        editParts(f, neg && v.signum() != 0, ip, fp);
    }

    private static void numToEdit(Field src, Field dst) {
        Parts p = numParts(src);
        editParts(dst, p.neg, p.ip, p.fp);
    }

    private static void editParts(Field dst, boolean neg, int[] ip, int[] fp) {
        EditInfo ei = editInfo(dst);
        int nint = ei.nint, nfrac = ei.nfrac;
        int[] digs = align(ip, fp, nint, nfrac);
        boolean pre = false;
        if (ei.syms.length > 0) {
            String s0 = ei.syms[0];
            if (s0.equals("+") || s0.equals("-") || s0.equals("$")) {
                // observed: a sign / currency symbol in the first position takes the next digit on the
                // left; a non-zero digit there starts significance and makes the value non-zero
                int k = ip.length - nint - 1;
                pre = k >= 0 && ip[k] != 0;
            }
        }
        boolean negTrail = neg && (pre || anyNonZero(align(ip, fp, nint, nfrac + 1)));
        boolean negLead = neg && (pre || anyNonZero(digs));
        byte[] chars = new byte[digs.length];
        for (int i = 0; i < digs.length; i++) chars[i] = (byte) (0x30 + digs[i]);
        byte[] data = editBytes(dst, ei, negLead, chars, pre, negTrail);
        for (int i = 0; i < dst.size; i++) dst.b[dst.off + i] = i < data.length ? data[i] : 0x20;
    }

    /** Edit digit characters by the picture (see toride_rt.py _edit_bytes for the observed rules). */
    private static byte[] editBytes(Field f, EditInfo ei, boolean neg, byte[] chars, boolean pre, boolean negTrail) {
        boolean allzero = true;
        for (byte c : chars) if (c != 0x30) allzero = false;
        if (f.bwz && allzero && !pre) {
            byte[] r = new byte[f.size];
            java.util.Arrays.fill(r, (byte) 0x20);
            return r;
        }
        boolean hasStar = false, hasNine = false;
        for (String c : ei.syms) {
            if (c.equals("*")) hasStar = true;
            else if (c.equals("9")) hasNine = true;
        }
        if (allzero && !pre && !hasNine) {
            ByteArrayOutputStream o = new ByteArrayOutputStream();
            if (hasStar) {
                for (int k = 0; k < ei.syms.length; k++)
                    for (int q = 0; q < ei.syms[k].length(); q++) o.write(ei.kinds[k] == 'p' ? 0x2E : 0x2A);
                return o.toByteArray();
            }
            byte[] r = new byte[f.size];
            java.util.Arrays.fill(r, (byte) 0x20);
            return r;
        }
        int fill = hasStar ? 0x2A : 0x20;
        byte[] out = new byte[f.size + 4];
        int n = 0;
        int di = 0;
        boolean started = pre;
        boolean intPart = true;
        int lastBlank = -1;
        boolean floatDone = ei.floatSym == 0;
        for (int k = 0; k < ei.syms.length; k++) {
            String c = ei.syms[k];
            char kind = ei.kinds[k];
            if (kind == 'd' || kind == 'f') {
                int ch = chars[di++] & 0xFF;
                if (!started && ch == 0x30 && !c.equals("9")) {
                    out[n++] = (byte) (c.equals("*") ? 0x2A : 0x20);
                    if (intPart && !c.equals("*")) lastBlank = n - 1;
                } else {
                    started = true;
                    if (ch == 0x20 && intPart) lastBlank = n;
                    out[n++] = (byte) (ch == 0x42 ? 0x20 : ch);
                }
            } else if (kind == 'F') {
                out[n++] = 0x20;
                lastBlank = n - 1;
            } else if (kind == 'p' || kind == 'v') {
                if (!floatDone) {
                    putFloat(out, lastBlank, ei.floatSym, neg);
                    floatDone = true;
                }
                intPart = false;
                started = true;
                if (kind == 'p') out[n++] = 0x2E;
            } else if (kind == 'i') {
                int ch;
                switch (c) {
                    case "B": ch = 0x20; break;
                    case "0": ch = 0x30; break;
                    case "/": ch = 0x2F; break;
                    case ",": ch = 0x2C; break;
                    default: ch = c.charAt(0);
                }
                if (started || c.equals("0") || c.equals("/")) out[n++] = (byte) ch;
                else {
                    out[n++] = (byte) fill;
                    if (intPart && fill == 0x20) lastBlank = n - 1;
                }
            } else if (kind == 's') {
                boolean ng = n > 0 ? negTrail : neg;
                switch (c) {
                    case "+": out[n++] = (byte) (ng ? 0x2D : 0x2B); break;
                    case "-": out[n++] = (byte) (ng ? 0x2D : 0x20); break;
                    case "CR":
                        out[n++] = (byte) (ng ? 'C' : ' ');
                        out[n++] = (byte) (ng ? 'R' : ' ');
                        break;
                    default:
                        out[n++] = (byte) (ng ? 'D' : ' ');
                        out[n++] = (byte) (ng ? 'B' : ' ');
                }
            } else if (kind == 'c') {
                out[n++] = 0x24;
            }
        }
        if (!floatDone) putFloat(out, lastBlank, ei.floatSym, neg);
        byte[] r = new byte[n];
        System.arraycopy(out, 0, r, 0, n);
        return r;
    }

    private static void putFloat(byte[] out, int pos, char sym, boolean neg) {
        int ch = sym == '$' ? 0x24 : sym == '+' ? (neg ? 0x2D : 0x2B) : (neg ? 0x2D : 0x20);
        if (pos >= 0) out[pos] = (byte) ch;
    }

    /** Value of a numeric-edited item.  Observed: every digit character counts (also an
     *  inserted '0'), '-' or "CR" make it negative ("DB" does not). */
    static BigDecimal deedit(Field f) {
        EditInfo ei = editInfo(f);
        BigInteger v = BigInteger.ZERO;
        boolean neg = false;
        for (int i = 0; i < f.size; i++) {
            int c = f.u(i);
            if (isDig(c)) v = v.multiply(BigInteger.TEN).add(BigInteger.valueOf(c - 0x30));
            else if (c == 0x2D) neg = true;
            else if (c == 'C' && i + 1 < f.size && f.u(i + 1) == 'R') neg = true;
        }
        return new BigDecimal(neg ? v.negate() : v, ei.nfrac);
    }

    // ===================================================================== comparisons and classes

    private static byte[] cmpView(Field x) {
        if (x.litVal != null) return x.litText;
        if (x.isNum()) return alnumView(x);
        return x.bytes();
    }

    private static int cmpBytes(byte[] a, byte[] b) {
        int n = Math.max(a.length, b.length);
        for (int i = 0; i < n; i++) {
            int x = i < a.length ? a[i] & 0xFF : 0x20;
            int y = i < b.length ? b[i] & 0xFF : 0x20;
            if (x != y) return x < y ? -1 : 1;
        }
        return 0;
    }

    /** Alphanumeric comparison (ALL literals and figurative constants repeat). */
    public int cmp(Field a, Field b) {
        if (a.type == T_ALL) {
            if (b.type == T_ALL) return cmpBytes(a.bytes(), b.bytes());
            return -cmp(b, a);
        }
        // observed: a COMP / COMP-3 item compared with a figurative constant or ALL literal
        // compares its storage bytes; with any other operand its digits
        byte[] x = (b.type == T_ALL && (a.type == T_BINARY || a.type == T_PACKED) && a.litVal == null)
            ? a.bytes() : cmpView(a);
        byte[] y = b.type == T_ALL ? repeat(b.bytes(), x.length) : cmpView(b);
        return cmpBytes(x, y);
    }

    public boolean isNumeric(Field x) {
        if (x.litVal != null) return true;
        if (x.type == T_ALL) {
            for (byte c : x.bytes()) if (!isDig(c & 0xFF)) return false;
            return true;
        }
        if (x.type == T_BINARY) return true;
        if (x.type == T_PACKED) {
            int[] nib = new int[x.size * 2];
            for (int i = 0; i < x.size; i++) {
                nib[2 * i] = x.u(i) >> 4;
                nib[2 * i + 1] = x.u(i) & 15;
            }
            for (int i = 0; i < nib.length - 1; i++) if (nib[i] > 9) return false;
            int s = nib[nib.length - 1];
            return x.sign ? (s == 0x0C || s == 0x0D || s == 0x0F) : s == 0x0F;
        }
        if (x.type == T_DISPLAY) {
            int n = x.size;
            if (x.sign && x.sep) {
                int s = x.lead ? x.u(0) : x.u(n - 1);
                if (s != 0x2B && s != 0x2D || n < 2) return false;
                for (int i = x.lead ? 1 : 0; i < (x.lead ? n : n - 1); i++) if (!isDig(x.u(i))) return false;
                return true;
            }
            int k = x.sign ? (x.lead ? 0 : n - 1) : -1;
            for (int i = 0; i < n; i++) {
                int c = x.u(i);
                if (i == k) {
                    if (!(isDig(c) || (c >= 0x70 && c <= 0x79))) return false;
                } else if (!isDig(c)) return false;
            }
            return true;
        }
        if (x.size == 0) return false;
        for (int i = 0; i < x.size; i++) if (!isDig(x.u(i))) return false;
        return true;
    }

    public boolean isAlpha(Field x, int kind) {
        byte[] d = x.litVal != null ? x.litText : x.bytes();
        for (byte bb : d) {
            int c = bb & 0xFF;
            boolean up = c >= 0x41 && c <= 0x5A, lo = c >= 0x61 && c <= 0x7A;
            boolean ok = c == 0x20 || (kind == 0 ? up || lo : kind == 1 ? up : lo);
            if (!ok) return false;
        }
        return true;
    }

    // ===================================================================== DISPLAY / ACCEPT

    private static boolean fracKeep(int c) {
        return isDig(c) || c == '+' || c == ',' || c == '-' || c == '/';
    }

    /** Bytes DISPLAY shows for one operand (observed rules, see toride_rt.py display_bytes). */
    static byte[] displayBytes(Field x) {
        if (x.litVal != null) return x.litText;
        if (x.type == T_ALL) return x.bytes();
        if (!x.isNum()) return x.bytes();
        byte[] body;
        boolean neg;
        if (x.type == T_DISPLAY) {
            Digs dg = dispDigits(x, true);
            int[] d = dg.d;
            neg = dg.neg;
            body = new byte[d.length];
            for (int i = 0; i < d.length; i++) body[i] = (byte) (0x30 + d[i]);
        } else if (x.type == T_PACKED) {
            Digs dg = packDigits(x);
            int[] d = dg.d;
            neg = dg.neg && x.sign;
            body = new byte[d.length];
            for (int i = 0; i < d.length; i++) body[i] = (byte) (0x30 + d[i]);
        } else {
            BigInteger v = binValue(x);
            neg = v.signum() < 0;
            int[] d = digitsOf(v.abs(), x.digits);
            body = new byte[d.length];
            for (int i = 0; i < d.length; i++) body[i] = (byte) (0x30 + d[i]);
        }
        boolean zero = true;
        for (byte c : body) if (c != 0x30) zero = false;
        if (neg && zero) neg = false;
        int s = x.scale;
        ByteArrayOutputStream o = new ByteArrayOutputStream();
        boolean trailSign = x.sign && x.sep && !x.lead && x.type == T_DISPLAY;
        if (x.sign && !trailSign) o.write(neg ? '-' : '+');
        if (s > 0 && s > body.length) {
            byte[] nb = new byte[s];
            java.util.Arrays.fill(nb, (byte) 0x30);
            System.arraycopy(body, 0, nb, s - body.length, body.length);
            body = nb;
        }
        int ni = body.length - Math.max(s, 0);
        for (int i = 0; i < ni; i++) {
            int c = body[i] & 0xFF;
            if (x.type != T_BINARY) {
                if (c == 0) continue;
                if (c == 0x42) c = 0x20;
            }
            o.write(c);
        }
        if (s > 0) {
            o.write('.');
            for (int i = ni; i < body.length; i++) {
                int c = body[i] & 0xFF;
                if (x.type != T_BINARY && !fracKeep(c)) c = c == 0x42 ? 0x20 : 0x30;
                o.write(c);
            }
        }
        if (trailSign) o.write(neg ? '-' : '+');
        return o.toByteArray();
    }

    public void display(boolean newline, boolean stderr, Field... items) {
        ByteArrayOutputStream o = new ByteArrayOutputStream();
        for (Field f : items) {
            byte[] d = displayBytes(f);
            o.write(d, 0, d.length);
        }
        if (newline) o.write('\n');
        byte[] data = o.toByteArray();
        if (stderr) {
            out.flush();
            System.err.write(data, 0, data.length);
            System.err.flush();
        } else {
            out.write(data, 0, data.length);
        }
    }

    private static final int ACCEPT_MAX = 8191;

    private byte[] readLine() {
        if (eof) return null;
        ByteArrayOutputStream line = new ByteArrayOutputStream();
        try {
            while (line.size() < ACCEPT_MAX) {
                int c = in.read();
                if (c < 0) {
                    eof = true;
                    if (line.size() == 0) return null;
                    break;
                }
                if (c == '\n') break;
                line.write(c);
            }
        } catch (IOException e) {
            eof = true;
            if (line.size() == 0) return null;
        }
        return line.toByteArray();
    }

    public void accept(Field f) {
        byte[] line = readLine();
        if (line == null) {
            if (f.isNum() || f.type == T_NUMED) moveFigure(ZERO, f);
            else for (int i = 0; i < f.size; i++) f.b[f.off + i] = 0x20;
            return;
        }
        for (byte c : line) {
            if (c == 3) throw abort(2, "interrupted");
        }
        if (f.type == T_DISPLAY && line.length > f.size) {
            byte[] t = new byte[f.size];
            System.arraycopy(line, 0, t, 0, f.size);
            line = t;
        }
        moveAny(new Field(line, 0, line.length, T_ALNUM, 0, 0, false, false, false, false, false, null, null, null), f);
    }

    // ===================================================================== functions

    private static byte[] text(Field x) {
        if (x.litVal != null) return x.litText;
        if (x.isNum()) return displayBytes(x);
        return x.bytes();
    }

    private static Field litBytes(byte[] d) {
        return new Field(d, 0, d.length, T_ALNUM, 0, 0, false, false, false, false, false, null, null, null);
    }

    public Field fnUpper(Field x) {
        byte[] d = text(x).clone();
        for (int i = 0; i < d.length; i++) if (d[i] >= 'a' && d[i] <= 'z') d[i] -= 32;
        return litBytes(d);
    }

    public Field fnLower(Field x) {
        byte[] d = text(x).clone();
        for (int i = 0; i < d.length; i++) if (d[i] >= 'A' && d[i] <= 'Z') d[i] += 32;
        return litBytes(d);
    }

    public Field fnReverse(Field x) {
        byte[] s = text(x);
        byte[] d = new byte[s.length];
        for (int i = 0; i < s.length; i++) d[i] = s[s.length - 1 - i];
        return litBytes(d);
    }

    /** TRIM: mode 0 both sides, 1 LEADING, 2 TRAILING (all spaces -> empty). */
    public Field fnTrim(Field x, int mode) {
        byte[] s = text(x);
        int a = 0, e = s.length;
        if (mode != 2) while (a < e && s[a] == 0x20) a++;
        if (mode != 1) while (e > a && s[e - 1] == 0x20) e--;
        byte[] d = new byte[e - a];
        System.arraycopy(s, a, d, 0, d.length);
        return litBytes(d);
    }

    public BigDecimal fnMod(BigDecimal a, BigDecimal b) {
        if (a == null || b == null) return null;
        if (b.signum() == 0) return BigDecimal.ZERO;
        BigDecimal q = a.divide(b, 0, RoundingMode.FLOOR);
        return a.subtract(b.multiply(q));
    }

    public BigDecimal fnRem(BigDecimal a, BigDecimal b) {
        if (a == null || b == null) return null;
        if (b.signum() == 0) return BigDecimal.ZERO;
        BigDecimal q = a.divide(b, 0, RoundingMode.DOWN);
        return a.subtract(b.multiply(q));
    }

    public static BigDecimal fnInteger(BigDecimal a) {
        return a == null ? null : a.setScale(0, RoundingMode.FLOOR);
    }

    public static BigDecimal fnIntegerPart(BigDecimal a) {
        return a == null ? null : a.setScale(0, RoundingMode.DOWN);
    }

    public static BigDecimal fnAbs(BigDecimal a) {
        return a == null ? null : a.abs();
    }

    // ===================================================================== STRING / UNSTRING / INSPECT

    /** Bytes of a STRING / UNSTRING / INSPECT operand (a figurative constant is one character). */
    private static byte[] opBytes(Field x) {
        if (x.litVal != null) return x.litText;
        if (x.type == T_BINARY || x.type == T_PACKED) return alnumView(x);
        return x.bytes();
    }

    private static int find(byte[] data, byte[] pat, int from) {
        if (pat.length == 0) return -1;
        outer:
        for (int i = Math.max(from, 0); i + pat.length <= data.length; i++) {
            for (int j = 0; j < pat.length; j++) if (data[i + j] != pat[j]) continue outer;
            return i;
        }
        return -1;
    }

    private static boolean matchAt(byte[] data, int i, byte[] pat, int hi) {
        if (pat == null || pat.length == 0 || i + pat.length > hi) return false;
        for (int j = 0; j < pat.length; j++) if (data[i + j] != pat[j]) return false;
        return true;
    }

    private Field strInto;
    private Field strPtr;
    private final List<Field[]> strSources = new ArrayList<>();
    private Field strDelim;

    public void stringInit(Field into, Field pointer) {
        strInto = into;
        strPtr = pointer;
        strSources.clear();
        strDelim = null;
    }

    public void stringDelimited(Field delim) {
        strDelim = delim;
    }

    public void stringAppend(Field value) {
        strSources.add(new Field[] {value, strDelim});
    }

    public void stringFinish() {
        Field into = strInto;
        int n = into.size;
        long p = strPtr == null ? 1 : intValue(strPtr);
        boolean over = false;
        if (p < 1 || p > n) {
            err = true;
            return;
        }
        int pos = (int) p - 1;
        for (Field[] sd : strSources) {
            byte[] data = opBytes(sd[0]);
            if (sd[1] != null) {
                int k = find(data, opBytes(sd[1]), 0);
                if (k >= 0) {
                    byte[] t = new byte[k];
                    System.arraycopy(data, 0, t, 0, k);
                    data = t;
                }
            }
            for (byte c : data) {
                if (pos >= n) {
                    over = true;
                    break;
                }
                into.b[into.off + pos++] = c;
            }
            if (over) break;
        }
        if (strPtr != null) store(BigDecimal.valueOf(pos + 1), strPtr, false, false);
        err = over;
    }

    private Field unsSrc;
    private Field unsPtr;
    private Field unsTally;
    private final List<Object[]> unsDelims = new ArrayList<>();
    private final List<Field[]> unsIntos = new ArrayList<>();

    public void unstringInit(Field src, Field pointer) {
        unsSrc = src;
        unsPtr = pointer;
        unsTally = null;
        unsDelims.clear();
        unsIntos.clear();
    }

    public void unstringDelimited(Field delim, boolean all) {
        unsDelims.add(new Object[] {opBytes(delim), all});
    }

    public void unstringInto(Field target, Field delimIn, Field countIn) {
        unsIntos.add(new Field[] {target, delimIn, countIn});
    }

    public void unstringTallying(Field f) {
        unsTally = f;
    }

    public void unstringFinish() {
        byte[] data = opBytes(unsSrc);
        int n = data.length;
        long p = unsPtr == null ? 1 : intValue(unsPtr);
        if (p < 1 || p > n) {
            err = true;
            return;
        }
        int pos = (int) p - 1;
        int count = 0;
        for (Field[] into : unsIntos) {
            if (pos >= n) break;
            Field tgt = into[0];
            int start = pos;
            byte[] found = null;
            boolean foundAll = false;
            int end;
            if (!unsDelims.isEmpty()) {
                int i = pos;
                search:
                while (i < n) {
                    for (Object[] d : unsDelims) {
                        byte[] dd = (byte[]) d[0];
                        if (matchAt(data, i, dd, n)) {
                            found = dd;
                            foundAll = (Boolean) d[1];
                            break search;
                        }
                    }
                    i++;
                }
                end = i;
            } else {
                int w = tgt.type == T_DISPLAY ? ndigits(tgt) : tgt.isNum() ? tgt.digits : tgt.size;
                end = Math.min(n, pos + w);
            }
            byte[] part = new byte[end - start];
            System.arraycopy(data, start, part, 0, part.length);
            if (found != null) {
                pos = end + found.length;
                if (foundAll) while (matchAt(data, pos, found, n)) pos += found.length;
            } else {
                pos = end;
            }
            moveAny(litBytes(part), tgt);
            if (into[1] != null) {
                if (found != null) moveAny(litBytes(found), into[1]);
                else moveFigure(SPACE, into[1]);
            }
            if (into[2] != null) store(BigDecimal.valueOf(part.length), into[2], false, false);
            count++;
        }
        boolean over = pos < n;
        if (unsPtr != null) store(BigDecimal.valueOf(pos + 1), unsPtr, false, false);
        if (unsTally != null) store(add(num(unsTally), BigDecimal.valueOf(count)), unsTally, false, false);
        err = over;
    }

    private static final int M_ALL = 0, M_LEADING = 1, M_FIRST = 2, M_TRAILING = 3, M_CHARS = 4, M_CONVERT = 5;

    private static final class Phrase {
        int mode;
        byte[] value;
        Field target;     // counter (TALLYING) or BY operand (REPLACING)
        Field to;         // CONVERTING: TO operand
        int lo;
        int hi;
        boolean active = true;
        int count;
    }

    private Field inspTarget;
    private boolean inspReplacing;
    private byte[] inspData;
    private final List<Phrase> phrases = new ArrayList<>();
    private int curLo;
    private int curHi;

    public void inspectInit(Field target, boolean replacing) {
        inspTarget = target;
        inspReplacing = replacing;
        inspData = target.bytes();
        phrases.clear();
    }

    public void inspectStart() {
        curLo = 0;
        curHi = inspData.length;
    }

    public void inspectBefore(Field x) {
        int k = find(inspData, opBytes(x), curLo);
        if (k >= 0 && k < curHi) curHi = k;
    }

    public void inspectAfter(Field x) {
        byte[] a = opBytes(x);
        int k = find(inspData, a, curLo);
        if (k < 0 || k >= curHi) {
            curLo = curHi;
        } else {
            curLo = k + a.length;
            if (curLo > curHi) curLo = curHi;
        }
    }

    private Phrase newPhrase(int mode, Field target, byte[] value) {
        Phrase p = new Phrase();
        p.mode = mode;
        p.target = target;
        p.value = value;
        p.lo = curLo;
        p.hi = Math.max(curHi, curLo);
        phrases.add(p);
        return p;
    }

    public void inspectCharacters(Field counterOrBy) {
        newPhrase(M_CHARS, counterOrBy, null);
    }

    public void inspect(int mode, Field counterOrBy, Field value) {
        newPhrase(mode, counterOrBy, opBytes(value));
    }

    public void inspectConverting(Field from, Field to) {
        Phrase p = newPhrase(M_CONVERT, from, opBytes(from));
        p.to = to;
    }

    private static byte[] byBytes(Field by, int n) {
        byte[] b = opBytes(by);
        if (by.type == T_ALL) return repeat(b, n);
        byte[] r = new byte[n];
        for (int i = 0; i < n; i++) r[i] = i < b.length ? b[i] : 0x20;
        return r;
    }

    public void inspectFinish() {
        byte[] data = inspData;
        int n = data.length;
        if (!phrases.isEmpty() && phrases.get(0).mode == M_CONVERT) {
            Phrase p = phrases.get(0);
            byte[] a = p.value;
            byte[] b = p.to.type == T_ALL ? repeat(opBytes(p.to), a.length) : opBytes(p.to);
            int[] table = new int[256];
            java.util.Arrays.fill(table, -1);
            for (int i = 0; i < a.length && i < b.length; i++) if (table[a[i] & 0xFF] < 0) table[a[i] & 0xFF] = b[i] & 0xFF;
            byte[] r = data.clone();
            for (int i = p.lo; i < p.hi; i++) if (table[r[i] & 0xFF] >= 0) r[i] = (byte) table[r[i] & 0xFF];
            System.arraycopy(r, 0, inspTarget.b, inspTarget.off, inspTarget.size);
            return;
        }
        byte[] r = data.clone();
        for (Phrase p : phrases) {
            if (p.mode != M_TRAILING || p.value == null || p.value.length == 0) continue;
            int j = p.hi;
            int len = p.value.length;
            while (j - len >= p.lo && matchAt(data, j - len, p.value, p.hi)) {
                j -= len;
                p.count++;
                if (inspReplacing) System.arraycopy(byBytes(p.target, len), 0, r, j, len);
            }
        }
        int i = 0;
        while (i < n) {
            int hit = -1;
            int ln = 1;
            for (int idx = 0; idx < phrases.size(); idx++) {
                Phrase p = phrases.get(idx);
                if (!p.active || p.mode == M_TRAILING || i < p.lo || i >= p.hi) continue;
                if (p.mode == M_CHARS) {
                    hit = idx;
                    break;
                }
                if (matchAt(data, i, p.value, p.hi)) {
                    hit = idx;
                    ln = p.value.length;
                    break;
                }
            }
            for (int idx = 0; idx < phrases.size(); idx++) {
                Phrase p = phrases.get(idx);
                if (p.mode == M_LEADING && p.active && idx != hit && p.lo <= i + ln - 1 && i < p.hi) p.active = false;
            }
            if (hit >= 0) {
                Phrase p = phrases.get(hit);
                p.count++;
                if (inspReplacing) System.arraycopy(byBytes(p.target, ln), 0, r, i, ln);
                if (p.mode == M_FIRST) p.active = false;
                i += ln;
            } else {
                i++;
            }
        }
        if (inspReplacing) {
            System.arraycopy(r, 0, inspTarget.b, inspTarget.off, inspTarget.size);
        } else {
            for (Phrase p : phrases) store(add(num(p.target), BigDecimal.valueOf(p.count)), p.target, false, false);
        }
    }

    // ===================================================================== LINE SEQUENTIAL files

    public FileH file(String name, String assign, Field record, Field status) {
        FileH f = new FileH(name, assign, record, status);
        files.add(f);
        return f;
    }

    /** A LINE SEQUENTIAL file. */
    public final class FileH {
        private final String name;
        private final String assign;
        private final Field record;
        private final Field status;
        private InputStream rd;
        private OutputStream wr;
        private int mode;
        private boolean atEof;

        FileH(String name, String assign, Field record, Field status) {
            this.name = name;
            this.assign = assign;
            this.record = record;
            this.status = status;
        }

        private void done(String code, boolean handled) {
            if (status != null) moveAny(lit(code), status);
            if (code.charAt(0) == '0' || (code.equals("10") && handled)) return;
            if (status == null) throw abort(1, "file error " + code + " on " + name);
        }

        /** OPEN: 1 INPUT, 2 OUTPUT, 3 EXTEND. */
        public void open(int m) {
            if (rd != null || wr != null) {
                done("41", false);
                return;
            }
            Path p = dir.resolve(assign);
            try {
                if (m == 1) rd = new java.io.BufferedInputStream(Files.newInputStream(p));
                else if (m == 2) wr = new java.io.BufferedOutputStream(Files.newOutputStream(p));
                else {
                    if (!Files.isRegularFile(p)) throw new IOException("missing");
                    wr = new java.io.BufferedOutputStream(Files.newOutputStream(p, java.nio.file.StandardOpenOption.APPEND));
                }
            } catch (IOException | RuntimeException e) {
                rd = null;
                wr = null;
                done("35", false);
                return;
            }
            mode = m;
            atEof = false;
            done("00", false);
        }

        public void close() {
            if (rd == null && wr == null) {
                done("42", false);
                return;
            }
            shutdown();
            done("00", false);
        }

        void shutdown() {
            try {
                if (rd != null) rd.close();
                if (wr != null) wr.close();
            } catch (IOException e) {
                // ignore
            }
            rd = null;
            wr = null;
            mode = 0;
        }

        /** READ: 0 record read, 1 end of file, 2 error. */
        public int read(boolean hasAtEnd) {
            if (rd == null || mode != 1) {
                done("47", false);
                return 2;
            }
            if (atEof) {
                done("46", false);
                return 2;
            }
            ByteArrayOutputStream line = new ByteArrayOutputStream();
            boolean got = false;
            try {
                while (true) {
                    int c = rd.read();
                    if (c < 0) break;
                    if (c == '\n') {
                        got = true;
                        break;
                    }
                    if (c == '\r') continue;      // observed: carriage returns are dropped
                    got = true;
                    line.write(c);
                }
            } catch (IOException e) {
                // treated as end of file
            }
            if (!got) {
                atEof = true;
                done("10", hasAtEnd);
                return 1;
            }
            byte[] d = line.toByteArray();
            int n = record.size;
            for (int i = 0; i < n; i++) record.b[record.off + i] = i < d.length ? d[i] : 0x20;
            done("00", false);
            return 0;
        }

        public void write(Field rec) {
            if (wr == null || (mode != 2 && mode != 3)) {
                done("48", false);
                return;
            }
            int n = rec.size;
            while (n > 0 && rec.b[rec.off + n - 1] == 0x20) n--;
            try {
                wr.write(rec.b, rec.off, n);
                wr.write('\n');
            } catch (IOException e) {
                done("30", false);
                return;
            }
            done("00", false);
        }
    }
}
