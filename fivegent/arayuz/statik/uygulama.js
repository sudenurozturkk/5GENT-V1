"use strict";
/* 5GENT arayüzü. Güvenlik: tüm dinamik içerik textContent ile basılır (innerHTML yok). */

// ------------------------------------------------------------------ yardımcılar
// replaceChildren'a koşullu (null/false) öğe geçilebilsin: "null" metni basılmasın
const _rc = Element.prototype.replaceChildren;
Element.prototype.replaceChildren = function (...c) { return _rc.apply(this, c.filter((x) => x !== null && x !== undefined && x !== false)); };
const ROL_AD = {avci: "avcı", kanitci: "kanıtçı", denetci: "denetçi", yamaci: "yamacı", lider: "lider", varyantci: "varyantçı", durumcu: "durumcu", uzman_protokol: "uzman · protokol",
  uzman_bellek: "uzman · bellek", uzman_tamsayi: "uzman · tamsayı", uzman_durum: "uzman · durum"};
const $ = (s, k = document) => k.querySelector(s);
function el(etiket, oz = {}, ...cocuklar) {
  const e = document.createElement(etiket);
  for (const [k, v] of Object.entries(oz || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "sinif") e.className = v;
    else if (k === "metin") e.textContent = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "stil") e.setAttribute("style", v);
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const c of cocuklar.flat()) if (c !== null && c !== undefined && c !== false) e.append(c instanceof Node ? c : document.createTextNode(String(c)));
  return e;
}
const rozet = (metin, tur = "") => el("span", {sinif: "rozet " + tur, metin});
const sayi = (n) => (n === null || n === undefined) ? "–" : Number(n).toLocaleString("tr-TR");
const zaman = (t) => t ? new Date(t * 1000).toLocaleString("tr-TR", {dateStyle: "short", timeStyle: "short"}) : "–";
const sure = (sn) => { if (!sn && sn !== 0) return "–"; sn = Math.round(sn); return sn < 60 ? sn + " sn" : sn < 3600 ? Math.round(sn / 60) + " dk" : (sn / 3600).toFixed(1) + " sa"; };
function bildir(m) { const b = el("div", {sinif: "bildirim", metin: m}); document.body.append(b); setTimeout(() => b.remove(), 4200); }

async function api(yol, govde) {
  const ops = govde ? {method: "POST", headers: {"Content-Type": "application/json", "X-5gent-Istek": "1"}, body: JSON.stringify(govde)} : {};
  const r = await fetch(yol, ops);
  if (r.status === 401) { location.href = "/giris"; throw new Error("oturum"); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.hata || ("HTTP " + r.status));
  return j;
}

const SONUC = {
  yamalandi: ["Doğrulandı + yamalandı", "iyi"], dogrulandi: ["Doğrulandı", "vurgu"], belirsiz: ["Belirsiz", "uyari"],
  elendi: ["Yanlış alarm / elendi", "mor"], kanitlanamadi: ["Kanıtlanamadı", ""],
};
function sonucSinifi(s) {
  s = String(s || "");
  if (s === "dogrulandi-yamalandi") return "yamalandi";
  if (s.startsWith("dogrulandi")) return "dogrulandi";
  if (s.includes("yanlis-alarm") || s === "harness-hatasi" || s === "kanitsiz-iddia") return "elendi";
  if (s.includes("belirsiz")) return "belirsiz";
  return "kanitlanamadi";
}
const TUR = {tarama: ["Geniş tarama", "bilgi"], operasyon: ["Kırmızı takım", "vurgu"], ajan: ["Tekli ajan", "mor"],
  varyant: ["Varyant analizi", "uyari"], "canli-lab": ["Canlı lab", "iyi"]};

const IKON = {
  gosterge: "M3 13h8V3H3v10zm0 8h8v-6H3v6zm10 0h8V11h-8v10zm0-18v6h8V3h-8z",
  kosumlar: "M4 6h16M4 12h16M4 18h10",
  yeni: "M12 5v14M5 12h14",
  profiller: "M4 7h16M4 7l2-3h12l2 3M4 7v12h16V7M9 12h6",
  hakkinda: "M12 8h.01M11 12h1v5h1M12 3a9 9 0 100 18 9 9 0 000-18z",
  kiyas: "M4 20V11M10 20V5M16 20v-6M21 20H3",
  sozluk: "M4 5a2 2 0 012-2h13v16H6a2 2 0 00-2 2zM4 5v16M8 7h7M8 11h5",
};
function ikon(ad) {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("fill", "none"); s.setAttribute("stroke", "currentColor");
  s.setAttribute("stroke-width", "1.8"); s.setAttribute("stroke-linecap", "round"); s.setAttribute("stroke-linejoin", "round");
  const p = document.createElementNS("http://www.w3.org/2000/svg", "path"); p.setAttribute("d", IKON[ad]); s.append(p);
  return s;
}

// ------------------------------------------------------------------ yönlendirme
let zamanlayici = null;
const SAYFALAR = [["gosterge", "Gösterge paneli"], ["kosumlar", "Koşumlar"], ["yeni", "Yeni koşum"], ["kiyas", "Kıyas (Bench)"], ["profiller", "Hedefler ve tipler"], ["hakkinda", "Nasıl çalışır"], ["sozluk", "Sözlük"]];
function navCiz(aktif) {
  const n = $("#nav"); n.replaceChildren();
  for (const [ad, baslik] of SAYFALAR) n.append(el("a", {href: "#/" + ad, sinif: aktif === ad ? "aktif" : ""}, ikon(ad), baslik));
}
async function yonlendir() {
  clearInterval(zamanlayici); zamanlayici = null;
  $("#yan").classList.remove("acik");
  const p = (location.hash || "#/gosterge").slice(2).split("/");
  const sayfa = p[0] || "gosterge";
  navCiz(sayfa === "kosum" ? "kosumlar" : sayfa);
  const kok = $("#icerik"); kok.replaceChildren(el("div", {sinif: "bos", metin: "Yükleniyor…"}));
  try {
    if (sayfa === "gosterge") await gosterge(kok);
    else if (sayfa === "kosumlar") await kosumlar(kok);
    else if (sayfa === "yeni") await yeniKosum(kok);
    else if (sayfa === "profiller") await profiller(kok);
    else if (sayfa === "hakkinda") hakkinda(kok);
    else if (sayfa === "sozluk") sozluk(kok, p[1] ? decodeURIComponent(p[1]) : null);
    else if (sayfa === "kiyas") await kiyas(kok);
    else if (sayfa === "kosum") await kosumDetay(kok, p[1], p[2] || "ozet");
    else kok.replaceChildren(el("div", {sinif: "bos", metin: "Sayfa yok."}));
  } catch (e) { if (e.message !== "oturum") kok.replaceChildren(el("div", {sinif: "uyari-kutu", metin: "Hata: " + e.message})); }
}
function baslik(m) { $("#baslik").textContent = m; document.title = m + " — 5GENT"; }
function damga() { $("#yenilendi").textContent = "güncellendi " + new Date().toLocaleTimeString("tr-TR"); }

// ------------------------------------------------------------------ gösterge
async function gosterge(kok) {
  baslik("Gösterge paneli");
  const [oz, ks] = await Promise.all([api("/api/ozet"), api("/api/kosumlar")]);
  const b = oz.bulgu || {};
  const kpi = (etiket, deger, alt, renk, aciklama) => el("div", {sinif: "kart kpi"}, el("div", {sinif: "etiket", metin: etiket}),
    el("div", {sinif: "deger", metin: deger, stil: renk ? "color:var(--" + renk + ")" : null}), el("div", {sinif: "alt", metin: alt || ""}),
    aciklama ? el("div", {sinif: "aciklama"}, aciklama) : null);
  const dogru = (b.dogrulandi || 0) + (b.yamalandi || 0);
  kok.replaceChildren(
    el("div", {sinif: "kart ic", stil: "margin-bottom:16px"},
      el("h2", {stil: "margin-bottom:4px", metin: "Bugüne kadar ne bulduk?"}),
      el("p", {stil: "margin:0", metin: sayi(oz.kosum) + " koşumda yapay zekâ ekibinin şüphelerinden " + sayi(dogru) + " tanesi gerçek hata olarak doğrulandı, bunların " + sayi(b.yamalandi || 0) + " tanesi için doğrulanmış yama var. " + sayi(b.elendi || 0) + " şüphe yanlış alarm olarak elendi."}),
      el("div", {sinif: "kucuk soluk", stil: "margin-top:6px"}, "Terimlerin anlamı için ", el("a", {href: "#/hakkinda", stil: "color:var(--vurgu)", metin: "Nasıl çalışır"}), " ve ", el("a", {href: "#/sozluk", stil: "color:var(--vurgu)", metin: "Sözlük"}), " sayfalarına bakın.")),
    el("div", {sinif: "izgara k6"},
      kpi("Koşum", sayi(oz.kosum), Object.entries(oz.tur || {}).map(([k, v]) => (TUR[k] || [k])[0] + ": " + v).join(" · "), null, "Ekibin bir hedef üzerinde yaptığı her arama bir koşumdur."),
      kpi("Şu an çalışan", sayi(oz.calisan), oz.calisan ? "canlı izleniyor" : "boşta", oz.calisan ? "iyi" : null, "Çalışan koşumun Ekip akışı sekmesi canlı güncellenir."),
      kpi("Doğrulanan bulgu", sayi(dogru), "dört kanıt kapısı geçti", "vurgu", el("span", {}, "Hakem yeniden çalıştırdı (", terim("K1"), "), hata hedef kodda (", terim("K2"), "), alıntılar doğru (", terim("D2"), ").")),
      kpi("Yamalanan", sayi(b.yamalandi || 0), "yama da sınandı", "iyi", el("span", {}, "Yama hatayı kapattı (", terim("Y1"), ") ve yeni hata açmadı (", terim("Y2"), ").")),
      kpi("Elenen yanlış alarm", sayi(b.elendi || 0), "kapılar ayıkladı", "mor", "Yapay zekânın 'buldum' dediği ama kanıtlanamayan iddialar. Bunları ayıklamak sistemin işidir."),
      kpi("Model kullanımı", sayi(oz.token), "token (tüm koşumlar)", null, el("span", {}, "Ajanların okuduğu ve yazdığı metin miktarı; ", terim("EVREN"), " üzerinden."))),
    el("div", {sinif: "izgara k2", stil: "margin-top:16px"},
      el("div", {sinif: "kart ic"}, el("h2", {metin: "Son koşumlar"}), kosumTablosu(ks.slice(0, 8), true)),
      el("div", {sinif: "kart ic"}, el("h2", {metin: "Bulgu sonuçları"}), sonucCubuklari(b),
        el("div", {sinif: "ayirici"}),
        el("div", {sinif: "kucuk soluk"}, "Bir şüphe ancak hakemin altı kapısından geçerse 'doğrulandı' sayılır (", el("a", {href: "#/hakkinda", stil: "color:var(--vurgu)", metin: "nasıl?"}), "). 'Kanıtlanamadı', hatanın olmadığı anlamına gelmez; yalnızca o denemede kanıt bulunamadı."))));
  damga();
  zamanlayici = setInterval(() => { if (location.hash.startsWith("#/gosterge") || !location.hash) gosterge(kok).catch(() => {}); }, 8000);
}
function sonucCubuklari(b) {
  const top = Object.values(b).reduce((a, c) => a + c, 0) || 1;
  return el("div", {sinif: "yigin"}, ...Object.keys(SONUC).map((k) => el("div", {},
    el("div", {sinif: "satir", stil: "justify-content:space-between"}, rozet(SONUC[k][0], SONUC[k][1]), el("b", {metin: sayi(b[k] || 0)})),
    el("div", {sinif: "cubuk", stil: "margin-top:6px"}, el("i", {stil: "width:" + Math.round(100 * (b[k] || 0) / top) + "%"})))));
}

// ------------------------------------------------------------------ koşumlar
function kosumTablosu(ks, kisa) {
  if (!ks.length) return el("div", {sinif: "bos"}, "Henüz koşum yok. ", el("a", {href: "#/yeni", stil: "color:var(--vurgu);font-weight:600", metin: "İlk koşumu başlatın →"}));
  const tb = el("tbody");
  for (const k of ks) {
    const bulgu = el("div", {sinif: "satir"});
    for (const [c, n] of Object.entries(k.bulgu || {})) bulgu.append(rozet((SONUC[c] || [c])[0] + " " + n, (SONUC[c] || ["", ""])[1]));
    if (!Object.keys(k.bulgu || {}).length) bulgu.append(el("span", {sinif: "soluk kucuk", metin: k.kapsam_islev ? k.kapsam_islev + " işlev kapsamda" : "–"}));
    tb.append(el("tr", {sinif: "tik", onclick: () => location.hash = "#/kosum/" + k.id},
      el("td", {}, el("div", {sinif: "satir"}, el("span", {sinif: "nokta" + (k.calisiyor ? " canli" : ""), title: k.calisiyor ? "çalışıyor" : "bitti"}),
        el("b", {metin: k.ad})), kisa ? null : el("div", {sinif: "kucuk soluk mono", metin: k.dizin})),
      el("td", {}, rozet((TUR[k.tur] || [k.tur])[0], (TUR[k.tur] || ["", ""])[1])),
      el("td", {metin: k.profil || "–"}),
      kisa ? null : el("td", {sinif: "kucuk", metin: zaman(k.baslangic)}),
      el("td", {}, bulgu),
      kisa ? null : el("td", {sinif: "mono kucuk", metin: sayi(k.token)})));
  }
  const bas = ["Koşum", "Tür", "Hedef", kisa ? null : "Başlangıç", "Bulgular", kisa ? null : "Token"].filter(Boolean);
  return el("div", {sinif: "tablo-kap"}, el("table", {sinif: "tablo"}, el("thead", {}, el("tr", {}, ...bas.map((b) => el("th", {metin: b})))), tb));
}
async function kosumlar(kok) {
  baslik("Koşumlar");
  let ks = await api("/api/kosumlar"); let filtre = "hepsi"; let ara = "";
  const kap = el("div");
  const ciz = () => {
    const f = ks.filter((k) => (filtre === "hepsi" || (filtre === "calisan" ? k.calisiyor : k.tur === filtre)) &&
      (!ara || (k.ad + " " + (k.profil || "")).toLowerCase().includes(ara)));
    kap.replaceChildren(kosumTablosu(f, false));
  };
  const cipler = el("div", {sinif: "filtre"});
  const cip = (ad, metin) => el("button", {sinif: "cip" + (filtre === ad ? " aktif" : ""), metin, onclick: (e) => { filtre = ad; [...cipler.querySelectorAll(".cip")].forEach((c) => c.classList.remove("aktif")); e.currentTarget.classList.add("aktif"); ciz(); }});
  cipler.append(cip("hepsi", "Hepsi"), cip("calisan", "Çalışan"), cip("tarama", "Geniş tarama"), cip("operasyon", "Kırmızı takım"), cip("ajan", "Tekli ajan"),
    cip("varyant", "Varyant analizi"), cip("canli-lab", "Canlı lab"),
    el("input", {sinif: "arama", placeholder: "Ara: ad, hedef…", oninput: (e) => { ara = e.target.value.toLowerCase(); ciz(); }, stil: "margin-left:auto"}));
  kok.replaceChildren(cipler, kap); ciz(); damga();
  zamanlayici = setInterval(async () => { if (!location.hash.startsWith("#/kosumlar")) return; ks = await api("/api/kosumlar"); ciz(); damga(); }, 6000);
}

// ------------------------------------------------------------------ koşum ayrıntısı
async function kosumDetay(kok, id, sekme) {
  const k = await api("/api/kosum/" + id);
  baslik(k.ad);
  const sekmeler = [["ozet", "Özet"], ["bulgular", "Bulgular", k.bulgu_toplam], k.tur === "tarama" ? ["kapsam", "Kapsam defteri", k.kapsam_islev] : null,
    k.tur === "operasyon" ? ["akis", "Ekip akışı"] : null, k.tur === "operasyon" ? ["pano", "Ekip panosu"] : null, k.tur === "varyant" ? ["varyant", "Varyant defteri"] : null,
    k.tur === "canli-lab" ? ["canli", "Canlı lab"] : null, ["iz", "Denetim izi", k.olay_sayisi], ["gunluk", "Günlük"]].filter(Boolean);
  const durdur = (k.calisiyor && k.kaynak === "arayuz") ? el("button", {sinif: "dugme tehlike", metin: "Durdur", onclick: async () => {
    if (!confirm("Koşum durdurulsun mu? (Kırmızı takım operasyonu daha sonra --devam ile sürdürülebilir.)")) return;
    try { await api("/api/kosum/" + id + "/durdur", {}); bildir("Durdurma sinyali gönderildi."); } catch (e) { bildir(e.message); } }}) : null;
  const bas = el("div", {sinif: "satir", stil: "justify-content:space-between;margin-bottom:4px"},
    el("div", {sinif: "satir"}, el("span", {sinif: "nokta" + (k.calisiyor ? " canli" : "")}), rozet((TUR[k.tur] || [k.tur])[0], (TUR[k.tur] || ["", ""])[1]),
      k.profil ? rozet("hedef: " + k.profil) : null, el("span", {sinif: "kucuk soluk", metin: (k.calisiyor ? "çalışıyor · " : "bitti · ") + "başlangıç " + zaman(k.baslangic) + " · son olay " + zaman(k.son_olay)})),
    durdur);
  const sk = el("div", {sinif: "sekmeler"}, ...sekmeler.map(([ad, m, n]) => el("a", {href: "#/kosum/" + id + "/" + ad, sinif: ad === sekme ? "aktif" : ""}, m,
    n !== undefined && n !== null ? el("span", {sinif: "rozet sayi", metin: sayi(n)}) : null)));
  const govde = el("div");
  kok.replaceChildren(bas, sk, govde);
  const ciz = async () => {
    if (sekme === "ozet") ozetSekme(govde, k);
    else if (sekme === "bulgular") bulgularSekme(govde, id, await api("/api/kosum/" + id + "/bulgular"));
    else if (sekme === "kapsam") kapsamSekme(govde, await api("/api/kosum/" + id + "/kapsam"));
    else if (sekme === "akis") { if (!govde.firstChild || !govde.dataset.akis) { govde.dataset.akis = "1"; akisSekme(govde, k, await api("/api/kosum/" + id + "/pano"), await api("/api/kosum/" + id + "/bulgular"), await api("/api/kosum/" + id + "/kayit?son=6000")); } }
    else if (sekme === "pano") panoSekme(govde, await api("/api/kosum/" + id + "/pano"));
    else if (sekme === "varyant") varyantSekme(govde, await api("/api/kosum/" + id + "/varyant"));
    else if (sekme === "canli") canliSekme(govde, await api("/api/kosum/" + id + "/canli"));
    else if (sekme === "iz") izSekme(govde, await api("/api/kosum/" + id + "/kayit?son=800"));
    else if (sekme === "gunluk") { const g = await api("/api/kosum/" + id + "/gunluk"); govde.replaceChildren(el("pre", {sinif: "kod sar", stil: "max-height:72vh", metin: g.metin || "(boş)"})); }
    damga();
  };
  await ciz();
  if (k.calisiyor && sekme !== "ozet") zamanlayici = setInterval(() => { if (location.hash.includes(id)) ciz().catch(() => {}); }, 5000);
}

