import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.PrintStream;
import java.math.BigDecimal;
import java.math.BigInteger;
import java.math.RoundingMode;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.List;

/** Translation of COBOL program INVOICE (GnuCOBOL 3.1.2 semantics). */
public class Main {

    static final Charset CS = StandardCharsets.ISO_8859_1;

    // ---------- runtime helpers ----------

    /** ACCEPT from stdin: one line, without the newline; EOF gives "". */
    static String acceptLine(InputStream in) throws IOException {
        StringBuilder sb = new StringBuilder();
        while (true) {
            int c = in.read();
            if (c < 0 || c == '\n') {
                break;
            }
            sb.append((char) c);
        }
        return sb.toString();
    }

    static String fit(String s, int n) {
        if (s.length() >= n) {
            return s.substring(0, n);
        }
        StringBuilder sb = new StringBuilder(s);
        while (sb.length() < n) {
            sb.append(' ');
        }
        return sb.toString();
    }

    static boolean isNumeric(String s) {
        if (s.length() == 0) {
            return false;
        }
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c < '0' || c > '9') {
                return false;
            }
        }
        return true;
    }

    static void display(PrintStream out, String s) {
        byte[] b = (s + "\n").getBytes(CS);
        out.write(b, 0, b.length);
    }

    /** Read all records of a LINE SEQUENTIAL file. */
    static List<String> readRecords(Path p, int recLen) throws IOException {
        byte[] data = Files.readAllBytes(p);
        List<String> recs = new ArrayList<String>();
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < data.length; i++) {
            int c = data[i] & 0xFF;
            if (c == '\r') {
                continue;
            }
            if (c == '\n') {
                recs.add(fit(sb.toString(), recLen));
                sb.setLength(0);
                continue;
            }
            sb.append((char) c);
        }
        if (sb.length() > 0) {
            recs.add(fit(sb.toString(), recLen));
        }
        return recs;
    }

    /** WRITE to a LINE SEQUENTIAL file: trailing spaces removed. */
    static void writeRecord(OutputStream os, String rec) throws IOException {
        int end = rec.length();
        while (end > 0 && rec.charAt(end - 1) == ' ') {
            end--;
        }
        os.write(rec.substring(0, end).getBytes(CS));
        os.write('\n');
    }

    static String digits(BigDecimal v, int total, int scale) {
        String u = v.abs().setScale(scale, RoundingMode.DOWN).unscaledValue().toString();
        StringBuilder sb = new StringBuilder();
        for (int i = u.length(); i < total; i++) {
            sb.append('0');
        }
        sb.append(u);
        String s = sb.toString();
        if (s.length() > total) {
            s = s.substring(s.length() - total);
        }
        return s;
    }

    static String numN(long n, int width) {
        long m = 1;
        for (int i = 0; i < width; i++) {
            m *= 10;
        }
        String s = Long.toString(Math.abs(n) % m);
        StringBuilder sb = new StringBuilder();
        for (int i = s.length(); i < width; i++) {
            sb.append('0');
        }
        sb.append(s);
        return sb.toString();
    }

    static String editL(String pic, long value, int srcDigits) {
        return edit(pic, BigDecimal.valueOf(value), srcDigits, 0);
    }

    /** MOVE numeric TO numeric-edited (pic fully expanded). */
    static String edit(String pic, BigDecimal value, int srcDigits, int srcScale) {
        boolean neg = value.signum() < 0;
        String src = digits(value, srcDigits, srcScale);
        int n = pic.length();
        int count = 0;
        boolean countSign = true;
        boolean countCurr = true;
        for (int i = 0; i < n; i++) {
            char c = pic.charAt(i);
            if (c == '9' || c == 'Z' || c == '*') {
                count++;
                countSign = false;
                countCurr = false;
            } else if (countCurr && c == '$') {
                count++;
            } else if (countSign && (c == '+' || c == '-')) {
                count++;
            } else if (c == '.') {
                break;
            }
        }
        int si = src.length() - srcScale - count;
        char[] out = new char[n];
        java.util.Arrays.fill(out, ' ');
        int end = n;
        boolean isZero = true;
        boolean suppress = true;
        boolean trailingSign = false;
        boolean trailingCurr = false;
        char pad = ' ';
        char signSymbol = 0;
        char currSymbol = 0;
        boolean signFirst = false;
        for (int d = 0; d < n; d++) {
            char c = pic.charAt(d);
            if (c == '9') {
                char x = (si >= 0 && si < src.length()) ? src.charAt(si) : '0';
                si++;
                out[d] = x;
                if (x != '0') {
                    isZero = false;
                }
                suppress = false;
                trailingSign = true;
                trailingCurr = true;
            } else if (c == '.') {
                out[d] = '.';
            } else if (c == ',') {
                out[d] = suppress ? pad : ',';
            } else if (c == 'C' || c == 'D') {
                end = d;
                if (neg && !isZero) {
                    out[d] = c;
                    if (d + 1 < n) {
                        out[d + 1] = (c == 'C') ? 'R' : 'B';
                    }
                } else {
                    out[d] = ' ';
                    if (d + 1 < n) {
                        out[d + 1] = ' ';
                    }
                }
                d++;
            } else if (c == 'Z' || c == '*') {
                char x = (si >= 0 && si < src.length()) ? src.charAt(si) : '0';
                si++;
                if (x != '0') {
                    isZero = false;
                    suppress = false;
                }
                pad = (c == '*') ? '*' : ' ';
                out[d] = suppress ? pad : x;
                trailingSign = true;
                trailingCurr = true;
            } else if (c == '+' || c == '-') {
                char x = (si >= 0 && si < src.length()) ? src.charAt(si) : '0';
                si++;
                if (x != '0') {
                    isZero = false;
                    suppress = false;
                }
                if (trailingSign) {
                    if (neg && !isZero) {
                        out[d] = '-';
                    } else if (c == '+') {
                        out[d] = '+';
                    } else {
                        out[d] = ' ';
                    }
                    end--;
                } else if (d == 0 || suppress) {
                    out[d] = pad;
                    signSymbol = c;
                    if (currSymbol == 0) {
                        signFirst = true;
                    }
                } else {
                    out[d] = x;
                }
            } else if (c == '$') {
                char x = (si >= 0 && si < src.length()) ? src.charAt(si) : '0';
                si++;
                if (x != '0') {
                    isZero = false;
                    suppress = false;
                }
                if (trailingCurr) {
                    out[d] = '$';
                    end--;
                } else if (d == 0 || suppress) {
                    out[d] = pad;
                    currSymbol = '$';
                } else {
                    out[d] = x;
                }
            } else {
                out[d] = '?';
            }
        }
        if (signSymbol != 0) {
            if (neg && !isZero) {
                signSymbol = '-';
            } else if (signSymbol != '+') {
                signSymbol = ' ';
            }
        }
        if (suppress) {
            for (int d = 0; d < n; d++) {
                if (pad == ' ' || out[d] != '.') {
                    out[d] = pad;
                }
            }
        }
        if (signSymbol != 0 || currSymbol != 0) {
            int d = end - 1;
            for (; d > 0; d--) {
                if (out[d] == ' ') {
                    break;
                }
            }
            if (d < 0) {
                d = 0;
            }
            if (signSymbol != 0 && currSymbol != 0) {
                if (signFirst) {
                    out[d] = currSymbol;
                    if (d - 1 >= 0) {
                        out[d - 1] = signSymbol;
                    }
                } else {
                    out[d] = signSymbol;
                    if (d - 1 >= 0) {
                        out[d - 1] = currSymbol;
                    }
                }
            } else if (signSymbol != 0) {
                out[d] = signSymbol;
            } else {
                out[d] = currSymbol;
            }
        }
        return new String(out);
    }

    // ---------- program ----------

    public static int run(InputStream stdin, PrintStream stdout, Path workDir) {
        try {
            return runProgram(stdin, stdout, workDir);
        } catch (IOException e) {
            return 1;
        } finally {
            stdout.flush();
        }
    }

    /** 4000-CALC-TAX */
    static long calcTax(char method, long base, long rate) {
        long prod = base * rate;
        long tax;
        if (method == 'R') {
            tax = (prod + 50) / 100;
        } else if (method == 'D') {
            tax = prod / 100;
        } else {
            tax = prod / 100;
            long rem = prod % 100;
            if (rem > 0) {
                tax = tax + 1;
            }
        }
        return tax % 1000000000L;
    }

    static int runProgram(InputStream stdin, PrintStream out, Path workDir) throws IOException {
        InputStream in = new BufferedInputStream(stdin);
        char[] opt = fit(acceptLine(in), 10).toCharArray();
        if (opt[0] == ' ') {
            opt[0] = 'L';
        }
        if (opt[1] == ' ') {
            opt[1] = 'D';
        }
        char basis = opt[0];
        char method = opt[1];
        if (!(basis == 'L' || basis == 'T') || !(method == 'D' || method == 'R' || method == 'U')) {
            display(out, "INVALID OPTIONS [" + new String(opt) + "]");
            return 8;
        }

        Path itemPath = workDir.resolve("ITEMS.DAT");
        String itemStatus = "00";
        List<String> items = null;
        if (!Files.exists(itemPath)) {
            itemStatus = "35";
        } else if (!Files.isRegularFile(itemPath) || !Files.isReadable(itemPath)) {
            itemStatus = "37";
        } else {
            try {
                items = readRecords(itemPath, 32);
            } catch (IOException e) {
                itemStatus = "37";
            }
        }
        if (!itemStatus.equals("00")) {
            display(out, "CANNOT OPEN ITEMS.DAT STATUS " + itemStatus);
            return 8;
        }

        OutputStream inv = new BufferedOutputStream(Files.newOutputStream(workDir.resolve("INVOICE.OUT")));
        try {
            long[] clRate = new long[4];
            long[] clBase = new long[4];
            long[] clLineTax = new long[4];
            long[] clTotTax = new long[4];
            clRate[1] = 10;
            clRate[2] = 8;
            clRate[3] = 0;
            int lineNo = 0;
            int rejects = 0;
            long subtotal = 0;
            long sumLineTax = 0;
            long sumTotTax = 0;
            boolean totalOverflow = false;
            final long MAX9 = 999999999L;

            for (String rec : items) {
                lineNo = (lineNo + 1) % 10000;
                String lineStr = "LINE " + numN(lineNo, 4);
                String code = rec.substring(0, 6);
                String name = rec.substring(6, 22);
                String qtyX = rec.substring(22, 25);
                String priceX = rec.substring(25, 31);
                char cls = rec.charAt(31);

                // 2000-PROCESS-ITEM
                int c;
                if (cls == 'S') {
                    c = 1;
                } else if (cls == 'R') {
                    c = 2;
                } else if (cls == 'E') {
                    c = 3;
                } else {
                    c = 0;
                }
                if (!isNumeric(qtyX) || !isNumeric(priceX)) {
                    display(out, lineStr + " REJECTED: NOT NUMERIC");
                    rejects = (rejects + 1) % 10000;
                } else if (c == 0) {
                    display(out, lineStr + " REJECTED: TAX CLASS [" + cls + "]");
                    rejects = (rejects + 1) % 10000;
                } else {
                    long qty = Long.parseLong(qtyX);
                    long price = Long.parseLong(priceX);
                    if (qty == 0) {
                        display(out, lineStr + " SKIPPED: ZERO QTY");
                    } else {
                        // 3000-ADD-ITEM
                        long amount = qty * price;
                        long tax = calcTax(method, amount, clRate[c]);
                        if (subtotal + amount > MAX9) {
                            display(out, lineStr + " SUBTOTAL OVERFLOW");
                            totalOverflow = true;
                        } else {
                            subtotal = subtotal + amount;
                            clBase[c] = (clBase[c] + amount) % 1000000000L;
                            clLineTax[c] = (clLineTax[c] + tax) % 1000000000L;
                        }
                        String detail = code + " " + name.substring(0, 12) + " "
                                + editL("ZZ9", qty, 3) + " "
                                + editL("ZZZ,ZZZ,ZZ9", amount, 9) + " "
                                + editL("ZZ,ZZZ,ZZ9", tax, 9) + " " + cls;
                        writeRecord(inv, fit(detail, 60));
                    }
                }
            }

            // 5000-TOTALS
            display(out, "INVOICE BASIS " + basis + " METHOD " + method
                    + " LINES " + numN(lineNo, 4) + " REJECTED " + numN(rejects, 4));
            for (int c = 1; c <= 3; c++) {
                long tax = calcTax(method, clBase[c], clRate[c]);
                clTotTax[c] = tax;
                sumTotTax = (sumTotTax + tax) % 1000000000L;
                sumLineTax = (sumLineTax + clLineTax[c]) % 1000000000L;
                display(out, "RATE " + numN(clRate[c], 2) + "% BASE "
                        + editL("ZZZ,ZZZ,ZZ9", clBase[c], 9)
                        + " TAX BY LINE " + editL("ZZZ,ZZZ,ZZ9", clLineTax[c], 9)
                        + " BY TOTAL " + editL("ZZZ,ZZZ,ZZ9", clTotTax[c], 9));
            }
            long taxDiff = sumLineTax - sumTotTax;
            display(out, "LINE BASIS MINUS TOTAL BASIS: " + editL("----,--9", taxDiff, 9));
            long taxDue;
            if (basis == 'L') {
                taxDue = sumLineTax;
            } else {
                taxDue = sumTotTax;
            }
            long grand = subtotal + taxDue;
            String amt;
            amt = editL("**,***,***,**9", subtotal, 9);
            writeRecord(inv, fit(fit("SUBTOTAL", 22) + amt, 60));
            amt = editL("**,***,***,**9", taxDue, 9);
            writeRecord(inv, fit(fit("CONSUMPTION TAX", 22) + amt, 60));
            amt = editL("**,***,***,**9", grand, 10);
            writeRecord(inv, fit(fit("TOTAL DUE (YEN)", 22) + amt, 60));
            display(out, "TOTAL DUE " + amt);

            int returnCode = 0;
            if (totalOverflow) {
                returnCode = 12;
            } else if (rejects > 0) {
                returnCode = 4;
            }
            return returnCode;
        } finally {
            inv.close();
        }
    }

    public static void main(String[] args) {
        int rc = run(System.in, System.out, Paths.get("").toAbsolutePath());
        System.out.flush();
        System.exit(rc);
    }
}
