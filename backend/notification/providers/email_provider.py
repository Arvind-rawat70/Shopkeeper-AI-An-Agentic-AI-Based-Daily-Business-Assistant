import os
import smtplib
import ssl
from email.message import EmailMessage
from dotenv import load_dotenv

load_dotenv()


class EmailProvider:
    def __init__(self):
        self.sender = os.getenv("EMAIL_SENDER", "").strip().strip('"').strip("'")
        self.password = os.getenv("EMAIL_PASSWORD", "").strip().strip('"').strip("'").replace(" ", "")
        self.host = os.getenv("EMAIL_HOST", "smtp.gmail.com").strip()

        ssl_port = os.getenv("EMAIL_PORT_SSL")
        use_ssl = os.getenv("EMAIL_USE_SSL", "false").strip().lower() in ("1", "true", "yes")
        self.port = int(ssl_port or os.getenv("EMAIL_PORT", "587"))
        self.use_ssl = use_ssl or self.port == 465

    def sendEmail(self, recipient, subject, message):
        return self.send_email(recipient, subject, message)

    def send_email(self, recipient, subject, message):
        if not self.sender or not self.password:
            raise ValueError("Email configuration is missing")

        email = EmailMessage()
        email["Subject"] = subject
        email["From"] = self.sender
        email["To"] = recipient.strip()
        email.set_content(message)

        try:
            if self.use_ssl:
                server = smtplib.SMTP_SSL(
                    self.host,
                    self.port,
                    timeout=30,
                    context=ssl.create_default_context(),
                )
            else:
                server = smtplib.SMTP(self.host, self.port, timeout=30)

            with server:
                if not self.use_ssl:
                    server.starttls(context=ssl.create_default_context())
                server.login(self.sender, self.password)
                server.send_message(email)
        except smtplib.SMTPAuthenticationError as exc:
            raise RuntimeError(
                "SMTP authentication failed. Use a Gmail App Password with 2-Step Verification enabled."
            ) from exc
        except smtplib.SMTPServerDisconnected as exc:
            raise RuntimeError(
                "SMTP server disconnected during authentication. Check Gmail App Password and account security settings."
            ) from exc

        return True
