# Architecture decisions

## Retain the existing application contracts

Build on ChatDB, RemoteAssistant and the existing tool interfaces. Preserve legacy settings, Groq and owner review. Add optional migrations in place.

## Recover from evidence

Store concise execution state and evidence. When a write may already have occurred, require reconciliation before repeating it. A timeout alone does not establish failure.

## Validate at the appropriate boundary

Distinguish protocol fixtures, model stubs, builds and physical device validation. Unavailable devices, production accounts and signing material are external prerequisites for their corresponding acceptance checks.

## Reserve a desktop write before executing it

An acknowledged desktop text command can outlive its transport connection. Persist an operation ID, a pairing-scoped HMAC fingerprint and coarse state before putting it on the worker queue. If the worker restarts before it records a terminal state, report unknown and preserve the reservation. The phone can check the editor or reconcile the operation without a duplicate write.
