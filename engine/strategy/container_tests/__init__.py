"""Tests that run inside the pinned Freqtrade image (S3-01). Standard-library unittest only.

    docker compose -f infra/compose/compose.yaml run --rm --no-deps -T --entrypoint python \\
        freqtrade -m unittest discover -s /opt/engine/strategy/container_tests -t /opt -v
"""
