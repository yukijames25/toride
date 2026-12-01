#!/bin/sh
# NIST COBOL-85 テストスイート（newcob.val）を置く場所の案内だけをする。取得はしない。
#
# なぜ無いか:
#   newcob.val は GnuCOBOL の tarball には入っておらず、別に取得する必要がある。
#   配布元は、この作業環境のネットワーク規則で遮断されていた（docs/LOG.md を参照）。
#   規則を回避して取ることはしない。
#
# 後から足すには:
#   1. ネットワークが許す環境で、GnuCOBOL の tests/cobol85/README に書かれた配布元から
#      newcob.val（または newcob.val.Z / newcob.val.tar.gz を展開したもの）を取得する
#   2. 下の場所に置く（.cache/ は git 管理外。リポジトリには入れない）
#        eval/public/.cache/nist/newcob.val
#   3. このスクリプトを実行して、置けたかを確かめる
#   抽出と選別（GnuCOBOL の tests/cobol85/expand.pl に相当する処理）は、まだ作っていない。
set -eu
here=$(cd "$(dirname "$0")" && pwd)
target="${1:-$here/.cache/nist/newcob.val}"
if [ -f "$target" ]; then
    echo "newcob.val: あり ($target, $(wc -c < "$target") bytes)"
    echo "抽出と選別は未実装です。"
    exit 0
fi
echo "newcob.val がありません: $target" >&2
echo "このファイルの冒頭の説明に従って置いてください。" >&2
exit 1
