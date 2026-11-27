const defaults = {
  enabled: true,
  port: 8765,
  token: "",
  unlockAntiCopy: true,
  hoverFallback: true,
  replaceReadonly: false
};

async function restore() {
  const settings = { ...defaults, ...(await chrome.storage.sync.get(defaults)) };
  for (const [key, value] of Object.entries(settings)) {
    const element = document.getElementById(key);
    if (!element) continue;
    if (element.type === "checkbox") element.checked = Boolean(value);
    else element.value = value;
  }
}

const saveButton = document.getElementById("save");
const saveIcon = saveButton.querySelector("use");
const portInput = document.getElementById("port");
const portError = document.getElementById("port-error");
const status = document.getElementById("status");
let feedbackTimer;

function showSaved() {
  clearTimeout(feedbackTimer);
  document.getElementById("status").textContent = "Đã lưu";
  function draw(frame) {
    const name = frame === 8 ? "check" : "save-" + frame;
    saveIcon.setAttribute("href", "icons/controls.svg#" + name);
    if (frame < 8) {
      feedbackTimer = setTimeout(() => draw(frame + 1), 20);
    } else {
      feedbackTimer = setTimeout(() => {
        saveIcon.setAttribute("href", "icons/controls.svg#save");
        document.getElementById("status").textContent = "";
      }, 1500);
    }
  }
  draw(matchMedia("(prefers-reduced-motion: reduce)").matches ? 8 : 1);
}

saveButton.addEventListener("click", async () => {
  clearTimeout(feedbackTimer);
  status.textContent = "";
  status.classList.remove("error");
  saveIcon.setAttribute("href", "icons/controls.svg#save");
  if (!portInput.checkValidity()) {
    portError.textContent = "Nhập số nguyên từ 1 đến 65535.";
    portInput.setAttribute("aria-invalid", "true");
    portInput.focus();
    return;
  }
  saveButton.disabled = true;
  try {
    await chrome.storage.sync.set({
      enabled: document.getElementById("enabled").checked,
      port: portInput.valueAsNumber,
      token: document.getElementById("token").value.trim(),
      unlockAntiCopy: document.getElementById("unlockAntiCopy").checked,
      hoverFallback: document.getElementById("hoverFallback").checked,
      replaceReadonly: document.getElementById("replaceReadonly").checked
    });
    showSaved();
  } catch {
    status.classList.add("error");
    status.textContent = "Không lưu được cài đặt vào trình duyệt. Hãy thử lại.";
  } finally {
    saveButton.disabled = false;
  }
});

portInput.addEventListener("input", () => {
  if (portInput.validity.valid) {
    portError.textContent = "";
    portInput.removeAttribute("aria-invalid");
  }
});

restore();
