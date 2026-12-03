"""DELIBERATELY VULNERABLE canary for S1-03. Never merge. Branch is deleted after the CI run."""

import subprocess

api_key = "y8s8n6QI1WpBuTkzjey-rjXRAmR0UYsIwrRbJwZF"


def run(cmd: str) -> int:
    return subprocess.call(cmd, shell=True)


def evaluate(expr: str) -> object:
    return eval(expr)
# canary re-run marker
