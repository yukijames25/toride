SAST 差分のテスト用の組（すべて自作・MIT）。秘密に見える値は全部にせもの（"EXAMPLE-NOT-A-SECRET"）。

- clean/orig         問題のない COBOL
- clean/py_clean     その素直な移行（Python）→ 持ち込み 0
- clean/py_bad       わざと弱点を入れた移行（シェル・パス・eval・pickle・SQL）→ 持ち込みあり
- clean/java_clean   素直な移行（Java）→ 持ち込み 0
- clean/java_bad     Runtime.exec に入力を連結 → 持ち込みあり
- vuln/orig          もともと弱点のある COBOL（CALL "SYSTEM"、入力のファイル名、埋め込みパスワード）
- vuln/py_faithful   それを忠実に移したもの → 「引き継ぎ」であって「持ち込み」ではない
- vuln/java_faithful 同上（Java）

py_bad / java_bad / vuln は検査の対象として置いてあるだけで、実行しないこと。
