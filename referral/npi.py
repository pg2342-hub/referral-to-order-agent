"""NPI check digit: the Luhn formula over the 10 digits with the 80840 prefix, as CMS specifies for the NPI."""


def valid_npi(npi: str) -> bool:
    s = "".join(ch for ch in str(npi) if ch.isdigit())
    if len(s) != 10:
        return False
    digits = [int(c) for c in "80840" + s]
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 1:
            d *= 2
            d = d - 9 if d > 9 else d
        total += d
    return total % 10 == 0


def with_check_digit(first9: str) -> str:
    for c in "0123456789":
        if valid_npi(first9 + c):
            return first9 + c
    raise ValueError(first9)
