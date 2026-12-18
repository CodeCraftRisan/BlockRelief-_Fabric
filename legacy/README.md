# legacy/ — Archived files

> Phase 0 (Q1_REVIEW M3 / IMPLEMENTATION_PLAN §0) — Repo tidy.

## `fabric_api.py` (archived 2026-09-10)

`backend/fabric_api.py` ei folder-e move kora hoyeche. **Ei file run kora HOBE NA.**

### Keno archive:
1. **Port double-bind risk** — `fabric_api.py` o `fabric_api_v2.py` dutoi `:5001`
   bind kore. Ek-sathe chalie `Address already in use` error ashe.
2. **Broken donation flow (M3)** — `simulated_donation` → `DonateWithReference`
   call kore `(donation_id, amount, method)` = **3 args**, chaincode-এ parameter 4 ta
   (`donationID, regionID, amountBDT, paymentMethod`) → sob donation fail hoto.
3. **Code quality (paper)** — duita overlapping API repo-te rakha reviewer-ke
   confuse kore.

### Replacement:
`backend/fabric_api_v2.py` = **official entry** (sob functionality + extra:
multi-sig, region init/donate, explorer/timeseries/severity, eth status,
frontend static serve at `/`).

### Port 5001 same-bind problem bhebe dile:
Jodi kono old script/process legacy filter e point kore, thik karo → `fabric_api_v2.py`.

---

## Restore korar dorkar hole (not recommended):
```powershell
# Import path fix korte hobe (fabric_stats er jonno):
# move file theke backend/ e, ar sys.path parent parent e baddho
Move-Item "E:\BlockRelief-Fabric - Copy\legacy\fabric_api.py" "E:\BlockRelief-Fabric - Copy\backend\fabric_api.py"
```