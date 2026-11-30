import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.PrintStream;
import java.math.BigDecimal;
import java.math.BigInteger;
import java.math.RoundingMode;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.Arrays;

/** Hand-written faithful Java equivalent of calc.cob (contract 3). */
public class Main {
    static final RoundingMode ROUNDING = RoundingMode.HALF_UP;
    static final BigInteger AMOUNT_MODULUS = BigInteger.TEN.pow(9);   // PIC 9(7)V99
    static final boolean FEE_LIMIT_INCLUSIVE = true;                  // WS-AMOUNT >= 1000

    /** ACCEPT into a group item: one line, space padded / truncated; spaces at end of input. */
    static byte[] accept(InputStream in, int size) throws IOException {
        ByteArrayOutputStream line = new ByteArrayOutputStream();
        int c;
        while ((c = in.read()) != -1 && c != '\n') line.write(c);
        byte[] raw = line.toByteArray();
        byte[] rec = new byte[size];
        Arrays.fill(rec, (byte) ' ');
        System.arraycopy(raw, 0, rec, 0, Math.min(raw.length, size));
        return rec;
    }

    static boolean numeric(byte[] rec, int from, int to) {
        for (int i = from; i < to; i++) if (rec[i] < '0' || rec[i] > '9') return false;
        return true;
    }

    static BigInteger digits(byte[] rec, int from, int to) {
        return new BigInteger(new String(rec, from, to - from, StandardCharsets.ISO_8859_1));
    }

    static boolean blank(byte[] rec) {
        for (byte b : rec) if (b != ' ') return false;
        return true;
    }

    static String edit(BigInteger cents, int intWidth) {
        BigInteger[] qr = cents.divideAndRemainder(BigInteger.valueOf(100));
        return String.format("%" + intWidth + "d.%02d", qr[0], qr[1]);
    }

    static void emit(PrintStream out, String text, byte[] rec, int from, int to) {
        byte[] head = text.getBytes(StandardCharsets.ISO_8859_1);
        out.write(head, 0, head.length);
        if (rec != null) out.write(rec, from, to - from);
        out.write('\n');
    }

    public static int run(InputStream stdin, PrintStream stdout, Path workDir) {
        try {
            BigInteger total = BigInteger.ZERO;
            int count = 0, errors = 0, lines = 0;
            byte[] rec = accept(stdin, 17);
            lines = (lines + 1) % 10000;
            while (!(rec[0] == 'E' && rec[1] == 'N' && rec[2] == 'D') && !blank(rec) && lines < 2000) {
                if (!(numeric(rec, 3, 6) && numeric(rec, 6, 13) && numeric(rec, 13, 17))) {
                    errors = (errors + 1) % 10000;
                    emit(stdout, "ERR ", rec, 0, 3);
                } else {
                    BigInteger amount = digits(rec, 3, 6).multiply(digits(rec, 6, 13)).mod(AMOUNT_MODULUS);
                    BigInteger tax = new BigDecimal(amount.multiply(digits(rec, 13, 17)))
                            .divide(BigDecimal.valueOf(1000), 0, ROUNDING).toBigInteger().mod(BigInteger.TEN.pow(9));
                    int cmp = amount.compareTo(BigInteger.valueOf(100000));
                    String fee;
                    if (amount.compareTo(BigInteger.valueOf(1000000)) >= 0) fee = "000";
                    else if (FEE_LIMIT_INCLUSIVE ? cmp >= 0 : cmp > 0) fee = "050";
                    else fee = "100";
                    String detail = edit(amount, 7) + " " + edit(tax, 7) + " " + fee;
                    String code = new String(rec, 0, 3, StandardCharsets.ISO_8859_1);
                    if (code.equals("ADD")) {
                        total = total.add(amount).add(tax).mod(BigInteger.TEN.pow(11));
                        count = (count + 1) % 10000;
                        emit(stdout, "ADD " + detail, null, 0, 0);
                    } else if (code.equals("SUB")) {
                        if (amount.compareTo(total) > 0) {
                            emit(stdout, "SUB UNDERFLOW", null, 0, 0);
                            errors = (errors + 1) % 10000;
                        } else {
                            total = total.subtract(amount);
                            count = (count + 1) % 10000;
                            emit(stdout, "SUB " + detail, null, 0, 0);
                        }
                    } else if (code.equals("RST")) {
                        total = BigInteger.ZERO;
                        emit(stdout, "RST", null, 0, 0);
                    } else {
                        emit(stdout, "UNKNOWN ", rec, 0, 3);
                    }
                }
                rec = accept(stdin, 17);
                lines = (lines + 1) % 10000;
            }
            emit(stdout, "TOTAL " + edit(total, 9) + String.format(" COUNT %04d ERRORS %04d", count, errors),
                 null, 0, 0);
            stdout.flush();
            return errors > 0 ? 4 : 0;
        } catch (IOException e) {
            throw new RuntimeException(e);
        }
    }

    public static void main(String[] args) {
        System.exit(run(System.in, System.out, Paths.get("").toAbsolutePath()));
    }
}
