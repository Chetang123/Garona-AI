def get_recent_context(conn, user_id, conversation_id, limit=8):
    """
    Retrieve recent messages from a conversation owned by this user.
    Messages are returned in chronological order.
    """

    if not user_id or not conversation_id:
        return []

    try:
        limit = max(1, min(int(limit), 20))
    except (TypeError, ValueError):
        limit = 8

    rows = conn.execute(
        """
        SELECT m.role, m.content
        FROM messages AS m
        JOIN conversations AS c
            ON c.id = m.conversation_id
        WHERE c.id = ?
          AND c.user_id = ?
          AND m.user_id = ?
        ORDER BY m.id DESC
        LIMIT ?
        """,
        (conversation_id, user_id, user_id, limit)
    ).fetchall()

    messages = [
        {
            "role": row["role"],
            "content": row["content"]
        }
        for row in reversed(rows)
    ]

    return messages
