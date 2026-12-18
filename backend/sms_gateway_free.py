"""
============================================================
  FREE SMS Integration using SMTP Email-to-SMS Gateway

  Most mobile carriers support email-to-SMS forwarding.
  This is completely FREE and requires no API key!

  Example: 01712345678@sms.bd.com → SMS to 01712345678
============================================================
"""

import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import os

# Bangladesh Mobile Operator Email Gateways
OPERATOR_GATEWAYS = {
    'grameenphone': '{number}@sms.grameenphone.com',
    'robi': '{number}@sms.robimobile.com.bd',
    'banglalink': '{number}@sms.banglalink.net',
    'teletalk': '{number}@sms.teletalk.com.bd',
    'airtel': '{number}@sms.bd.airtel.com',
}

# Free SMTP servers (no API key needed)
SMTP_SERVERS = {
    'gmail': {
        'host': 'smtp.gmail.com',
        'port': 587,
        'example': 'your_email@gmail.com'
    },
    'outlook': {
        'host': 'smtp-mail.outlook.com',
        'port': 587,
        'example': 'your_email@outlook.com'
    },
    'yahoo': {
        'host': 'smtp.mail.yahoo.com',
        'port': 587,
        'example': 'your_email@yahoo.com'
    }
}


def detect_operator(mobile_number):
    """
    Detect mobile operator from number prefix

    Bangladesh mobile number patterns:
    - Grameenphone: 017, 013
    - Robi: 018
    - Banglalink: 019, 014
    - Teletalk: 015
    - Airtel: 016
    """
    mobile = str(mobile_number).replace('+88', '').replace('88', '')

    if mobile.startswith('017') or mobile.startswith('013'):
        return 'grameenphone'
    elif mobile.startswith('018'):
        return 'robi'
    elif mobile.startswith('019') or mobile.startswith('014'):
        return 'banglalink'
    elif mobile.startswith('015'):
        return 'teletalk'
    elif mobile.startswith('016'):
        return 'airtel'
    else:
        return 'grameenphone'  # default


def send_sms_via_email(mobile_number, message, sender_email=None, sender_password=None):
    """
    Send SMS via Email-to-SMS gateway (FREE!)

    Setup:
    1. Create a Gmail account (e.g., blockrelief.bd@gmail.com)
    2. Enable "App Passwords" in Google Account settings
    3. Use that app password (not your regular password)

    Args:
        mobile_number: Bangladesh mobile number (e.g., 01712345678)
        message: SMS text (max 160 characters recommended)
        sender_email: Your Gmail address
        sender_password: Gmail App Password

    Returns:
        bool: True if sent successfully
    """
    # Load from environment if not provided
    sender_email = sender_email or os.getenv('SMS_SENDER_EMAIL', 'blockrelief.bd@gmail.com')
    sender_password = sender_password or os.getenv('SMS_SENDER_PASSWORD')

    if not sender_password:
        print("❌ SMS_SENDER_PASSWORD not set")
        print("Setup Guide:")
        print("1. Go to: https://myaccount.google.com/apppasswords")
        print("2. Generate 'App Password' for 'Mail'")
        print("3. Set environment variable: SMS_SENDER_PASSWORD=your_app_password")
        return False

    # Detect operator and construct SMS email
    operator = detect_operator(mobile_number)
    gateway_template = OPERATOR_GATEWAYS.get(operator, OPERATOR_GATEWAYS['grameenphone'])

    # Clean mobile number (remove +88, 88, spaces)
    clean_number = str(mobile_number).replace('+88', '').replace('88', '').replace(' ', '').replace('-', '')
    sms_email = gateway_template.format(number=clean_number)

    try:
        # Create message
        msg = MIMEMultipart()
        msg['From'] = sender_email
        msg['To'] = sms_email
        msg['Subject'] = ''  # Leave empty for SMS

        # SMS text (keep it short!)
        body = message[:160]  # Limit to 160 chars
        msg.attach(MIMEText(body, 'plain'))

        # Send via Gmail SMTP
        server = smtplib.SMTP(SMTP_SERVERS['gmail']['host'], SMTP_SERVERS['gmail']['port'])
        server.starttls()
        server.login(sender_email, sender_password)

        text = msg.as_string()
        server.sendmail(sender_email, sms_email, text)
        server.quit()

        print(f"✅ SMS sent to {mobile_number} via {operator}")
        return True

    except Exception as e:
        print(f"❌ SMS sending failed: {e}")
        return False


def send_donation_otp(mobile_number, otp):
    """Send OTP via email-to-SMS gateway"""
    message = f"BlockRelief OTP: {otp}. Valid for 5 minutes. Do not share."
    return send_sms_via_email(mobile_number, message)


def send_payment_confirmation(mobile_number, amount_bdt, receipt_id):
    """Send payment confirmation via email-to-SMS gateway"""
    message = f"BlockRelief: {amount_bdt} BDT credited. Receipt: {receipt_id}"
    return send_sms_via_email(mobile_number, message)


def test_sms_gateway():
    """Test the SMS gateway with a sample message"""
    print("=== Testing FREE SMS Gateway ===\n")

    # Check if configured
    sender_email = os.getenv('SMS_SENDER_EMAIL')
    sender_password = os.getenv('SMS_SENDER_PASSWORD')

    if not sender_email or not sender_password:
        print("⚠️  SMS Gateway not configured!")
        print("\nSetup Instructions:")
        print("1. Create a Gmail account (e.g., blockrelief.bd@gmail.com)")
        print("2. Enable 2-factor authentication")
        print("3. Generate App Password:")
        print("   https://myaccount.google.com/apppasswords")
        print("4. Set environment variables:")
        print(f"   export SMS_SENDER_EMAIL=your_email@gmail.com")
        print(f"   export SMS_SENDER_PASSWORD=your_16_char_app_password")
        return

    # Test with dummy number
    test_number = "01712345678"  # Replace with your actual number for testing
    test_message = "BlockRelief Test: SMS gateway is working!"

    print(f"Sender: {sender_email}")
    print(f"Test Number: {test_number}")
    print(f"Operator: {detect_operator(test_number)}")
    print(f"Message: {test_message}\n")

    result = send_sms_via_email(test_number, test_message)

    if result:
        print("\n✅ SMS gateway test successful!")
        print("Check your mobile for the test message.")
    else:
        print("\n❌ SMS gateway test failed!")
        print("Check your Gmail credentials and App Password.")


# Alternative: Use Termux SMS API (if running on Android device)
def send_sms_via_termux(mobile_number, message):
    """
    Send SMS using Termux:API (FREE, but requires Android device)

    Setup:
    1. Install Termux app
    2. Install Termux:API app
    3. Run: pkg install termux-api

    This is useful if you're running the backend on an Android device
    or tablet with SIM card.
    """
    import subprocess

    try:
        # Call termux-sms-send command
        result = subprocess.run(
            ['termux-sms-send', '-n', mobile_number, message],
            capture_output=True,
            text=True,
            timeout=10
        )

        if result.returncode == 0:
            print(f"✅ SMS sent to {mobile_number} via Termux")
            return True
        else:
            print(f"❌ Termux SMS failed: {result.stderr}")
            return False

    except FileNotFoundError:
        print("⚠️  Termux:API not installed")
        return False
    except Exception as e:
        print(f"❌ Termux SMS error: {e}")
        return False


if __name__ == "__main__":
    test_sms_gateway()
