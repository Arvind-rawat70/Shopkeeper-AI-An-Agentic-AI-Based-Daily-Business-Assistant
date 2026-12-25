from notification.notifcation_service import NotificationService
from notification.notification_perference import NotificationPreference

from notification.channels.email_notifcation import EmailNotification
from notification.channels.sms_notification import SMSNotification

from notification.providers.email_provider import EmailProvider
from notification.providers.sms_provider import SMS_provider

from worker.notification_queue import NotificationQueue


# Create providers
email_provider = EmailProvider()
sms_provider = SMS_provider(api_key=None)


# Create notification channels
email_channel = EmailNotification(email_provider)
sms_channel = SMSNotification(sms_provider)


# Register channels
channels = {
    "email": email_channel,
    "sms": sms_channel,
}


# Example preferences.
# Replace this dictionary with your MySQL-backed preferences later.
preferences = {
    "owner@gmail.com": NotificationPreference(
        user_id=101,
        enabled_channels=["email"],
    )
}


# Create queue
notification_queue = NotificationQueue()


def build_notification_service():

    return NotificationService(
        channels=channels,
        notification_queue=notification_queue,
        preference_repository=preferences,
    )