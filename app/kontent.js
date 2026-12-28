"use strict";
/* 28.12.2026: KONTENT PLANY (diňe işgär/admin). Serwer: kontent.py. Bu faýl diňe bölüm açylanda ýüklenýär;
   planyň özi we düzgünler serwerden, işgär tokeni bilen gelýär. index.html-den $, ic, esc, api, toast, admBar, closeAdmin ulanylýar. */
window.KP = (() => {
  const T = (tm, ru) => LANG === "ru" ? ru : tm;
  const WD = () => T(["Duşenbe","Sişenbe","Çarşenbe","Penşenbe","Anna","Şenbe","Ýekşenbe"], ["Понедельник","Вторник","Среда","Четверг","Пятница","Суббота","Воскресенье"]);
  const WS = () => T(["Du","Si","Ça","Pe","An","Şe","Ýe"], ["Пн","Вт","Ср","Чт","Пт","Сб","Вс"]);
  const MON = () => T(["ýanwar","fewral","mart","aprel","maý","iýun","iýul","awgust","sentýabr","oktýabr","noýabr","dekabr"], ["январь","февраль","март","апрель","май","июнь","июль","август","сентябрь","октябрь","ноябрь","декабрь"]);
  const TY = {auk:["gavel","Auksion karusel","Карусель: аукцион"], cop:["car","Copart karusel","Карусель: Copart"], obz:["cam","Çarynyň obzory","Обзор Чары"],
    mus:["key","Müşderi maşyny","Машина клиента"], sto:["eye","Instagram Stories","Instagram Stories"], bas:["note","Başga post","Другой пост"]};
  const ty = g => TY[g] || TY.bas, tn = g => T(ty(g)[1], ty(g)[2]);
  let D = {b:[], duzgun:[], kim:[], admin:false}, wk = "", F = null;
  const day = k => new Date(k + "T00:00:00Z"), key = d => d.toISOString().slice(0, 10);
  const wd = k => (day(k).getUTCDay() + 6) % 7;
  const plus = (k, n) => { const d = day(k); d.setUTCDate(d.getUTCDate() + n); return key(d); };
  const monday = k => plus(k, -wd(k));
  const dub = ms => new Date(ms + 4 * 3600e3), today = () => key(dub(Date.now()));   /* Dubaý wagty */
  const fmt = k => k.slice(8, 10) + "." + k.slice(5, 7);

  function css() {
    if ($("#kpCss")) return;
    const s = document.createElement("style"); s.id = "kpCss";
    s.textContent = `.kp{--auk:#12b76a;--cop:#00aeef;--obz:#f79009;--mus:#9b6bff;--sto:#ee46bc;--bas:#7a7f8c}
.kp-pr{display:flex;align-items:center;gap:12px;margin-bottom:14px}.kp-pr div{flex:1;height:10px;border-radius:6px;background:var(--surface-2);overflow:hidden}
.kp-pr i{display:block;height:100%;background:var(--accent);border-radius:6px;transition:width .4s}.kp-pr b{font:800 20px var(--display);white-space:nowrap}.kp-pr span{color:var(--muted);font-size:13px}
.kp-wk{display:flex;gap:8px;overflow-x:auto;scrollbar-width:none;margin-bottom:12px}.kp-wk button{flex:1 0 132px;min-height:50px;border-radius:12px;border:1px solid var(--line);background:var(--surface);font-weight:700;font-size:14px;text-align:center}
.kp-wk small{font-weight:600;color:var(--muted);font-size:12px}.kp-wk .on{background:var(--accent);border-color:var(--accent);color:var(--accent-ink)}.kp-wk .on small{color:inherit}
.kp-st{display:flex;gap:6px;margin-bottom:14px}.kp-st button{flex:1;min-width:0;min-height:68px;border-radius:14px;border:1px solid var(--line);background:var(--surface);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px}
.kp-st small{font-size:12px;color:var(--muted);font-weight:600}.kp-st b{font:800 20px/1 var(--display)}.kp-st .f b{color:var(--good)}.kp-st .t{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent) inset}
.kp-st span{display:flex;gap:3px;height:6px}.kp-st i{width:6px;height:6px;border-radius:50%}
.kp-d{background:var(--surface);border:1px solid var(--line);border-radius:20px;overflow:hidden;margin-bottom:14px;scroll-margin-top:76px}
.kp-bn{height:6px;display:flex}.kp-bn i{flex:1}
.kp-h{display:flex;align-items:center;gap:12px;padding:14px 14px 12px}.kp-h>b{font:800 40px/.9 var(--display);min-width:50px}.kp-h h2{font:800 19px/1.15 var(--display)}.kp-h p{color:var(--muted);font-size:13.5px;margin-top:2px}
.kp-h em{margin-left:auto;font-style:normal;font-size:12.5px;font-weight:700;padding:4px 10px;border-radius:20px;white-space:nowrap;background:var(--accent);color:var(--accent-ink)}.kp-h em.f{background:rgba(18,183,106,.16);color:var(--good)}
.kp-p{display:flex;gap:12px;align-items:center;padding:12px 14px;border-top:1px solid var(--line)}.kp-p.on{background:rgba(18,183,106,.07)}.kp-p.on .kp-x p:not(.kd),.kp-p.on .kp-x strong{text-decoration:line-through;text-decoration-color:var(--muted)}
.kp-i{flex:none;width:44px;height:44px;border-radius:14px;display:grid;place-items:center;color:#fff}.kp-i .i{width:23px;height:23px}
.kp-x{flex:1;min-width:0;overflow-wrap:anywhere}.kp-x div{display:flex;flex-wrap:wrap;align-items:baseline;gap:3px 9px}.kp-x b{font:800 17px var(--display)}.kp-x strong{font-size:14.5px}
.kp-x em{font-style:normal;font-size:12px;font-weight:700;color:var(--muted);border:1px solid var(--line);border-radius:20px;padding:1px 8px}.kp-x p{font-size:13.5px;line-height:1.4;color:var(--muted);margin-top:3px}
.kp-x .kd{color:var(--good);font-size:12.5px;font-weight:700;margin-top:4px}.kp-x .ke{color:var(--accent-txt);font-size:13px;font-weight:700;padding:8px 12px 4px 0}
.kp-t{flex:none;width:48px;height:48px;border-radius:50%;border:2px solid var(--line);display:grid;place-items:center;color:var(--muted)}.kp-t.on{background:#12b76a;border-color:#12b76a;color:#fff}.kp-t:disabled{opacity:.5}.kp-t .i{width:24px;height:24px;stroke-width:3}
.kp-r{background:var(--surface);border:1px solid var(--line);border-radius:18px;padding:2px 16px}.kp-r summary{min-height:48px;display:flex;align-items:center;font-weight:700;cursor:pointer}.kp-r ul{padding-left:18px;margin-bottom:14px;color:var(--muted);font-size:14px}.kp-r li{margin:6px 0}
.kp-f label{display:block;font-size:13px;font-weight:700;color:var(--muted);margin:0 0 12px}.kp-f .inp{display:block;width:100%;margin-top:6px;color:var(--fg)}.kp-f textarea.inp{height:auto;padding:12px 14px;font:inherit;font-weight:400}
.kp-f .two{display:grid;grid-template-columns:1fr 1fr;gap:10px}.kp-f .two>*{min-width:0}.kp-del{display:block;width:100%;min-height:48px;margin-top:10px;text-align:center;color:#FF5A64;font-weight:700}`;
    document.head.appendChild(s);
  }

  async function open() {
    css(); F = null;
    D = await api("/api/kp/list"); ADM = "kp"; renderAdmin();
    const el = document.getElementById("kp-" + today()); if (el && wd(today())) el.scrollIntoView({block:"start"});
  }
  const back = () => { F = null; renderAdmin(); };

  function draw() {
    if (F) return form();
    const v = $("#view"), tk = today(), days = {};
    D.b.slice().sort((a, b) => a.d + a.t < b.d + b.t ? -1 : 1).forEach(r => (days[r.d] = days[r.d] || []).push(r));
    const all = Object.keys(days).sort(), cur = monday(tk);
    const wks = [...new Set(all.map(monday).concat(cur))].sort();
    if (!wks.includes(wk)) wk = cur;
    const keys = all.filter(k => monday(k) === wk), rs = keys.flatMap(k => days[k]), dn = rs.filter(r => r.done).length;
    const dot = r => '<i style="background:var(--' + (TY[r.g] ? r.g : "bas") + ')"></i>';
    v.innerHTML = admBar(T("Kontent plany", "Контент-план"), true) + '<div class="adm kp">' +
      '<div class="kp-pr"><div><i style="width:' + (rs.length ? dn / rs.length * 100 : 0) + '%"></i></div><b>' + dn + ' / ' + rs.length + '</b><span>' + T("goýuldy", "готово") + '</span></div>' +
      '<div class="kp-wk">' + wks.map(w => '<button data-w="' + w + '" class="' + (w === wk ? "on" : "") + '" aria-pressed="' + (w === wk) + '">' +
        (w === cur ? T("Bu hepde", "Эта неделя") : w === plus(cur, 7) ? T("Indiki hepde", "След. неделя") : T("Hepde", "Неделя")) + '<br><small>' + fmt(w) + ' – ' + fmt(plus(w, 6)) + '</small></button>').join("") + '</div>' +
      (keys.length ? '<div class="kp-st">' + keys.map(k => '<button data-d="' + k + '" class="' + (k === tk ? "t " : "") + (days[k].every(r => r.done) ? "f" : "") + '"><small>' + WS()[wd(k)] + '</small><b>' + +k.slice(8) + '</b><span>' + days[k].map(dot).join("") + '</span></button>').join("") + '</div>' : '') +
      (D.admin ? '<button class="dadd" id="kpNew">' + ic("add") + T("Post goş", "Добавить пост") + '</button>' : '') +
      (keys.length ? keys.map(k => sec(k, days[k], tk, dot)).join("") : '<div class="empty" style="padding:30px 10px">' + T("Bu hepde üçin plan ýok", "На эту неделю плана нет") + '</div>') +
      '<details class="kp-r"><summary>' + T("Düzgünler", "Правила") + '</summary><ul>' + D.duzgun.map(x => '<li>' + esc(x) + '</li>').join("") + '</ul></details></div>';
    $("#aBack").onclick = closeAdmin;
    if ($("#kpNew")) $("#kpNew").onclick = () => { F = {d: keys.includes(tk) || wk <= cur ? tk : wk, t:"17:00", g:"auk", kim:"", n:""}; renderAdmin(); scrollTo(0, 0); };
    v.querySelectorAll("[data-w]").forEach(b => b.onclick = () => { wk = b.dataset.w; renderAdmin(); });
    const on = v.querySelector(".kp-wk .on"); if (on) on.parentNode.scrollLeft = on.offsetLeft - on.parentNode.offsetLeft - 40;
    v.querySelectorAll("[data-d]").forEach(b => b.onclick = () => $("#kp-" + b.dataset.d).scrollIntoView({behavior:"smooth", block:"start"}));
    v.querySelectorAll("[data-e]").forEach(b => b.onclick = () => { F = Object.assign({}, D.b.find(r => r.id === b.dataset.e)); renderAdmin(); scrollTo(0, 0); });
    v.querySelectorAll("[data-k]").forEach(b => b.onclick = async () => {
      const r = D.b.find(x => x.id === b.dataset.k); b.disabled = true;
      try { const j = await api("/api/kp/belle", {id: r.id, on: !r.done}); r.done = j.r.done; toast(r.done ? T("Goýuldy ✓", "Готово ✓") : T("Belgi aýryldy", "Отметка снята")); if (ADM === "kp" && !F) renderAdmin(); }
      catch (e) { b.disabled = false; toast(e.message); }
    });
  }
  function sec(k, ps, tk, dot) {
    const m = ps.filter(r => r.g !== "sto"), full = ps.every(r => r.done);
    return '<section class="kp-d" id="kp-' + k + '"><div class="kp-bn">' + (m.length ? m : ps).map(dot).join("") + '</div>' +
      '<div class="kp-h"><b>' + +k.slice(8) + '</b><div><h2>' + WD()[wd(k)] + '</h2><p>' + MON()[+k.slice(5, 7) - 1] + ' · ' + T(ps.length + " post", "постов: " + ps.length) + '</p></div>' +
        (full ? '<em class="f">' + T("Hemmesi goýuldy", "Всё готово") + '</em>' : k === tk ? '<em>' + T("Şu gün", "Сегодня") + '</em>' : '') + '</div>' +
      ps.map(r => { const w = r.done && dub(r.done.ts * 1000).toISOString();
        return '<div class="kp-p' + (r.done ? " on" : "") + '"><span class="kp-i" style="background:var(--' + (TY[r.g] ? r.g : "bas") + ')">' + ic(ty(r.g)[0]) + '</span>' +
          '<div class="kp-x"><div><b>' + esc(r.t) + '</b><strong>' + tn(r.g) + '</strong>' + (r.kim ? '<em>' + esc(r.kim) + '</em>' : '') + '</div><p>' + esc(r.n) + '</p>' +
          (w ? '<p class="kd">✓ ' + esc(r.done.k) + ' · ' + fmt(w) + ' ' + w.slice(11, 16) + '</p>' : '') +
          (D.admin ? '<button class="ke" data-e="' + esc(r.id) + '">' + T("Düzet", "Изменить") + '</button>' : '') + '</div>' +
          '<button class="kp-t' + (r.done ? " on" : "") + '" data-k="' + esc(r.id) + '" aria-pressed="' + !!r.done + '" aria-label="' + T("Goýuldy diýip belle", "Отметить как опубликованное") + '">' + ic("check") + '</button></div>'; }).join("") + '</section>';
  }
  function form() {
    const x = F, v = $("#view");
    v.innerHTML = admBar(x.id ? T("Posty düzet", "Изменить пост") : T("Täze post", "Новый пост"), true) + '<div class="adm kp kp-f">' +
      '<div class="two"><label>' + T("Sene", "Дата") + '<input class="inp" type="date" id="kD" value="' + esc(x.d) + '"></label><label>' + T("Wagty (Dubaý)", "Время (Дубай)") + '<input class="inp" type="time" id="kT" value="' + esc(x.t) + '"></label></div>' +
      '<label>' + T("Görnüşi", "Тип") + '<select class="inp" id="kG">' + Object.keys(TY).map(g => '<option value="' + g + '"' + (g === x.g ? " selected" : "") + '>' + tn(g) + '</option>').join("") + '</select></label>' +
      '<label>' + T("Kim edýär", "Кто делает") + '<input class="inp" id="kK" list="kKl" maxlength="40" value="' + esc(x.kim) + '"><datalist id="kKl">' + D.kim.map(k => '<option value="' + esc(k) + '">').join("") + '</datalist></label>' +
      '<label>' + T("Näme goýýarys", "Что публикуем") + '<textarea class="inp" id="kN" rows="4" maxlength="400">' + esc(x.n) + '</textarea></label>' +
      '<button class="abtn" id="kS" style="width:100%">' + T("Ýatda sakla", "Сохранить") + '</button>' + (x.id ? '<button class="kp-del" id="kX">' + T("Posty poz", "Удалить пост") + '</button>' : '') + '</div>';
    $("#aBack").onclick = back;
    $("#kS").onclick = async () => {
      const b = $("#kS"), o = {id: x.id || "", d: $("#kD").value, t: $("#kT").value.slice(0, 5), g: $("#kG").value, kim: $("#kK").value, n: $("#kN").value}; b.disabled = true;
      try { await api("/api/kp/yaz", o); wk = monday(o.d); toast(T("Ýatda saklandy", "Сохранено")); await open(); } catch (e) { b.disabled = false; toast(e.message); }
    };
    if ($("#kX")) $("#kX").onclick = async () => {
      const b = $("#kX"); if (!b.dataset.c) { b.dataset.c = "1"; b.textContent = T("Hakykatdanam pozmalymy?", "Точно удалить?"); return; }
      try { await api("/api/kp/poz", {id: x.id}); toast(T("Pozuldy", "Удалено")); await open(); } catch (e) { toast(e.message); }
    };
  }
  return {open, draw};
})();