function ozetSekme(g, k) {
  const meta = k.meta || {}; const par = meta.parametreler || {};
  const kul = Object.entries(k.kullanim || {});
  const op = k.operasyon || {};
  g.replaceChildren(el("div", {sinif: "izgara k2"},
    el("div", {sinif: "kart ic"}, el("h2", {metin: "Koşum"}),
      tanim([["Dizin", el("span", {sinif: "mono kucuk", metin: k.dizin})], ["Tür", (TUR[k.tur] || [k.tur])[0]], ["Hedef profili", k.profil || "–"],
        ["Kaynak", k.kaynak === "arayuz" ? "arayüzden başlatıldı" : "dizinde bulundu"], ["Olay sayısı", sayi(k.olay_sayisi)], ["Token", sayi(k.token)],
        ...Object.entries(par).filter(([a]) => !["tur", "profil"].includes(a)).map(([a, b]) => [a, String(b)])]),
      meta.kapsam ? el("div", {}, el("h3", {metin: "Operasyon kapsamı"}), el("div", {sinif: "kucuk", metin: meta.kapsam})) : null),
    el("div", {sinif: "kart ic"}, el("h2", {metin: "Model kullanımı"}),
      kul.length ? el("table", {sinif: "tablo"}, el("thead", {}, el("tr", {}, ...["Model", "İstek", "Girdi", "Çıktı", "Hata", "Yedeğe geçiş"].map((x) => el("th", {metin: x})))),
        el("tbody", {}, ...kul.map(([m, u]) => el("tr", {}, el("td", {sinif: "mono", metin: m}), el("td", {metin: sayi(u.istek)}), el("td", {metin: sayi(u.girdi)}),
          el("td", {metin: sayi(u.cikti)}), el("td", {metin: sayi(u.hata)}), el("td", {metin: sayi(u.yedege_gecis || 0)})))))
        : el("div", {sinif: "soluk kucuk", metin: "Kullanım koşum bitince yazılır."}),
      op.turlar ? el("div", {}, el("h3", {metin: "Operasyon turları"}), tanim(Object.entries(op.turlar).map(([a, b]) => [a, typeof b === "number" ? sure(b) : b]))) : null)));
}
function tanim(satirlar) {
  return el("table", {sinif: "tablo kucuk"}, el("tbody", {}, ...satirlar.map(([a, b]) => el("tr", {}, el("td", {sinif: "soluk", stil: "width:170px", metin: a}), el("td", {}, b instanceof Node ? b : String(b ?? "–"))))));
}

// ---------- kanıt zinciri
function kapilar(asamalar, kisa = false) {
  const d = {};
  for (const a of asamalar || []) for (const [k, v] of Object.entries(a)) if (/^(K1|K2|D1|D2|Y|Y1|Y2)$/.test(k)) d[k] = String(v);
  const durum = (k) => {
    const v = d[k]; if (!v) return "yok";
    if (k === "K1") return v.includes("yeniden üretildi") ? "gecti" : "kaldi";
    if (k === "K2") return v.includes("hedef/kütüphane") ? "gecti" : "kaldi";
    if (k === "D1") return v.startsWith("UYARI") ? "uyari" : "gecti";
    if (k === "D2") { if (v.includes("BAŞARISIZ")) return "kaldi"; const m = v.match(/(\d+)\/(\d+)/); return m && m[1] === m[2] && m[2] !== "0" ? "gecti" : "uyari"; }
    if (k === "Y1") return /yamasız=cokme yamalı=temiz/.test(v) ? "gecti" : "kaldi";
    if (k === "Y2") return v.includes(": temiz") ? "gecti" : "kaldi";
    return "yok";
  };
  const ADLAR = {K1: "K1 tekrar çöktü", K2: "K2 hata hedef kodda", D1: "D1 etki tutarlı", D2: "D2 alıntılar doğru", Y1: "Y1 yama düzeltti", Y2: "Y2 yama temiz"};
  const isaret = {gecti: "✓", kaldi: "✗", uyari: "!", yok: "·"};
  return {d, durum, el: el("div", {sinif: "zincir"}, ...Object.keys(ADLAR).map((k) => el(kisa ? "span" : "a", {sinif: "halka " + durum(k), href: kisa ? null : "#/sozluk/" + k, title: KAPI_SADE[k] + " — " + SOZLUK[k].bir + "\n\nBu bulguda: " + (d[k] || "bu aşamaya gelinmedi") + (kisa ? "" : "\n(Tıkla: sözlükte aç)")}, isaret[durum(k)] + " " + (kisa ? k : ADLAR[k]))))};
}
function diffEl(metin) {
  const p = el("pre", {sinif: "kod diff"});
  for (const s of String(metin || "").split("\n")) p.append(el("span", {sinif: s.startsWith("+") && !s.startsWith("+++") ? "ek" : s.startsWith("-") && !s.startsWith("---") ? "sil" : s.startsWith("@@") ? "bas" : "", metin: s + "\n"}));
  return p;
}
function bulgularSekme(g, id, bulgular) {
  if (!bulgular.length) { g.replaceChildren(el("div", {sinif: "bos", metin: "Henüz kanıt hattından geçen hipotez yok."})); return; }
  let filtre = "hepsi";
  const liste = el("div", {sinif: "yigin"});
  const sayac = {}; bulgular.forEach((b) => { const c = sonucSinifi(b.sonuc); sayac[c] = (sayac[c] || 0) + 1; });
  const cipler = el("div", {sinif: "filtre"}, el("button", {sinif: "cip aktif", metin: "Hepsi " + bulgular.length, onclick: (e) => sec("hepsi", e)}),
    ...Object.keys(SONUC).filter((c) => sayac[c]).map((c) => el("button", {sinif: "cip", metin: SONUC[c][0] + " " + sayac[c], onclick: (e) => sec(c, e)})));
  function sec(c, e) { filtre = c; [...cipler.children].forEach((x) => x.classList.remove("aktif")); e.target.classList.add("aktif"); ciz(); }
  const sira = {yamalandi: 0, dogrulandi: 1, belirsiz: 2, elendi: 3, kanitlanamadi: 4};
  const ciz = () => liste.replaceChildren(...bulgular.filter((b) => filtre === "hepsi" || sonucSinifi(b.sonuc) === filtre)
    .sort((a, b) => sira[sonucSinifi(a.sonuc)] - sira[sonucSinifi(b.sonuc)]).map((b) => bulguKarti(id, b)));
  g.replaceChildren(el("div", {sinif: "bilgi-kutu", stil: "margin-bottom:12px", metin: "Her kart bir şüphenin hikâyesidir: üç satırda ne olduğu, ne kadar ciddi olduğu ve şimdi ne durumda olduğu. Altındaki halkalar altı kanıt kapısıdır; birine tıklarsanız ne sorduğu açılır. Ham ayrıntılar katlanmış bölümlerdedir."}), cipler, liste);
  ciz();
}
// üç cümlelik sade özet: ne oldu, ne kadar ciddi, ne durumda
function bulguOzet(b, c, z, denetci) {
  const h = b.hipotez || {};
  const tur = h.tur && SOZLUK[h.tur] ? h.tur : (h.tur === "tamsayi-tasmasi" ? "tamsayi" : null);
  const turYazi = TUR_YAZI[h.tur] || h.tur || "bir hata";
  const prot = protokolBul(b.islev, h.dosya, h.aciklama, h.saldirgan_yolu);
  const ne = el("span", {}, el("code", {metin: b.islev || "?"}), " işlevinde ", tur ? terim(tur, turYazi) : turYazi,
    prot ? el("span", {}, " (", terim(prot), " mesajı işlenirken)") : null, ".");
  let ciddi;
  if (c === "elendi" || c === "kanitlanamadi") ciddi = el("span", {metin: "Gerçek bir hata olduğu gösterilemediği için etki değerlendirilmedi."});
  else {
    const etki = denetci && denetci.etki ? kisa(denetci.etki, 220) : (tur ? SOZLUK[tur].neden : "Denetçi etki yazmadı.");
    const ag = /ağ|uzaktan|saldırgan|paket|mesaj/i.test((denetci && denetci.erisilebilirlik) || h.saldirgan_yolu || "");
    ciddi = el("span", {}, etki, ag ? el("span", {}, " Ağdan gelen bir mesajla tetiklenebiliyor (", terim("DoS", "hizmet kesintisi"), " riski).") : null);
  }
  const kalan = ["K1", "K2", "D2", "Y1", "Y2"].find((k) => z.durum(k) === "kaldi");
  const durum = {
    yamalandi: "Yama yazıldı ve iki kez sınandı: aynı girdi artık çökertmiyor (Y1), yamalı kod kısa fuzz'da yeni hata vermedi (Y2).",
    dogrulandi: "Hata gerçek ve hedef kodda; ancak doğrulanmış bir yama henüz yok.",
    belirsiz: "Kapılar net karar veremedi; insan incelemesi gerekiyor.",
    elendi: "Yanlış alarm olarak elendi" + (kalan ? ": " + kalan + " kapısı (" + KAPI_SADE[kalan].toLocaleLowerCase("tr-TR") + ") geçilemedi." : "."),
    kanitlanamadi: "Ajan çökme üretemedi. Bu, hatanın olmadığı anlamına gelmez; yalnızca bu denemede kanıt bulunamadı.",
  }[c] || SONUC_YAZI[c] || "";
  const satir = (a, ...m) => el("div", {}, el("span", {metin: a}), el("span", {}, ...m));
  return el("div", {sinif: "ozet3"}, satir("Ne oldu?", ne), satir("Ne kadar ciddi?", ciddi), satir("Şimdi ne durumda?", durum));
}
function bulguKarti(id, b) {
  const c = sonucSinifi(b.sonuc); const z = kapilar(b.asamalar);
  const h = b.hipotez || {};
  const kn = b.kanit || {};
  const denetci = (b.asamalar || []).map((a) => a.denetci).filter(Boolean).pop();
  const kanitci = (b.asamalar || []).map((a) => a.kanitci).filter(Boolean);
  const harnessId = kn.harness_id || (kanitci[kanitci.length - 1] || {}).harness_id;
  const kart = el("div", {sinif: "kart bulgu"},
    el("div", {sinif: "bulgu-bas"}, el("div", {}, el("div", {sinif: "ad", metin: b.islev || "?"}),
      el("div", {sinif: "kucuk soluk", metin: [h.tur, h.satir ? "satır " + h.satir : null, b.pano_id ? "pano " + b.pano_id : null, h.guven !== undefined ? "güven " + h.guven : null].filter(Boolean).join(" · ")})),
      el("div", {sinif: "satir"}, rozet(SONUC[c][0], SONUC[c][1]), el("span", {sinif: "mono kucuk soluk", metin: b.sonuc}))),
    b.tesadufi ? el("div", {sinif: "bilgi-kutu kucuk", stil: "margin-top:8px", metin: "Tesadüfi bulgu: kanıtçı kendi hipotezini çürüttü, ama aynı koşumda hedef kodda başka bir çökme kaydetti; sistem modelin özetine değil araç kaydına bakıp onu kapılara aldı. " + (((b.asamalar || []).find((a) => a.T) || {}).T || "")}) : null,
    bulguOzet(b, c, z, denetci),
    z.el,
    (h.aciklama || h.saldirgan_yolu) ? el("details", {}, el("summary", {metin: "Ajanın teknik açıklaması"}),
      el("p", {stil: "margin:8px 0 4px", metin: h.aciklama || ""}),
      h.saldirgan_yolu ? el("div", {sinif: "kucuk soluk", metin: "Saldırgan yolu: " + h.saldirgan_yolu}) : null) : null);
  if (denetci) {
    kart.append(el("details", {open: c === "dogrulandi" || c === "yamalandi" ? true : null}, el("summary", {metin: "Bağımsız denetçi: " + (denetci.karar || "?")}),
      tanim([["Neden", denetci.neden], ["Kök neden", denetci.kok_neden], ["Erişilebilirlik", denetci.erisilebilirlik], ["Etki", denetci.etki],
        ["Harness sözleşmeye uygun", denetci.harness_sozlesmeye_uygun === undefined ? "–" : (denetci.harness_sozlesmeye_uygun ? "evet" : "hayır")]]),
      (denetci.alintilar || []).length ? el("div", {}, el("h3", {metin: "Dayandığı kaynak alıntıları (D2 denetledi)"}),
        ...(denetci.alintilar || []).map((a) => el("div", {sinif: "kucuk", stil: "margin:4px 0"}, el("span", {sinif: "mono soluk", metin: (a.dosya || "") + ":" + (a.satir || "") + "  "}), el("code", {metin: a.metin || ""})))) : null,
      z.d.D1 && z.d.D1.startsWith("UYARI") ? el("div", {sinif: "uyari-kutu", stil: "margin-top:8px", metin: z.d.D1}) : null));
  }
  if (kn.asan_ozeti) kart.append(el("details", {}, el("summary", {metin: "Çökme kanıtı (ASan / panik özeti)"}), el("pre", {sinif: "kod", metin: kn.asan_ozeti})));
  if (harnessId) {
    const kap = el("div"); let yuklendi = false;
    kart.append(el("details", {ontoggle: async (e) => {
      if (!e.target.open || yuklendi) return; yuklendi = true;
      const hs = await api("/api/kosum/" + id + "/harnessler"); const ad = hs.find((x) => x.startsWith(harnessId));
      if (!ad) { kap.replaceChildren(el("div", {sinif: "soluk kucuk", metin: "Harness dosyası bulunamadı."})); return; }
      const f = await api("/api/kosum/" + id + "/dosya?yol=" + encodeURIComponent("harness/" + ad));
      kap.replaceChildren(el("div", {sinif: "kucuk soluk", metin: f.yol}), el("pre", {sinif: "kod", metin: f.metin}));
    }}, el("summary", {metin: "Harness kaynağı (" + harnessId + ")"}), kap));
  }
  for (const kc of kanitci) if (kc.sozlesme_gerekcesi || kc.not) kart.append(el("details", {}, el("summary", {metin: "Kanıtçının notu"}),
    el("div", {sinif: "kucuk", metin: [kc.sozlesme_gerekcesi && "Tampon sözleşmesi: " + kc.sozlesme_gerekcesi, kc.not].filter(Boolean).join("\n\n"), stil: "white-space:pre-wrap"})));
  if (b.yama) kart.append(el("details", {open: true}, el("summary", {metin: "Yama (Y1: " + (b.yama.Y1 ? "geçti" : "kaldı") + ", Y2: " + (b.yama.Y2 ? "geçti" : "kaldı") + ")"}), diffEl(b.yama.fark)));
  return kart;
}

