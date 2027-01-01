"""Shared messaging and notification helpers for students, tutors, and admins."""
import db
from utils import now_iso


def list_contacts(current_uid: int, role_filter: str = "all", query: str = ""):
    sql = """
        SELECT id, name, email, role
        FROM users
        WHERE id != ? AND COALESCE(is_active, 1) = 1
    """
    params = [current_uid]
    if role_filter in ("student", "tutor", "admin"):
        sql += " AND role = ?"
        params.append(role_filter)
    if query.strip():
        sql += " AND (LOWER(name) LIKE ? OR LOWER(email) LIKE ?)"
        like = f"%{query.strip().lower()}%"
        params.extend([like, like])
    sql += " ORDER BY role, name"
    return db.fetch_all(sql, tuple(params))


def get_or_create_dm(uid_a: int, uid_b: int) -> int:
    row = db.fetch_one(
        """
        SELECT c.id
        FROM conversations c
        JOIN conversation_members m1 ON c.id = m1.conversation_id AND m1.user_id = ?
        JOIN conversation_members m2 ON c.id = m2.conversation_id AND m2.user_id = ?
        WHERE c.is_group = 0
          AND (SELECT COUNT(*) FROM conversation_members WHERE conversation_id = c.id) = 2
        LIMIT 1
        """,
        (uid_a, uid_b),
    )
    if row:
        return int(row["id"])

    ts = now_iso()
    with db.session() as c:
        cur = c.execute(
            "INSERT INTO conversations(title, is_group, created_by, created_at) VALUES(NULL, 0, ?, ?)",
            (uid_a, ts),
        )
        cid = cur.lastrowid
        c.execute(
            "INSERT INTO conversation_members(conversation_id, user_id) VALUES(?, ?)",
            (cid, uid_a),
        )
        c.execute(
            "INSERT INTO conversation_members(conversation_id, user_id) VALUES(?, ?)",
            (cid, uid_b),
        )
    return int(cid)


def create_group_room(creator_id: int, title: str, member_ids: list[int]) -> int:
    ts = now_iso()
    members = {int(creator_id)} | {int(m) for m in (member_ids or [])}
    with db.session() as c:
        cur = c.execute(
            "INSERT INTO conversations(title, is_group, created_by, created_at) VALUES(?, 1, ?, ?)",
            (title.strip(), creator_id, ts),
        )
        cid = cur.lastrowid
        for uid in members:
            c.execute(
                "INSERT OR IGNORE INTO conversation_members(conversation_id, user_id) VALUES(?, ?)",
                (cid, uid),
            )
    return int(cid)


