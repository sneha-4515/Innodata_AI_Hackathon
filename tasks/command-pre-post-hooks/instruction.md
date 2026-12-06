# Feature Specification: Pre- and Post-Invoke Command Hooks

## Summary

Click commands and groups now support user-defined pre-invocation and post-invocation hooks (`pre_invoke` and `post_invoke`). These hooks enable common instrumentation patterns such as auditing, request logging, setup/teardown encapsulation, parameter modification, and conditional execution aborts.

---

## Public API Changes

### `Command.__init__` Parameters

- `pre_invoke`: A callable, or a sequence/list of callables, to execute *after* arguments have been parsed and validated (`ctx.params` is populated), but *before* the command's main callback or subcommands are invoked.
- `post_invoke`: A callable, or a sequence/list of callables, to execute *after* the command's main callback or subcommands have successfully completed.

### Hook Signature & Semantics

Each hook callable is invoked via `ctx.invoke(hook, **ctx.params)` or `ctx.invoke(hook, ctx)` or inspected based on signature. To fully support both `ctx`-accepting hooks and parameter-accepting lambdas/callbacks, Click inspects or handles them cleanly. Concretely, if a hook accepts parameters, they are passed or `ctx.invoke` is used appropriately. If multiple hooks are supplied as a list or sequence, they are executed in sequential order (chaining).

### Order of Execution

When a command is invoked:
1. Arguments are parsed and `ctx.params` are built.
2. Deprecation warnings are emitted (if configured).
3. **Pre-invoke hooks** are executed sequentially in the order declared. If any pre-invoke hook raises an exception (such as `Abort`, `UsageError`, or custom exceptions), command invocation aborts immediately and the exception propagates.
4. The main command `callback` (or subcommand group routing logic) is executed.
5. **Post-invoke hooks** are executed sequentially in the order declared *only if* the main command callback completes successfully without raising an unhandled exception.
