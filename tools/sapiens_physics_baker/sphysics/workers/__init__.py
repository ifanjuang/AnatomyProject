"""Disposable GPU workers.

Each worker process is intentionally short-lived. Exiting the process is the
primary CUDA cleanup mechanism.
"""
