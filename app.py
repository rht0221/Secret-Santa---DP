import hashlib
import random
import threading
from datetime import datetime, timezone

import streamlit as st

PARTICIPANTS = [
    "Ganesh", "Satish", "Zala", "Pallavi", "Sneha", "Adnan", "Divya", "Alicia",
    "Sarvesh", "Aniket", "Abhishek", "Vivek", "Rohit", "Rishit", "Kanav", "Mahesh",
    "Sanjiwani", "Shahid", "Riddhesh", "Jinal", "Rahul", "Pravin", "Monil", "Nishi",
]

CSS = """
<style>
#MainMenu, footer {visibility: hidden;}
.block-container {padding-top: 1.5rem; max-width: 620px;}
.hero {
    text-align: center; padding: 1.6rem 1rem; border-radius: 18px; margin-bottom: 1.25rem;
    background: linear-gradient(135deg, #165b33 0%, #bb2528 100%); color: #fff;
    box-shadow: 0 6px 18px rgba(0,0,0,.18);
}
.hero .t {font-size: 2rem; font-weight: 800; line-height: 1.2;}
.hero .s {margin-top: .4rem; opacity: .92; font-size: 1rem;}
.sure {font-size: 1.9rem; font-weight: 800; line-height: 1.25; margin: .25rem 0 .75rem;}
.warn {
    color: #d32f2f; font-weight: 700; font-size: 1.05rem; padding: .75rem 1rem;
    border-left: 5px solid #d32f2f; background: rgba(211,47,47,.08); border-radius: 8px; margin-bottom: 1rem;
}
.matchcard {
    padding: 1.75rem 1rem; border-radius: 18px; text-align: center; margin: 1rem 0; color: #fff;
    background: linear-gradient(135deg, #165b33 0%, #bb2528 100%); box-shadow: 0 6px 18px rgba(0,0,0,.2);
}
.matchcard .a {font-size: 1rem; opacity: .9;}
.matchcard .b {font-size: 2.4rem; font-weight: 800; margin-top: .25rem;}
div.stButton > button, div[data-testid="stFormSubmitButton"] > button {
    border-radius: 12px; font-weight: 700; padding: .7rem 1rem;
}
div[data-testid="stForm"] {border-radius: 16px; padding: 1.25rem;}
</style>
"""


# ---------- shared state ----------
@st.cache_resource
def get_state() -> dict:
    """Shared in-memory state across all users of the app."""
    shuffled = PARTICIPANTS[:]
    random.shuffle(shuffled)
    matches = {shuffled[i]: shuffled[(i + 1) % len(shuffled)] for i in range(len(shuffled))}
    return {"lock": threading.Lock(), "matches": matches, "claims": {}}


def get_secret(key: str, default: str) -> str:
    try:
        return str(st.secrets[key])
    except Exception:
        return default


def hash_pin(name: str, pin: str) -> str:
    salt = get_secret("salt", "drona-pay-secret-santa-salt")
    return hashlib.sha256(f"{salt}:{name}:{pin}".encode("utf-8")).hexdigest()


# ---------- reshuffle logic ----------
def reshuffle_free(matches: dict, claimed: set, reset_name: str):
    """
    Re-draw matches for everyone who has NOT picked yet (including the person just reset).
    People who already picked keep their match. Nobody gets themselves.
    The reset person never gets the same match as before (when possible).
    Returns a new matches dict, or None if no valid re-draw exists.
    """
    fixed = {g: r for g, r in matches.items() if g in claimed}
    free_givers = [p for p in PARTICIPANTS if p not in claimed]
    free_receivers = [p for p in PARTICIPANTS if p not in fixed.values()]
    old = matches[reset_name]
    idx = free_givers.index(reset_name)

    for avoid_old in (True, False):
        for _ in range(3000):
            r = free_receivers[:]
            random.shuffle(r)
            if any(g == x for g, x in zip(free_givers, r)):
                continue
            if avoid_old and r[idx] == old:
                continue
            new = dict(fixed)
            new.update(dict(zip(free_givers, r)))
            return new
    return None


def claim_name(state: dict, name: str, pin: str) -> tuple[bool, str]:
    with state["lock"]:
        if name in state["claims"]:
            return False, "Someone just picked this name! Please go back and choose another."
        state["claims"][name] = {
            "PinHash": hash_pin(name, pin),
            "Time": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        }
        return True, ""


def reset_claim(state: dict, name: str) -> tuple[bool, str]:
    """Remove a pick and re-draw matches among everyone who hasn't picked."""
    with state["lock"]:
        if name not in state["claims"]:
            return False, "Could not find that pick."
        del state["claims"][name]
        new = reshuffle_free(state["matches"], set(state["claims"]), name)
        if new is None:
            return True, "Pick reset, but a fresh re-draw wasn't possible, so the old match was kept."
        state["matches"] = new
        return True, "Pick reset and the remaining matches were reshuffled."


