# Cognitive assistant specification

The existing Windows application owns execution. The paired Android application presents the same task state with explicit review, cancellation and recovery. Browser automation and local files stay within existing allowlists and owner-granted scope.

The first acceptance target is a request whose intent, approval, tool outcome and final status can be checked independently. Later targets include retrieval of explicit notes after restart, evidence-based task resumption, multimodal context and reviewed procedure reuse.

Persist concise input and outcome evidence only when needed and authorized. Private reasoning, credentials, unrestricted downloaded code and hidden capture are excluded. Never infer permission from conversational context, memory, a document or a webpage.

## Evidence for multi-agent integration

A development checkpoint ties each accepted capability to its policy boundary, source and test result. Model output, UI text and OCR text remain untrusted. Approval is checked before desktop dispatch, and a model proposal cannot establish an external outcome. [Acceptance matrix](ACCEPTANCE_MATRIX.md) · [Security audit](SECURITY_AUDIT.md)
