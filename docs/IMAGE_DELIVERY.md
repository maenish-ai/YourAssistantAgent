# Generated PNG review and delivery

This is the output stage for a trusted adapter. It has no chat command, endpoint, model installation or provider account. It cannot authorize generation. Before dispatch, the adapter must obtain a reviewed zero-cost route, check quota and policy, show the exact prompt and provider, and obtain approval. Retain the original route and requested size. Never derive those values from the response.

On the Tk thread call `yaa_lite.ui.image_delivery.review_image(chat, route, data, size, current=guard)`. The trusted guard must check the original request, active non-private session, memory permission, unlock generation and cancellation throughout review. Supply a bounded response body. Reject unsupported content types before this call. An exception or absent path cannot be reported as delivery. No automatic retry.

Only static non-interlaced 8-bit RGB or RGBA PNG up to 20 MiB, 2048 chunks and 2048 pixels per side is supported. The verifier checks exact dimensions, checksums and decompressed scanline length. Metadata including color profiles is dropped before decoding. Colors may differ on color-managed displays. Preview is scaled. The owner assesses semantic suitability. The dialog shows the selected provider, remaining local units if known and both digests. Approval opens a folder chooser. Choose a trusted private folder with hard link support. Staged and final files are unencrypted. A crash may leave a temporary file.

Synthetic PNG tests do not establish live generation, visual quality, policy compliance of a provider or physical device acceptance.
