#!/bin/bash
# Linux launcher — make executable: chmod +x run_tracker.sh
cd "$(dirname "$0")"
streamlit run expense_tracker.py
