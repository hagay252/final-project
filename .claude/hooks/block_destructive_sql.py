"""PreToolUse hook: block destructive SQL before it reaches Supabase.

Reads the hook's JSON payload from stdin. Exit code 0 allows the call;
exit code 2 blocks it and shows stderr to Claude.

Keywords are matched as whole words, in any case, anywhere in the query,
including comments and string literals. This is deliberately strict: a query
that merely mentions a keyword is blocked, but columns such as `updated_at`
are not. If the payload cannot be read, the call is blocked.
"""

import json
import re
import sys

DESTRUCTIVE = re.compile(
    r"\b(DROP|DELETE|TRUNCATE|ALTER|UPDATE|INSERT|GRANT|REVOKE)\b",
    re.IGNORECASE,
)


def block(reason):
    print(f"BLOCKED by block_destructive_sql.py: {reason}", file=sys.stderr)
    sys.exit(2)


def main():
    try:
        # Decode explicitly: the Windows default encoding is not UTF-8.
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
        query = payload["tool_input"]["query"]
        if not isinstance(query, str):
            raise TypeError("query is not a string")
    except (ValueError, KeyError, TypeError) as error:
        block(f"could not read the SQL query ({type(error).__name__}).")

    found = sorted({match.upper() for match in DESTRUCTIVE.findall(query)})
    if found:
        block(
            f"destructive SQL keyword(s) found: {', '.join(found)}. "
            "Only read-only queries such as SELECT are allowed. "
            "Do not try to get around this; tell the user."
        )


if __name__ == "__main__":
    main()
