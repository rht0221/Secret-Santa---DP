import hashlib
import random
import threading
from datetime import datetime, timezone

import streamlit as st

PARTICIPANTS = [
    "Ganesh",
    "Satish",
    "Zala",
    "Pallavi",
    "Sneha",
    "Adnan",
    "Divya",
    "Alicia",
    "Sarvesh",
    "Aniket",
    "Abhishek",
    "Vivek",
    "Rohit",
    "Rishit",
    "Kanav",
    "Mahesh",
    "Sanjiwani",
    "Shahid",
    "Riddhesh",
    "Jinal",
    "Rahul",
    "Pravin",
    "Monil",
    "Nishi",
]


@st.cache_resource
def get_state() -> dict:
    """Shared in-memory state across all users of the app."""
    shuffled = PARTICIPANTS[:]
    random.shuffle(shuffled)
    matches = {
        shuffled[i]: shuffled[(i + 1) % len(shuffled)]
        for i in range(len(shuffled))
    }
    return {
        "lock": threading.Lock(),
        "matches": matches,
        "claims": {},  # {name: {"PinHash": str, "Time": str}}
    }


def get_secret(key: str, default: str) -> str:
    try:
        return str(st.secrets[key])
    except Exception:
        return default


def hash_pin(name: str, pin: str) -> str:
    salt = get_secret("salt", "drona-pay-secret-santa-salt")
    payload = f"{salt}:{name}:{pin}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def claim_name(state: dict, name: str, pin: str) -> tuple[bool, str]:
    """Atomically claim a name if it hasn't been claimed yet."""
    with state["lock"]:
        if name in state["claims"]:
            return False, "Someone just picked this name! Please go back and choose another."

        state["claims"][name] = {
            "PinHash": hash_pin(name, pin),
            "Time": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        }
        return True, ""


def reset_claim(state: dict, name: str) -> bool:
    """Remove a participant's claim."""
    with state["lock"]:
        if name not in state["claims"]:
            return False
        del state["claims"][name]
        return True


def show_match_card(giver: str, receiver: str) -> None:
    st.success(f"All set, **{giver}**! Here is your Secret Santa match:")
    st.markdown(
        f"""
        <div style="
            padding: 1.5rem;
            border-radius: 12px;
            background: linear-gradient(135deg, #165b33 0%, #bb2528 100%);
            color: white;
            text-align: center;
            margin: 1rem 0;
        ">
            <div style="font-size: 1rem; opacity: 0.9;">You are gifting</div>
            <div style="font-size: 2.2rem; font-weight: 800; margin-top: 0.25rem;">
                🎁 {receiver}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.caption("Keep it a secret! You can check again anytime using 'I already picked' and your 4-digit PIN.")


def main() -> None:
    st.set_page_config(
        page_title="Drona Pay Secret Santa",
        page_icon="🎁",
        layout="centered",
    )

    st.title("🎁 Drona Pay Secret Santa")
    st.write("Pick your name to see who you're gifting this year!")

    state = get_state()
    matches = state["matches"]
    claims = state["claims"]

    if "pending_name" not in st.session_state:
        st.session_state.pending_name = None
    if "revealed_match" not in st.session_state:
        st.session_state.revealed_match = None

    # Organizer-only sidebar
    admin_password = get_secret("admin_password", "dronapay-admin")
    with st.sidebar:
        with st.expander("Organizer"):
            admin_pw = st.text_input("Organizer password", type="password")
            if admin_pw and admin_pw == admin_password:
                st.metric("Picked so far", f"{len(claims)} / {len(PARTICIPANTS)}")
                claimed_names = sorted(claims.keys())
                if claimed_names:
                    person_to_reset = st.selectbox(
                        "Reset a person's pick",
                        options=claimed_names,
                    )
                    if st.button("Reset pick", use_container_width=True):
                        if reset_claim(state, person_to_reset):
                            st.success(f"Reset {person_to_reset}'s pick.")
                            st.rerun()
                        else:
                            st.warning("Could not find that pick.")
                else:
                    st.info("No one has picked yet.")
            elif admin_pw:
                st.error("Incorrect password.")

    # If match was just confirmed or unlocked, show it
    if st.session_state.revealed_match:
        giver, receiver = st.session_state.revealed_match
        show_match_card(giver, receiver)
        if st.button("Done", use_container_width=True):
            st.session_state.revealed_match = None
            st.session_state.pending_name = None
            st.rerun()
        return

    # Confirmation step for a new pick
    if st.session_state.pending_name:
        chosen = st.session_state.pending_name
        st.markdown(f"## You're choosing “{chosen}”")
        st.markdown(
            '<p style="color: #d32f2f; font-weight: 700; font-size: 1.05rem;">'
            "You can choose only once. This can't be reset or changed afterwards."
            "</p>",
            unsafe_allow_html=True,
        )

        pin = st.text_input(
            "Set a 4-digit PIN (to view your match again later)",
            max_chars=4,
            type="password",
            placeholder="e.g. 1234",
        )
        pin_valid = len(pin) == 4 and pin.isdigit()
        if pin and not pin_valid:
            st.caption("Please enter exactly 4 digits (0-9).")

        if st.button("Yes, that's me", type="primary", disabled=not pin_valid, use_container_width=True):
            ok, err = claim_name(state, chosen, pin)
            if ok:
                st.session_state.revealed_match = (chosen, matches[chosen])
                st.session_state.pending_name = None
                st.rerun()
            else:
                st.error(err)
                st.session_state.pending_name = None

        # Large visual gap between "Yes, that's me" and "Back"
        st.markdown("<div style='height: 3rem;'></div>", unsafe_allow_html=True)

        if st.button("Back", use_container_width=True):
            st.session_state.pending_name = None
            st.rerun()
        return

    # Main selection screen
    mode = st.radio(
        "Choose an option",
        ["Pick my name", "I already picked"],
        horizontal=True,
        label_visibility="collapsed",
    )

    if mode == "Pick my name":
        available = [p for p in PARTICIPANTS if p not in claims]
        if not available:
            st.info("Everyone has already picked their name! Use 'I already picked' to view your match.")
            return

        selected = st.selectbox("Select your name", options=available, index=0)
        if st.button("Continue", type="primary", use_container_width=True):
            st.session_state.pending_name = selected
            st.rerun()
    else:
        claimed_names = [p for p in PARTICIPANTS if p in claims]
        if not claimed_names:
            st.info("No one has picked yet. Switch to 'Pick my name' to get started!")
            return

        selected = st.selectbox("Select your name", options=claimed_names, index=0)
        pin = st.text_input("Enter your 4-digit PIN", max_chars=4, type="password")
        if st.button("Show my match", type="primary", use_container_width=True):
            if len(pin) != 4 or not pin.isdigit():
                st.error("Please enter your 4-digit PIN.")
            elif hash_pin(selected, pin) == claims[selected]["PinHash"]:
                st.session_state.revealed_match = (selected, matches[selected])
                st.rerun()
            else:
                st.error("Incorrect PIN. Please try again.")


if __name__ == "__main__":
    main()
