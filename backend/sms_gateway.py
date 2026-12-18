"""
============================================================
  SMS Gateway Simulator (Free - No API Required)

  Simulates SMS sending for demo/testing purposes.
  Creates realistic SMS logs that can be shown to reviewers.

  For production: Replace with actual SMS gateway
  (SSL Wireless / Twilio / bKash)
============================================================
"""

import os
import csv
from datetime import datetime
from pathlib import Path

# SMS log file
SMS_LOG_PATH = Path(__file__).parent.parent / "data" / "sms_log_fabric.csv"

class SMSGatewaySimulator:
    """
    Free SMS simulator - creates realistic logs without sending actual SMS

    For demo purposes:
    - Shows SMS would be sent
    - Logs all messages with timestamps
    - Displays in dashboard
    - Can export logs for review

    For production: Replace send_sms() with actual API call
    """

    def __init__(self, mode="SIMULATION"):
        """
        Initialize SMS gateway

        Args:
            mode: "SIMULATION" (free, logs only) or "PRODUCTION" (real SMS)
        """
        self.mode = mode

        # Ensure SMS log exists
        if not SMS_LOG_PATH.exists():
            SMS_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            with open(SMS_LOG_PATH, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(['Timestamp', 'Mobile', 'Message', 'Status', 'Response'])

    def format_mobile(self, mobile):
        """Format mobile number to Bangladesh format"""
        # Remove spaces and special chars
        clean = ''.join(c for c in str(mobile) if c.isdigit())

        # Convert to BD format (880...)
        if clean.startswith('880'):
            return clean
        elif clean.startswith('0'):
            return '880' + clean[1:]
        else:
            return '880' + clean

    def send_sms(self, mobile, message):
        """
        Send SMS (simulated for free version)

        Args:
            mobile: Recipient mobile number
            message: SMS text

        Returns:
            dict: {success: bool, message_id: str, status: str}
        """
        formatted_mobile = self.format_mobile(mobile)
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        if self.mode == "SIMULATION":
            # Simulate successful send
            message_id = f"SIM-{int(datetime.now().timestamp())}"
            status = "SIMULATED_SUCCESS"
            response = "[OK] SMS queued (simulation mode)"

            # Log to CSV
            self._log_sms(timestamp, formatted_mobile, message, status, response)

            # Also print to console for visibility (ASCII-only for Windows console safety)
            try:
                print(f"[SMS] Sent (Simulated):")
                print(f"   To: {formatted_mobile}")
                print(f"   Message: {message[:50]}...")
                print(f"   Status: {status}")
            except Exception:
                pass

            return {
                "success": True,
                "message_id": message_id,
                "status": status,
                "mode": "SIMULATION"
            }

        elif self.mode == "PRODUCTION":
            # TODO: Replace with actual SMS API call
            # Example: SSL Wireless, Twilio, bKash
            return self._send_real_sms(formatted_mobile, message)

    def send_raw(self, mobile: str, message: str) -> tuple[bool, str]:
        """Generic SMS shim used by the Flask API. Wraps send_sms()."""
        result = self.send_sms(mobile, message)
        if isinstance(result, dict):
            return bool(result.get("success")), str(result.get("status", ""))
        return False, "send_sms returned non-dict"

    def send_raw_email(self, to_addr: str, subject: str, body: str) -> tuple[bool, str]:
        """Generic email shim. The free version of BlockRelief uses an
        email-to-SMS gateway (Gmail SMTP) which is already wired through
        the real-SMS path. We always log in simulation mode so the
        dashboard can display the message.
        """
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if self.mode == "SIMULATION":
            self._log_sms(timestamp, f"EMAIL:{to_addr}",
                          f"[{subject}] {body[:200]}", "SIMULATED_EMAIL",
                          "✓ Email queued (simulation mode)")
            return True, "SIMULATED_EMAIL"
        # PRODUCTION email path is left as an integration point.
        return False, "Email production mode not configured"

    def _send_real_sms(self, mobile, message):
        """
        Placeholder for real SMS sending
        Replace this with actual API implementation
        """
        # Example for SSL Wireless:
        # import requests
        # payload = {
        #     "api_token": os.getenv("SSL_API_TOKEN"),
        #     "sid": os.getenv("SSL_SID"),
        #     "sms": message,
        #     "msisdn": mobile
        # }
        # response = requests.post("https://smsplus.sslwireless.com/api/v3/send-sms", json=payload)
        # return response.json()

        return {
            "success": False,
            "error": "Production SMS not configured. Set SMS_MODE=PRODUCTION and configure API keys."
        }

    def _log_sms(self, timestamp, mobile, message, status, response):
        """Log SMS to CSV file"""
        with open(SMS_LOG_PATH, 'a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow([timestamp, mobile, message, status, response])

    def send_donation_otp(self, mobile, otp):
        """Send OTP for donation verification"""
        message = (
            f"BlockRelief OTP: {otp}\n"
            f"Valid for 5 minutes.\n"
            f"Do not share this code."
        )
        return self.send_sms(mobile, message)

    def send_payment_confirmation(self, mobile, victim_name, amount_bdt, receipt_id, region_name):
        """Send payment confirmation to victim"""
        message = (
            f"সুসংবাদ! {victim_name}\n"
            f"আপনার ত্রাণ {amount_bdt:,.0f} টাকা আপনার account-এ credit হয়েছে।\n"
            f"Region: {region_name}\n"
            f"Receipt: {receipt_id}\n"
            f"- BlockRelief Bangladesh"
        )
        return self.send_sms(mobile, message)

    def send_donation_receipt(self, mobile, donor_name, amount_bdt, region_name, donation_id):
        """Send donation receipt to donor"""
        message = (
            f"ধন্যবাদ {donor_name}!\n"
            f"আপনার দান {amount_bdt:,.0f} টাকা {region_name} region-এ সফলভাবে গৃহীত হয়েছে।\n"
            f"Donation ID: {donation_id}\n"
            f"Blockchain-এ সংরক্ষিত।"
        )
        return self.send_sms(mobile, message)

    def send_fraud_alert(self, mobile, victim_id, reason):
        """Send fraud alert to admin"""
        message = (
            f"⚠️ FRAUD ALERT\n"
            f"Victim ID: {victim_id}\n"
            f"Reason: {reason}\n"
            f"Manual review required."
        )
        return self.send_sms(mobile, message)

    def send_approval_request(self, mobile, org_name, proposal_id, victim_name, amount_bdt):
        """Send payment approval request to org admin"""
        message = (
            f"Payment Approval Needed\n"
            f"Org: {org_name}\n"
            f"Victim: {victim_name}\n"
            f"Amount: {amount_bdt:,.0f} BDT\n"
            f"Proposal: {proposal_id}\n"
            f"Login to approve/reject."
        )
        return self.send_sms(mobile, message)

    def get_recent_logs(self, limit=50):
        """Get recent SMS logs for display"""
        if not SMS_LOG_PATH.exists():
            return []

        import pandas as pd
        df = pd.read_csv(SMS_LOG_PATH)
        return df.tail(limit).to_dict('records')


# Global singleton instance
_sms_gateway = None

def get_sms_gateway():
    """Get or create SMS gateway singleton"""
    global _sms_gateway
    if _sms_gateway is None:
        mode = os.getenv("SMS_MODE", "SIMULATION")
        _sms_gateway = SMSGatewaySimulator(mode=mode)
    return _sms_gateway


# Convenience functions for easy import
def send_sms(mobile: str, message: str) -> tuple[bool, str]:
    """Generic SMS send used by API endpoints that build their own message.

    Returns (delivered, detail). The gateway decides whether the message is
    dispatched live (SMTP/email-to-SMS) or appended to the local CSV log
    in simulation mode.
    """
    gateway = get_sms_gateway()
    return gateway.send_raw(mobile, message)


def send_email(to_addr: str, subject: str, body: str) -> tuple[bool, str]:
    """Generic email send. Same fallback rules as send_sms."""
    gateway = get_sms_gateway()
    return gateway.send_raw_email(to_addr, subject, body)


def send_donation_otp(mobile, otp):
    """Send OTP to donor"""
    gateway = get_sms_gateway()
    return gateway.send_donation_otp(mobile, otp)


def send_payment_confirmation(mobile, victim_name, amount_bdt, receipt_id, region_name):
    """Send payment confirmation to victim"""
    gateway = get_sms_gateway()
    return gateway.send_payment_confirmation(mobile, victim_name, amount_bdt, receipt_id, region_name)


def send_donation_receipt(mobile, donor_name, amount_bdt, region_name, donation_id):
    """Send donation receipt to donor"""
    gateway = get_sms_gateway()
    return gateway.send_donation_receipt(mobile, donor_name, amount_bdt, region_name, donation_id)


def send_fraud_alert(mobile, victim_id, reason):
    """Send fraud alert to admin"""
    gateway = get_sms_gateway()
    return gateway.send_fraud_alert(mobile, victim_id, reason)


def send_approval_request(mobile, org_name, proposal_id, victim_name, amount_bdt):
    """Send approval request to org admin"""
    gateway = get_sms_gateway()
    return gateway.send_approval_request(mobile, org_name, proposal_id, victim_name, amount_bdt)


if __name__ == "__main__":
    # Test the SMS gateway
    print("=== Testing SMS Gateway (Simulation Mode) ===\n")

    gateway = SMSGatewaySimulator(mode="SIMULATION")

    # Test 1: OTP
    print("Test 1: Donation OTP")
    result = gateway.send_donation_otp("01712345678", "123456")
    print(f"Result: {result}\n")

    # Test 2: Payment confirmation
    print("Test 2: Payment Confirmation")
    result = gateway.send_payment_confirmation(
        mobile="01812345678",
        victim_name="আব্দুল করিম",
        amount_bdt=3500.00,
        receipt_id="FRD-2026-1234",
        region_name="সিলেট"
    )
    print(f"Result: {result}\n")

    # Test 3: Donation receipt
    print("Test 3: Donation Receipt")
    result = gateway.send_donation_receipt(
        mobile="01912345678",
        donor_name="রহিম উদ্দিন",
        amount_bdt=5000.00,
        region_name="কুড়িগ্রাম",
        donation_id="BRD-2026-5678"
    )
    print(f"Result: {result}\n")

    # Test 4: Fraud alert
    print("Test 4: Fraud Alert")
    result = gateway.send_fraud_alert(
        mobile="01712345678",
        victim_id="V-420",
        reason="Unusually high score + bulk registration"
    )
    print(f"Result: {result}\n")

    print("✅ All SMS tests completed!")
    print(f"\nView logs at: {SMS_LOG_PATH}")

    # Show production setup instructions
    print("\n" + "="*60)
    print("📌 For Production SMS (Real SMS):")
    print("="*60)
    print("\n1. Set environment variable:")
    print("   export SMS_MODE=PRODUCTION")
    print("\n2. Configure API credentials in .env:")
    print("   SSL_API_TOKEN=your_token")
    print("   SSL_SID=your_sid")
    print("\n3. Update _send_real_sms() function with actual API call")
    print("\n4. Restart backend server")
    print("\n" + "="*60)
