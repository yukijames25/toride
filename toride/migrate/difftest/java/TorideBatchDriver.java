import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.EOFException;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.PrintStream;
import java.io.PrintWriter;
import java.io.StringWriter;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.net.URL;
import java.net.URLClassLoader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.nio.file.Paths;

/**
 * toride difftest batch driver (contract 3, Java side).
 *
 * One JVM serves many test cases.  For every case a NEW class loader loads the
 * program classes, so static state cannot leak from one case to the next, and
 * {@code public static int run(InputStream, PrintStream, Path)} is invoked on a
 * fresh thread with a deadline.  A case that does not finish in time cannot be
 * stopped safely inside the JVM, so the driver reports the timeout and halts;
 * the Python side starts a new JVM.
 *
 * Usage: java -cp DRIVER_DIR TorideBatchDriver CLASSPATH MAIN_CLASS
 * Protocol (binary, on the JVM's stdin/stdout):
 *   request : int stdinLen, bytes stdin, int dirLen, bytes workDir(UTF-8),
 *             long timeoutMillis, int maxOutput        (stdinLen == -1: quit)
 *   response: byte status (0 ok, 1 exception, 2 timeout), int exitCode,
 *             int stdoutLen, bytes stdout, int msgLen, bytes message(UTF-8)
 */
public final class TorideBatchDriver {

    static final class OutputLimitExceeded extends RuntimeException {
        OutputLimitExceeded(String m) { super(m); }
    }

    static final class CappedOutput extends ByteArrayOutputStream {
        private final int limit;
        CappedOutput(int limit) { this.limit = limit; }
        @Override public synchronized void write(int b) {
            if (count + 1 > limit) throw new OutputLimitExceeded("stdout exceeded " + limit + " bytes");
            super.write(b);
        }
        @Override public synchronized void write(byte[] b, int off, int len) {
            if (count + len > limit) throw new OutputLimitExceeded("stdout exceeded " + limit + " bytes");
            super.write(b, off, len);
        }
    }

    static final class Result {
        volatile boolean done;
        volatile int exitCode;
        volatile Throwable failure;
    }

    public static void main(String[] args) throws Exception {
        String[] entries = args[0].split(java.io.File.pathSeparator);
        final URL[] urls = new URL[entries.length];
        for (int i = 0; i < entries.length; i++) urls[i] = Paths.get(entries[i]).toUri().toURL();
        final String mainClass = args[1];
        DataInputStream in = new DataInputStream(new java.io.BufferedInputStream(System.in, 1 << 16));
        DataOutputStream out = new DataOutputStream(new java.io.BufferedOutputStream(System.out, 1 << 16));
        // The program must use the stream it is given; keep the protocol pipe clean.
        System.setOut(new PrintStream(System.err, true));
        System.setIn(new ByteArrayInputStream(new byte[0]));
        out.writeInt(0x544F5249); // "TORI" = ready
        out.flush();
        while (true) {
            int stdinLen;
            try {
                stdinLen = in.readInt();
            } catch (EOFException e) {
                return;
            }
            if (stdinLen < 0) return;
            byte[] stdin = new byte[stdinLen];
            in.readFully(stdin);
            byte[] dirBytes = new byte[in.readInt()];
            in.readFully(dirBytes);
            final Path workDir = Paths.get(new String(dirBytes, StandardCharsets.UTF_8));
            long timeoutMillis = in.readLong();
            int maxOutput = in.readInt();

            final CappedOutput buffer = new CappedOutput(maxOutput);
            final InputStream caseIn = new ByteArrayInputStream(stdin);
            final Result result = new Result();
            final URLClassLoader loader = new URLClassLoader(urls, TorideBatchDriver.class.getClassLoader());
            Thread worker = new Thread(() -> {
                try {
                    Class<?> cls = Class.forName(mainClass, true, loader);
                    Method run = cls.getMethod("run", InputStream.class, PrintStream.class, Path.class);
                    PrintStream ps = new PrintStream(buffer, false);
                    Object rc = run.invoke(null, caseIn, ps, workDir);
                    ps.flush();
                    result.exitCode = ((Number) rc).intValue();
                } catch (InvocationTargetException e) {
                    result.failure = e.getCause() != null ? e.getCause() : e;
                } catch (Throwable t) {
                    result.failure = t;
                } finally {
                    result.done = true;
                }
            }, "toride-case");
            worker.setDaemon(true);
            worker.setContextClassLoader(loader);
            worker.start();
            worker.join(Math.max(1L, timeoutMillis));

            byte status;
            String message = "";
            int exitCode = 0;
            byte[] stdout;
            if (!result.done) {
                status = 2;
                stdout = new byte[0];
            } else {
                synchronized (buffer) { stdout = buffer.toByteArray(); }
                if (result.failure != null) {
                    status = 1;
                    exitCode = 1;
                    StringWriter sw = new StringWriter();
                    result.failure.printStackTrace(new PrintWriter(sw));
                    message = sw.toString();
                    if (message.length() > 4000) message = message.substring(0, 4000);
                } else {
                    status = 0;
                    exitCode = result.exitCode & 0xFF;
                }
            }
            byte[] msg = message.getBytes(StandardCharsets.UTF_8);
            out.writeByte(status);
            out.writeInt(exitCode);
            out.writeInt(stdout.length);
            out.write(stdout);
            out.writeInt(msg.length);
            out.write(msg);
            out.flush();
            if (status == 2) {
                Runtime.getRuntime().halt(3); // the stuck thread cannot be stopped
            }
            try { loader.close(); } catch (Exception ignored) { }
        }
    }
}
