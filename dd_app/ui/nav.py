"""Page registry so any screen can send the user to another (filled in by app.py)."""
import streamlit as st

PAGES = {}


def go(name):
    st.switch_page(PAGES[name])
