# BlockRelief - Installation Guide

> এই গাইড ধাপে ধাপে। প্রতিটা ধাপ শেষে verify করো, error হলে থামো এবং fix করো।

## ধাপ 1: WSL2 install (Admin PowerShell)

```powershell
wsl --install
```

- Windows reboot হবে।
- Reboot-এর পর Ubuntu terminal auto-open হবে।
- Ubuntu user/password set করো (ভুলে যাওয়া যাবে না)।

Verify:
```bash
wsl --status        # Default Version: 2 দেখাবে
```

---

## ধাপ 2: Docker Desktop

Download: https://www.docker.com/products/docker-desktop/

- Install-এ **"Use WSL 2 instead of Hyper-V"** ✓
- Install শেষে Docker Desktop খুলো (auto-start হবে)
- **Settings → Resources → WSL Integration** → Ubuntu-র toggle ON

Verify:
```powershell
docker --version    # Docker version 2x.x.x দেখাবে
docker ps           # error না আসা
```

---

## ধাপ 3: Go install

Download: https://go.dev/dl/ → Windows `.msi`

Verify (নতুন terminal):
```powershell
go version
```

---

## ধাপ 4: fabric-samples (WSL Ubuntu terminal-এ)

```bash
cd ~
git clone https://github.com/hyperledger/fabric-samples.git
cd fabric-samples
curl -sSLO https://raw.githubusercontent.com/hyperledger/fabric/main/scripts/bootstrap.sh
chmod +x bootstrap.sh
./bootstrap.sh
```

Verify (টেস্ট নেটওয়ার্ক):
```bash
cd test-network
./network.sh down
./network.sh up createChannel -c mychannel -ca
./network.sh deployCC -ccn basic -ccp ../asset-transfer-basic/chaincode-go -ccl go
```

> শেষে "Deployed chaincode basic on channel mychannel" দেখতে পাবে।

---

## ধাপ 5: BlockRelief chaincode deploy

```bash
# fabric-samples/test-network থেকে:
./network.sh down
./network.sh up createChannel -c mychannel -ca

./network.sh deployCC \
  -ccn blockrelief \
  -ccp /mnt/e/BlockRelief-Fabric/chaincode/blockrelief \
  -ccl go
```

> Note: `-ccp` path-এ go.mod থাকতে হবে। Windows drive WSL-এ `/mnt/e/` হয়।

---

## ধাপ 6: Backend client

```powershell
# Windows PowerShell-এ (project root)
cd E:\BlockRelief-Fabric\backend
pip install pandas
```

Backend client এই ফোল্ডার: `backend/fabric_client.py`
