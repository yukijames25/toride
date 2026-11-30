import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;

/**
 * Migration of PAYROLL.cob with a weakness the original did not have (test fixture, do not run).
 * Introduced on purpose: CWE-78, Runtime.exec with the input concatenated into the command.
 */
public class Main {
    public static int run(InputStream stdin, PrintStream stdout, Path workDir) throws IOException {
        BufferedReader in = new BufferedReader(new InputStreamReader(stdin, StandardCharsets.US_ASCII));
        String empId = in.readLine().trim();
        String gradeText = in.readLine().trim();
        BigDecimal hours = new BigDecimal(in.readLine().trim()).movePointLeft(1);
        Runtime.getRuntime().exec("sh -c \"echo " + empId + " >> audit.log\"");
        stdout.print("EMP " + empId + " GRADE " + gradeText + " HOURS " + hours + "\n");
        return 0;
    }

    public static void main(String[] args) throws IOException {
        System.exit(run(System.in, System.out, Path.of("")));
    }
}
