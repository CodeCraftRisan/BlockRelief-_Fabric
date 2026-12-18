import shutil
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from backend import fabric_api_v2 as api


class DonorWalletFlowTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        root = Path(self.tempdir.name)
        self.accounts = root / "donor_accounts.csv"
        self.transactions = root / "donor_transactions.csv"
        self.donations = root / "donations_fabric.csv"
        shutil.copyfile(Path(__file__).resolve().parents[1] / "data" / "donor_accounts.csv", self.accounts)
        pd.DataFrame(columns=[
            "Transaction_ID", "Donation_ID", "Donor_ID", "Platform_ID",
            "Account_Number", "Amount_BDT", "Balance_Before_BDT",
            "Balance_After_BDT", "RegionID", "Status", "Created_At", "Fabric_Tx",
        ]).to_csv(self.transactions, index=False)
        pd.DataFrame(columns=[
            "Donation_ID", "Public_ID", "RegionID", "Payment_Method",
            "Payment_Method_Code", "Amount_BDT", "Status", "TxHash",
            "Masked_Mobile", "Donor_Name", "Gateway_Status", "Timestamp", "Blockchain",
        ]).to_csv(self.donations, index=False)

        self.originals = {
            "DONOR_ACCOUNTS_CSV": api.DONOR_ACCOUNTS_CSV,
            "DONOR_TRANSACTIONS_CSV": api.DONOR_TRANSACTIONS_CSV,
            "DONATIONS_CSV": api.DONATIONS_CSV,
            "invoke": api.fabric_stats.invoke,
            "get_regions": api.fabric_stats.get_all_regions,
            "get_donations": api.fabric_stats.get_all_donations,
            "send_otp": api.send_donation_otp_free,
            "send_email": api.send_email_otp,
            "send_receipt": api.send_donation_receipt_free,
            "demo": api._DEMO_MODE,
            "bridge": api.ETHEREUM_BRIDGE_AVAILABLE,
        }
        api.DONOR_ACCOUNTS_CSV = self.accounts
        api.DONOR_TRANSACTIONS_CSV = self.transactions
        api.DONATIONS_CSV = self.donations
        api.send_donation_otp_free = lambda *_: {"status": "SIMULATED", "delivered": False}
        api.send_email_otp = lambda *_: {"status": "SENT_EMAIL", "delivered": True}
        api.send_donation_receipt_free = lambda *_: None
        api._DEMO_MODE = True
        api.ETHEREUM_BRIDGE_AVAILABLE = False
        api._otp_store.clear()
        api._RATE_LIMITS.clear()
        self.client = api.app.test_client()

    def tearDown(self):
        api.DONOR_ACCOUNTS_CSV = self.originals["DONOR_ACCOUNTS_CSV"]
        api.DONOR_TRANSACTIONS_CSV = self.originals["DONOR_TRANSACTIONS_CSV"]
        api.DONATIONS_CSV = self.originals["DONATIONS_CSV"]
        api.fabric_stats.invoke = self.originals["invoke"]
        api.fabric_stats.get_all_regions = self.originals["get_regions"]
        api.fabric_stats.get_all_donations = self.originals["get_donations"]
        api.send_donation_otp_free = self.originals["send_otp"]
        api.send_email_otp = self.originals["send_email"]
        api.send_donation_receipt_free = self.originals["send_receipt"]
        api._DEMO_MODE = self.originals["demo"]
        api.ETHEREUM_BRIDGE_AVAILABLE = self.originals["bridge"]
        self.tempdir.cleanup()

    def _request_otp(self, donor_id, method, amount):
        response = self.client.post("/api/send_payment_otp", json={
            "donor_id": donor_id,
            "payment_method": method,
            "amount_bdt": amount,
            "region_id": "",
            "email": "donor.test@gmail.com",
        })
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()["otp"]

    def test_profiles_have_different_account_sets_and_success_debits_balance(self):
        profiles = self.client.get("/api/donor-profiles").get_json()
        counts = {profile["donorID"]: len(profile["accounts"]) for profile in profiles}
        self.assertEqual(counts["DNR-001"], 1)
        self.assertEqual(counts["DNR-008"], 4)
        self.assertNotIn("email", profiles[0])

        otp = self._request_otp("DNR-001", "bkash", 1000)
        api.fabric_stats.invoke = lambda *_: (True, "FABRIC-TEST-TX")
        response = self.client.post("/api/simulated_donation", json={
            "donor_id": "DNR-001", "payment_method": "bkash",
            "amount_bdt": 1000, "region_id": "", "otp": otp,
        })
        body = response.get_json()
        self.assertEqual(response.status_code, 200, body)
        self.assertEqual(body["Balance_Before_BDT"], 25000)
        self.assertEqual(body["Remaining_Balance_BDT"], 24000)
        accounts = pd.read_csv(self.accounts)
        balance = accounts.loc[
            (accounts.Donor_ID == "DNR-001") & (accounts.Platform_ID == "bkash"),
            "Current_Balance_BDT",
        ].iloc[0]
        self.assertEqual(balance, 24000)

    def test_fabric_failure_restores_reserved_balance(self):
        otp = self._request_otp("DNR-004", "rocket", 500)
        api.fabric_stats.invoke = lambda *_: (False, "rejected for test")
        response = self.client.post("/api/simulated_donation", json={
            "donor_id": "DNR-004", "payment_method": "rocket",
            "amount_bdt": 500, "region_id": "", "otp": otp,
        })
        self.assertEqual(response.status_code, 500)
        accounts = pd.read_csv(self.accounts)
        balance = accounts.loc[
            (accounts.Donor_ID == "DNR-004") & (accounts.Platform_ID == "rocket"),
            "Current_Balance_BDT",
        ].iloc[0]
        self.assertEqual(balance, 22000)
        transactions = pd.read_csv(self.transactions)
        self.assertEqual(transactions.iloc[-1].Status, "REVERSED")

    def test_real_mode_refuses_otp_when_email_delivery_fails(self):
        api._DEMO_MODE = False
        api.send_email_otp = lambda *_: {
            "status": "EMAIL_NOT_CONFIGURED",
            "delivered": False,
            "reason": "Gmail sender or Google App Password is missing",
        }
        response = self.client.post("/api/send_payment_otp", json={
            "donor_id": "DNR-001",
            "payment_method": "bkash",
            "amount_bdt": 10,
            "region_id": "NETROKONA",
            "email": "donor.test@gmail.com",
        })
        body = response.get_json()
        self.assertEqual(response.status_code, 503, body)
        self.assertEqual(body["code"], "EMAIL_NOT_CONFIGURED")
        self.assertNotIn("otp", body)
        self.assertNotIn("DNR-001", api._otp_store)

    def test_campaign_reconciles_confirmed_audit_while_fabric_is_offline(self):
        pd.DataFrame([{
            "Donation_ID": "BRD-2026-0099", "Public_ID": "ANON-0099",
            "RegionID": "NETROKONA", "Payment_Method": "bKash Simulation",
            "Payment_Method_Code": 1, "Amount_BDT": 10, "Status": "CONFIRMED",
            "TxHash": "FABRIC-TEST-TX", "Masked_Mobile": "013****0006",
            "Donor_Name": "Imran Hossain", "Gateway_Status": "OTP_VERIFIED",
            "Timestamp": "2026-09-25 13:07:02", "Blockchain": "hyperledger-fabric",
        }]).to_csv(self.donations, index=False)
        api.fabric_stats.get_all_regions = lambda: []
        api.fabric_stats.get_all_donations = lambda: []

        response = self.client.get("/api/campaigns")
        self.assertEqual(response.status_code, 200, response.get_json())
        campaigns = response.get_json()["active"]
        netrokona = next(item for item in campaigns if item["regionID"] == "NETROKONA")
        self.assertEqual(netrokona["collectedBDT"], 10)
        self.assertEqual(netrokona["donationCount"], 1)
        self.assertEqual(netrokona["events"][0]["donationID"], "BRD-2026-0099")


if __name__ == "__main__":
    unittest.main()
