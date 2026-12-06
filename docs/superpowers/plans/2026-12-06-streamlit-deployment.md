# Streamlit Deployment Implementation Plan

**Goal**
Deploy the B.C. property transfer dashboard from GitHub.

**Architecture**
Python loads the official CSV snapshots. SQLite compares equivalent periods and reconciles regional district totals. Streamlit reads the checked results. Community Cloud deploys `streamlit_app.py` from `main`.

1. Save the official CSV snapshots with source links and the retrieval date.
2. Test the matched-period totals, reconciliation, duplicate keys, and missing months.
3. Implement CSV validation, SQL queries, and the Streamlit dashboard.
4. Run the tests and render the dashboard with the configured dependency version.
5. Push the verified app to a new GitHub repository. Connect Streamlit Cloud and check the public app.
