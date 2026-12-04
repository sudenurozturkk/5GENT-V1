document.getElementById("f").addEventListener("submit", async (e) => {
  e.preventDefault();
  const r = await fetch("/api/giris", {method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({anahtar: document.getElementById("a").value.trim()})});
  if (r.ok) location.href = "/"; else document.getElementById("h").textContent = "Anahtar yanlış.";
});
