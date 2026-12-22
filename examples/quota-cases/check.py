"""Offline acceptance examples for a proposed multi-limit admission rule."""
import json
from pathlib import Path


def decide(rpm, tpm, rpd, prompt, output_cap):
    if None in (rpm, tpm, rpd):
        return "UNKNOWN"
    if rpm < 1:
        return "RPM"
    if tpm < prompt + output_cap:
        return "TPM"
    if rpd < 1:
        return "RPD"
    return "ALLOW"


if __name__ == "__main__":
    cases = json.loads(Path(__file__).with_name("cases.json").read_text())
    if not cases:
        raise SystemExit("Empty case set")
    for number, (*inputs, expected) in enumerate(cases, 1):
        actual = decide(*inputs)
        if actual != expected:
            raise SystemExit(f"Case {number}: expected {expected}, got {actual}")
    print(f"{len(cases)} cases passed")
