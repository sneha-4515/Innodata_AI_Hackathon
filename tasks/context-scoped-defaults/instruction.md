# Context-Scoped Parameter Defaults

This specification introduces context-scoped parameter defaults in Click, allowing command contexts to dynamically override parameter default values (e.g., from configuration files or parent commands/contexts).

## Public API Changes

1. **`Context.set_default(param_name: str, value: t.Any) -> None`**
   - Sets or overrides a context-scoped default for the given parameter name.
   - These values are checked before falling back to static parameter defaults or context `default_map` entries, but are overridden by explicit user inputs (command line arguments, environment variables).

2. **Parameter Default Resolution Hierarchy**
   - When consuming or resolving a parameter's default value, Click checks in the following order of precedence:
     1. Command line argument / User input
     2. Environment variable
     3. `Context.set_default()` scoped defaults (including inheritance from parent contexts if not locally overridden)
     4. `Context.default_map`
     5. Parameter static default (`default=...`)

## Edge Cases & Behaviors

- **Nested Contexts & Inheritance**: Child contexts inherit context-scoped defaults set on parent contexts unless explicitly overridden in the child context via `set_default()`.
- **Explicit User Values**: Values provided explicitly via command line options or arguments always take precedence over context-scoped defaults.
- **Type Matching**: Context-scoped defaults are processed and type-cast identically to standard parameter defaults.
