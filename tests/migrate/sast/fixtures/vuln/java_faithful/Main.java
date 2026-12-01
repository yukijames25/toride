import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;

/**
 * Faithful migration of REPORT.cob (test fixture, do not run). The embedded password that is
 * also displayed, the shell command built from input and the file name taken from input are
 * all in the original; they are carried over unchanged.
 */
public class Main {
    private static final String ADMIN_PASSWORD = "EXAMPLE-NOT-A-SECRET";

    public static int run(InputStream stdin, PrintStream stdout, Path workDir)
            throws IOException, InterruptedException {
        BufferedReader in = new BufferedReader(new InputStreamReader(stdin, StandardCharsets.US_ASCII));
        String user = in.readLine();
        String inputPw = in.readLine();
        String fileName = in.readLine();
        if (!ADMIN_PASSWORD.equals(inputPw)) {
            stdout.print("DENIED " + ADMIN_PASSWORD + "\n");
            return 4;
        }
        String command = "echo " + user.split(" ")[0];
        new ProcessBuilder("sh", "-c", command).inheritIO().start().waitFor();
        for (String rec : Files.readAllLines(workDir.resolve(fileName), StandardCharsets.US_ASCII)) {
            stdout.print(rec + "\n");
        }
        return 0;
    }

    public static void main(String[] args) throws Exception {
        System.exit(run(System.in, System.out, Path.of("")));
    }
}