// ---------- kapsam defteri
function kapsamSekme(g, satirlar) {
  if (!satirlar.length) { g.replaceChildren(el("div", {sinif: "bos", metin: "Kapsam defteri henüz yazılmadı. Tarama her triaj ve derin inceleme adımından sonra defteri günceller (bu koşum eski sürümle başlatıldıysa yalnız sonunda yazılır)."})); return; }
  let asama = "hepsi"; let ara = ""; const kap = el("div");
  const a = (d) => (d.asama || "").split(":")[0];
  const say = {}; satirlar.forEach((d) => say[a(d)] = (say[a(d)] || 0) + 1);
  const derinDog = satirlar.filter((d) => (d.asama || "").includes("DOĞRULANDI")).length;
  const ciz = () => {
    const f = satirlar.filter((d) => (asama === "hepsi" || a(d) === asama) && (!ara || (d.islev + d.dosya).toLowerCase().includes(ara)))
      .sort((x, y) => ((y.triaj || {}).risk ?? -1) - ((x.triaj || {}).risk ?? -1) || y.envanter_puani - x.envanter_puani);
    const tb = el("tbody", {}, ...f.slice(0, 400).map((d) => {
      const t = d.triaj || {}; const risk = t.risk;
      return el("tr", {},
        el("td", {}, el("div", {sinif: "mono", stil: "font-weight:600", metin: d.islev}), el("div", {sinif: "kucuk soluk mono", metin: d.dosya + ":" + d.satir})),
        el("td", {sinif: "kucuk", metin: (d.ozellikler || []).join(", ")}),
        el("td", {}, risk === undefined ? el("span", {sinif: "soluk", metin: "–"}) : el("div", {}, el("div", {sinif: "mono kucuk", metin: risk.toFixed(2)}),
          el("div", {sinif: "cubuk", stil: "margin-top:4px"}, el("i", {stil: "width:" + Math.round(risk * 100) + "%;background:" + (risk >= .5 ? "var(--kotu)" : risk >= .3 ? "var(--uyari)" : "var(--iyi)")})))),
        el("td", {sinif: "mono kucuk", metin: t.alinti || "–"}),
        el("td", {}, el("div", {sinif: "kucuk", metin: d.asama}), t.gerekce ? el("details", {}, el("summary", {sinif: "kucuk", metin: "triaj gerekçesi"}),
          el("div", {sinif: "kucuk", metin: t.gerekce}), t.not ? el("div", {sinif: "uyari-kutu kucuk", stil: "margin-top:6px", metin: t.not}) : null) : null));
    }));
    kap.replaceChildren(el("div", {sinif: "tablo-kap"}, el("table", {sinif: "tablo"}, el("thead", {}, el("tr", {}, ...["İşlev", "Envanter özellikleri", "Triaj riski", "Alıntı", "Aşama"].map((x) => el("th", {metin: x})))), tb)),
      f.length > 400 ? el("div", {sinif: "kucuk soluk", stil: "margin-top:6px", metin: "İlk 400 satır gösteriliyor."}) : null);
  };
  const cipler = el("div", {sinif: "filtre"});
  for (const [ad, m] of [["hepsi", "Hepsi " + satirlar.length], ["E", "E · yalnız envanter " + (say.E || 0)], ["T", "T · triaj " + (say.T || 0)], ["D", "D · derin " + (say.D || 0)]])
    cipler.append(el("button", {sinif: "cip" + (ad === asama ? " aktif" : ""), metin: m, onclick: (e) => { asama = ad; [...cipler.querySelectorAll(".cip")].forEach((x) => x.classList.remove("aktif")); e.target.classList.add("aktif"); ciz(); }}));
  cipler.append(el("input", {sinif: "arama", placeholder: "İşlev ara…", stil: "margin-left:auto", oninput: (e) => { ara = e.target.value.toLowerCase(); ciz(); }}));
  g.replaceChildren(el("div", {sinif: "kart ic", stil: "margin-bottom:14px"}, el("h2", {metin: "Huni"}),
    el("div", {sinif: "huni"}, el("div", {}, el("b", {metin: sayi(satirlar.length)}), el("span", {sinif: "kucuk soluk", metin: "E · envanter (model yok)"})),
      el("div", {}, el("b", {metin: sayi((say.T || 0) + (say.D || 0))}), el("span", {sinif: "kucuk soluk", metin: "T · triaj (alıntı denetimli)"})),
      el("div", {}, el("b", {metin: sayi(say.D || 0)}), el("span", {sinif: "kucuk soluk", metin: "D · derin inceleme · " + derinDog + " doğrulandı"}))),
    el("div", {sinif: "kucuk soluk", stil: "margin-top:10px", metin: "Hiçbir aşama 'açık yok' demek değildir; yalnız 'bu derinlikte bakıldı' demektir (bulamadık ≠ yok)."})), cipler, kap);
  ciz();
}

// ---------- varyant defteri
function varyantSekme(g, defter) {
  if (!defter.length) { g.replaceChildren(el("div", {sinif: "bos", metin: "Varyant defteri henüz yazılmadı (madenci yamaları seçiyor)."})); return; }
  const aday = defter.reduce((a, y) => a + (y.adaylar || []).length, 0);
  const elen = defter.reduce((a, y) => a + (y.elenen || []).length, 0);
  const kanit = defter.reduce((a, y) => a + (y.adaylar || []).filter((x) => x.kanit).length, 0);
  const dog = defter.reduce((a, y) => a + (y.adaylar || []).filter((x) => x.kanit && String(x.kanit.sonuc || "").startsWith("dogrulandi")).length, 0);
  const huni = el("div", {sinif: "kart ic", stil: "margin-bottom:14px"}, el("h2", {metin: "Yamadan varyanta"}),
    el("div", {sinif: "huni"}, el("div", {}, el("b", {metin: sayi(defter.length)}), el("span", {sinif: "kucuk soluk", metin: "güvenlik yaması (madenci, modelsiz)"})),
      el("div", {}, el("b", {metin: sayi(aday)}), el("span", {sinif: "kucuk soluk", metin: "düzeltilmemiş kardeş adayı · " + elen + " elendi"})),
      el("div", {}, el("b", {metin: sayi(kanit)}), el("span", {sinif: "kucuk soluk", metin: "kanıt hattına girdi · " + dog + " doğrulandı"}))),
    el("div", {sinif: "kucuk soluk", stil: "margin-top:10px", metin: "Varyantçı her düzeltmenin hata DESENİNİ çıkarır ve güncel kodda aynı desenin düzeltilmemiş kardeşlerini birebir alıntıyla bildirir. Yamanın düzelttiği yerin kendisi, alıntısı tutmayan ve kanıt ortamının derleyemediği adaylar elenir."}));
  const kart = (y) => {
    const ym = y.yama || {};
    const tb = el("tbody", {}, ...(y.adaylar || []).map((a) => {
      const k = a.kanit || {};
      const c = k.sonuc ? sonucSinifi(k.sonuc) : null;
      return el("tr", {},
        el("td", {}, el("div", {sinif: "mono", stil: "font-weight:600", metin: a.islev}), el("div", {sinif: "kucuk soluk mono", metin: (a.dosya || "?") + ":" + (a.satir || "?")})),
        el("td", {sinif: "mono kucuk", metin: a.guven ?? "–"}), el("td", {sinif: "mono kucuk", metin: a.alinti_dogru || "–"}),
        el("td", {}, c ? rozet(SONUC[c][0], SONUC[c][1]) : el("span", {sinif: "soluk kucuk", metin: "kanıta seçilmedi"})),
        el("td", {}, el("details", {}, el("summary", {sinif: "kucuk", metin: "benzerlik"}), el("div", {sinif: "kucuk", metin: a.benzerlik || ""}),
          a.neden_duzeltilmemis ? el("div", {sinif: "kucuk soluk", stil: "margin-top:6px", metin: "Neden düzeltilmemiş: " + a.neden_duzeltilmemis}) : null)));
    }));
    return el("div", {sinif: "kart ic", stil: "margin-bottom:12px"},
      el("div", {sinif: "satir", stil: "justify-content:space-between"}, el("div", {}, el("span", {sinif: "mono soluk", metin: (ym.hash || "") + "  "}), el("b", {metin: ym.konu || ""})),
        el("div", {sinif: "satir"}, rozet((ym.tarih || "")), rozet("puan " + (ym.puan ?? "–"), "mor"), y.bekliyor ? rozet("analiz bekliyor", "uyari") : null)),
      y.desen ? el("div", {sinif: "bilgi-kutu kucuk", stil: "margin:10px 0", metin: "Desen: " + y.desen}) : null,
      (y.adaylar || []).length ? el("div", {sinif: "tablo-kap"}, el("table", {sinif: "tablo"}, el("thead", {}, el("tr", {}, ...["Kardeş aday", "Güven", "Alıntı", "Kanıt", ""].map((x) => el("th", {metin: x})))), tb))
        : el("div", {sinif: "kucuk soluk", metin: y.bekliyor ? "" : "Düzeltilmemiş kardeş adayı bildirilmedi."}),
      (y.elenen || []).length ? el("div", {sinif: "kucuk soluk", stil: "margin-top:8px"}, "Elenen: ", ...(y.elenen || []).map((e) => el("span", {sinif: "mono", stil: "margin-right:10px", metin: e[0] + " (" + e[1] + ")"}))) : null);
  };
  g.replaceChildren(huni, ...defter.map(kart));
}

// ---------- canlı lab
function canliSekme(g, d) {
  if (!d || !d.odaklar) { g.replaceChildren(el("div", {sinif: "bos", metin: "Canlı lab defteri henüz yazılmadı (ilk odak sürüyor)."})); return; }
  const od = Object.entries(d.odaklar);
  const AD = {kimlik: "Kural kimlikleri", sinir: "Sayı sınırları", sira: "Durum makinesi / sıra", ie: "IE içerikleri", assert: "Ağdan erişilebilir assert"};
  const ust = el("div", {sinif: "kart ic", stil: "margin-bottom:14px"}, el("h2", {metin: "Canlı ağ fonksiyonu · durumlu diziler"}),
    el("div", {sinif: "huni"}, el("div", {}, el("b", {metin: sayi(d.denenen_dizi)}), el("span", {sinif: "kucuk soluk", metin: "canlı süreçte denenen dizi"})),
      el("div", {}, el("b", {metin: sayi(od.length)}), el("span", {sinif: "kucuk soluk", metin: "odak (durumcu ajanı)"})),
      el("div", {}, el("b", {metin: sayi((d.bulgular || []).length)}), el("span", {sinif: "kucuk soluk", metin: "çökme/kilitlenme adayı · " + (d.bulgular || []).filter((b) => String(b.sonuc).startsWith("dogrulandi")).length + " doğrulandı"}))),
    el("div", {sinif: "kucuk soluk", stil: "margin-top:10px", metin: "Girdi, ASan+UBSan'lı canlı UPF'e yerel adreste gönderilen PFCP mesaj dizisidir. Kapılar modelin özetine değil araç kaydına bakar: T (kayıttaki çökme), K1c (taze süreçte 2/2 yeniden oynatma), K2c (hedef kod + sınıf), bağımsız denetçi + D2 alıntı."}));
  const odakKart = ([ad, o]) => el("div", {sinif: "kart ic", stil: "margin-bottom:12px"},
    el("div", {sinif: "satir", stil: "justify-content:space-between"}, el("b", {metin: AD[ad] || ad}), el("div", {sinif: "satir"}, rozet(o.dizi + " dizi", "bilgi"), rozet(sure(o.sure_sn)),
      rozet((o.model_bulgular || []).length ? (o.model_bulgular || []).length + " model bulgusu" : "bulgu yok", (o.model_bulgular || []).length ? "uyari" : ""))),
    o.ozet ? el("p", {sinif: "kucuk", metin: o.ozet.length > 700 ? o.ozet.slice(0, 700) + "…" : o.ozet}) : null,
    (o.denemeler || []).length ? el("details", {}, el("summary", {sinif: "kucuk", metin: "Kapsama defteri: " + o.denemeler.length + " hipotez"}),
      el("div", {sinif: "tablo-kap"}, el("table", {sinif: "tablo kucuk"}, el("tbody", {}, ...(o.denemeler || []).map((x) => el("tr", {},
        el("td", {sinif: "mono", stil: "width:70px", metin: x.dizi_id || "–"}), el("td", {metin: x.hipotez || ""}), el("td", {sinif: "soluk", metin: x.gozlem || ""}))))))) : null);
  const bul = (d.bulgular || []).map((b) => { const s = b.siniflandirma || {}; const c = sonucSinifi(b.sonuc);
    return el("div", {sinif: "kart bulgu", stil: "margin-bottom:10px"}, el("div", {sinif: "bulgu-bas"}, el("div", {}, el("div", {sinif: "ad", metin: (s.suclu_cerceve || b.dizi_id)}),
      el("div", {sinif: "kucuk soluk mono", metin: (s.kaynak_konum || b.durum) + " · " + (b.sinif || "")})), rozet(SONUC[c][0], SONUC[c][1])),
      el("div", {sinif: "zincir"}, ...(b.asamalar || []).map((a) => { const [k, v] = Object.entries(a)[0]; if (k === "denetci") return el("span", {sinif: "halka " + (v.karar === "gercek" ? "gecti" : "uyari"), title: v.neden || "", metin: "denetçi: " + (v.karar || "?")});
        const ok = /yeniden üretildi|uzaktan-dos|bellek-guvenligi|tanimsiz|kilitlenme|doğrulandı/.test(String(v)); return el("span", {sinif: "halka " + (ok ? "gecti" : "kaldi"), title: String(v), metin: (ok ? "✓ " : "✗ ") + k}); })),
      el("details", {}, el("summary", {sinif: "kucuk", metin: "Dizi (JSON)"}), el("pre", {sinif: "kod", metin: JSON.stringify(b.dizi, null, 1)})),
      (s.cerceveler || []).length ? el("details", {}, el("summary", {sinif: "kucuk", metin: "Yığın"}), el("pre", {sinif: "kod", metin: (s.cerceveler || []).join("\n")})) : null); });
  const adaylar = d.assert_adaylari || [];
  g.replaceChildren(ust,
    (d.bulgular || []).length ? el("div", {}, el("h2", {sinif: "bolum-baslik", metin: "Kapılara giren diziler"}), ...bul) : el("div", {sinif: "bilgi-kutu", stil: "margin-bottom:12px", metin: "Bu dizilerle çökme ya da kilitlenme gözlenmedi. Bulamadık ≠ yok: denenen hipotezler aşağıdaki kapsama defterindedir."}),
    el("h2", {sinif: "bolum-baslik", metin: "Odaklar"}), ...od.map(odakKart),
    adaylar.length ? el("div", {sinif: "kart ic"}, el("h2", {metin: "Assert haritası (modelsiz) · " + adaylar.length + " aday"}),
      el("div", {sinif: "tablo-kap"}, el("table", {sinif: "tablo kucuk"}, el("thead", {}, el("tr", {}, ...["Konum", "Koşul", "Giriş işleyicisinden yol", "Puan"].map((x) => el("th", {metin: x})))),
        el("tbody", {}, ...adaylar.map((a) => el("tr", {}, el("td", {sinif: "mono", metin: a.dosya + ":" + a.satir}), el("td", {sinif: "mono", metin: a.kosul}),
          el("td", {sinif: "mono soluk", metin: (a.yol || []).join(" › ")}), el("td", {sinif: "mono", metin: a.puan}))))))) : null);
}

// ---------- ekip panosu
const PANO_ETIKET = {senaryo: ["Senaryo", "bilgi"], hipotez: ["Şüphe", "vurgu"], itiraz: ["İtiraz", "kotu"], destek: ["Katılıyor", "iyi"], zincir: ["Birleştirdi", "mor"], secim: ["Lider seçimi", ""], kanit: ["Kanıt sonucu", "uyari"]};
// ---------- ekip akışı: ajanların ortak pano üzerinden birlikte çalışmasının oynatılabilir görünümü
const AKIS_RENK = {senaryo: "--bilgi", hipotez: "--vurgu", destek: "--iyi", itiraz: "--kotu", zincir: "--mor", secim: "--metin2", kanit: "--uyari"};
// Her ajanın amblemi (24'lük ızgarada çizgi ikon), rengi, unvanı ve sade dille görevi
const AJANLAR = {
  lider: {ad: "Lider", unvan: "Stratejist", renk: "--vurgu", ikon: "M5 21V4M5 4h11l-2.5 4 2.5 4H5",
    gorev: "Nereye bakılacağına karar verir: saldırı senaryolarını yazar, sonunda hangi şüphelerin sınanacağını seçer."},
  protokol: {ad: "Protokol", unvan: "Saldırgan gözü", renk: "--bilgi", ikon: "M12 13v8M8.5 9.5a5 5 0 017 0M5.5 6.5a9 9 0 0113 0M12 13.2a1.2 1.2 0 100-2.4 1.2 1.2 0 000 2.4z",
    gorev: "Kendini saldırganın yerine koyar: ağdan gelen hangi alan bu koda kadar ulaşabiliyor?"},
  bellek: {ad: "Bellek", unvan: "Taşma avcısı", renk: "--mor", ikon: "M7 7h10v10H7zM10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4",
    gorev: "Bellek hatalarını arar: arabelleğin dışına okuma ya da yazma, silinmiş belleği kullanma."},
  tamsayi: {ad: "Tamsayı", unvan: "Hesap denetçisi", renk: "--uyari", ikon: "M5 9h14M5 15h14M10 4L8 20M16 4l-2 16",
    gorev: "Uzunluk ve boyut hesaplarını denetler: eksiye düşen, taşan ya da yanlış karşılaştırılan sayılar."},
  durum: {ad: "Durum", unvan: "Akış takipçisi", renk: "--iyi", ikon: "M4 5h5v5H4zM15 5h5v5h-5zM9.5 15h5v5h-5zM9 7.5h6M17.5 10l-4 5M6.5 10l4 5",
    gorev: "Mesajların sırasına bakar: beklenmedik sırada gelen ya da yarım kalan işlemler sistemi nasıl etkiler?"},
  orkestrator: {ad: "Orkestratör", unvan: "Hakem · model değil", renk: "--metin2", ikon: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6zM8.5 12l2.5 2.5 4.5-4.5",
    gorev: "Yapay zekâ değildir. Seçilen şüpheleri kanıt ekibine (kanıtçı, denetçi, yamacı) sınatır, sonuçları kendisi yeniden çalıştırır ve 'bulundu' kararını yalnız o verir."},
};
const ALT_ROL = {kanitci: "Kanıtçı", denetci: "Denetçi", yamaci: "Yamacı"};
const ajanOf = (rol) => { rol = String(rol || ""); if (ALT_ROL[rol]) return "orkestrator";
  return rol.replace(/^uzman_/, "").replace(/_(capraz|secim|geri.*)$/, ""); };
