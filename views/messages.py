"""Shared Inbox (Messages & Notifications) + AI Advisor for students, tutors, and admins."""
import streamlit as st

import advisor_bot
import messaging


def inbox_page(user: dict):
    uid = int(user["id"])

    if "inbox_view" not in st.session_state:
        st.session_state["inbox_view"] = "Messages"

    col_title, col_menu = st.columns([5, 1])
    with col_title:
        st.header(f"Inbox — {st.session_state['inbox_view']}")
    with col_menu:
        st.write("")
        with st.popover("Menu", use_container_width=True):
            for option in ["Messages", "Notifications", "AI Advisor"]:
                btn_type = "primary" if st.session_state["inbox_view"] == option else "secondary"
                if st.button(option, key=f"nav_tab_{option}", use_container_width=True, type=btn_type):
                    st.session_state["inbox_view"] = option
                    st.rerun()

    active_view = st.session_state["inbox_view"]

    if active_view == "Messages":
        left, right = st.columns([1.2, 2.5], gap="medium")

        with left:
            c_new_dm, c_new_grp = st.columns(2)
            with c_new_dm:
                new_dm_exp = st.popover("New chat", use_container_width=True)
            with c_new_grp:
                new_grp_exp = st.popover("New group", use_container_width=True)

            with new_dm_exp:
                role_filter = st.selectbox(
                    "Role",
                    ["all", "student", "tutor", "admin"],
                    key="msg_role_filter",
                )
                search = st.text_input("Search user", key="msg_search")
                contacts = messaging.list_contacts(uid, role_filter=role_filter, query=search)
                if contacts:
                    labels = {f"{c['name']} ({c['role']})": int(c["id"]) for c in contacts}
                    selected = st.selectbox("Recipient", list(labels.keys()), key="msg_recipient")
                    if st.button("Start chat", key="btn_open_dm", type="primary", use_container_width=True):
                        cid = messaging.get_or_create_dm(uid, labels[selected])
                        st.session_state["active_conv_id"] = cid
                        st.rerun()
                else:
                    st.caption("No matching users.")

            with new_grp_exp:
                room_title = st.text_input("Group name", key="group_title")
                all_others = messaging.list_contacts(uid)
                other_map = {f"{c['name']} ({c['role']})": int(c["id"]) for c in all_others}
                chosen = st.multiselect("Members", list(other_map.keys()), key="group_members")
                if st.button("Create group", key="btn_create_room", type="primary", use_container_width=True):
                    if room_title.strip():
                        cid = messaging.create_group_room(
                            uid,
                            room_title.strip(),
                            [other_map[k] for k in chosen],
                        )
                        st.session_state["active_conv_id"] = cid
                        st.rerun()

            st.divider()
            st.caption("CHATS")
            convs = messaging.list_conversations(uid)
            active_id = st.session_state.get("active_conv_id")

            if not convs:
                st.caption("No conversations yet. Click New chat to start.")
            else:
                # Auto-select the most recent conversation if none is active
                if not active_id:
                    active_id = int(convs[0]["id"])
                    st.session_state["active_conv_id"] = active_id

                for c in convs:
                    cid = int(c["id"])
                    is_active = active_id is not None and int(active_id) == cid
                    unread = f" ({c['unread_count']})" if c["unread_count"] else ""
                    label = f"{c['display_title']}{unread}"
                    if st.button(
                        label,
                        key=f"conv_{cid}",
                        use_container_width=True,
                        type="primary" if is_active else "secondary",
                    ):
                        st.session_state["active_conv_id"] = cid
                        messaging.mark_conversation_read(cid, uid)
                        st.rerun()
                    if c["last_body"]:
                        preview = c["last_body"][:45] + ("..." if len(c["last_body"]) > 45 else "")
                        st.caption(preview)

        with right:
            active_id = st.session_state.get("active_conv_id")
            if not active_id:
                st.info("Select a chat on the left or click New chat to start a conversation.")
            else:
                active_conv = next((c for c in convs if int(c["id"]) == int(active_id)), None)
                header_title = active_conv["display_title"] if active_conv else f"Chat #{active_id}"

                messaging.mark_conversation_read(int(active_id), uid)
                msgs = messaging.get_messages(int(active_id))

                with st.container(border=True):
                    st.markdown(f"### {header_title}")

                chat_box = st.container(height=420, border=True)
                with chat_box:
                    if not msgs:
                        st.caption("No messages yet. Say hello below.")
                    for m in msgs:
                        is_self = int(m["sender_id"]) == uid
                        with st.chat_message("user" if is_self else "assistant"):
                            st.write(m["body"])
                            st.caption(f"{m['sender_name']} · {m['created_at']}")

                body = st.chat_input(f"Message {header_title}...")
                if body and body.strip():
                    messaging.send_message(int(active_id), uid, user["name"], body.strip())
                    st.rerun()

    elif active_view == "Notifications":
        _, c_top_r = st.columns([3, 1])
        with c_top_r:
            if st.button("Mark all read", use_container_width=True):
                messaging.mark_all_notifications_read(uid)
                st.rerun()

        notes = messaging.list_notifications(uid)
        if not notes:
            st.info("No notifications yet.")
        for n in notes:
            status = "[Unread] " if not n["is_read"] else ""
            with st.container(border=True):
                st.markdown(f"**{status}{n['title']}** · {n['kind']} · {n['created_at']}")
                st.write(n["body"])
                if n["ref_conversation_id"]:
                    if st.button("Open thread", key=f"open_thread_{n['id']}"):
                        st.session_state["active_conv_id"] = int(n["ref_conversation_id"])
                        st.session_state["inbox_view"] = "Messages"
                        st.rerun()

    elif active_view == "AI Advisor":
        cfg = advisor_bot.get_api_config()
        status_label = (
            f"Advisor status: {cfg['provider']} · {cfg['model']}"
            if cfg["has_key"]
            else "Advisor status: offline fallback mode"
        )
        col_stat, col_clr = st.columns([5, 1])
        with col_stat:
            st.caption(status_label)
        with col_clr:
            if st.button("Clear chat", use_container_width=True):
                advisor_bot.clear_history(uid)
                st.rerun()

        history = advisor_bot.get_history(uid)
        box = st.container(height=420, border=True)
        with box:
            if not history:
                st.caption("Ask a grammar, vocabulary, speaking, or study-planning question below.")
            for m in history:
                with st.chat_message(m["sender_role"]):
                    st.markdown(m["message_text"])

        q = st.chat_input("Ask AI Advisor...")
        if q and q.strip():
            with st.spinner("Contacting AI Advisor..."):
                try:
                    reply, source = advisor_bot.ask_advisor(user, q.strip())
                    st.rerun()
                except Exception as exc:
                    st.error(f"AI Advisor failed: {exc}")
