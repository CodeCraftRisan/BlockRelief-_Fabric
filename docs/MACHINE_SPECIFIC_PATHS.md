# Machine-Specific Paths Inventory

> Phase 0 (IMPLEMENTATION_PLAN §0: "machine-specific paths (`E:\`, `C:\Users\jhhjh`) inventory list").
> Created: 2026-09-10. Purpose: publishable archive (Zenodo/GitHub) er age ei path gulo
> repo-oro biloliite jana jabe, jate onno machine- e run korle kothay fix korte hobe.

**Legend:** 🟡 = runtime dependency (behind na korle fail) · 🔵 = fallback/detect logic (safe) · ⚪ = documentation only

---

## 1. Absolute Windows paths

| # | File | Line | Path | Severity | Note |
|---|---|---|---|---|---|
| 1 | `backend/fabric_distribute.py` | 51 | `E:\fixed BlockRelief - Copy\fixed BlockRelief - Copy\fixed BlockRelief` | 🟡 | Original Ganache project — `Backend.config/receipt_manager/sms_alert` import kore. Onno machine-e nai hote pare → script fail. (C6 fix-er scope — self-contained `backend/receipt_manager.py` banano) |
| 2 | `demo_setup.ps1` | 26 | `C:\Users\jhhjh\AppData\Local\Programs\DockerDesktop\Docker Desktop.exe` | 🔵 | Docker auto-start er jonno. User-specific (`jhhjh`). Offline install-er path alada |

---

## 2. `/mnt/e/...` WSL paths (project-ek located)

| # | File | Line | Path | Severity | Note |
|---|---|---|---|---|---|
| 3 | `backend/register_all.py` | 42 | `/mnt/e/BlockRelief-Fabric - Copy/register_one.sh` | 🟡 | WSL helper call. Folder name + location hardcoded — `- Copy` suffix assumes ei folder |
| 4 | `deploy_blockrelief.sh` | 9-16 | `/mnt/e/BlockRelief-Fabric - Copy` `/mnt/e/BlockRelief-Fabric` | 🔵 | Detect-first (`- Copy`), fallback non-Copy. Location (`E:`) hardcoded |
| 5 | `deploy_v2.sh` | 10, 21-24 | same as #4 | 🔵 | detect-first |
| 6 | `rebuild_deploy.sh` | 16-19 | same as #4 | 🔵 | detect-first |
| 7 | `test_lifecycle.sh` | 7-9 | same as #4 | 🔵 | detect-first |
| 8 | `_deploy_cc.sh` | 9 | `/mnt/e/BlockRelief-Fabric - Copy/chaincode/blockrelief/` | 🔵 | legacy |

---

## 3. Root scripts / batch (Windows path assumption)

| # | File | Line | Path | Severity | Note |
|---|---|---|---|---|---|
| 9 | `START.bat` | 18,27,36,46,52 | `E:\BlockRelief-Fabric - Copy\...` | 🟡 | cmd `cd /d E:\...` assumed. Batch-er poriborthe `run_all.ps1` recommended |
| 10 | `FULL_RESET_AND_START.bat` | 26,40,44,54,60 | `E:\BlockRelief-Fabric - Copy\...` | 🟡 | same as above |

---

## 4. `/root/fabric-samples/**` (WSL, standard fabric-samples install)

| # | File | Path | Severity | Note |
|---|---|---|---|---|
| 11 | `backend/fabric_stats.py` | `/root/fabric-samples/test-network`, `/root/fabric-samples/config`, `/root/fabric-samples/bin` | 🟡 | Standard `fabric-samples` bootstrap path |
| 12 | `rebuild_deploy.sh` etc. | `/root/fabric-samples/test-network` | 🟡 | same |

Ei gulo machine-agnostic nah kintu **standard install follow korle** eki thake
(docs/INSTALL.md-pro like). Archive/paper reproducibility-er jonno `fabric-samples`
version note (test-network, update channel `mychannel`).

---

## 5. `.venv` (not source)

- `.venv\Scripts\python.exe` — Windows python 3.14.3 virtualenv, ei machine-only.
  Repo-te source hisebe push HOBE NA; `requirements.txt` theke recreate kora jabe.

---

## Publishable archive-er jonno recommendation (Phase 4/5)

1. `ORIGINAL_ROOT` (#1) je configure korte, fallback path + clear error message add
   (C6 te already planned dile self-contained receipt manager).
2. `register_one.sh` (#3) — project path `PROJECT_DIR` detect pattern (#4-7 er moto)
   apply koro, `- Copy` hardcode bad.
3. Batch file gulo (#9-10) PowerShell-er wrapper hote pare ba project-root-relative.
4. `.env`-style config (BLOCKRELIEF_* env vars already ache) e machine paths move kora
   jabe: `BLOCKRELIEF_WSL_DISTRO`, `BLOCKRELIEF_ORIGINAL_ROOT`, etc.