const ajanBilgi = (a) => AJANLAR[a] || {ad: a[0].toUpperCase() + a.slice(1), unvan: "Uzman", renk: "--metin2", ikon: "M12 12a4 4 0 100-8 4 4 0 000 8zM4 21a8 8 0 0116 0", gorev: "Uzman ajan."};
const TUR_YAZI = {"okuma-tasmasi": "bellek dışından okuma", "yazma-tasmasi": "bellek dışına yazma", "tamsayi-tasmasi": "sayı taşması", tamsayi: "sayı taşması",
  "null-deref": "boş işaretçi kullanımı", "serbest-sonrasi": "silinmiş belleği kullanma"};
const SONUC_YAZI = {yamalandi: "hata gerçek, yaması da doğrulandı", dogrulandi: "hata gerçek", belirsiz: "sonuç belirsiz", elendi: "yanlış alarm, elendi", kanitlanamadi: "kanıtlanamadı"};
const KAPI_SADE = {K1: "Tekrar çöküyor mu?", K2: "Hata hedef kodda mı?", D1: "Etki iddiası tutarlı mı?", D2: "Alıntılar koddakiyle aynı mı?", Y1: "Yama hatayı gideriyor mu?", Y2: "Yama yeni hata açıyor mu?"};
const ARAC_YAZI = {
  kod_ara: (a) => `Kodda “${a.desen || a.metin || "?"}” aradı`, islev_kaynagi: (a) => `${a.ad || "bir"} işlevinin kaynağını okudu`,
  dosya_oku: (a) => `${a.yol || "bir dosya"} dosyasını okudu${a.bas ? " (satır " + a.bas + (a.son ? "–" + a.son : "") + ")" : ""}`,
  cagiranlari_bul: (a) => `${a.ad || a.islev || "işlevi"} kimlerin çağırdığına baktı`, gercekleri_listele: () => "Ekibin ortak notlarına baktı",
  gercek_kaydet: (a) => `Ortak hafızaya not düştü: ${(a.iddia || "").slice(0, 90)}`, harness_derle: () => "Bir test programı (harness) yazıp derledi",
  harness_calistir: (a) => `Test programını ${a.sure || a.saniye || ""} sn rastgele girdilerle çalıştırdı (fuzz)`, girdi_dene: () => "Hazırladığı bir girdiyi denedi",
  yama_uygula: () => "Bir yama yazıp uyguladı"};
const kisa = (s, n) => { s = String(s || ""); return s.length > n ? s.slice(0, n - 1) + "…" : s; };
function cumle(i) {
  const c = i.icerik || {}; const A = ajanBilgi(i.yazar).ad;
  if (i.tur === "senaryo") return `${A} bir saldırı senaryosu önerdi: “${c.baslik}”.`;
  if (i.tur === "hipotez") return `${A}, ${c.islev} işlevinde ${TUR_YAZI[c.tur] || "bir hata"} olabileceğinden şüpheleniyor (güven %${Math.round((c.guven || 0) * 100)}).`;
  if (i.tur === "destek") return `${A}, ${i.hedef} şüphesine katılıyor.`;
  if (i.tur === "itiraz") return `${A}, ${i.hedef} şüphesine itiraz ediyor.`;
  if (i.tur === "zincir") return `${A}, ${i.hedef} şüphesini başka bir zayıflıkla birleştirdi.`;
  if (i.tur === "secim") return `Lider, gerçekten sınanmak üzere ${(c.secilenler || []).join(", ")} şüphelerini seçti.`;
  if (i.tur === "kanit") return `Hakem ${i.hedef} şüphesini çalıştırarak sınadı: ${SONUC_YAZI[sonucSinifi(c.sonuc)]}.`;
  return "";
}
const svg = (etiket, oz = {}, ...c) => { const e = document.createElementNS("http://www.w3.org/2000/svg", etiket); for (const [k, v] of Object.entries(oz)) if (v !== null && v !== undefined) e.setAttribute(k, v); c.flat().forEach((x) => x && e.append(x)); return e; };
function amblem(a, boyut = 40) {
  const b = ajanBilgi(a);
  return el("span", {sinif: "amblem", stil: `--r:var(${b.renk});width:${boyut}px;height:${boyut}px`},
    svg("svg", {viewBox: "0 0 24 24", width: boyut * 0.55, height: boyut * 0.55, fill: "none", stroke: "currentColor", "stroke-width": 1.8, "stroke-linecap": "round", "stroke-linejoin": "round"}, svg("path", {d: b.ikon})));
}

function akisSekme(g, k, pano, bulgular, kayit) {
  const iletiler = pano.filter((i) => PANO_ETIKET[i.tur]);
  if (!iletiler.length) { g.replaceChildren(el("div", {sinif: "bos", metin: "Bu koşumun ekip panosu boş."})); return; }
  const meta = k.meta || {}; const par = meta.parametreler || {};
  const modelOf = (r) => (meta.roller_model || {})[r] || par["model_" + r] || par["model_uzman_" + r] || null;
  const yazarOf = (pid) => (pano.find((i) => i.id === pid) || {}).yazar;
  const etkinlik = (kayit || []).filter((e) => e.rol && (e.olay === "arac" || e.olay === "dusunce"));
  const uzmanlar = [...new Set(iletiler.map((i) => i.yazar))].filter((y) => y !== "lider" && y !== "orkestrator");
  // ---- yerleşim (viewBox 820x470)
  const W = 820, H = 470, MX = 410, MY = 235;
  const poz = {pano: [MX, MY], lider: [80, MY], orkestrator: [740, MY]};
  const ustSira = uzmanlar.filter((_, n) => n % 2 === 0), altSira = uzmanlar.filter((_, n) => n % 2 === 1);
  [[ustSira, 70], [altSira, 380]].forEach(([liste, y]) => liste.forEach((u, n) => {
    poz[u] = [liste.length === 1 ? MX : 250 + n * (320 / (liste.length - 1)), y];
  }));
  const dugumler = ["lider", ...uzmanlar, "orkestrator"];
  const renk = (t) => `var(${AKIS_RENK[t] || "--metin3"})`;
  const uc = (i) => {
    const a = i.yazar in poz ? i.yazar : "orkestrator";
    let b = "pano";
    if (i.hedef && ["destek", "itiraz", "zincir"].includes(i.tur)) b = yazarOf(i.hedef) || "pano";
    if (b === a) b = "pano";
    return [a, b];
  };
  const yolD = (a, b) => {
    const [x1, y1] = poz[a], [x2, y2] = poz[b];
    if (b === "pano" || a === "pano") return `M${x1},${y1} L${x2},${y2}`;
    const cx = (x1 + x2) / 2 + (MX - (x1 + x2) / 2) * 0.9, cy = (y1 + y2) / 2 + (MY - (y1 + y2) / 2) * 0.9;
    return `M${x1},${y1} Q${cx},${cy} ${x2},${y2}`;
  };
  let adim = iletiler.length, secili = {tur: "ileti", deger: iletiler.length - 1}, ajanSekme = "yazdi", oynuyor = null;
  const azHareket = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const cizim = svg("svg", {viewBox: `0 0 ${W} ${H}`, class: "akis-svg", role: "img", "aria-label": "Ajanların ortak pano üzerinden haberleşmesi"});
  const kenarKat = svg("g"), aktifKat = svg("g"), dugumKat = svg("g"), balonKat = svg("g");
  cizim.append(kenarKat, aktifKat, dugumKat, balonKat);
  const panel = el("div", {sinif: "kart ic akis-panel"});
  const seritKap = el("div", {sinif: "yigin", stil: "gap:6px"});
  const kaydirac = el("input", {type: "range", min: 1, max: iletiler.length, value: adim, sinif: "akis-kaydirac", "aria-label": "Zaman çizgisi"});
  const oynat = el("button", {sinif: "dugme birincil", metin: "▶ Baştan oynat"});
  const adimYazi = el("div", {sinif: "akis-anlati"});
  const hiz = el("select", {"aria-label": "Hız"}, ...[["1400", "Yavaş"], ["700", "Normal"], ["250", "Hızlı"]].map(([v, m]) => el("option", {value: v, selected: v === "700" ? true : null}, m)));

  const kanitlanan = bulgular.filter((b) => ["yamalandi", "dogrulandi"].includes(sonucSinifi(b.sonuc))).length;
  const kpi = (etiket, deger, alt) => el("div", {sinif: "kart kpi"}, el("div", {sinif: "etiket", metin: etiket}), el("div", {sinif: "deger", metin: deger}), alt ? el("div", {sinif: "alt", metin: alt}) : null);
  const sayilar = el("div", {sinif: "izgara k3", stil: "margin-bottom:16px"},
    kpi("Birlikte çalışan ajan", sayi(dugumler.length), uzmanlar.length + " uzman, bir lider ve bir hakem"),
    kpi("Panoya yazılan mesaj", sayi(iletiler.length), sayi(iletiler.filter((i) => i.tur === "hipotez").length) + " şüphe, " + sayi(iletiler.filter((i) => ["destek", "itiraz", "zincir"].includes(i.tur)).length) + " karşılıklı yorum"),
    kpi("Kanıtlanan hata", sayi(kanitlanan) + " / " + sayi(bulgular.length), "sınanan şüphelerden gerçek çıkanlar"));

  function ciz() {
    const gorulen = iletiler.slice(0, adim);
    const son = gorulen[gorulen.length - 1];
    const say = {}; const yazarSay = {};
    gorulen.forEach((i) => { const [a, b] = uc(i); const key = a + ">" + b + ">" + i.tur; say[key] = (say[key] || 0) + 1; yazarSay[i.yazar] = (yazarSay[i.yazar] || 0) + 1; });
    kenarKat.replaceChildren(...Object.entries(say).map(([key, n]) => { const [a, b, t] = key.split(">");
      return svg("path", {d: yolD(a, b), fill: "none", stroke: renk(t), "stroke-opacity": 0.3, "stroke-width": Math.min(1.2 + n * 0.7, 9), "stroke-linecap": "round"}); }));
    aktifKat.replaceChildren();
    if (son) {
      const [a, b] = uc(son); const d = yolD(a, b);
      aktifKat.append(svg("path", {d, fill: "none", stroke: renk(son.tur), "stroke-width": 3, "stroke-linecap": "round", class: azHareket ? "" : "akis-akan"}));
      if (!azHareket) { const nokta = svg("circle", {r: 6, fill: renk(son.tur)}); nokta.append(svg("animateMotion", {dur: "0.6s", path: d, fill: "freeze"})); aktifKat.append(nokta); }
    }
    const aktif = son && (son.yazar in poz ? son.yazar : "orkestrator");
    const dugum = (ad, [x, y]) => {
      const b = ajanBilgi(ad); const R = ad === "lider" || ad === "orkestrator" ? 34 : 30;
      const sec = secili.tur === "ajan" && secili.deger === ad;
      const grup = svg("g", {class: "akis-dugum" + (ad === aktif ? " aktif" : "") + (sec ? " secili" : ""), tabindex: 0, role: "button",
        "aria-label": b.ad + ", " + b.unvan, transform: `translate(${x},${y})`, style: `--r:var(${b.renk})`});
      grup.append(svg("circle", {r: R + 6, class: "hale"}));
      grup.append(ad === "orkestrator" ? svg("rect", {x: -R, y: -R, width: 2 * R, height: 2 * R, rx: 12, class: "govde"}) : svg("circle", {r: R, class: "govde"}));
      const s = R * 0.95;
      grup.append(svg("g", {transform: `translate(${-s / 2},${-s / 2}) scale(${s / 24})`, class: "ikon"}, svg("path", {d: b.ikon})));
      const t = svg("text", {"text-anchor": "middle", y: R + 20, class: "ad"}); t.textContent = b.ad; grup.append(t);
      const t2 = svg("text", {"text-anchor": "middle", y: R + 36, class: "alt"});
      t2.textContent = [b.unvan, modelOf(ad)].filter(Boolean).join(" · "); grup.append(t2);
      if (yazarSay[ad]) { const rz = svg("g", {transform: `translate(${R * 0.75},${-R * 0.75})`, class: "rozet-svg"});
        rz.append(svg("circle", {r: 10})); const tt = svg("text", {"text-anchor": "middle", y: 4}); tt.textContent = yazarSay[ad]; rz.append(tt); grup.append(rz); }
      const sec_ = () => { secili = {tur: "ajan", deger: ad}; ajanSekme = "yazdi"; ciz(); };
      grup.addEventListener("click", sec_);
      grup.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); sec_(); } });
      return grup;
    };
    const panoG = svg("g", {class: "akis-dugum pano", transform: `translate(${MX},${MY})`});
    panoG.append(svg("rect", {x: -70, y: -34, width: 140, height: 68, rx: 14, class: "govde"}));
    const pt = svg("text", {"text-anchor": "middle", y: -4, class: "ad"}); pt.textContent = "Ortak pano"; panoG.append(pt);
    const pt2 = svg("text", {"text-anchor": "middle", y: 15, class: "alt"}); pt2.textContent = gorulen.length + " mesaj"; panoG.append(pt2);
    dugumKat.replaceChildren(panoG, ...dugumler.map((d) => dugum(d, poz[d])));
    // konuşma balonu: o an konuşan ajanın söylediği, sade dille
    balonKat.replaceChildren();
    if (son && aktif) {
      const [x, y] = poz[aktif]; const metin = kisa(cumle(son), 40);
      const gen = Math.min(300, 16 + metin.length * 6.4);
      const R = aktif === "lider" || aktif === "orkestrator" ? 34 : 30;
      const by = y < MY - 40 ? y + R + 46 : y > MY + 40 ? y - R - 40 : y - R - 34;   // üst sıra: altına; alt sıra ve yanlar: üstüne
      const bx = Math.max(8, Math.min(W - gen - 8, x - gen / 2));
      const bg = svg("g", {class: "balon", style: `--r:var(${ajanBilgi(aktif).renk})`});
      bg.append(svg("rect", {x: bx, y: by, width: gen, height: 30, rx: 10}));
      const bt = svg("text", {x: bx + 10, y: by + 20}); bt.textContent = metin; bg.append(bt);
      balonKat.append(bg);
    }
    const secim = gorulen.filter((i) => i.tur === "secim").pop();
    if (!secim) seritKap.replaceChildren(el("div", {sinif: "kucuk soluk", metin: "Lider henüz sınanacak şüpheleri seçmedi. Seçince burada görünecek."}));
    else seritKap.replaceChildren(...((secim.icerik || {}).secilenler || []).map((pid) => {
      const kanit = gorulen.find((i) => i.tur === "kanit" && i.hedef === pid);
      const b = bulgular.find((x) => x.pano_id === pid) || {};
      const h = pano.find((x) => x.id === pid) || {}; const c = sonucSinifi(kanit && (kanit.icerik || {}).sonuc);
      return el("div", {sinif: "akis-serit" + (kanit && kanit === son ? " yeni" : "")},
        el("a", {href: "#", sinif: "mono", metin: pid, onclick: (e) => { e.preventDefault(); git(pid); }}),
        el("div", {}, el("code", {sinif: "kucuk", metin: (h.icerik || {}).islev || b.islev || ""}), el("div", {sinif: "kucuk soluk", metin: TUR_YAZI[(h.icerik || {}).tur] || ""})),
        kanit ? kapilar(b.asamalar, true).el : el("div", {sinif: "zincir"}, el("span", {sinif: "halka yok", metin: "sınanıyor…"})),
        kanit ? rozet(SONUC[c][0], SONUC[c][1]) : rozet("sırada"));
    }));
    kaydirac.value = adim;
    adimYazi.replaceChildren(
      el("span", {sinif: "mono soluk", metin: `${adim}/${iletiler.length}`}), son ? amblem(son.yazar in poz ? son.yazar : "orkestrator", 24) : "", el("span", {metin: son ? cumle(son) : ""}));
    paneliCiz();
  }

  function git(pid) { const n = iletiler.findIndex((i) => i.id === pid); if (n < 0) return; durdur(); adim = n + 1; secili = {tur: "ileti", deger: n}; ciz(); }
  function etkinlikEl(e) {
    if (e.olay === "dusunce") return el("div", {sinif: "akis-olay dusunce"},
      el("div", {sinif: "kucuk soluk", metin: "💭 " + (ALT_ROL[e.rol] ? ALT_ROL[e.rol] + " düşündü" : "Düşündü") + (e.zaman ? " · " + new Date(e.zaman * 1000).toLocaleTimeString("tr-TR") : "")}),
      e.metin ? el("div", {metin: e.metin}) : null,
      e.akil ? el("details", {}, el("summary", {sinif: "kucuk", metin: "Modelin iç düşünme metni"}), el("div", {sinif: "kucuk sar", metin: e.akil})) : null);
    const f = ARAC_YAZI[e.ad]; const a = e.arg || {};
    return el("div", {sinif: "akis-olay arac"},
      el("div", {sinif: "kucuk soluk", metin: "🔎 " + (ALT_ROL[e.rol] ? ALT_ROL[e.rol] + " · " : "") + (e.zaman ? new Date(e.zaman * 1000).toLocaleTimeString("tr-TR") : "")}),
      el("div", {metin: f ? f(a) : e.ad}),
      el("details", {}, el("summary", {sinif: "kucuk", metin: "Teknik ayrıntı"}), el("code", {sinif: "kucuk", metin: e.ad + " " + JSON.stringify(a)}),
        e.cikti ? el("pre", {sinif: "kod", stil: "max-height:220px", metin: e.cikti}) : null));
  }
  function paneliCiz() {
    const anZaman = (iletiler[adim - 1] || {}).zaman || Infinity;
    if (secili.tur === "ajan") {
      const r = secili.deger; const b = ajanBilgi(r);
      const yazdi = iletiler.slice(0, adim).filter((i) => i.yazar === r);
      const ajanEt = etkinlik.filter((e) => ajanOf(e.rol) === r && (e.zaman || 0) <= anZaman);
      const bakti = ajanEt.filter((e) => e.olay === "arac"), dusundu = ajanEt.filter((e) => e.olay === "dusunce");
      const sekme = (ad, m, n) => el("button", {sinif: "cip" + (ajanSekme === ad ? " aktif" : ""), onclick: () => { ajanSekme = ad; paneliCiz(); }}, m + " ", el("span", {sinif: "soluk", metin: sayi(n)}));
      let icerik;
      if (ajanSekme === "yazdi") icerik = yazdi.length ? yazdi.slice().reverse().map((i) => el("a", {href: "#", sinif: "akis-olay", onclick: (e) => { e.preventDefault(); git(i.id); }},
        el("div", {sinif: "satir kucuk soluk"}, el("span", {sinif: "mono", metin: i.id}), rozet(PANO_ETIKET[i.tur][0], PANO_ETIKET[i.tur][1])), el("div", {metin: cumle(i)}),
        (i.icerik || {}).gerekce || (i.icerik || {}).aciklama ? el("div", {sinif: "kucuk soluk", metin: "“" + kisa((i.icerik || {}).gerekce || (i.icerik || {}).aciklama, 160) + "”"}) : null))
        : [el("div", {sinif: "kucuk soluk", metin: "Bu ana kadar panoya bir şey yazmadı."})];
      else if (ajanSekme === "bakti") icerik = bakti.length ? bakti.slice().reverse().map(etkinlikEl) : [el("div", {sinif: "kucuk soluk", metin: "Bu koşumun kaydında bu ajanın araç kullanımı yok."})];
      else icerik = dusundu.length ? dusundu.slice().reverse().map(etkinlikEl) : [el("div", {sinif: "kucuk soluk", metin: "Bu koşumun kaydında bu ajanın düşünce metni yok (yalnız 9 Aralık 2026 sonrası koşumlarda kaydedilir)."})];
      panel.replaceChildren(
        el("div", {sinif: "satir", stil: "gap:12px;margin-bottom:8px"}, amblem(r, 48), el("div", {}, el("div", {stil: "font-weight:700;font-size:16px", metin: b.ad}), el("div", {sinif: "kucuk soluk", metin: b.unvan}))),
        el("p", {sinif: "kucuk", stil: "margin:0 0 8px", metin: b.gorev}),
        el("div", {sinif: "satir", stil: "margin-bottom:12px"}, modelOf(r) ? rozet("model: " + modelOf(r), "bilgi") : rozet(r === "orkestrator" ? "yapay zekâ değil" : "model bilgisi yok")),
        el("div", {sinif: "filtre", stil: "margin-bottom:8px"}, sekme("yazdi", "Yazdıkları", yazdi.length), sekme("bakti", "Baktıkları", bakti.length), sekme("dusundu", "Düşündükleri", dusundu.length)),
        el("div", {sinif: "akis-liste"}, ...icerik));
      return;
    }
    const i = iletiler[Math.min(secili.deger, adim - 1)] || iletiler[adim - 1];
    const a = i.yazar in poz ? i.yazar : "orkestrator";
    const parcalar = [
      el("div", {sinif: "satir", stil: "gap:10px;margin-bottom:10px"}, amblem(a, 40), el("div", {}, el("div", {stil: "font-weight:650", metin: ajanBilgi(a).ad}),
        el("div", {sinif: "kucuk soluk", metin: (i.zaman ? new Date(i.zaman * 1000).toLocaleTimeString("tr-TR") + " · " : "") + "mesaj " + i.id}))),
      el("div", {sinif: "akis-cumle", metin: cumle(i)}),
      el("details", {stil: "margin-top:8px"}, el("summary", {sinif: "kucuk", metin: "Mesajın tamamı"}), panoIletiEl(i, git))];
    const once = etkinlik.filter((e) => ajanOf(e.rol) === a && e.olay === "dusunce" && (e.zaman || 0) <= (i.zaman || 0)).pop();
    if (once && once.metin) parcalar.push(el("div", {sinif: "akis-olay dusunce", stil: "margin-top:10px"}, el("div", {sinif: "kucuk soluk", metin: "💭 " + (ALT_ROL[once.rol] ? ALT_ROL[once.rol] + " bu sonuçtan önce ne düşünüyordu" : "Bu mesajdan önce ne düşünüyordu")}), el("div", {metin: kisa(once.metin, 400)})));
    const ilgili = i.tur === "kanit" || i.tur === "hipotez" ? bulgular.find((b) => b.pano_id === (i.tur === "kanit" ? i.hedef : i.id)) : null;
    if (ilgili && i.tur === "kanit") parcalar.push(el("div", {stil: "margin-top:12px"}, el("div", {sinif: "kucuk", stil: "font-weight:650;margin-bottom:4px", metin: "Kanıt kapıları"}),
      el("div", {sinif: "yigin", stil: "gap:4px"}, ...Object.entries(KAPI_SADE).map(([kp, soru]) => { const d = kapilar(ilgili.asamalar).durum(kp);
        return el("div", {sinif: "satir kucuk", stil: "gap:8px"}, el("span", {sinif: "halka " + d, stil: "border-radius:6px;padding:2px 8px", metin: kp}), el("span", {metin: soru}),
          el("span", {sinif: "soluk", stil: "margin-left:auto", metin: {gecti: "evet", kaldi: "hayır", uyari: "uyarı", yok: "—"}[d]})); })),
      el("a", {href: "#/kosum/" + k.id + "/bulgular", sinif: "kucuk", stil: "display:inline-block;margin-top:8px", metin: "Kanıtın tamamı: çökme çıktısı ve yama →"})));
    if (i.hedef) { const h = pano.find((x) => x.id === i.hedef); if (h && PANO_ETIKET[h.tur]) parcalar.push(el("div", {stil: "margin-top:12px"}, el("div", {sinif: "kucuk soluk", metin: "Yanıt verdiği mesaj"}),
      el("a", {href: "#", sinif: "akis-olay", onclick: (e) => { e.preventDefault(); git(h.id); }}, el("div", {sinif: "satir kucuk soluk"}, amblem(h.yazar in poz ? h.yazar : "orkestrator", 22), el("span", {sinif: "mono", metin: h.id})), el("div", {metin: cumle(h)})))); }
    panel.replaceChildren(...parcalar);
  }
  function durdur() { if (oynuyor) { clearInterval(oynuyor); oynuyor = null; oynat.textContent = "▶ Baştan oynat"; } }
  oynat.onclick = () => {
    if (oynuyor) { durdur(); oynat.textContent = "▶ Sürdür"; return; }
    if (adim >= iletiler.length) adim = 0;
    oynat.textContent = "❚❚ Duraklat";
    oynuyor = setInterval(() => { if (!document.body.contains(cizim)) return durdur(); adim++; if (secili.tur !== "ajan") secili = {tur: "ileti", deger: adim - 1}; ciz(); if (adim >= iletiler.length) durdur(); }, Number(hiz.value));
  };
  hiz.onchange = () => { if (oynuyor) { durdur(); oynat.onclick(); } };
  kaydirac.oninput = () => { durdur(); adim = Number(kaydirac.value); if (secili.tur !== "ajan") secili = {tur: "ileti", deger: adim - 1}; ciz(); };
  const ornek = meta.ornek ? el("div", {sinif: "bilgi-kutu kucuk", stil: "margin-bottom:12px", metin: "Örnek veri: " + meta.ornek}) : null;
  const anlatim = el("div", {sinif: "kart ic akis-giris"},
    el("div", {stil: "font-weight:650;margin-bottom:4px", metin: "Bu ekran ne anlatıyor?"}),
    el("div", {sinif: "kucuk", metin: "Yapay zekâ ajanları bir ekip gibi hata arar. Lider nereye bakılacağını söyler; uzmanlar şüphelerini ortak panoya yazar, birbirine katılır ya da itiraz eder. Lider en güçlü şüpheleri seçer. Orkestratör (yapay zekâ değil) bunları gerçekten çalıştırarak sınar: ancak bütün kapılardan geçen hata 'bulundu' sayılır. Oynat'a basın ya da bir ajana tıklayın."}));
  g.replaceChildren(ornek || "", anlatim, sayilar,
    el("div", {sinif: "akis-izgara"},
      el("div", {sinif: "kart ic"},
        el("div", {sinif: "akis-zaman"}, oynat, hiz, kaydirac),
        adimYazi,
        cizim,
        el("div", {sinif: "akis-hat"},
          el("div", {sinif: "satir", stil: "justify-content:space-between;margin-bottom:6px"}, el("div", {stil: "font-weight:650", metin: "Sınanan şüpheler"}),
            el("details", {sinif: "kucuk akis-sozluk"}, el("summary", {metin: "Kapılar ne demek?"}),
              el("div", {sinif: "yigin", stil: "gap:2px;margin-top:6px"}, ...Object.entries(KAPI_SADE).map(([kp, s]) => el("div", {}, el("b", {metin: kp + " "}), s))))),
          seritKap)),
      panel));
  ciz();
}

