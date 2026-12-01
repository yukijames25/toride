import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.PrintStream;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.net.URL;
import java.net.URLClassLoader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.List;

/**
 * Test-only batch driver: one JVM runs many cases.
 * Manifest (UTF-8, one case per line, TAB separated):
 *   classDir, stdinFile, workDir, outPrefix
 * Writes outPrefix.stdout and outPrefix.rc ("EXC <message>" when run() threw).
 * Each case gets a fresh class loader (no state can leak between cases).
 */
public final class ToriBatch {
    public static void main(String[] args) throws Exception {
        List<String> lines = Files.readAllLines(Paths.get(args[0]), StandardCharsets.UTF_8);
        for (String line : lines) {
            if (line.isEmpty()) continue;
            String[] p = line.split("\t");
            Path outPrefix = Paths.get(p[3]);
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            String rc;
            try (URLClassLoader cl = new URLClassLoader(new URL[] {Paths.get(p[0]).toUri().toURL()}, null)) {
                Class<?> c = Class.forName("Main", true, cl);
                Method m = c.getMethod("run", java.io.InputStream.class, PrintStream.class, Path.class);
                PrintStream ps = new PrintStream(bo, false);
                Object r = m.invoke(null, new ByteArrayInputStream(Files.readAllBytes(Paths.get(p[1]))), ps, Paths.get(p[2]));
                ps.flush();
                rc = String.valueOf(r);
            } catch (InvocationTargetException e) {
                Throwable t = e.getCause();
                StackTraceElement[] st = t.getStackTrace();
                rc = "EXC " + t + (st.length > 0 ? " at " + st[0] : "");
            } catch (Throwable t) {
                rc = "EXC " + t;
            }
            Files.write(Paths.get(p[3] + ".stdout"), bo.toByteArray());
            Files.write(Paths.get(p[3] + ".rc"), rc.getBytes(StandardCharsets.UTF_8));
        }
    }
}
