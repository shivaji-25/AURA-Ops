from __future__ import annotations

FORBIDDEN_DEV_SCHEMAS: frozenset[str] = frozenset(
    {
        "cinebook_auth",
        "cinebook_catalog",
        "cinebook_booking",
        "cinebook_payment",
        "cinebook_admin",
        "aura_ops",
    }
)


def assert_isolated_test_schema(schema_name: str) -> None:
    """Strictly forbid writing synthetic workload data into normal dev or aura_ops schemas."""
    low = schema_name.strip().lower()
    if low in FORBIDDEN_DEV_SCHEMAS or not low.startswith("aura_test_cinebook_"):
        raise ValueError(f"Refusing write to non-isolated schema '{schema_name}'. Must start with 'aura_test_cinebook_'.")


def assert_synthetic_email(email: str) -> None:
    """Ensure synthetic accounts never use real/external email domains."""
    if not email.lower().endswith("@aura-test.invalid"):
        raise ValueError(f"Synthetic email '{email}' must use reserved '.invalid' domain (@aura-test.invalid).")