function panoIletiEl(i, git) {
  const c = i.icerik || {}; const [et, renk] = PANO_ETIKET[i.tur];
  let govde;
  if (i.tur === "senaryo") govde = el("div", {}, el("b", {metin: c.baslik}), el("div", {sinif: "kucuk", metin: "Giriş: " + (c.giris_noktasi || "–")}),
    el("div", {sinif: "kucuk", metin: "Veri yolu: " + (c.veri_yolu || "–")}), el("div", {sinif: "satir", stil: "margin-top:4px"}, ...(c.hedef_islevler || []).map((x) => rozet(x)), ...(c.bakis_acilari || []).map((x) => rozet("bakış: " + x, "bilgi"))));
  else if (i.tur === "hipotez") govde = el("div", {}, el("div", {sinif: "satir"}, el("code", {metin: (c.islev || "") + (c.satir ? ":" + c.satir : "")}), c.tur ? rozet(c.tur) : null, rozet("güven " + (c.guven ?? "?"))),
    el("div", {stil: "margin-top:4px", metin: c.aciklama}), c.saldirgan_yolu ? el("div", {sinif: "kucuk soluk", metin: "Saldırgan yolu: " + c.saldirgan_yolu}) : null);
  else if (i.tur === "secim") govde = el("div", {}, "Kanıt hattına: ", ...(c.secilenler || []).map((x) => el("a", {href: "#", metin: x + " ", onclick: (e) => { e.preventDefault(); git(x); }})));
  else if (i.tur === "kanit") govde = el("div", {}, rozet(SONUC[sonucSinifi(c.sonuc)][0], SONUC[sonucSinifi(c.sonuc)][1]), " ", el("span", {sinif: "mono kucuk", metin: c.sonuc}));
  else govde = el("div", {metin: c.gerekce || ""});
  return el("div", {sinif: "ileti " + i.tur, id: "ileti-" + i.id},
    el("div", {sinif: "ust-satir"}, el("span", {sinif: "pid", metin: i.id}), rozet(et, renk), el("span", {metin: i.yazar}),
      i.hedef ? el("a", {href: "#", metin: "→ " + i.hedef, onclick: (e) => { e.preventDefault(); git(i.hedef); }}) : null), govde);
}
function panoSekme(g, iletiler) {
  const gorunur = iletiler.filter((i) => PANO_ETIKET[i.tur]);
  if (!gorunur.length) { g.replaceChildren(el("div", {sinif: "bos", metin: "Pano boş."})); return; }
  let yazar = "hepsi";
  const yazarlar = [...new Set(gorunur.map((i) => i.yazar))];
  const say = {}; gorunur.forEach((i) => say[i.tur] = (say[i.tur] || 0) + 1);
  const liste = el("div", {sinif: "yigin", stil: "gap:8px"});
  const ciz = () => liste.replaceChildren(...gorunur.filter((i) => yazar === "hepsi" || i.yazar === yazar).map((i) => panoIletiEl(i, git)));
  function git(pid) { const e = document.getElementById("ileti-" + pid); if (!e) return; e.scrollIntoView({behavior: "smooth", block: "center"}); e.classList.add("vurgulu"); setTimeout(() => e.classList.remove("vurgulu"), 1800); }
  const cipler = el("div", {sinif: "filtre"}, el("span", {sinif: "kucuk soluk", metin: "Yazar:"}),
    ...["hepsi", ...yazarlar].map((y) => el("button", {sinif: "cip" + (y === yazar ? " aktif" : ""), metin: y === "hepsi" ? "Hepsi" : y, onclick: (e) => { yazar = y; [...cipler.querySelectorAll(".cip")].forEach((x) => x.classList.remove("aktif")); e.target.classList.add("aktif"); ciz(); }})));
  g.replaceChildren(el("div", {sinif: "satir", stil: "margin-bottom:12px"}, ...Object.entries(say).map(([t, n]) => rozet(PANO_ETIKET[t][0] + " " + n, PANO_ETIKET[t][1]))), cipler, liste);
  ciz();
}

// ---------- denetim izi
function izSekme(g, olaylar) {
  let tur = "hepsi"; const liste = el("div", {sinif: "kart", stil: "overflow:hidden"});
  const ciz = () => {
    const f = olaylar.filter((o) => tur === "hepsi" || (tur === "arac" ? o.olay === "arac" : o.olay !== "arac")).slice().reverse();
    liste.replaceChildren(...f.slice(0, 600).map((o) => {
      let ozet = "";
      if (o.olay === "arac") ozet = el("div", {}, el("code", {metin: o.ad}), " ", el("span", {sinif: "kucuk soluk mono", metin: JSON.stringify(o.arg || {}).slice(0, 220)}),
        el("details", {}, el("summary", {sinif: "kucuk", metin: "çıktı"}), el("pre", {sinif: "kod", metin: o.cikti || ""})));
      else if (o.olay === "rol_basla") ozet = el("div", {}, el("b", {metin: "▶ " + o.rol}), " ", el("span", {sinif: "kucuk soluk", metin: (o.gorev || "").slice(0, 200)}));
      else if (o.olay === "rol_bitti") ozet = el("div", {}, el("b", {metin: "■ " + o.rol}), el("details", {}, el("summary", {sinif: "kucuk", metin: "sonuç"}), el("pre", {sinif: "kod sar", metin: JSON.stringify(o.sonuc, null, 1)})));
      else ozet = el("span", {sinif: "kucuk", metin: JSON.stringify(o).slice(0, 300)});
      return el("div", {sinif: "olay"}, el("span", {sinif: "mono soluk", metin: o.zaman ? new Date(o.zaman * 1000).toLocaleTimeString("tr-TR") : ""}),
        rozet(o.olay, o.olay === "arac" ? "" : o.olay.startsWith("rol") ? "bilgi" : "uyari"), ozet);
    }));
  };
  const cipler = el("div", {sinif: "filtre"}, ...[["hepsi", "Hepsi"], ["arac", "Araç çağrıları"], ["rol", "Rol olayları"]].map(([a, m]) =>
    el("button", {sinif: "cip" + (a === tur ? " aktif" : ""), metin: m, onclick: (e) => { tur = a; [...cipler.children].forEach((x) => x.classList.remove("aktif")); e.target.classList.add("aktif"); ciz(); }})),
    el("span", {sinif: "kucuk soluk", stil: "margin-left:auto", metin: "Her araç çağrısı kayıt altındadır (en yeni üstte)."}));
  g.replaceChildren(cipler, liste); ciz();
}