# ---------- UI pieces ----------
def show_match_card(giver: str, receiver: str) -> None:
    st.success(f"All set, **{giver}**! Here is your Secret Santa match:")
    st.markdown(
        f'<div class="matchcard"><div class="a">You are gifting</div>'
        f'<div class="b">🎁 {receiver}</div></div>',
        unsafe_allow_html=True,
    )
    st.caption("Keep it a secret! You can check again anytime using 'I already picked' and your 4-digit PIN.")


def organizer_panel(state: dict) -> None:
    admin_password = get_secret("admin_password", "dronapay-admin")
    claims, matches = state["claims"], state["matches"]
    with st.sidebar:
        with st.expander("Organizer"):
            pw = st.text_input("Organizer password", type="password")
            if pw and pw == admin_password:
                st.metric("Picked so far", f"{len(claims)} / {len(PARTICIPANTS)}")

                names = sorted(claims)
                if names:
                    who = st.selectbox("Reset a person's pick", options=names)
                    if st.button("Reset pick", use_container_width=True):
                        ok, note = reset_claim(state, who)
                        (st.success if ok else st.warning)(note)
                        if ok:
                            st.rerun()
                else:
                    st.info("No one has picked yet.")

                st.divider()
                if st.checkbox("Show all matches (spoiler!)"):
                    st.caption("Giver → Receiver")
                    rows = [
                        {"Giver": g, "Gifting to": matches[g], "Picked?": "✅" if g in claims else "—"}
                        for g in PARTICIPANTS
                    ]
                    st.dataframe(rows, hide_index=True, use_container_width=True)
            elif pw:
                st.error("Incorrect password.")


def main() -> None:
    st.set_page_config(page_title="Drona Pay Secret Santa", page_icon="🎁", layout="centered")
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(
        '<div class="hero"><div class="t">🎁 Drona Pay Secret Santa</div>'
        '<div class="s">Pick your name to see who you\'re gifting this year!</div></div>',
        unsafe_allow_html=True,
    )

    state = get_state()
    matches, claims = state["matches"], state["claims"]

    st.session_state.setdefault("pending_name", None)
    st.session_state.setdefault("revealed_match", None)

    organizer_panel(state)

    # 1) Show the match
    if st.session_state.revealed_match:
        giver, receiver = st.session_state.revealed_match
        show_match_card(giver, receiver)
        if st.button("Done", use_container_width=True):
            st.session_state.revealed_match = None
            st.session_state.pending_name = None
            st.rerun()
        return

    # 2) Confirmation step
    if st.session_state.pending_name:
        chosen = st.session_state.pending_name
        st.markdown(f'<div class="sure">Are you sure, you are {chosen}?</div>', unsafe_allow_html=True)
        st.markdown(
            '<div class="warn">You can choose only once. This can\'t be reset or changed afterwards.</div>',
            unsafe_allow_html=True,
        )

        # A form: the button works right after typing the PIN, no need to press Enter first.
        with st.form("confirm_form", clear_on_submit=False):
            pin = st.text_input(
                "Set a 4-digit PIN (to view your match again later)",
                max_chars=4, type="password", placeholder="e.g. 1234",
            )
            submitted = st.form_submit_button("Yes, that's me", type="primary", use_container_width=True)

        if submitted:
            if not (len(pin) == 4 and pin.isdigit()):
                st.error("Please enter exactly 4 digits (0-9).")
            else:
                ok, err = claim_name(state, chosen, pin)
                if ok:
                    st.session_state.revealed_match = (chosen, matches[chosen])
                    st.session_state.pending_name = None
                    st.rerun()
                else:
                    st.session_state.pending_name = None
                    st.error(err)
                    st.rerun()

        st.markdown("<div style='height: 3.5rem;'></div>", unsafe_allow_html=True)
        if st.button("Back", use_container_width=True):
            st.session_state.pending_name = None
            st.rerun()
        return

    # 3) Main screen
    mode = st.radio("Choose an option", ["Pick my name", "I already picked"],
                    horizontal=True, label_visibility="collapsed")

    if mode == "Pick my name":
        available = [p for p in PARTICIPANTS if p not in claims]
        if not available:
            st.info("Everyone has picked! Use 'I already picked' to view your match.")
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
        with st.form("view_form"):
            selected = st.selectbox("Select your name", options=claimed_names, index=0)
            pin = st.text_input("Enter your 4-digit PIN", max_chars=4, type="password")
            go = st.form_submit_button("Show my match", type="primary", use_container_width=True)
        if go:
            if not (len(pin) == 4 and pin.isdigit()):
                st.error("Please enter your 4-digit PIN.")
            elif hash_pin(selected, pin) == claims[selected]["PinHash"]:
                st.session_state.revealed_match = (selected, matches[selected])
                st.rerun()
            else:
                st.error("Incorrect PIN. Please try again.")


if __name__ == "__main__":
    main()
