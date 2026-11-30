
import os
import json
import hashlib
import logging
from datetime import datetime, timedelta, timezone

import firebase_admin
from firebase_admin import credentials, firestore, messaging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s: %(message)s"
)


def initialize_firebase():
    raw_key = os.environ.get("FIREBASE_SERVICE_ACCOUNT")
    if not raw_key:
        raise RuntimeError("FIREBASE_SERVICE_ACCOUNT secret is missing")

    service_account = json.loads(raw_key)
    cred = credentials.Certificate(service_account)

    if not firebase_admin._apps:
        firebase_admin.initialize_app(cred)

    return firestore.client()


db = initialize_firebase()


def delivery_id(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def get_sender_name(sender_uid):
    profile = (
        db.collection("playerProfiles")
        .document(sender_uid)
        .get()
    )

    if profile.exists:
        name = profile.to_dict().get("name")
        if name:
            return str(name)

    return "NOVA CHAT"


def send_to_user(uid, title, body, event_id, page="notifications"):
    token_doc = db.collection("fcmTokens").document(uid).get()

    if not token_doc.exists:
        logging.info("No FCM token for user %s", uid)
        return False

    token = token_doc.to_dict().get("token")
    if not token:
        return False

    marker_id = delivery_id(event_id)
    marker = (
        db.collection("pushDelivery")
        .document(uid)
        .collection("items")
        .document(marker_id)
    )

    if marker.get().exists:
        return False

    message = messaging.Message(
        token=token,
        notification=messaging.Notification(
            title=str(title or "NOVA CHAMPIONS"),
            body=str(body or "عندك إشعار جديد")
        ),
        data={
            "title": str(title or "NOVA CHAMPIONS"),
            "body": str(body or "عندك إشعار جديد"),
            "page": str(page),
            "eventId": marker_id
        },
        android=messaging.AndroidConfig(priority="high")
    )

    try:
        messaging.send(message)
        marker.set({
            "eventId": event_id,
            "sentAt": firestore.SERVER_TIMESTAMP
        })
        logging.info("Push sent to %s", uid)
        return True

    except messaging.UnregisteredError:
        logging.warning("Expired FCM token for %s", uid)
        db.collection("fcmTokens").document(uid).delete()
        return False

    except Exception:
        logging.exception("Could not send push to %s", uid)
        return False


def send_announcements():
    logging.info("Checking announcements")

    notifications = db.collection_group("items").stream()

    for doc in notifications:
        parts = doc.reference.path.split("/")

        if len(parts) != 4 or parts[0] != "userNotifications":
            continue

        uid = parts[1]
        data = doc.to_dict() or {}

        if data.get("type") != "announcement":
            continue

        if data.get("read") is None:
            continue

        send_to_user(
            uid=uid,
            title=data.get("title", "NOVA CHAMPIONS"),
            body=data.get("body", ""),
            event_id="announcement_" + doc.id,
            page=data.get("page", "news")
        )


def send_chat_messages():
    logging.info("Checking chat messages")

    conversations = db.collection("conversations").stream()
    cutoff = datetime.now(timezone.utc) - timedelta(days=2)

    for conversation in conversations:
        conv = conversation.to_dict() or {}
        members = conv.get("members", [])
        unread = conv.get("unreadCounts", {})

        if not isinstance(members, list) or len(members) < 2:
            continue

        messages = (
            conversation.reference.collection("messages")
            .order_by("createdAt", direction=firestore.Query.DESCENDING)
            .limit(200)
            .stream()
        )

        for message_doc in messages:
            msg = message_doc.to_dict() or {}
            created = msg.get("createdAt")

            if created and hasattr(created, "timestamp"):
                if created < cutoff:
                    continue

            sender = msg.get("senderUid")
            body = msg.get("text", "")

            if not sender or not body:
                continue

            sender_name = get_sender_name(sender)

            for recipient in members:
                if recipient == sender:
                    continue

                if int(unread.get(recipient, 0) or 0) <= 0:
                    continue

                event_id = (
                    "chat_" + conversation.id + "_"
                    + message_doc.id + "_" + recipient
                )

                send_to_user(
                    uid=recipient,
                    title=sender_name,
                    body=str(body)[:180],
                    event_id=event_id,
                    page="chat"
                )


if __name__ == "__main__":
    logging.info("NOVA CHAMPIONS push sender started")
    send_announcements()
    send_chat_messages()
    logging.info("NOVA CHAMPIONS push sender finished")
