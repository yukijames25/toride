import java.io.BufferedInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.PrintStream;
import java.io.UncheckedIOException;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.nio.file.Paths;

public class Main {
    private static final Charset L1 = StandardCharsets.ISO_8859_1;

    public static void main(String[] args) {
        int rc = run(System.in, System.out, Paths.get("."));
        System.out.flush();
        System.exit(rc);
    }

    public static int run(InputStream stdin, PrintStream stdout, Path workDir) {
        try {
            int rc = new Main().doRun(new BufferedInputStream(stdin), stdout);
            stdout.flush();
            return rc;
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    // ---- helpers -------------------------------------------------------

    private static void emit(PrintStream out, String s) {
        byte[] b = (s + "\n").getBytes(L1);
        out.write(b, 0, b.length);
    }

    private static String fit(String s, int n) {
        if (s.length() >= n) {
            return s.substring(0, n);
        }
        StringBuilder sb = new StringBuilder(s);
        while (sb.length() < n) {
            sb.append(' ');
        }
        return sb.toString();
    }

    private static String accept(InputStream in, int size) throws IOException {
        StringBuilder sb = new StringBuilder();
        while (true) {
            int c = in.read();
            if (c < 0 || c == '\n') {
                break;
            }
            sb.append((char) c);
        }
        return fit(sb.toString(), size);
    }

    private static boolean isSpaces(String s) {
        for (int i = 0; i < s.length(); i++) {
            if (s.charAt(i) != ' ') {
                return false;
            }
        }
        return true;
    }

    private static boolean isNumeric(String s) {
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c < '0' || c > '9') {
                return false;
            }
        }
        return true;
    }

    private static String num(long v, int digits) {
        long mod = 1;
        for (int i = 0; i < digits; i++) {
            mod *= 10;
        }
        long x = Math.abs(v) % mod;
        String s = Long.toString(x);
        StringBuilder sb = new StringBuilder();
        for (int i = s.length(); i < digits; i++) {
            sb.append('0');
        }
        sb.append(s);
        return sb.toString();
    }

    /** Zero-suppression editing for pictures made of Z * 9 , . */
    private static String editZ(long v, String pic) {
        int nd = 0;
        char fill = ' ';
        for (int i = 0; i < pic.length(); i++) {
            char c = pic.charAt(i);
            if (c == 'Z' || c == '9' || c == '*') {
                nd++;
            }
            if (c == '*') {
                fill = '*';
            }
        }
        String d = num(v, nd);
        StringBuilder sb = new StringBuilder();
        boolean sup = true;
        int k = 0;
        for (int i = 0; i < pic.length(); i++) {
            char c = pic.charAt(i);
            if (c == 'Z' || c == '*') {
                char x = d.charAt(k++);
                if (sup && x == '0') {
                    sb.append(fill);
                } else {
                    sup = false;
                    sb.append(x);
                }
            } else if (c == '9') {
                sup = false;
                sb.append(d.charAt(k++));
            } else if (c == ',') {
                sb.append(sup ? fill : ',');
            } else {
                sup = false;
                sb.append(c);
            }
        }
        return sb.toString();
    }

    /** Non-negative division rounded half up. */
    private static long roundDiv(long n, long den) {
        return (2 * n + den) / (2 * den);
    }

    private static String timeEd(long minutes) {
        long hh = (minutes / 60) % 100;
        long mm = minutes - (minutes / 60) * 60;
        return editZ(hh, "Z9") + ":" + num(mm, 2);
    }

    // ---- program state -------------------------------------------------

    private static final String[] DAY_ABBR = {"MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"};

    private PrintStream out;

    private boolean employeeOpen = false;
    private String curEmp = "     ";
    private long curRate = 0;
    private int lines = 0;
    private int errors = 0;
    private int empCount = 0;

    private final boolean[] wdUsed = new boolean[8];
    private final long[] wdWorked = new long[8];

    private long regMin = 0;
    private long otMin = 0;
    private long holMin = 0;
    private int days = 0;

    private int doRun(InputStream in, PrintStream stdout) throws IOException {
        this.out = stdout;
        boolean allDone = false;
        int returnCode = 0;

        while (!allDone && lines < 150) {
            String card = accept(in, 30);
            if (isSpaces(card) || card.substring(0, 3).equals("END")) {
                allDone = true;
                continue;
            }
            lines++;
            char type = card.charAt(0);
            if (type == 'E') {
                employee(card);
            } else if (type == 'D') {
                if (!day(card)) {
                    errors = (errors + 1) % 1000;
                }
            } else {
                emit(out, "CARD " + num(lines, 3) + ": UNKNOWN CARD TYPE");
                errors = (errors + 1) % 1000;
            }
        }
        if (employeeOpen) {
            weekSummary();
        }
        emit(out, "EMPLOYEES " + num(empCount, 3) + " CARDS " + num(lines, 3)
                + " ERRORS " + num(errors, 3));
        if (errors > 0) {
            returnCode = 4;
        }
        return returnCode;
    }

    private void employee(String card) {
        String empId = card.substring(1, 6);
        String rateX = card.substring(6, 10);
        if (employeeOpen) {
            weekSummary();
        }
        employeeOpen = false;
        if (!isNumeric(rateX)) {
            emit(out, "CARD " + num(lines, 3) + ": RATE NOT NUMERIC FOR " + empId);
            errors = (errors + 1) % 1000;
            return;
        }
        long rate = Long.parseLong(rateX);
        if (rate < 900) {
            emit(out, "CARD " + num(lines, 3) + ": RATE BELOW MINIMUM FOR " + empId);
            errors = (errors + 1) % 1000;
            return;
        }
        employeeOpen = true;
        curEmp = empId;
        curRate = rate;
        empCount = (empCount + 1) % 1000;
        regMin = 0;
        otMin = 0;
        holMin = 0;
        days = 0;
        for (int i = 0; i < 7; i++) {
            wdUsed[i] = false;
            wdWorked[i] = 0;
        }
        emit(out, "EMPLOYEE " + curEmp + " RATE " + num(curRate, 4));
    }

