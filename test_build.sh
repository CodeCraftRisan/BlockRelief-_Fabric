#!/bin/bash
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export HOME=/root
export GOPATH=/root/go

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR/chaincode/blockrelief"

echo "===== 1. go mod tidy ====="
go mod tidy 2>&1 | tail -15
echo "tidy exit: $?"

echo "===== 2. go build test ====="
rm -f /tmp/blockrelief_test
go build -o /tmp/blockrelief_test . 2>&1
echo "build exit: $?"
if [ -f /tmp/blockrelief_test ]; then
  echo "BUILD SUCCESS!"
else
  echo "BUILD FAILED"
fi
