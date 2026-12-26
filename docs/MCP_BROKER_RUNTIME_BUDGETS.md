# MCP Broker Runtime Budgets

The downstream MCP broker applies `MCPBrokerConfig.timeout_seconds` as a wall-clock budget to each synchronous broker operation:

- server metadata discovery;
- tool catalog discovery;
- tool invocation, including live tool discovery, schema validation, execution, and client-session teardown.

The timeout wraps the complete asynchronous operation rather than only individual protocol requests. Individual request timeouts remain useful for identifying which protocol operation stalled; the outer budget prevents several individually bounded stages from accumulating into an unbounded broker call.

When the budget expires, the operation raises the standard asyncio timeout exception (which is a `TimeoutError` on supported Python versions). Async cancellation is propagated through the MCP client context so its normal cleanup can run. A Python coroutine timeout is not an OS-level kill guarantee: a child process that ignores termination or blocks outside cancellable async code still requires an external process supervisor/container policy. Do not treat this control as CPU, memory, process-count, or network isolation.

The default budget remains 30 seconds and the existing validated range remains 1–300 seconds. No environment variable or public method signature changes are introduced by this change.

## Child environment key policy

Child environment overrides are validated using case-insensitive key comparison on every platform. This is intentionally stricter than POSIX environment semantics so the same broker configuration cannot bypass protected-variable checks when deployed on Windows, where environment variable names are case-insensitive. Duplicate names that differ only by case are rejected rather than relying on platform-specific merge ordering. Protected variables include executable search paths and language/runtime injection hooks.


## Executable identity at launch

The broker resolves the configured executable once when the broker instance is created, checks that resolved path against the executable allowlist, and passes that absolute path to the stdio transport. It does not ask the child launcher to resolve the original command through PATH again. This prevents a later parent-process PATH change from redirecting launch to a different executable after validation. This check does not protect against an attacker who can replace the executable file or its parent directory; deployments still need trusted, non-writable executable locations and OS-level isolation.


## Concurrent downstream operation budget

The MCPBrokerConfig.max_concurrent_operations setting limits simultaneous metadata, discovery, and tool-call lifecycles within one broker instance. The default is 4; valid values are 1–64. Set BIOIMAGINGMCP_MCP_MAX_CONCURRENT_OPERATIONS to configure it. When all slots are occupied, a caller waits only within its existing operation timeout; if capacity does not become available, the call fails with TimeoutError before opening another downstream session. The slot is released on success, failure, or timeout.

This is application-level admission control, not an OS CPU or memory limit. It is scoped to one broker instance and does not coordinate independent processes or broker instances. Hard resource isolation remains the responsibility of the deployment supervisor/container.
