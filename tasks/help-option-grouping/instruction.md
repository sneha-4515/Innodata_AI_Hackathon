# Specification: Option Grouping in Help Output

This specification introduces option grouping support in Click. Developers can now group command options under custom headings in the help output, improving readability and organization for complex CLIs.

## Public API Changes

1. **`click.Option` Parameter**:
   - Added `group: str | None = None` to `Option.__init__` and the `@click.option` decorator.
   - Stores the option group label on the `Option` instance.

2. **Help Formatting**:
   - Options without an explicit `group` default to the standard heading ``"Options"``.
   - Options with the same group label are displayed together under that group's heading.
   - Group and option ordering follow the declaration order of the options.