def create_notification(
    recipient_id: int,
    title: str,
    body: str,
    kind: str = "system",
    actor_id=None,
    ref_conversation_id=None,
):
    with db.session() as c:
        c.execute(
            """
            INSERT INTO notifications(
                recipient_id, actor_id, kind, title, body, ref_conversation_id, is_read, created_at
            )
            VALUES(?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (recipient_id, actor_id, kind, title, body, ref_conversation_id, now_iso()),
        )


def send_message(conversation_id: int, sender_id: int, sender_name: str, body: str):
    clean = (body or "").strip()
    if not clean:
        return
    ts = now_iso()
    with db.session() as c:
        cur = c.execute(
            "INSERT INTO messages(conversation_id, sender_id, body, created_at) VALUES(?, ?, ?, ?)",
            (conversation_id, sender_id, clean, ts),
        )
        msg_id = cur.lastrowid
        c.execute(
            """
            UPDATE conversation_members
            SET last_read_message_id = ?
            WHERE conversation_id = ? AND user_id = ?
            """,
            (msg_id, conversation_id, sender_id),
        )
        recipients = c.execute(
            "SELECT user_id FROM conversation_members WHERE conversation_id = ? AND user_id != ?",
            (conversation_id, sender_id),
        ).fetchall()
        preview = clean if len(clean) <= 100 else clean[:97] + "..."
        for r in recipients:
            c.execute(
                """
                INSERT INTO notifications(
                    recipient_id, actor_id, kind, title, body, ref_conversation_id, is_read, created_at
                )
                VALUES(?, ?, 'message', ?, ?, ?, 0, ?)
                """,
                (
                    r["user_id"],
                    sender_id,
                    f"New message from {sender_name}",
                    preview,
                    conversation_id,
                    ts,
                ),
            )


def list_conversations(uid: int):
    rows = db.fetch_all(
        """
        SELECT
            c.id,
            c.title,
            c.is_group,
            m.last_read_message_id,
            (SELECT body FROM messages WHERE conversation_id = c.id ORDER BY id DESC LIMIT 1) AS last_body,
            (SELECT created_at FROM messages WHERE conversation_id = c.id ORDER BY id DESC LIMIT 1) AS last_at,
            (
                SELECT COUNT(*) FROM messages msg
                WHERE msg.conversation_id = c.id
                  AND msg.sender_id != ?
                  AND msg.id > m.last_read_message_id
            ) AS unread_count
        FROM conversations c
        JOIN conversation_members m ON c.id = m.conversation_id
        WHERE m.user_id = ?
        ORDER BY COALESCE(last_at, c.created_at) DESC
        """,
        (uid, uid),
    )
    for row in rows:
        if row["title"]:
            row["display_title"] = row["title"]
        else:
            peers = db.fetch_all(
                """
                SELECT u.name, u.role
                FROM conversation_members cm
                JOIN users u ON cm.user_id = u.id
                WHERE cm.conversation_id = ? AND cm.user_id != ?
                """,
                (row["id"], uid),
            )
            row["display_title"] = (
                ", ".join(f"{p['name']} ({p['role']})" for p in peers)
                if peers
                else f"Chat #{row['id']}"
            )
    return rows


def get_messages(conversation_id: int, limit: int = 100):
    return db.fetch_all(
        """
        SELECT
            msg.id,
            msg.sender_id,
            u.name AS sender_name,
            u.role AS sender_role,
            msg.body,
            msg.created_at
        FROM messages msg
        JOIN users u ON msg.sender_id = u.id
        WHERE msg.conversation_id = ?
        ORDER BY msg.id ASC
        LIMIT ?
        """,
        (conversation_id, limit),
    )


def mark_conversation_read(conversation_id: int, uid: int):
    latest = db.fetch_one(
        "SELECT COALESCE(MAX(id), 0) AS max_id FROM messages WHERE conversation_id = ?",
        (conversation_id,),
    )
    max_id = int(latest["max_id"]) if latest else 0
    with db.session() as c:
        c.execute(
            """
            UPDATE conversation_members
            SET last_read_message_id = ?
            WHERE conversation_id = ? AND user_id = ?
            """,
            (max_id, conversation_id, uid),
        )
        c.execute(
            """
            UPDATE notifications
            SET is_read = 1
            WHERE recipient_id = ? AND ref_conversation_id = ? AND is_read = 0
            """,
            (uid, conversation_id),
        )


def unread_notification_count(uid: int) -> int:
    row = db.fetch_one(
        "SELECT COUNT(*) AS n FROM notifications WHERE recipient_id = ? AND is_read = 0",
        (uid,),
    )
    return int(row["n"]) if row else 0


def list_notifications(uid: int, limit: int = 50):
    return db.fetch_all(
        """
        SELECT id, kind, title, body, ref_conversation_id, is_read, created_at
        FROM notifications
        WHERE recipient_id = ?
        ORDER BY id DESC
        LIMIT ?
        """,
        (uid, limit),
    )


def mark_all_notifications_read(uid: int):
    with db.session() as c:
        c.execute(
            "UPDATE notifications SET is_read = 1 WHERE recipient_id = ? AND is_read = 0",
            (uid,),
        )
