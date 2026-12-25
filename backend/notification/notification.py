from dataclasses import dataclass


@dataclass
class Notification:
    recipient: str
    subject: str
    message: str
    type: str

    def to_dict(self):
        return {
            "recipient": self.recipient,
            "subject": self.subject,
            "message": self.message,
            "type": self.type,
        }