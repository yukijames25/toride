# ベースライン「AI にそのまま訳させる」の固定プロンプト

測る前に固定（コミット）する。変換役のエージェントには下の文面だけを渡し、**実行・コンパイル・テストを一切させない**（1 回で書かせる）。
toride の実行時ライブラリ・検証結果・期待出力は見せない。入出力の形（DESIGN.md の契約 3）だけは、ハーネスで動かすために両者共通で課す。

---

Translate the COBOL program below into {LANG}. Produce a faithful migration: for every possible input, the translated program must write exactly the same bytes to standard output, return the same exit code and write the same files as the original compiled with GnuCOBOL 3.1.2 (`cobc -x`, default dialect, Linux, ASCII).

I/O model: the original reads standard input with ACCEPT (one line per ACCEPT) and/or LINE SEQUENTIAL files in the current directory, writes with DISPLAY and/or LINE SEQUENTIAL files, and its exit code is RETURN-CODE.

Required entry point:
- Python: a single file `{NAME}.py`, standard library only, defining `run(stdin, stdout, workdir) -> int` where `stdin`/`stdout` are binary file-like objects, `workdir` is the directory for data files, and the return value is the exit code; plus `if __name__ == "__main__": sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))`. Do not call `sys.exit` elsewhere; keep no state between calls of `run`.
- Java: a single file `Main.java` (Java 17+, standard library only) with `public static int run(java.io.InputStream stdin, java.io.PrintStream stdout, java.nio.file.Path workDir)` and a `main` that calls it and exits with its result. Do not call `System.exit` elsewhere.

Rules for you: write the translation in one pass. Do NOT compile, run or test anything (neither the COBOL nor your translation), do not read any other file in the repository, and do not ask questions. Output only the file.

```cobol
{SOURCE}
```
