// Character counter, SMS segment counter, live preview and contact picker.
(function () {
  const message = document.getElementById("id_message");
  if (!message) return;

  const phone = document.getElementById("id_phone_number");
  const contact = document.getElementById("id_contact");
  const counter = document.getElementById("counter");
  const charCount = document.getElementById("char-count");
  const segCount = document.getElementById("segment-count");
  const encoding = document.getElementById("encoding");
  const previewBody = document.getElementById("preview-body");
  const previewTo = document.getElementById("preview-to");
  const form = document.getElementById("sms-form");
  const max = parseInt(counter.dataset.max, 10);

  // Characters allowed in the GSM-7 alphabet (basic + extension table).
  const GSM = "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?" +
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà";
  const GSM_EXT = "^{}\\[~]|€";

  function segments(text) {
    if (!text.length) return { count: 0, enc: "GSM-7" };
    let gsmLen = 0, unicode = false;
    for (const ch of text) {
      if (GSM.includes(ch)) gsmLen += 1;
      else if (GSM_EXT.includes(ch)) gsmLen += 2;
      else { unicode = true; break; }
    }
    if (unicode) {
      const len = [...text].length;
      return { count: len <= 70 ? 1 : Math.ceil(len / 67), enc: "Unicode" };
    }
    return { count: gsmLen <= 160 ? 1 : Math.ceil(gsmLen / 153), enc: "GSM-7" };
  }

  function update() {
    const text = message.value;
    const seg = segments(text);
    charCount.textContent = text.length;
    segCount.textContent = seg.count;
    encoding.textContent = seg.enc;
    counter.classList.toggle("over", text.length > max);

    if (text.trim()) previewBody.textContent = text;
    else previewBody.innerHTML = '<span class="text-muted fst-italic">Your message will appear here.</span>';
    previewTo.textContent = (phone && phone.value.trim()) || "—";
  }

  // Fill the phone field when a saved contact is chosen.
  if (contact) {
    let numbers = {};
    try { numbers = JSON.parse(document.getElementById("contact-numbers").textContent); } catch (e) {}
    contact.addEventListener("change", function () {
      if (numbers[contact.value]) { phone.value = numbers[contact.value]; update(); }
    });
  }

  // Prevent double submission and show a spinner while sending.
  if (form) {
    form.addEventListener("submit", function () {
      const btn = document.getElementById("send-btn");
      btn.disabled = true;
      document.getElementById("send-spinner").classList.remove("d-none");
    });
  }

  message.addEventListener("input", update);
  if (phone) phone.addEventListener("input", update);
  update();
})();
