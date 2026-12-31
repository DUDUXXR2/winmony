"""Shared guest serial receipt protocol: echoed input is not completion."""
import re


def tagged_command(command: str, tag: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{12}", tag):
        raise ValueError("Invalid receipt tag")
    return command + "; __wmrc=$?; printf '\\nWINMONY_DONE_%s=%d\\n' '" + tag + "' \"$__wmrc\""


def completed_receipt(text: str, tag: str, prompt: str = "localhost:~#") -> int | None:
    if not re.fullmatch(r"[0-9a-f]{12}", tag):
        raise ValueError("Invalid receipt tag")
    text = text.replace("\r", "")
    marker = re.search(r"(?m)^WINMONY_DONE_" + tag + r"=([0-9]+)[ ]*$", text)
    if marker is None:
        return None
    # Require the new shell prompt after the receipt, not an earlier echoed prompt.
    if not re.search(r"(?m)^" + re.escape(prompt) + r"[ ]*", text[marker.end():]):
        return None
    return int(marker.group(1))