// ------------------------------------------------------------------ yeni koşum
async function yeniKosum(kok) {
  baslik("Yeni koşum");
  const profs = await api("/api/profiller");
  let modeller = [];
  api("/api/modeller").then((m) => { modeller = m; document.querySelectorAll("select[data-model]").forEach((s) => {
    const secili = s.value; m.forEach((x) => { if (![...s.options].some((o) => o.value === x.id)) s.append(el("option", {value: x.id, metin: x.id})); }); s.value = secili; }); }).catch(() => {});
  let mod = "tarama";
  const MODLAR = [["tarama", "Geniş tarama", "Huni: tüm hedef işlevlerin envanteri → hızlı triaj → en riskli işlevlere derin inceleme. Kapsam defteri üretir."],
    ["operasyon", "Kırmızı takım operasyonu", "Lider senaryo yazar, dört bakış açısı uzmanı panoda tartışır, seçilenler kanıt hattına girer."],
    ["ajan", "Tekli ajan", "Belirttiğiniz işlevler için avcı → kanıtçı → denetçi → yamacı zinciri (kapalı döngü)."],
    ["varyant", "Yamadan varyant analizi", "Hedefin git geçmişindeki güvenlik düzeltmelerinden hata desenini çıkarır; güncel kodda düzeltilmemiş kardeşleri arar ve kanıt hattına sokar."],
    ["canli", "Canlı lab (durumlu)", "ASan'lı ağ fonksiyonunu (UPF, PFCP) yerel adreste çalıştırır; durumcu ajanı mesaj DİZİLERİ ile durum makinesini dener. Çökme taze süreçte yeniden oynatılır."]];
  const modKap = el("div", {sinif: "mod-sec"});
  const alanKap = el("div");
  const modelSec = (ad, bos = "varsayılan") => el("select", {sinif: "secim", name: ad, "data-model": "1"}, el("option", {value: "", metin: bos}), ...modeller.map((m) => el("option", {value: m.id, metin: m.id})));
  const alan = (etiket, girdi, yardim) => el("div", {}, el("label", {sinif: "etiket", metin: etiket}), girdi, yardim ? el("div", {sinif: "yardim", metin: yardim}) : null);
  const sayiAlan = (ad, v, min, max) => el("input", {sinif: "alan", type: "number", name: ad, value: v, min, max});
  const profSec = el("select", {sinif: "secim", name: "profil"}, ...profs.map((p) => el("option", {value: p.dosya, metin: p.ad + (p.dil === "go" ? " (Go)" : "") + (p.hazir ? "" : " — kaynak hazır değil")})));
  function alanlar() {
    const ortak = [alan("Hedef profili", profSec, "Hedefe özgü derleme ve tip paketleri"), alan("Koşum adı", el("input", {sinif: "alan", name: "ad", placeholder: "boş: otomatik"})),
      alan("Token bütçesi", sayiAlan("butce_token", 3000000, 0, 50000000), "Sınıra yaklaşınca roller toparlanır (EVREN: 15M/gün)"),
      alan("Varsayılan model", modelSec("model_varsayilan", "ortamdaki (FIVEGENT_MODEL_AD)")), alan("Yedek model", modelSec("yedek_model", "yok"), "Birincil düşerse")];
    let ozel = [];
    if (mod === "tarama") ozel = [alan("Triaj sayısı", sayiAlan("triaj", 20, 1, 500), "Envanterin ilk N işlevi"), alan("Derin inceleme", sayiAlan("derin", 3, 0, 50), "En riskli N işlev"),
      alan("İşlev başına hipotez", sayiAlan("hipotez", 3, 1, 10), "Kapalı döngü sınırı"),
      alan("Derin eşiği", el("input", {sinif: "alan", type: "number", name: "derin_esik", value: "0.4", min: "0", max: "1", step: "0.05"}), "Triaj riski bu değeri geçen işlevler derine iner"),
      alan("En az derin", sayiAlan("derin_en_az", 1, 0, 50), "Triaj yanılsa da en riskli N işlev derine iner"),
      alan("Derin model", modelSec("model")), alan("Triaj modeli", modelSec("model_triaj"), "Hızlı bir model önerilir")];
    if (mod === "operasyon") ozel = [alan("Senaryo sayısı", sayiAlan("senaryo", 3, 1, 8)), alan("Kanıta gidecek hipotez", sayiAlan("kanit", 3, 1, 10)),
      ...["lider", "uzman_protokol", "uzman_bellek", "uzman_tamsayi", "uzman_durum", "kanitci", "denetci", "yamaci"].map((r) => alan("Model: " + ROL_AD[r], modelSec("model_" + r)))];
    if (mod === "varyant") ozel = [alan("Şu tarihten beri", el("input", {sinif: "alan", name: "since", value: "2025-01-01"}), "Madencinin bakacağı git geçmişi"),
      alan("Analiz edilecek yama", sayiAlan("yama", 8, 1, 60), "Puanı en yüksek N düzeltme"), alan("Kanıta gidecek aday", sayiAlan("kanit", 4, 0, 20)),
      alan("Varyantçı / kanıtçı modeli", modelSec("model")), alan("Denetçi modeli", modelSec("model_denetci"), "Farklı bir model önerilir")];
    if (mod === "canli") ozel = [alan("Odaklar", el("input", {sinif: "alan", name: "odak", value: "kimlik,sinir,sira,ie,assert"}), "kimlik, sinir, sira, ie, assert (assert: modelsiz assert haritasından aday listesi)"),
      alan("Rol adım bütçesi", sayiAlan("adim_butcesi", 18, 6, 40)), alan("Denetçi modeli", modelSec("model_denetci"))];
    if (mod === "ajan") ozel = [alan("İşlevler", el("input", {sinif: "alan", name: "islevler", placeholder: "ogs_fqdn_parse, ogs_pco_parse"}), "Virgülle; Go metotları Tip.Metot"),
      alan("İşlev başına hipotez", sayiAlan("hipotez", 3, 1, 10)), ...["avci", "kanitci", "denetci", "yamaci"].map((r) => alan("Model: " + ROL_AD[r], modelSec("model_" + r)))];
    if ((mod === "canli" || mod === "varyant") && [...profSec.options].some((o) => o.value === "open5gs-ubsan.json")) profSec.value = "open5gs-ubsan.json";
    alanKap.replaceChildren(el("div", {sinif: "form-izgara"}, ...ortak, ...ozel),
      mod === "operasyon" ? el("div", {stil: "margin-top:14px"}, alan("Operasyon kapsamı", el("textarea", {sinif: "alan", name: "kapsam", placeholder: "Örn. ağdan gelen NAS/GTP/PFCP mesajlarını ayrıştıran yardımcılar (lib/proto, lib/core). Hedef işlevler derlenebilen kütüphanelerde olmalı."}),
        "Liderin saldırı yüzeyini çıkaracağı alanı tarif edin")) : null);
  }
  for (const [ad, m, a] of MODLAR) modKap.append(el("div", {sinif: "mod" + (ad === mod ? " secili" : ""), onclick: (e) => { mod = ad; [...modKap.children].forEach((x) => x.classList.remove("secili")); e.currentTarget.classList.add("secili"); alanlar(); }},
    el("b", {metin: m}), el("p", {metin: a})));
  alanlar();
  const form = el("form", {onsubmit: async (e) => {
    e.preventDefault();
    const v = {tur: mod}; new FormData(form).forEach((d, k) => { if (d !== "") v[k] = d; });
    const btn = $("button[type=submit]", form); btn.disabled = true;
    try { const r = await api("/api/kosum", v); bildir("Koşum başlatıldı."); location.hash = "#/kosum/" + r.id + "/iz"; }
    catch (err) { bildir("Başlatılamadı: " + err.message); btn.disabled = false; }
  }}, el("div", {sinif: "kart ic"}, el("h2", {metin: "1 · Mod"}), modKap), el("div", {sinif: "kart ic", stil: "margin-top:16px"}, el("h2", {metin: "2 · Ayarlar"}), alanKap),
    el("div", {sinif: "satir", stil: "margin-top:16px;justify-content:flex-end"}, el("span", {sinif: "kucuk soluk", metin: "Koşum sunucuda arka planda çalışır; sayfayı kapatabilirsiniz."}),
      el("button", {sinif: "dugme birincil", type: "submit", metin: "Koşumu başlat"})));
  kok.replaceChildren(el("div", {sinif: "uyari-kutu", stil: "margin-bottom:16px", metin: "Kapsam: yalnız kum havuzundaki açık kaynak / kendi kodunuz. Canlı ağa ya da gerçek sisteme dokunulmaz; kanıt, yeniden üretilebilen ASan çökmesi ya da Go paniğidir. Model çağrıları seçilen sağlayıcıya kaynak kod ve çökme özeti gönderir."}), form);
}

// ------------------------------------------------------------------ profiller
async function profiller(kok) {
  baslik("Hedefler ve tipler");
  const [profs, tipler] = await Promise.all([api("/api/profiller"), api("/api/tipler")]);
  kok.replaceChildren(el("h2", {sinif: "bolum-baslik", metin: "Hedef profilleri"}),
    el("div", {sinif: "izgara k3"}, ...profs.map((p) => el("div", {sinif: "kart ic"},
      el("div", {sinif: "satir", stil: "justify-content:space-between"}, el("b", {metin: p.ad}), el("div", {sinif: "satir"}, rozet(p.dil === "go" ? "Go · yerleşik fuzz" : "C · ASan/libFuzzer", p.dil === "go" ? "bilgi" : "vurgu"),
        rozet(p.hazir ? "kaynak hazır" : "derlenmedi", p.hazir ? "iyi" : "uyari"))),
      el("p", {sinif: "kucuk", metin: p.aciklama}), el("div", {sinif: "kucuk soluk", metin: "Giriş noktaları: " + (p.giris_noktalari || "–")}),
      el("div", {sinif: "satir", stil: "margin-top:8px"}, ...(p.tipler || []).map((t) => rozet(t, "mor"))),
      el("details", {}, el("summary", {sinif: "kucuk", metin: "Derleme tarifi"}), el("pre", {sinif: "kod sar", metin: p.derleme_tarifi || "–"}))))),
    el("h2", {sinif: "bolum-baslik", stil: "margin-top:26px", metin: "Kaynak tipi paketleri (oyun kitapları)"}),
    el("div", {sinif: "izgara k2"}, ...tipler.map((t) => el("div", {sinif: "kart ic"}, el("b", {metin: t.ad}), el("p", {sinif: "kucuk soluk", metin: t.aciklama}),
      el("details", {}, el("summary", {sinif: "kucuk", metin: "Oyun kitabı (" + (t.oyun_kitabi || []).length + ")"}), el("ul", {sinif: "kucuk"}, ...(t.oyun_kitabi || []).map((m) => el("li", {metin: m})))),
      el("details", {}, el("summary", {sinif: "kucuk", metin: "Bakış açısı ekleri"}), tanim(Object.entries(t.bakis_ekleri || {})))))));
}

// ------------------------------------------------------------------ kıyas (5GENT-Bench)
async function kiyas(kok) {
  baslik("Kıyas: 5GENT-Bench");
  const t = await api("/api/kiyas");
  if (t.yok) { kok.replaceChildren(el("div", {sinif: "bos", metin: "Henüz kıyas tablosu yok: python3 fivegent/kiyas/tablo.py"})); return; }
  const kisa = {taban_v0: "Temel tarama", v0_ajan: "Ajan v0", desen_v01: "Desen v0.1", desen_v011: "Desen v0.1.1", ajan_v01: "Ajan v0.1", ajan_v02: "Ajan v0.2", hibrit_v01: "Hibrit", v03: "v0.3"};
  const kpi = (y) => {
    const o = t.ozet[y.anahtar] || {};
    return el("div", {sinif: "kart kpi"}, el("div", {sinif: "etiket", metin: y.ad}),
      el("div", {sinif: "deger", metin: o.olculen ? (o.bulunan_hedef_dosyada ?? o.bulunan) + " / " + o.olculen : "–", stil: o.bulunan ? "color:var(--iyi)" : null}),
      el("div", {sinif: "alt", metin: (y.model ? (o.token ? sayi(o.token) + " token · " : "") : "modelsiz · ") + (o.sure_sn ? sure(o.sure_sn) : "")}));
  };
  const hucre = (h) => {
    if (!h) return el("td", {}, el("span", {sinif: "soluk", metin: "–"}));
    const ipucu = ["dizi: " + sayi(h.dizi), "çöken: " + sayi(h.coken), h.token ? "token: " + sayi(h.token) : null, h.sure_sn ? "süre: " + sure(h.sure_sn) : null,
      h.konumlar && h.konumlar.length ? "konum: " + h.konumlar.join(", ") : null, h.puanlama === 2 ? "yeniden puanlandı" : null].filter(Boolean).join("\n");
    const r = !h.bulundu ? rozet("✗", "kotu") : h.hedefte === false ? rozet("✓ başka dosya", "uyari")
      : rozet(h.ajan_buldu === false && h.desen_buldu ? "✓ katalog" : h.kapidan === false ? "✓ (kapı: hayır)" : "✓ bulundu", "iyi");
    return el("td", {title: ipucu}, r);
  };
  const tb = el("tbody", {});
  for (const h of t.hatalar) {
    const c = t.hucreler[h.id] || {};
    tb.append(el("tr", {}, el("td", {}, el("b", {metin: h.id}), h.ek ? el("span", {metin: " "}) : null, h.ek ? rozet("v0.1 eki", "mor") : null),
      el("td", {sinif: "kucuk mono", metin: h.issue || "–"}), el("td", {sinif: "kucuk soluk", stil: "white-space:nowrap", metin: h.tarih || ""}),
      el("td", {sinif: "kucuk", metin: h.ozet || ""}), ...t.yontemler.map((y) => hucre(c[y.anahtar]))));
  }
  kok.replaceChildren(
    el("div", {sinif: "izgara", stil: "grid-template-columns:repeat(" + t.yontemler.length + ",minmax(0,1fr))"}, ...t.yontemler.map(kpi)),
    el("div", {sinif: "kart ic", stil: "margin-top:16px"},
      el("h2", {metin: t.kume + " — düzeltilmiş hatalar üzerinde ölçülen bulma"}),
      el("div", {sinif: "kucuk soluk", metin: t.olcut}),
      el("div", {sinif: "kucuk soluk", metin: "Ortam: " + t.ortam + " · güncelleme " + t.guncelleme}),
      el("div", {sinif: "tablo-kap", stil: "margin-top:12px;max-height:none"}, el("table", {sinif: "tablo"},
        el("thead", {}, el("tr", {}, ...["Hata", "Issue", "Tarih", "Özet"].map((x) => el("th", {metin: x})), ...t.yontemler.map((y) => el("th", {metin: kisa[y.anahtar] || y.ad})))), tb))),
    el("div", {sinif: "izgara k2", stil: "margin-top:16px"},
      el("div", {sinif: "kart ic"}, el("h2", {metin: "Yöntemler"}), el("ul", {sinif: "kucuk"}, ...t.yontemler.map((y) => el("li", {}, el("b", {metin: y.ad + ": "}), y.aciklama)))),
      el("div", {sinif: "kart ic"}, el("h2", {metin: "Dürüstlük notları"}), el("ul", {sinif: "kucuk"}, ...t.notlar.map((n) => el("li", {metin: n}))))));
}

// ------------------------------------------------------------------ sözlük (her teknik terimin sade karşılığı)
// Her kayıt: ad, kat (kategori), bir (tek cümlelik özet), ne (ne yapar / nasıl), neden (neden önemli), ek (örnek, isteğe bağlı)
const SOZLUK_KAT = [["kapi", "Kanıt kapıları", "Bir şüphenin 'gerçek hata' sayılması için geçmesi gereken altı sınav. Hepsini yapay zekâ değil, orkestratör kendisi yürütür."],
  ["protokol", "Protokoller", "Mobil ağın parçalarının birbirleriyle konuşurken kullandığı diller. Saldırgan bu dillerde bozuk ya da beklenmedik mesaj gönderir."],
  ["ag", "Ağın parçaları", "5G/4G çekirdek ağını oluşturan yazılım bileşenleri. Hataları bunların kodunda arıyoruz."],
  ["arac", "Araçlar ve yöntemler", "Ajanların kullandığı test araçları. Kanıtı model değil, bu araçların çıktısı oluşturur."],
  ["hata", "Hata türleri", "Bulduğumuz hataların sade adları ve gerçek hayatta ne anlama geldikleri."],
  ["sonuc", "Sonuç etiketleri", "Bir şüphenin kanıt hattından çıktığı hâl."]];
