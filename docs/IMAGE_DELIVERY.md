# Generated PNG review and delivery

This is the output stage for a trusted adapter. It has no chat command, endpoint, model installation or provider account. It cannot authorize generation. Before dispatch, the adapter must obtain a reviewed zero-cost route, check quota and policy, show the exact prompt and provider, and obtain approval. Retain the original route and requested size. Never derive those values from the response.

On the Tk thread call `yaa_lite.ui.image_delivery.review_image(chat, route, data, size, current=guard)`. The trusted guard must check the original request, active non-private session, memory permission, unlock generation and cancellation throughout review. Supply a bounded response body. Reject unsupported content types before this call. An exception or absent path cannot be reported as delivery. No automatic retry.

Only static non-interlaced 8-bit RGB or RGBA PNG up to 20 MiB, 2048 chunks and 2048 pixels per side is supported. The verifier checks exact dimensions, checksums and decompressed scanline length. Metadata including color profiles is dropped before decoding. Colors may differ on color-managed displays. Preview is scaled. The owner assesses semantic suitability. The dialog shows the selected provider, remaining local units if known and both digests. Approval opens a folder chooser. Choose a trusted private folder with hard link support. Staged and final files are unencrypted. A crash may leave a temporary file.

Synthetic PNG tests do not establish live generation, visual quality, policy compliance of a provider or physical device acceptance.

## Optional local generation

Trusted desktop setup may call the following once per chat after reviewing the installed model, license, pinned dependencies, content checks, offline isolation, resource budget and zero-cost evidence. The application does not download or load a model. No provider is enabled by default.

```python
from yaa_lite.capabilities.image_generation import offline_pipeline
from yaa_lite.ui.image_generation import install_images

install_images(chat, review, generate=offline_pipeline(loaded_pipeline),
               permitted=local_policy, memory_mib=available_memory_mib)
```

Use a current ReviewedOffer for image-generation with LOCAL, LOCAL_ONLY, text/plain input, image/png output and grant unit images when limited. The trusted local policy receives an ImagePrompt on a worker thread and must explicitly approve it. Never accept policy or generator code from model output or discovery. The loaded pipeline must be offline, accept prompt, width, height, num_images_per_prompt and output_type, and return a single PIL image and a one-element nsfw_content_detected list with literal False. Missing flags block delivery.

Select Local image, enter only the desired prompt and choose a square size. Review the exact prompt and provider before approval. One reservation covers one image. Close to discard pending results. Already running inference can continue and its reservation stays consumed. A second decision is required before creating an unencrypted file. No external fallback. Neither approval nor an automated content flag establishes legal or policy compliance on its own.
