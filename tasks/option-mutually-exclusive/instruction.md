# Feature Specification: Mutually Exclusive Options

## Summary
Allow options in Click commands to be declared as mutually exclusive. If more than one option from a mutually exclusive set (or group) is provided by the user on the command line, Click must raise a usage error.

## Public API Changes

### 1. `Option` Parameter: `mutually_exclusive`
- The `click.Option` class (and by extension the `@click.option` decorator) accepts a new parameter `mutually_exclusive`.
- `mutually_exclusive` can be passed as a sequence (list or tuple) containing either:
  - Strings representing other option names (e.g. `"other_opt"` or `"other-opt"`).
  - Direct `click.Option` instances.
- When an option is declared mutually exclusive with another option or set of options, specifying more than one of them on the command line triggers a usage error.
- Mutually exclusive relationships are symmetrical or bidirectional; declaring `mutually_exclusive=['b']` on option `a` automatically includes `b` in the exclusion set (or they can be cross-declared).

### 2. Exception Handling
- When a user specifies more than one mutually exclusive option, Click raises a `click.UsageError` (or a subclass/specific message indicating the conflict).
- The error message should clearly indicate that the options are mutually exclusive (e.g. mentioning the conflicting options).

## Edge Cases to Support
1. **Specifying all mutually exclusive options together**: Raises a usage error.
2. **Specifying a subset of mutually exclusive options**: Raises a usage error.
3. **Using aliases or secondary option names**: Correctly identifies options whether invoked by their primary name, short flag, long flag, or identifier.
4. **Interaction with required options**: If options are mutually exclusive, typically at most one can be specified. If none are specified and none are required, parsing succeeds unless required constraints fail.
