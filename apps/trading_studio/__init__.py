"""VORNEQ Trading Studio domain core. PAPER ONLY.

Pure functions and in-memory objects: no network, storage, credentials or
Django app. Not in INSTALLED_APPS and not routed. Nothing here can reach a
real venue; test_trading_studio enforces the closed import list.
"""
