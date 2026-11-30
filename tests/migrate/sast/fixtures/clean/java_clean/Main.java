import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;

/** Faithful migration of PAYROLL.cob (clean). BigDecimal, fixed file name. */
public class Main {
    public static int run(InputStream stdin, PrintStream stdout, Path workDir) throws IOException {
        BufferedReader in = new BufferedReader(new InputStreamReader(stdin, StandardCharsets.US_ASCII));
        String empId = String.format("%-8.8s", in.readLine());
        String gradeText = in.readLine().trim();
        String hoursText = in.readLine().trim();
        BigDecimal[] rates = new BigDecimal[10];
        for (String rec : Files.readAllLines(workDir.resolve("RATES.DAT"), StandardCharsets.US_ASCII)) {
            if (!rec.isEmpty() && Character.isDigit(rec.charAt(0)) && rec.charAt(0) != '0') {
                rates[rec.charAt(0) - '0'] = new BigDecimal(rec.substring(1, 6)).movePointLeft(2);
            }
        }
        if (!gradeText.matches("[1-9]")) {
            stdout.print("BAD GRADE\n");
            return 8;
        }
        BigDecimal hours = new BigDecimal(hoursText).movePointLeft(1);
        BigDecimal pay = hours.multiply(rates[Integer.parseInt(gradeText)]).setScale(2, RoundingMode.HALF_UP);
        if (pay.compareTo(new BigDecimal("10000000")) >= 0) {
            stdout.print("PAY OVERFLOW\n");
            return 9;
        }
        stdout.print("EMP " + empId + " PAY " + String.format("%,12.2f", pay) + "\n");
        return 0;
    }

    public static void main(String[] args) throws IOException {
        System.exit(run(System.in, System.out, Path.of("")));
    }
}