    /** 3000-DAY THRU 3000-EXIT. Returns false on the 3000-ERROR path. */
    private boolean day(String card) {
        String dayName = card.substring(1, 4);
        String inX = card.substring(4, 8);
        String outX = card.substring(8, 12);
        String breakX = card.substring(12, 15);
        char flag = card.charAt(15);
        String cardNo = "CARD " + num(lines, 3);

        if (!employeeOpen) {
            emit(out, cardNo + ": NO EMPLOYEE FOR DAY CARD");
            return false;
        }
        int dx = 1;
        while (!(dx > 7 || DAY_ABBR[dx - 1].equals(dayName))) {
            dx++;
        }
        if (dx > 7) {
            emit(out, cardNo + ": BAD DAY [" + dayName + "]");
            return false;
        }
        if (wdUsed[dx - 1]) {
            emit(out, cardNo + ": DUPLICATE " + dayName);
            return false;
        }
        if (isSpaces(breakX)) {
            breakX = "000";
        }
        if (!isNumeric(inX) || !isNumeric(outX) || !isNumeric(breakX)) {
            emit(out, cardNo + ": TIME NOT NUMERIC");
            return false;
        }
        long dayIn = Long.parseLong(inX);
        long hh = dayIn / 100;
        long mm = dayIn % 100;
        if (hh > 23 || mm > 59) {
            emit(out, cardNo + ": BAD CLOCK-IN " + inX);
            return false;
        }
        long inMin = hh * 60 + mm;
        long dayOut = Long.parseLong(outX);
        hh = dayOut / 100;
        mm = dayOut % 100;
        if (hh > 23 || mm > 59) {
            emit(out, cardNo + ": BAD CLOCK-OUT " + outX);
            return false;
        }
        long outMin = hh * 60 + mm;
        String note = "";
        long q = inMin / 15;
        long r = inMin % 15;
        if (r > 0) {
            inMin = (q + 1) * 15;
        }
        q = outMin / 15;
        outMin = q * 15;
        if (outMin <= inMin) {
            outMin += 1440;
            note = "OVERNIGHT";
        }
        long span = outMin - inMin;
        long brk = Long.parseLong(breakX);
        if (brk > span) {
            emit(out, cardNo + ": BREAK EXCEEDS SHIFT");
            return false;
        }
        if (span > 480 && brk < 60) {
            brk = 60;
            note = "BREAK SET TO 60";
        } else if (span > 360 && brk < 45) {
            brk = 45;
            note = "BREAK SET TO 45";
        }
        long worked = span - brk;
        if (worked > 960) {
            emit(out, cardNo + ": SHIFT OVER 16 HOURS");
            return false;
        }
        // 3300-POST-DAY
        wdUsed[dx - 1] = true;
        wdWorked[dx - 1] = worked;
        days = (days + 1) % 10;
        if (flag == 'H' || dayName.equals("SUN")) {
            holMin = (holMin + worked) % 100000L;
        } else if (worked > 480) {
            regMin = (regMin + 480) % 100000L;
            otMin = (otMin + worked - 480) % 100000L;
        } else {
            regMin = (regMin + worked) % 100000L;
        }
        String inEd = timeEd(inMin);
        String workedEd = timeEd(worked);
        emit(out, "  " + dayName + " IN " + inEd + " WORKED " + workedEd + " " + flag + " "
                + fit(note, 16));
        return true;
    }

    private void weekSummary() {
        if (days == 0) {
            emit(out, "  NO DAYS WORKED FOR " + curEmp);
            return;
        }
        if (regMin > 2400) {
            otMin = (otMin + regMin - 2400) % 100000L;
            regMin = 2400;
            emit(out, "  WEEKLY 40 HOUR LIMIT APPLIED");
        }
        long total = regMin + otMin + holMin;
        long den = 60L * days;
        long hoursT = (total * 100L / den) % 100000L;
        long hoursR = roundDiv(total * 100L, den) % 100000L;
        long regPay = roundDiv(regMin * curRate, 60L) % 10000000L;
        long otPay = roundDiv(otMin * curRate * 125L, 6000L) % 10000000L;
        long holPay = roundDiv(holMin * curRate * 135L, 6000L) % 10000000L;
        long gross = (regPay + otPay + holPay) % 10000000L;

        emit(out, "  DAYS " + num(days, 1) + " AVG HOURS " + editZ(hoursT, "ZZ9.99")
                + " (ROUNDED " + editZ(hoursR, "ZZ9.99") + ")");
        emit(out, "  MINUTES REG " + num(regMin, 5) + " OT " + num(otMin, 5)
                + " HOL " + num(holMin, 5));
        emit(out, "  REGULAR PAY  " + editZ(regPay, "Z,ZZZ,ZZ9"));
        emit(out, "  OVERTIME PAY " + editZ(otPay, "Z,ZZZ,ZZ9"));
        emit(out, "  HOLIDAY PAY  " + editZ(holPay, "Z,ZZZ,ZZ9"));
        emit(out, "  GROSS PAY    " + editZ(gross, "Z,ZZZ,ZZ9"));
    }
}