const SOZLUK = {
  K1: {kat: "kapi", ad: "K1 · Tekrar çöküyor mu?", bir: "Ajanın 'bu girdi programı çökertti' iddiası, orkestratör tarafından temiz bir ortamda yeniden denenir.",
    ne: "Ajan bir girdi ve bir test programı (harness) bırakır. Orkestratör bunu kendi kum havuzunda, ajandan bağımsız olarak yeniden çalıştırır ve ASan raporu çıkıyor mu bakar.",
    neden: "Yapay zekâ 'çöktü' diye yanılabilir ya da uydurabilir. K1, iddiayı değil gerçekte olanı esas alır.", ek: "Geçmezse sonuç: kanıtlanamadı."},
  K2: {kat: "kapi", ad: "K2 · Hata hedef kodda mı?", bir: "Çökme gerçekten incelenen yazılımda mı oldu, yoksa ajanın yazdığı test programının kendi hatası mı?",
    ne: "ASan raporundaki ilk suçlu satıra bakılır. Satır hedefin kaynak ağacındaysa (ör. Open5GS lib/ ya da src/) geçer; harness dosyasındaysa kalır.",
    neden: "Ajan bazen test programını yanlış yazar ve kendi hatasını bulgu sanır. Bu kapı en sık görülen yanlış alarmı ayıklar.", ek: "Geçmezse sonuç: elendi (yanlış alarm)."},
  D1: {kat: "kapi", ad: "D1 · Etki iddiası tutarlı mı?", bir: "Bağımsız denetçi ajanın 'bu hata şuna yol açar' iddiası, ASan'ın gördüğü erişim türüyle çelişiyor mu?",
    ne: "Denetçi, önceki ajanların konuşmasını görmeden hatayı yeniden değerlendirir. Orkestratör, denetçinin söylediği etkiyi (okuma mı yazma mı, kaç bayt) ASan raporuyla karşılaştırır.",
    neden: "Etkiyi abartmak (ör. okuma hatasına 'kod çalıştırma' demek) raporu güvenilmez kılar. Çelişki varsa kart üstünde uyarı görünür."},
  D2: {kat: "kapi", ad: "D2 · Alıntılar koddakiyle aynı mı?", bir: "Denetçinin dayandığı kaynak kod satırları dosyada birebir var mı?",
    ne: "Denetçi gerekçesini kod alıntılarıyla yazmak zorundadır. Orkestratör her alıntıyı belirtilen dosya ve satırda arar; harfi harfine tutmayan alıntı sayılmaz.",
    neden: "Yapay zekânın en tehlikeli hatası, var olmayan kodu varmış gibi anlatmasıdır. D2 bunu mekanik olarak yakalar."},
  Y1: {kat: "kapi", ad: "Y1 · Yama hatayı gideriyor mu?", bir: "Aynı çökme girdisi yamasız sürümde çöker, yamalı sürümde çökmezse geçer.",
    ne: "Yamacı ajanın önerdiği değişiklik kaynağın bir kopyasına uygulanır, hedefin kendi derleme ayarlarıyla derlenir ve K1'deki girdi iki sürümde de denenir.",
    neden: "'Düzelttim' demek yetmez; düzeltmenin gerçekten işe yaradığı ölçülmeli."},
  Y2: {kat: "kapi", ad: "Y2 · Yama yeni hata açıyor mu?", bir: "Yamalı sürüm kısa bir rastgele girdi testinden (fuzz) yeni çökme olmadan çıkarsa geçer.",
    ne: "Yamalı kod, aynı test programıyla bir süre fuzz edilir. Yeni bir ASan raporu çıkarsa yama reddedilir.",
    neden: "Bir hatayı kapatırken başka bir hata açan yamalar gerçek projelerde sık görülür."},

  NAS: {kat: "protokol", ad: "NAS", bir: "Telefonun çekirdek ağla doğrudan konuştuğu kontrol dili: kayıt olma, kimlik doğrulama, internet oturumu isteme.",
    ne: "Telefon ile AMF (4G'de MME) arasındadır; baz istasyonu yalnızca taşır. Mesajlar ikili (binary) biçimde kodlanır.",
    neden: "Bazı NAS mesajları kimlik doğrulamadan önce kabul edilir. Yani sıradan bir telefon (ya da sahte bir telefon) çekirdeğe bozuk mesaj ulaştırabilir.", ek: "Yer: N1 arayüzü."},
  NGAP: {kat: "protokol", ad: "NGAP", bir: "Baz istasyonunun (gNB) çekirdek ağa (AMF) konuştuğu dil.",
    ne: "Baz istasyonu telefon bağlantılarını, devir (handover) işlemlerini ve NAS mesajlarını bu protokolle iletir. ASN.1 adlı katı bir şemayla kodlanır.",
    neden: "Ele geçirilmiş ya da sahte bir baz istasyonu çekirdeğe doğrudan bozuk NGAP mesajı gönderebilir.", ek: "Yer: N2 arayüzü (SCTP üzerinden)."},
  PFCP: {kat: "protokol", ad: "PFCP", bir: "Oturum yöneticisinin (SMF) veri taşıyıcısına (UPF) 'bu kullanıcının paketlerini şöyle yönlendir' kurallarını yüklediği dil.",
    ne: "Kurallar PDR (hangi paket), FAR (ne yapılsın), QER (hız sınırı) gibi iç içe bilgi öğeleriyle (IE) gönderilir.",
    neden: "UPF tüm kullanıcı trafiğini taşır. PFCP'deki bir hata trafiği kesebilir ya da başka kullanıcının oturumunu ele geçirmeye yol açabilir. 2026'daki iFinder çalışmasında bulguların yarıdan fazlası PFCP'deydi.", ek: "Yer: N4 arayüzü (UDP 8805)."},
  "GTP-U": {kat: "protokol", ad: "GTP-U", bir: "Kullanıcının asıl verisini (web, video) baz istasyonundan çekirdeğe taşıyan tünel.",
    ne: "Her paket TEID adlı bir tünel numarasıyla etiketlenir; UPF bu numaraya bakıp paketi doğru kullanıcıya bağlar.",
    neden: "Saldırgan için en kolay ulaşılan yüzeylerden biridir; kullanıcı düzlemindeki bir çökme herkesin internetini keser.", ek: "Yer: N3/N9 arayüzü (UDP 2152)."},
  GTPv2: {kat: "protokol", ad: "GTPv2-C", bir: "4G çekirdekte oturum kurma ve taşıma için kontrol dili (MME, SGW, PGW arasında).",
    ne: "Kullanıcı bağlandığında, yer değiştirdiğinde ya da ayrıldığında tünel bilgileri bu protokolle güncellenir.",
    neden: "Dolaşım (roaming) bağlantılarında operatörler arasında da kullanılır; dışarıdan erişilebilen bir yüzeydir.", ek: "Yer: S11, S5/S8 arayüzleri."},
  SBI: {kat: "protokol", ad: "SBI (HTTP/2 + JSON)", bir: "5G çekirdek parçalarının birbirleriyle web servisi gibi konuştuğu arayüz.",
    ne: "Her ağ fonksiyonu (AMF, SMF, UDM…) bir REST API sunar. NRF hangi fonksiyonun nerede olduğunu tutar; erişim OAuth2 belirteçleri ve karşılıklı TLS ile sınırlanır.",
    neden: "Web dünyasının tüm hata sınıfları (yetki atlatma, bozuk JSON, çok parçalı ileti ayrıştırma) çekirdek ağa taşınmış olur. Yetki denetimi eksikse ele geçirilmiş bir fonksiyon diğerlerini yönetebilir."},
  Diameter: {kat: "protokol", ad: "Diameter", bir: "4G'de abone veritabanına (HSS) ve faturalamaya erişim dili; operatörler arası dolaşımda da kullanılır.",
    ne: "MME, kullanıcıyı tanımak ve yetkilendirmek için HSS'e Diameter (S6a) ile sorar.",
    neden: "Dolaşım ağı üzerinden yabancı operatörlerden gelebilir; konum takibi ve hizmet kesintisi saldırılarında kullanılır."},
  SGsAP: {kat: "protokol", ad: "SGsAP", bir: "4G çekirdeğin eski 2G/3G santraliyle (MSC) SMS ve sesli arama için konuştuğu dil.",
    ne: "4G'deki telefona gelen arama ya da SMS bu yolla haber verilir.",
    neden: "Eski ve yeni nesli birbirine bağlayan köprüler, iki tarafın varsayımlarının çeliştiği yerlerdir."},
  SS7: {kat: "protokol", ad: "SS7 (kapsam dışı)", bir: "2G/3G döneminden kalma operatörler arası sinyalleşme ağı.",
    ne: "Arama yönlendirme, SMS ve dolaşım için hâlâ kullanılır.",
    neden: "Gerçek dünyada konum takibi ve SMS ele geçirme saldırılarının en sık kaynağıdır. Ancak bu sorunlar yazılım hatası değil protokol tasarımından gelir; 5GENT kod hatası aradığı için kapsamı dışındadır."},

  AMF: {kat: "ag", ad: "AMF", bir: "5G çekirdeğin kapı görevlisi: telefonların kaydını, kimlik doğrulamasını ve hareketliliğini yönetir.", ne: "NAS ve NGAP mesajlarını işler.", neden: "İnternete en yakın kontrol parçasıdır; çökerse bölgedeki tüm telefonlar ağdan düşer."},
  SMF: {kat: "ag", ad: "SMF", bir: "İnternet oturumlarını (PDU oturumu) kurar ve UPF'e kural yükler.", ne: "UPF ile PFCP, diğer fonksiyonlarla SBI üzerinden konuşur.", neden: "Yanlış kural, trafiğin yanlış yere akmasına yol açar."},
  UPF: {kat: "ag", ad: "UPF", bir: "Kullanıcı verisinin geçtiği yönlendirici.", ne: "GTP-U tünellerini açıp kapatır, PFCP kurallarını uygular.", neden: "Tüm veri buradan geçer; en yüksek trafik ve en geniş saldırı yüzeyi."},
  NRF: {kat: "ag", ad: "NRF", bir: "5G çekirdeğin rehberi: hangi fonksiyon nerede, kim kime erişebilir.", ne: "Fonksiyonların kaydını tutar, erişim belirteci (OAuth2) verir.", neden: "Rehber kandırılırsa trafik sahte bir fonksiyona yönlendirilebilir."},
  MME: {kat: "ag", ad: "MME", bir: "4G'deki AMF karşılığı: telefon kaydı ve hareketlilik.", ne: "NAS, S1AP, GTPv2-C, Diameter ve SGsAP konuşur.", neden: "Çok protokollü olduğu için en çok hata bulunan 4G parçasıdır."},
  "Open5GS": {kat: "ag", ad: "Open5GS", bir: "C ile yazılmış açık kaynak 4G/5G çekirdek ağı. 5GENT'in ana hedefi.", ne: "Araştırmalarda, test ağlarında ve bazı özel ağlarda kullanılır.", neden: "Açık olduğu için bulgu ve yamalar herkesçe doğrulanabilir."},
  "free5GC": {kat: "ag", ad: "free5GC", bir: "Go ile yazılmış açık kaynak 5G çekirdek. 5GENT'in ikinci hedefi.", ne: "Go'da bellek taşması yerine 'panik' (program kendini durdurur) görülür.", neden: "Farklı dilde ikinci hedef, yöntemin tek projeye ezber olmadığını gösterir."},

  ASan: {kat: "arac", ad: "ASan (AddressSanitizer)", bir: "Programın izin verilmeyen bir bellek alanına dokunduğu anı yakalayıp hangi satırda olduğunu raporlayan derleyici eklentisi.",
    ne: "Hedef kod ASan ile derlenir. Bir dizinin dışına okuma ya da yazma, silinmiş belleği kullanma gibi durumlarda program durur ve ayrıntılı rapor bırakır.",
    neden: "Kanıtın asıl kaynağıdır: 'çöktü' iddiası ASan raporuyla somutlaşır. K1, K2 ve D1 bu rapora dayanır."},
  UBSan: {kat: "arac", ad: "UBSan", bir: "Sayı taşması, geçersiz kaydırma gibi 'tanımsız davranışları' yakalayan eklenti.", ne: "ASan ile birlikte derlenir.", neden: "Sayı hataları çoğu zaman çökmeden önce sessizce yanlış uzunluk üretir; UBSan bunu görünür kılar."},
  libFuzzer: {kat: "arac", ad: "libFuzzer", bir: "Programa saniyede binlerce rastgele ya da değiştirilmiş girdi veren test motoru.",
    ne: "Yeni kod satırlarına ulaştıran girdileri saklar ve onları değiştirerek ilerler (kapsam güdümlü fuzz).", neden: "İnsanın aklına gelmeyecek bozuk mesajları otomatik üretir."},
  fuzz: {kat: "arac", ad: "Fuzz (fuzzing)", bir: "Yazılıma çok sayıda bozuk girdi verip çöküp çökmediğine bakma yöntemi.",
    ne: "Rastgele, şablondan türetilmiş ya da kapsam bilgisiyle yönlendirilmiş girdiler kullanılır.", neden: "Güvenlik hatalarını bulmanın en yaygın ve en kanıtlanmış yoludur."},
  harness: {kat: "arac", ad: "Harness (test programı)", bir: "Hedef işlevi tek başına çağıran, fuzz motorunun girdisini ona veren küçük program.",
    ne: "Ajan, incelediği işlev için bir harness yazar; orkestratör onu derleyip çalıştırır.", neden: "Tüm çekirdeği ayağa kaldırmadan tek bir ayrıştırıcıyı saatlerce test etmeyi sağlar. Yanlış yazılan harness sahte çökme verir; K2 bunu ayıklar."},
  kapsam: {kat: "arac", ad: "Kapsam (coverage)", bir: "Testin kodun hangi satırlarını ve dallarını gerçekten çalıştırdığının ölçüsü.",
    ne: "Canlı lab, hiç çalışmamış işlevleri listeler; ajan oraya ulaşacak mesaj dizisi kurar.", neden: "Körlemesine denemek yerine ulaşılmamış koda yönelmek."},
  "canli-lab": {kat: "arac", ad: "Canlı lab", bir: "Hedef ağ fonksiyonunu (ör. UPF) yerel makinede gerçekten çalıştırıp ona mesaj dizileri gönderen test ortamı.",
    ne: "Bazı hatalar tek mesajda değil, belli bir sıradaki mesajlarda ortaya çıkar. Lab bu durumlu dizileri dener.", neden: "Tek mesajlık testin göremediği 'durum' hatalarını yakalar. Hedef her zaman bizim başlattığımız yerel süreçtir; canlı ağa dokunulmaz."},
  kahin: {kat: "arac", ad: "Mantık kâhini", bir: "Program çökmese bile 3GPP standardına aykırı davranışı yakalayan kural denetleyicisi.",
    ne: "Gözlenen mesaj dizisini, her biri standarttan madde atfıyla yazılmış kurallarla karşılaştırır.", neden: "En tehlikeli hataların bir kısmı çökme değil yanlış karardır (ör. yetkisiz isteği kabul etmek)."},
  katalog: {kat: "arac", ad: "Desen kataloğu", bir: "Bilinen hata kalıplarını (eksik alan, sınır dışı kimlik, aşırı uzunluk) yapay zekâsız ve sistematik olarak deneyen araç.",
    ne: "Hedef sürümün gerçekten okuduğu her bilgi öğesine aynı kalıpları uygular.", neden: "Ucuz ve tekrarlanabilir bir taban çizgisi; ajan, kataloğun ulaşamadığı yerlere yönlendirilir."},
  bwrap: {kat: "arac", ad: "Kum havuzu (bwrap)", bir: "Ajanların çalıştırdığı her şeyin kapalı bir kutuda çalışması.",
    ne: "Ağ erişimi yok, kaynak klasörü dışına yazma yok, kabuk yok; yamalar yalnız kopyaya uygulanır.", neden: "Hata arayan yapay zekânın kendisi de bir risk; yetkileri kodla sınırlanır."},
  pano: {kat: "arac", ad: "Ortak pano", bir: "Ajanların şüphelerini, itirazlarını ve desteklerini yazdığı ortak defter.",
    ne: "Her ileti numaralıdır ve hangi iletiye cevap verdiğini söyler. Ekip akışı ekranı bu defteri canlandırır.", neden: "Ajanların birbirini denetlemesini ve kararların izlenebilir olmasını sağlar."},
  EVREN: {kat: "arac", ad: "EVREN", bir: "Ajanların çağırdığı yapay zekâ modellerinin sunulduğu model sunucusu.",
    ne: "Her ajan rolü bir model kullanır; kullanılan model ve token sayısı her koşumda kayda geçer.", neden: "Hangi modelin ne kadar kullanıldığı bilinmeden sonuçlar ve maliyet karşılaştırılamaz."},

  "okuma-tasmasi": {kat: "hata", ad: "Bellek dışından okuma", bir: "Program, ayrılan alanın ötesindeki belleği okur.", ne: "Genellikle mesajdaki bir uzunluk alanına körü körüne güvenmekten doğar.", neden: "Çökme (hizmet kesintisi) ya da bellekteki başka verinin sızması."},
  "yazma-tasmasi": {kat: "hata", ad: "Bellek dışına yazma", bir: "Program, ayrılan alanın ötesine yazar.", ne: "Kopyalanan veri hedef alandan büyük olduğunda olur.", neden: "En ciddi sınıf: bazı koşullarda saldırganın kod çalıştırmasına kadar gidebilir."},
  "null-deref": {kat: "hata", ad: "Boş işaretçi kullanımı", bir: "Program, olmayan bir veriyi varmış gibi kullanır ve çöker.", ne: "Mesajda beklenen bir alan eksik geldiğinde sık görülür.", neden: "Uzaktan tetiklenebilen çökme = hizmet kesintisi (DoS)."},
  "serbest-sonrasi": {kat: "hata", ad: "Silinmiş belleği kullanma", bir: "Program, geri verdiği bir belleği kullanmaya devam eder.", ne: "Oturum kapanırken ya da beklenmedik sırada gelen mesajlarda olur.", neden: "Çökme ya da bellek bozulması; istismar edilebilir olabilir."},
  tamsayi: {kat: "hata", ad: "Sayı taşması", bir: "Bir uzunluk hesabı eksiye düşer ya da sınırını aşar.", ne: "Ör. 'uzunluk − 4' işlemi uzunluk 2 iken çok büyük bir sayıya dönüşür.", neden: "Çoğu bellek taşmasının asıl nedeni budur."},
  assert: {kat: "hata", ad: "Assert ile çökme", bir: "Kod 'bu asla olmaz' dediği bir durumla karşılaşınca kendini kapatır.", ne: "Geliştirici kontrolü olarak konur ama ağdan gelen veriyle tetiklenebiliyorsa hatadır.", neden: "Bellek bozulmaz ama tüm servis durur (DoS)."},
  DoS: {kat: "hata", ad: "Hizmet kesintisi (DoS)", bir: "Saldırganın sistemi çökertmesi ya da kullanılamaz hâle getirmesi.", ne: "Tek bir bozuk paketle bir ağ fonksiyonunu düşürmek en tipik örnektir.", neden: "Çekirdek ağda bir fonksiyonun düşmesi binlerce kullanıcıyı etkiler."},
  "pre-auth": {kat: "hata", ad: "Kimlik doğrulamadan önce", bir: "Saldırganın hiçbir hesap ya da SIM yetkisi olmadan tetikleyebildiği hata.", ne: "Kayıt öncesi kabul edilen mesajlardaki hatalar bu sınıftadır.", neden: "Saldırgan için en ucuz, savunan için en ciddi senaryo."},
  mantik: {kat: "hata", ad: "Mantık hatası", bir: "Program çökmez ama yanlış karar verir.", ne: "Ör. başka bir kullanıcının oturumuna kural eklemeye izin vermek ya da yetkisiz isteği kabul etmek.", neden: "Fuzz ile görünmez; standarda göre ne olması gerektiğini bilen bir denetleyici (kâhin) gerekir."},

  yamalandi: {kat: "sonuc", ad: "Yamalandı", bir: "Hata gerçek ve yaması Y1 ile Y2'den geçti.", ne: "Altı kapının tamamı geçti.", neden: "Üretici projeye gönderilmeye hazır en güçlü sonuç."},
  dogrulandi: {kat: "sonuc", ad: "Doğrulandı", bir: "Hata gerçek (K1, K2, D1, D2 geçti) ama yama henüz doğrulanmadı.", ne: "", neden: ""},
  elendi: {kat: "sonuc", ad: "Elendi", bir: "Yanlış alarm: kapılardan biri ajanın iddiasını çürüttü.", ne: "Çoğunlukla K2 (hata harness'teydi) ya da D2 (uydurma alıntı).", neden: "Elenenleri göstermek, sistemin kendini nasıl denetlediğini gösterir."},
  kanitlanamadi: {kat: "sonuc", ad: "Kanıtlanamadı", bir: "Ajan çökme üretemedi.", ne: "", neden: "Hatanın olmadığı anlamına gelmez; yalnızca bu denemede kanıt bulunamadı."},
  belirsiz: {kat: "sonuc", ad: "Belirsiz", bir: "Kapılar net karar veremedi (ör. etki iddiası uyarılı).", ne: "", neden: "İnsan incelemesi gerekir."},
};
// metin içinden sözlük anahtarı tahmini (işlev adı, dosya yolu → protokol)
function protokolBul(...metinler) {
  const s = metinler.filter(Boolean).join(" ").toLowerCase();
  const kural = [[/pfcp/, "PFCP"], [/ngap|ngsetup|s1ap/, "NGAP"], [/\bnas|nas_|5gmm|5gsm|emm|esm/, "NAS"], [/gtpv2|gtp2|s11|s5c/, "GTPv2"], [/gtp|gtpu|teid/, "GTP-U"],
    [/sbi|nrf|nnrf|http2|multipart|openapi/, "SBI"], [/diameter|s6a|fd_/, "Diameter"], [/sgsap|sgs_/, "SGsAP"]];
  for (const [r, k] of kural) if (r.test(s)) return k;
  return null;
}
// bir terimi tıklanabilir, üstüne gelince açıklanan bir öğeye çevirir
function terim(anahtar, metin) {
  const s = SOZLUK[anahtar]; if (!s) return el("span", {metin: metin || anahtar});
  return el("a", {sinif: "terim", href: "#/sozluk/" + encodeURIComponent(anahtar), title: s.ad + ": " + s.bir, metin: metin || anahtar});
}
function sozluk(kok, odak) {
  baslik("Sözlük");
  let ara = "";
  const liste = el("div", {sinif: "yigin"});
  const kart = (k, s) => el("div", {sinif: "kart ic sozluk-kart" + (k === odak ? " odak" : ""), id: "s-" + k},
    el("div", {sinif: "satir", stil: "justify-content:space-between;align-items:baseline"}, el("h3", {stil: "margin:0", metin: s.ad}),
      el("span", {sinif: "kucuk soluk", metin: (SOZLUK_KAT.find((x) => x[0] === s.kat) || [])[1] || ""})),
    el("p", {sinif: "sozluk-bir", metin: s.bir}),
    s.ne ? el("div", {sinif: "kucuk"}, el("b", {metin: "Ne yapar: "}), s.ne) : null,
    s.neden ? el("div", {sinif: "kucuk", stil: "margin-top:4px"}, el("b", {metin: "Neden önemli: "}), s.neden) : null,
    s.ek ? el("div", {sinif: "kucuk soluk", stil: "margin-top:4px", metin: s.ek}) : null);
  const ciz = () => {
    const q = ara.toLocaleLowerCase("tr-TR");
    const uy = ([k, s]) => !q || [k, s.ad, s.bir, s.ne, s.neden].join(" ").toLocaleLowerCase("tr-TR").includes(q);
    liste.replaceChildren(...SOZLUK_KAT.map(([kat, ad, aciklama]) => {
      const ogeler = Object.entries(SOZLUK).filter(([, s]) => s.kat === kat).filter(uy);
      if (!ogeler.length) return null;
      return el("section", {}, el("h2", {metin: ad}), el("div", {sinif: "kucuk soluk", stil: "margin:-4px 0 10px", metin: aciklama}),
        el("div", {sinif: "izgara k2"}, ...ogeler.map(([k, s]) => kart(k, s))));
    }).filter(Boolean));
    if (!liste.children.length) liste.append(el("div", {sinif: "bos", metin: "Eşleşen terim yok."}));
  };
  kok.replaceChildren(
    el("div", {sinif: "bilgi-kutu", stil: "margin-bottom:12px", metin: "Arayüzde altı noktalı çizgiyle gösterilen her terim buraya bağlanır. Üstüne gelince kısa açıklama, tıklayınca bu sayfa açılır."}),
    el("input", {sinif: "arama", type: "search", placeholder: "Terim ara: K1, PFCP, ASan, harness…", stil: "max-width:420px;margin-bottom:14px",
      oninput: (e) => { ara = e.target.value; ciz(); }}),
    liste);
  ciz();
  if (odak) setTimeout(() => { const h = document.getElementById("s-" + odak); if (h) h.scrollIntoView({block: "center"}); }, 30);
}

