"use strict";

// Ô nhập tiền: vừa gõ vừa hiện số đầy đủ, để "1tr5" không bị hiểu nhầm.
for (const input of document.querySelectorAll("[data-money]")) {
  const hint = document.getElementById(input.id + "-hint");
  let timer, latest = 0;
  input.addEventListener("input", () => {
    clearTimeout(timer);
    const turn = ++latest;
    if (!input.value.trim()) { hint.textContent = ""; return; }
    timer = setTimeout(async () => {
      try {
        const response = await fetch("/doc-tien?q=" + encodeURIComponent(input.value));
        const result = await response.json();
        if (turn !== latest) return;  // người dùng đã gõ tiếp
        hint.textContent = result.text;
        hint.classList.toggle("bad", !result.ok);
      } catch {
        hint.textContent = "";  // chỉ là xem trước; lúc lưu máy chủ vẫn kiểm tra lại
      }
    }, 150);
  });
}

for (const select of document.querySelectorAll("[data-autosubmit]")) {
  select.addEventListener("change", () => select.form.requestSubmit());
}

for (const form of document.querySelectorAll("[data-confirm]")) {
  form.addEventListener("submit", (event) => {
    if (!confirm(form.dataset.confirm)) event.preventDefault();
  });
}

const need = document.getElementById("need_percent");
const want = document.getElementById("want_percent");
if (need && want) {
  const update = () => {
    const left = 100 - Number(need.value) - Number(want.value);
    document.getElementById("saving_percent").textContent = left < 0 ? "quá 100%" : left + "%";
  };
  need.addEventListener("input", update);
  want.addEventListener("input", update);
}

// Chú thích khi rê chuột hoặc chuyển tới bằng bàn phím trên biểu đồ.
const tip = document.createElement("div");
tip.className = "tip";
tip.hidden = true;
document.body.append(tip);
let tipMark = null;

function hideTip() {
  tipMark = null;
  tip.hidden = true;
}

function showTip(mark) {
  tipMark = mark;
  tip.replaceChildren(...mark.dataset.tip.split("|").map((line, i) => {
    const row = document.createElement(i ? "span" : "strong");
    row.textContent = line;
    return row;
  }));
  tip.hidden = false;
  const box = mark.getBoundingClientRect();
  const left = box.left + box.width / 2 - tip.offsetWidth / 2;
  const above = box.top - tip.offsetHeight - 8;
  tip.style.left = Math.max(8, Math.min(left, innerWidth - tip.offsetWidth - 8)) + "px";
  tip.style.top = (above > 8 ? above : box.bottom + 8) + "px";
}

for (const mark of document.querySelectorAll("[data-tip]")) {
  mark.addEventListener("pointerenter", () => showTip(mark));
  mark.addEventListener("pointerleave", hideTip);
  mark.addEventListener("focusin", () => showTip(mark));
  mark.addEventListener("focusout", hideTip);
}
addEventListener("scroll", () => { if (tipMark) showTip(tipMark); }, { passive: true });
