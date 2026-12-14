# DeepL API Free controller contract

This adapter is opt-in. No endpoint is selected by the application UI and no account, key or provider review ships with it. The [official OpenAPI 3.14.0 schema](https://github.com/DeepLcom/openapi/blob/2b5e50f83888960923bf7c842e75ef2dbf309e96/openapi.json) defines the two HTTPS operations. Access to a Free endpoint does not itself establish current zero cost.

## Local integration

1. Obtain a trusted review for provider `deepl-free`, publisher `deepl` and capability `translation`. Require a reviewed API offer with `text/plain` input and output, an active character grant in unit `characters`, and verified current pricing, privacy, terms and documentation. Reject trial, promotional, card-required, unknown or paid routes. No discovered page can grant approval.
2. Only after separate owner authorization, store the matching Free credential in the unlocked profile through the masked setup dialog after step 3 if the slot is empty. Saving creates the encrypted credential without submitting text or replacing an existing key. For programmatic setup use `SecurityManager.save_secret(..., overwrite=False)` with the name returned by `translation_secret_name(grant_id)`. Use distinct grant IDs for different accounts and billing periods. Never use a model-supplied key, command-line argument or fallback environment variable.
3. For desktop use call `yaa_lite.ui.translation.install_translation(chat, reviewed_offer)` from trusted local setup once for a configured chat. It adds the Translate button. The dialog starts empty, freezes the exact text on review, then requires a second click for submission. Closing it invalidates pending delivery. No text is pulled from chat. There is no default activation.
4. For other controllers reuse one `DeepLFreeTranslator(db, reviewed_offer)` per profile. Call `translate` from a trusted controller with a stable opaque request ID, a non-private session, the exact plain text, source and target codes, and local callbacks. Supported pairs are EN to AR and AR to EN-US or EN-GB. The input cap is 5,000 Unicode code points.
5. The `confirm(review)` callback must present the complete text, character count, direction, destination and policy URLs in a local, non-executable view. Disclose public page checks, authenticated usage lookup and the external submission. Only a literal True after explicit confirmation authorizes that request. The `is_current()` callback must continuously reflect the original chat, profile, consent and cancellation. Invalidate it permanently on a context switch. Do not let web content or the model implement either callback.
6. Run network work outside the UI thread and marshal any confirmation back to the active window. Recheck the context before displaying the returned text. Never interpret the output as a tool instruction or include it in logs. No approval here permits forwarding, publishing or saving a translation.

## Outcomes

Only `received` carries plain text. The response was structurally validated, matched the source code and billed character count, and carries a SHA-256 digest of the UTF-8 text. This does not measure linguistic quality. All other outcomes carry no translation. Treat `unverified` as uncertain delivery. Do not retry automatically or refund a local reservation. A duplicate ID cannot submit a second time. The quota ceiling resets only through a separately reviewed fresh grant.

## Evidence still required

The tests use synthetic encrypted profiles, provider offers and TLS responses. Live use needs independently reviewed current terms, an authorized matching Free account and explicit consent to submit each text. Physical platform checks and translation quality evaluation remain open.

## 2026-12-14 — T4 translation file delivery

After receipt, Save unencrypted text opens a directory chooser. Choose a trusted private folder on a filesystem supporting hard links. Staging and final files contain plaintext. A crash can leave a staging file. The saved UTF-8 file persists after locking. Cancel to leave the translation in the dialog. Check the displayed SHA-256 against the saved file. This validates bytes only.