// ------------------------------------------------------------------ nasıl çalışır
function hakkinda(kok) {
  baslik("Nasıl çalışır");
  const k = (b, m) => el("div", {sinif: "kart ic"}, el("h2", {metin: b}), el("div", {sinif: "kucuk", stil: "white-space:pre-line", metin: m}));
  const adim = (no, ajan, bas, ...metin) => el("div", {sinif: "adim"}, el("span", {sinif: "no", metin: no}), amblem(ajan, 44), el("h3", {metin: bas}), el("p", {}, ...metin));
  const T = terim;
  kok.replaceChildren(
    el("div", {sinif: "kart ic"},
      el("h2", {metin: "Tek cümleyle"}),
      el("p", {stil: "margin:0;font-size:15px", metin: "5GENT, mobil ağın çekirdek yazılımındaki güvenlik hatalarını bir yapay zekâ ekibine aratır; ama bir hatanın gerçek olduğuna yapay zekâ değil, sonuçları kendisi yeniden çalıştıran bir hakem karar verir."})),
    el("h2", {stil: "margin:22px 0 10px", metin: "Bir hata nasıl bulunur: altı adım"}),
    el("div", {sinif: "adimlar"},
      adim("1", "lider", "Nereye bakılacak?", "Lider ajan hedef kodu (ör. ", T("Open5GS"), ") tarar ve saldırı senaryoları yazar: “sahte baz istasyonu ", T("NGAP"), " mesajını bozarsa ne olur?”"),
      adim("2", "protokol", "Uzmanlar şüphelenir", "Protokol, bellek, tamsayı ve durum uzmanları kodu okuyup şüphe yazar: “bu uzunluk alanına güveniliyor, ", T("okuma-tasmasi", "bellek dışından okuma"), " olabilir.”"),
      adim("3", "bellek", "Birbirlerini sorgularlar", "Şüpheler ", T("pano", "ortak panoya"), " yazılır. Diğer uzmanlar itiraz eder, destekler ya da iki şüpheyi birleştirir. Lider en umut vericileri seçer."),
      adim("4", "orkestrator", "Kanıt ekibi dener", "Kanıtçı bir ", T("harness", "test programı"), " yazar ve kodu ", T("fuzz", "bozuk girdilerle"), " dener. Çökerse ", T("ASan"), " tam satırı raporlar."),
      adim("5", "orkestrator", "Hakem altı kapıdan geçirir", "Orkestratör (model değil) iddiayı kendisi tekrar çalıştırır: ", T("K1"), ", ", T("K2"), ", ", T("D1"), ", ", T("D2"), ". Yalnız hepsinden geçen hata “doğrulandı” sayılır."),
      adim("6", "durum", "Yama ve rapor", "Yamacı düzeltme yazar; ", T("Y1"), " yamanın hatayı kapattığını, ", T("Y2"), " yeni hata açmadığını ölçer. Sonuç üreticiye gönderilmeye hazır bir rapordur.")),
    el("div", {sinif: "izgara k2", stil: "margin-top:16px"},
      el("div", {sinif: "kart ic"}, el("h2", {metin: "Neden böyle?"}),
        el("p", {sinif: "kucuk", stil: "margin-top:0", metin: "Yapay zekâ hızlıdır ama yanılabilir: var olmayan bir hatayı “buldum” diyebilir, kodu yanlış alıntılayabilir ya da etkiyi abartabilir. Bu yüzden 5GENT'te model hüküm vermez, kanıt üretir. Her karar, herkesin tekrar çalıştırabileceği bir araç çıktısına dayanır."}),
        el("p", {sinif: "kucuk", metin: "Kapılardan geçemeyen şüpheler de saklanır ve “elendi” ya da “kanıtlanamadı” diye gösterilir; böylece sistemin neyi ayıkladığı da görünür."})),
      el("div", {sinif: "kart ic"}, el("h2", {metin: "Hangi kapı ne sorar?"}),
        el("div", {sinif: "yigin", stil: "gap:6px"}, ...["K1", "K2", "D1", "D2", "Y1", "Y2"].map((x) => el("div", {sinif: "kucuk"}, el("b", {}, T(x, x)), " — " + SOZLUK[x].bir))))),
    el("div", {sinif: "kart ic", stil: "margin-top:16px"}, el("h2", {metin: "Hangi protokollere bakıyoruz?"}),
      el("div", {sinif: "kucuk soluk", stil: "margin-bottom:8px", metin: "Mobil ağ parçaları birbiriyle farklı dillerde konuşur. Saldırgan bu dillerde bozuk mesaj gönderir; biz de bu mesajları işleyen kodu inceleriz."}),
      el("table", {sinif: "tablo kucuk"}, el("thead", {}, el("tr", {}, ...["Protokol", "Kim kiminle konuşur", "Saldırgan nereden gelir"].map((x) => el("th", {metin: x})))),
        el("tbody", {}, ...[["NAS", "Telefon ↔ AMF/MME", "Herhangi bir telefon, kimlik doğrulamadan önce bile"], ["NGAP", "Baz istasyonu ↔ AMF", "Sahte ya da ele geçirilmiş baz istasyonu"],
          ["PFCP", "SMF ↔ UPF", "Çekirdek içinden; yanlış yapılandırılmış ağda dışarıdan"], ["GTP-U", "Baz istasyonu ↔ UPF (kullanıcı verisi)", "Kullanıcı trafiği, dolaşım ağı"],
          ["GTPv2", "MME ↔ SGW/PGW (4G)", "Dolaşım ortağı operatör"], ["SBI", "5G çekirdek parçaları arası (HTTP/2)", "Ele geçirilmiş bir ağ fonksiyonu"],
          ["Diameter", "MME ↔ HSS (4G abone veritabanı)", "Dolaşım ortağı operatör"], ["SGsAP", "MME ↔ eski santral (MSC)", "Eski nesil bağlantı"]]
          .map(([p, a, s]) => el("tr", {}, el("td", {}, T(p)), el("td", {metin: a}), el("td", {metin: s}))))),
      el("div", {sinif: "kucuk", stil: "margin-top:8px"}, "Tüm terimler için: ", el("a", {href: "#/sozluk", stil: "color:var(--vurgu);font-weight:600", metin: "Sözlük →"})))),
    el("details", {sinif: "kart ic", stil: "margin-top:16px"}, el("summary", {stil: "cursor:pointer;font-weight:650", metin: "Teknik ayrıntılar (uzmanlar için)"}),
      el("div", {sinif: "izgara k2", stil: "margin-top:12px"},
    k("İlke: model hüküm vermez, kanıt üretir", "Ajanlar kodu okur, hipotez kurar, harness yazar ve yama önerir. 'Bulundu' ve 'yamalandı' kararlarını orkestratör, araç çıktılarını kendisi yeniden çalıştırarak verir."),
    k("Kanıt kapıları", "K1 — iddia edilen çökme orkestratörce yeniden üretilir\nK2 — suçlu çerçeve hedef kodda mı, harness'te mi\nD1 — denetçinin etki iddiası ASan erişim türüyle tutarlı mı\nD2 — denetçinin kaynak alıntıları dosyada birebir var mı\nY1 — çökme girdisi yamasızda çöker, yamalıda çökmez\nY2 — yamalı sürüm kısa fuzz'da yeni çökme vermez"),
    k("Geniş tarama: huni", "E — envanter: modelsiz; imza, ad ipucu, ağ girişinden erişim\nT — triaj: hızlı model; gerekçe birebir alıntı ister, tutmazsa risk yarıya iner\nD — derin: tam ajan zinciri, kapalı döngü (kanıtlanana ya da hipotezler bitene kadar)\nKapsam defteri her işlevin hangi derinlikte incelendiğini yazar."),
    k("Kırmızı takım operasyonu", "Lider farklı senaryolar yazar; protokol saldırganı, bellek, tamsayı ve durum uzmanları bağımsız hipotez kurar, ortak panoda birbirine itiraz eder, destekler, zincirler. Kanıt sonuçları panoya döner; çürüyen yollar için yeni hipotez doğar. Operasyon kesilirse --devam ile kaldığı yerden sürer."),
    k("Güvenlik ve kapsam", "Kum havuzu kodla zorlanır: kaynak kökü dışına yol yok, kabuk yok, yama yalnız kopyada. Araç çıktıları güvenilmez veri olarak işaretlenir. Canlı ağa/sisteme dokunulmaz. Çökme girdileri arayüzden sunulmaz."),
    k("Yamadan varyant analizi", "Madenci (modelsiz) git geçmişinden güvenlik düzeltmelerini puanlar. Varyantçı her düzeltmenin hata desenini çıkarır ve güncel kodda aynı desenin düzeltilmemiş kardeşlerini birebir alıntıyla bildirir. Adaylar aynı kanıt hattından geçer; yamanın düzelttiği yerin kendisi ve alıntısı tutmayanlar elenir."),
    k("Canlı lab: durumlu diziler", "Tek mesajlık harness parser'ı dener; ağ fonksiyonu hatalarının çoğu ise DURUMDA yaşar. Lab, ASan+UBSan'lı UPF'i yerel adreste başlatır; durumcu ajanı yapılandırılmış PFCP dizileri (şablon + mutasyon, ikinci CP eşi) gönderir. Çökme = süreç ölür ve rapor bırakır; kilitlenme = süreç yaşar ama Heartbeat'e yanıt vermez. Doğrulama: aynı dizi taze süreçte 2/2. Geriye dönük sınav: düzeltilmiş bir uzaktan DoS (#4699) eski sürümde yeniden yakalandı."),
    k("Ağdan erişilebilir assert haritası", "Modelsiz çağrı grafiği: ağ fonksiyonundaki her süreç sonlandıran assert için N4 giriş işleyicisinden en kısa yol ve koşulun mesaj verisine bağlılığı. Yalın parametre ön koşulları ayıklanır; kalanlar durumcuya aday listesi olarak verilir, kanıt yine canlı süreçten gelir."),
    k("Kapsam geri bildirimi (v0.1)", "Canlı UPF, clang kaynak tabanlı kapsam ölçümüyle derlenir. Her temiz denemenin özeti, o dizinin İLK KEZ çalıştırdığı işlevleri verir; kapsam_raporu incelenen dosyalarda hiç çalışmamış işlevleri ve kısmen çalışmışların çalışmamış dallarını listeler. Ajan körlemesine değil, ulaşılmamış koda doğru dizi kurar. Sınır: sanitizer'ın öldürdüğü süreç profil yazmaz."),
    k("Desen kataloğu ve hibrit kip (v0.1)", "Modelsiz katalog iFinder hata sınıflarını (eksik/bozuk alan, sınır dışı ya da tanımsız kimlik, sayı sınırı, numaralandırma, DNS etiketi, kullanıcı düzlemi) hedef sürümün kendi IE ağacına tekdüze uygular; yalnız kodun gerçekten okuduğu IE'ler kullanılır. Hibrit kipte önce katalog koşar, ajan kataloğun ulaşamadığı durum ve dizi yollarına yönlendirilir. desen_tara aracıyla ajan bir IE'yi seçer, katalog o dilimi toplu dener."),
    k("Kullanıcı düzlemi: GTP-U (v0.1)", "Lab yalnız N4 (PFCP) değil N3'e de (GTP-U) gönderir: G-PDU (IPv4/IPv6 iç paket, başlık alanı zorlama), Echo, Error Indication. Hedef TEID, kurulum yanıtındaki Created PDR'dan alınır; hedef her zaman kendi başlattığımız yerel UPF'tir."),
    k("Ölçüm: 5GENT-Bench", "Düzeltilmiş gerçek hatalar üzerinde kör sınav: düzeltme öncesi sürümün .git'siz kaynağı, canlı UPF, yalnız dosya adı ipucu. Bulundu = dizi düzeltme öncesinde çöker, sonrasında çökmez. Her yöntem (modelsiz tarama, katalog, ajan, hibrit) aynı ölçütle puanlanır; sonuçlar Kıyas sayfasında, dürüstlük notlarıyla."),
    k("Diller", "C/C++: AddressSanitizer + libFuzzer; yama hedefin kendi derleme bayraklarıyla.\nGo: yerleşik fuzz motoru + panik sınıflandırma (dizi/dilim sınırı, nil, açık panic); etki 'ağdan tetiklenebilir çökme (DoS)' olarak etiketlenir.")));
}

// ------------------------------------------------------------------ başlat
$("#menu").addEventListener("click", () => $("#yan").classList.toggle("acik"));
window.addEventListener("hashchange", yonlendir);
yonlendir();
