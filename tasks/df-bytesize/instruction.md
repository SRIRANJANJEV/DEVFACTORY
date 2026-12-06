# Add a ByteSize parameter type for human-readable data sizes

You are working in the `pallets/click` repository (checked out at `/app`, release 8.5.1).

## Context

Command-line tools often accept sizes such as cache limits, chunk sizes or upload quotas. Click ships parameter types for integers, floats, ranges, paths, UUIDs and dates, but users who want to accept values like "10MB" or "4 KiB" must write and register their own conversion logic.

## Task

Add a new public parameter type, click.ByteSize, that converts human-readable data sizes into an integer number of bytes, with optional inclusive lower and upper bounds.

## Requirements

- Provide click.ByteSize, importable from the top-level click package, as a subclass of click.ParamType whose name is "bytesize" and whose repr is "ByteSize".
- The constructor accepts optional keyword arguments min and max (integers, in bytes, default None).
- Converted values are Python int byte counts.

## Acceptance criteria

- **AC-1:** click.ByteSize is exported from click, subclasses click.ParamType, has name "bytesize" and repr "ByteSize". A plain non-negative integer string (surrounding whitespace allowed), optionally followed by the unit B, converts to that many bytes, e.g. "512" -> 512 and "7B" -> 7.
- **AC-2:** Decimal units K/KB, M/MB, G/GB and T/TB (case-insensitive) multiply by 1000, 1000^2, 1000^3 and 1000^4. A decimal fraction is allowed and whitespace may separate number and unit, e.g. "1.5K" -> 1500, "10 MB" -> 10000000.
- **AC-3:** Binary units KiB, MiB, GiB and TiB (case-insensitive) multiply by 1024, 1024^2, 1024^3 and 1024^4, e.g. "0.5KiB" -> 512.
- **AC-4:** Anything else fails conversion with a usage error whose message contains "is not a valid byte size": empty or non-numeric text, negative numbers, unknown units, malformed numbers such as "1.K", and values that are not a whole number of bytes such as "1.5B" or "0.0001K".
- **AC-5:** When min or max is given, bounds are inclusive. A smaller value fails with a message containing "smaller than the minimum of <min> bytes" and a larger value fails with "larger than the maximum of <max> bytes".
- **AC-6:** A non-negative int value (for example an option default of 4096) is accepted as-is; a negative int fails. to_info_dict() includes the min and max values alongside the standard param_type and name keys.

## Expected behaviour

- Conversion is exact: no floating-point rounding is used to compute byte counts.

## Edge cases

- "0" is valid and converts to 0
- "KB" without a number is invalid
- "1 2" is invalid

## Constraints

- Do not change the behaviour of any existing parameter type.
- importing click must not import any module outside the set already allowed by the test suite.
- The new code must not emit warnings (the test suite treats warnings as errors).
- Python 3.10+ as supported by click 8.5

## Notes

- Keep all existing behaviour and the existing test suite passing.
- Your work is checked by automated tests that are not part of the repository.
