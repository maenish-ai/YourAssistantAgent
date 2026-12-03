const TOKEN_PATTERN = /^[A-Za-z0-9_-]{32,128}$/;

document.addEventListener("DOMContentLoaded", async () => {
  const input = document.getElementById("token");
  const status = document.getElementById("status");
  try {
    const saved = await chrome.storage.local.get("bridgeToken");
    input.value = typeof saved.bridgeToken === "string" ? saved.bridgeToken : "";
  } catch (_) {
    status.textContent = "Could not read extension storage.";
  }

  document.getElementById("save").addEventListener("click", async () => {
    const token = String(input.value || "").trim();
    if (!TOKEN_PATTERN.test(token)) {
      status.textContent = "Invalid token. Copy the complete token from the desktop app.";
      return;
    }
    try {
      await chrome.storage.local.set({bridgeToken: token});
      status.textContent = "Token saved. Return to the desktop app; the browser will reconnect.";
    } catch (_) {
      status.textContent = "Could not save the token.";
    }
  });

  document.getElementById("clear").addEventListener("click", async () => {
    try {
      await chrome.storage.local.remove("bridgeToken");
      input.value = "";
      status.textContent = "Token cleared. The extension can no longer connect.";
    } catch (_) {
      status.textContent = "Could not clear the token.";
    }
  });
});
