"use strict";
/* 24.12.2026: HYZMATLAR - jaý, rent maşyn, ID/wiza, harytlar. Serwer: hyzmat.py.
   index.html-den S, $, ic, esc, nf, api, toast, showOv, closeOv, openLb, shrinkBlob ulanylýar (çagyrylanda). */
const HZ = (() => {
  const T = (tm, ru) => LANG === "ru" ? ru : tm;
  /* serwerde türkmençe saklanýar, ekranda dile görä */
  const RUV = {"Studiýa":"Студия","1 otagly":"1-комнатная","2 otagly":"2-комнатная","3 otagly":"3-комнатная","Otag":"Комната","Sedan":"Седан","Jip":"Джип","Minwen":"Минивэн",
    "ID we wiza":"ID и виза","Prawa":"Водительские права","CV ýazmak":"Составление CV","Terjime":"Перевод","Beýleki":"Другое","Wiza":"Виза","Emirates prawasy":"Права ОАЭ","Wiza uzaltmak":"Продление визы","Maşgala wizasy":"Семейная виза","Terjime we dokument":"Перевод и документы","Iýmit":"Продукты","Çörek we süýji":"Хлеб и сладости","Egin-eşik":"Одежда",
    "Halyça we el işi":"Ковры и рукоделие","Başga haryt":"Другой товар","Başga etrap":"Другой район","Eýesi":"Владелец","Agent":"Агент","Rugsatly firma":"Лицензированная фирма","Mebelli":"С мебелью","Mebelsiz":"Без мебели",
    "Hemmesi içinde":"Всё включено","Tok, suw aýratyn":"Свет, вода отдельно","Rugsat belgisi ýalňyş":"Неверный номер разрешения","Surat hakyky däl":"Фото не настоящее","Baha ýalňyş":"Неверная цена","Gadagan bildiriş":"Запрещённое объявление","Hasap ýapyldy":"Аккаунт закрыт"};
  const V = v => LANG === "ru" ? RUV[v] || v : v;
  const ETR = ["Deira","Al Nahda","Al Qusais","International City","Bur Dubai","Al Barsha","JVC","Discovery Gardens","Başga etrap"];
  const SEB = ["Rugsat belgisi ýalňyş","Surat hakyky däl","Baha ýalňyş","Gadagan bildiriş"];
  const C = {
    jay:{l:["Jaý","Жильё"], i:"b_jay", w:["jaý","объявл."], ty:["Studiýa","1 otagly","2 otagly","3 otagly","Otag"], pl:["Aýlyk baha, AED","Цена в месяц, AED"], u:["AED / aý","AED / мес"], pr:[2000,4000,6000,8000],
      lic:["Bildiriş rugsadynyň belgisi","Номер разрешения на объявление"], lph:["Trakheesi belgisi","Номер Trakheesi"]},
    rent:{l:["Maşyn kärende","Прокат"], i:"b_rent", w:["maşyn","авто"], ty:["Sedan","Jip","Minwen"], pl:["Günlük baha, AED","Цена в день, AED"], u:["AED / gün","AED / день"], pr:[100,150,200,300], lic:["Lisenziýa belgisi","Номер лицензии"], lph:["Trade licence","Trade licence"]},
    id:{l:["Hyzmatlar","Услуги"], i:"b_id", w:["hyzmat","услуг"], ty:["Emirates ID","Wiza","Emirates prawasy","CV ýazmak","Terjime","Beýleki"], pl:["Hyzmat haky, AED","Цена услуги, AED"], u:["AED","AED"], pr:[200,500,1000], lic:["Lisenziýa belgisi","Номер лицензии"], lph:["Trade licence","Trade licence"]},
    har:{l:["Harytlar","Товары"], i:"b_har", w:["haryt","товаров"], ty:["Iýmit","Çörek we süýji","Egin-eşik","Halyça we el işi","Başga haryt"], pl:["Bahasy, AED","Цена, AED"], u:["AED","AED"], pr:[50,200,1000], lic:["Lisenziýa belgisi","Номер лицензии"], lph:["Trade licence","Trade licence"]}
  };
  const c = k => C[k], l2 = a => T(a[0], a[1]);
  /* 25.12 (Erkin): bir hyzmat bildirişinde birnäçe hyzmat, her birine öz bahasy: x.hy = [{t, p, n}]. Köne bildirişlerde hy ýok. */
  const KONE = {"ID we wiza":["Emirates ID","Wiza"], "Wiza uzaltmak":["Wiza"], "Maşgala wizasy":["Wiza"], "Prawa":["Emirates prawasy"], "Terjime we dokument":["Terjime"]};
  const has = (x, t) => x.hy ? x.hy.some(q => q.t === t) : x.t === t || (KONE[x.t] || []).includes(t);
  const hyN = q => q.n || V(q.t), SOR = () => T("Bahasyny soraň", "Цена по запросу");
  const ERR = {hyz:["Iň az 1 hyzmaty belläň.","Отметьте минимум 1 услугу."], tel:["Telefon belgisini doly ýazyň: 05X XXX XX XX ýa +993…","Введите номер полностью: 05X XXX XX XX или +993…"], doly:["Hökmany öýjükleri dolduryň.","Заполните обязательные поля."],
    otag:["Aýratyn otagy diňe rugsatly firma goýup bilýär. Dubaýda kireýine alan adam otagyny başga birine berip bilmeýär.","Отдельную комнату может разместить только лицензированная фирма. В Дубае арендатор не может пересдавать комнату."],
    rug:["Bu bölümde rugsat belgisi hökman.","В этом разделе номер разрешения обязателен."], surat:["Iň az 1 surat goýuň.","Добавьте минимум 1 фото."], uly:["Surat gaty uly.","Фото слишком большое."],
    gadagan:["Bölünen otag (partition) we koýka (bed space) kabul edilmeýär. Dubaýda bu gadagan.","Перегороженные комнаты (partition) и койко-места (bed space) не принимаются. В Дубае это запрещено."],
    wiza:["Iş wizasyny satmak ýa «garantiýa» bermek kabul edilmeýär.","Продажа рабочих виз и «гарантии» не принимаются."],
    prawa:["Synagsyz prawa satmak we galp dokument kabul edilmeýär.","Права без экзамена и поддельные документы не принимаются."], jog:["Jogapkärçilik tassyklamasyna basyň.","Отметьте подтверждение об ответственности."],
    kop:["Bu telefonda eýýäm 5 işjeň bildiriş bar.","На этот номер уже есть 5 активных объявлений."], amal:["Bu bildirişi uzaldyp ýa düzedip bolmaýar.","Это объявление нельзя продлить или изменить."], nomer:["Nomer entek barlanmadyk.","Номер ещё не проверен."], tapylmady:["Bu bildiriş ýapyldy.","Объявление закрыто."], bolum:["Bu bölüm häzir ýapyk.","Раздел сейчас закрыт."]};
  const erT = e => ERR[e] ? l2(ERR[e]) : LANG === "ru" && !/[а-я]/i.test(e) ? "Не отправлено. Попробуйте ещё раз." : e;
  let D = {acyk:false, items:[], rug:{}, bol:{}}, F = {}, sec = "jay", G = false, FD = null, AD = null, MY = [], loaded = false, sending = false;
  const st = () => !!D.acyk || isMkt();
  const keys = () => { try { return JSON.parse(localStorage.getItem("tek-hz") || "{}") || {}; } catch (e) { return {}; } };
  const keep = k => { try { localStorage.setItem("tek-hz", JSON.stringify(k)); } catch (e) {} };
  async function post(path, body, raw) {   /* api() 401-de giriş ekranyny açýar - bu ýerde gerek däl */
    const h = {"Content-Type": raw ? "application/octet-stream" : "application/json"}; Object.assign(h, AG.head());
    const r = await fetch(path, {method:"POST", headers:h, body: raw ? body : JSON.stringify(body)});
    let j = {}; try { j = await r.json(); } catch (e) {}
    if (r.status === 401) { const e = new Error(T("Hasabyňyza giriň", "Войдите в аккаунт")); e.gir = true; throw e; }
    if (!r.ok) throw new Error(erT(j.err || T("Ugradylmady. Interneti barlaň.", "Не отправлено. Проверьте интернет.")));
    return j;
  }
  async function load() {
    try {
      const r = await fetch("/api/hz", {headers: AG.head()}); if (!r.ok) return;
      D = Object.assign({rug:{}, bol:{}}, await r.json()); loaded = true;
      MY = Object.keys(keys()).length || AG.any() ? (await post("/api/hz/menin", {a: keys()})).items : [];
    } catch (e) {}
  }
  const secs = () => Object.keys(C).filter(k => D.bol[k] !== false);
  const ttl = x => x.hy ? x.hy.map(hyN).join(", ") : x.g ? (x.s === "har" ? "" : "") + V(x.t) : x.s === "jay" ? (x.t === "Otag" || x.t === "Studiýa" ? V(x.t) : V(x.t) + T(" kwartira", " квартира")) : x.m + (x.y ? ", " + x.y : "");
  const unit = x => x.s === "har" && x.un ? "AED / " + x.un : l2(C[x.s].u);
  /* baha: [san ýa söz, birligi]; t = süzgüçde saýlanan hyzmat */
  const prc = (x, t) => {
    if (!x.hy) return [nf(x.p), unit(x)];
    const q = t && x.hy.find(q => q.t === t), p = q ? q.p : x.p;
    return !p ? [SOR(), ""] : q || x.hy.length < 2 ? [nf(p), "AED"] : LANG === "ru" ? ["от " + nf(p), "AED"] : [nf(p), "AED-den"];
  };
  const prT = x => prc(x).join(" ").trim();
  const ph = f => "/hs/" + f;
  const opt = (list, cur, p) => '<option value="">' + p + '</option>' + list.map(o => { const [v, t] = Array.isArray(o) ? o : [o, V(o)]; return '<option value="' + esc(v) + '"' + (String(cur) === String(v) ? " selected" : "") + '>' + esc(t) + '</option>'; }).join("");
  const cats = (cur, at) => { const s = secs(); return '<div class="cats n' + s.length + '">' + s.map(k => '<button type="button" ' + at + '="' + k + '" class="' + (k === cur ? "on" : "") + '">' + ic(C[k].i) + l2(C[k].l) + '</button>').join("") + '</div>'; };

  const card = (x, t) => { const [pn, pu] = prc(x, t), hy = x.hy && [...x.hy].sort((a, b) => (b.t === t) - (a.t === t)), nm = hy ? hy.map(hyN).join(", ") : ttl(x); return '<article class="card" data-hz="' + x.id + '" tabindex="0" role="button" aria-label="' + esc(ttl(x)) + '"><div class="ph"><img loading="lazy" decoding="async" src="' + ph(x.ph[0]) + '" alt="">' +
    (x.rug ? '<span class="hzok">' + ic("check") + T("Rugsat belgisi bar", "Есть номер разрешения") + '</span>' : "") + (x.ph.length > 1 ? '<span class="camb">' + ic("cam") + x.ph.length + '</span>' : "") + '</div>' +
    '<div class="cb"><div class="meta">' + esc(x.hy ? x.ady : V(x.s === "jay" ? x.meb || x.who : x.t)) + '</div><div class="ctl" style="min-height:0">' + esc(nm) + '</div><div class="prc"' + (pu ? "" : ' style="font-size:15px"') + '>' + esc(pn) + ' <small style="display:inline">' + esc(pu) + '</small></div>' +
    '<div class="csp" style="margin:4px 0 6px">' + esc(x.s === "jay" ? x.met : x.s === "rent" && x.mon ? T("Aýlyk ", "В месяц ") + nf(x.mon) + " AED" : x.km) + '</div><div class="when">' + ic("pin") + '<span>' + esc(V(x.e)) + '</span></div></div></article>'; };
  const want = x => '<button type="button" class="hz_q" data-hz="' + x.id + '"><b>' + esc(l2(C[x.s].l) + ": " + ttl(x)) + '</b>' + (x.n ? '<p>' + esc(x.n) + '</p>' : "") + '<div class="f"><span class="pr">' + nf(x.p) + ' AED ' + T("çenli", "макс.") + '</span><span>' + esc(V(x.e)) + ' · ' + esc(x.ady) + '</span></div></button>';
  const bindOpen = root => root.querySelectorAll("[data-hz]").forEach(b => { b.onclick = () => detail(b.dataset.hz); if (b.tagName !== "BUTTON") b.onkeydown = e => { if (e.key === "Enter") detail(b.dataset.hz); }; });

  function view() {
    const v = $("#view"), s = secs();
    if (!loaded) { v.innerHTML = '<div class="empty">' + T("Ýüklenýär…", "Загрузка…") + '</div>'; load().then(() => { loaded = true; if (S.tab === "hz" && !ADM) render(); }); return; }
    if (!s.length) { v.innerHTML = '<div class="empty"><h3>' + T("Ýakynda", "Скоро") + '</h3></div>'; return; }
    if (!s.includes(sec)) sec = s[0];
    if (sec === "id") G = false;
    const f = F[sec] = F[sec] || {e:"", t:"", p:""}, z = C[sec];
    const all = D.items.filter(x => x.s === sec && !!x.g === G), r = all.filter(x => (!f.e || x.e === f.e) && (!f.t || has(x, f.t)) && (!f.p || (x.hy ? x.hy.some(q => q.p && q.p <= +f.p && (!f.t || q.t === f.t)) : x.p <= +f.p)));
    v.innerHTML = (D.acyk ? "" : '<div class="hzcl">' + ic("lock") + '<span><b>Bölüm entek ýapyk.</b> Diňe TEK işgärleri görýär.</span></div>') + cats(sec, "data-s") +
      (sec === "id" ? "" : '<div class="hzt"><button type="button" data-g="0" class="' + (G ? "" : "on") + '">' + T("Teklipler", "Предложения") + '</button><button type="button" data-g="1" class="' + (G ? "on" : "") + '">' + T("Gözleýärin", "Ищу") + '</button></div>') +
      '<button type="button" class="hzadd" id="hzAdd"><span class="p">+</span><span><b>' + (G ? T("Näme gözleýäniňizi ýazyň", "Напишите, что ищете") : T("Bildiriş goý", "Разместить объявление")) + '</b><small>' + T("Mugt, 2 minut. TEK barlandan soň görünýär.", "Бесплатно, 2 минуты. Появится после проверки TEK.") + '</small></span></button>' +
      '<div class="flt" style="margin-top:12px"><select data-f="e" aria-label="' + T("Etrap", "Район") + '" class="' + (f.e && "on") + '">' + opt(ETR, f.e, T("Etrap", "Район")) + '</select><select data-f="t" aria-label="' + T("Görnüşi", "Тип") + '" class="' + (f.t && "on") + '">' + opt(z.ty, f.t, T("Görnüşi", "Тип")) + '</select><select data-f="p" aria-label="' + T("Baha", "Цена") + '" class="' + (f.p && "on") + '">' + opt(z.pr.map(n => [n, T(nf(n) + " çenli", "до " + nf(n))]), f.p, T("Baha", "Цена")) + '</select></div>' +
      '<div class="rbar" style="margin:14px 0 10px"><div class="cnt">' + r.length + ' <span>' + (G ? T("bildiriş", "объявл.") : l2(z.w)) + '</span></div></div>' +
      (r.length ? '<div class="' + (G ? "want" : "grid") + '">' + r.map(x => G ? want(x) : card(x, f.t)).join("") + '</div>'
        : '<div class="empty" style="padding:24px 0"><h3>' + (all.length ? T("Beýle bildiriş ýok", "Таких объявлений нет") : T("Entek bildiriş ýok", "Объявлений пока нет")) + '</h3>' + (all.length ? '<button type="button" id="hzClr">' + T("Süzgüji arassala", "Сбросить фильтр") + '</button>' : T("Birinji bolup siz goýuň.", "Станьте первым.")) + '</div>') +
      (MY.length ? '<h2 class="pttl">' + T("Meniň bildirişlerim", "Мои объявления") + '</h2>' + MY.map(myRow).join("") : "") +
      '<p class="hznote">' + T("TEK diňe bildiriş ýeri, şertnamanyň tarapy däl. Bildirişdäki maglumat we rugsatlar üçin ony goýan adam jogap berýär.", "TEK — только площадка объявлений и не сторона договора. За сведения и разрешения отвечает тот, кто разместил объявление.") + '</p>';
    v.querySelectorAll("[data-s]").forEach(b => b.onclick = () => { sec = b.dataset.s; render(); });
    v.querySelectorAll("[data-g]").forEach(b => b.onclick = () => { G = b.dataset.g === "1"; render(); });
    v.querySelectorAll("[data-f]").forEach(q => q.onchange = () => { f[q.dataset.f] = q.value; render(); });
    $("#hzAdd").onclick = () => { if (!FD || FD.id || FD.s !== sec || FD.g !== G) FD = FD && !FD.id ? {s:sec, g:G, ph:(!G && FD.ph) || [], v:FD.v} : {s:sec, g:G, ph:[], v:{}}; start(); };
    if ($("#hzClr")) $("#hzClr").onclick = () => { F[sec] = null; render(); };
    bindOpen(v); bindMy(v);
  }
  const ago = x => x.st === "wait" ? ["w", T("TEK barlaýar", "На проверке")] : x.gorun ? ["g", T("Görünýär · ýene " + x.gun + " gün", "Видно · ещё " + x.gun + " дн.")] : x.st === "no" ? ["r", T("Kabul edilmedi: ", "Отклонено: ") + V(x.why)] : ["w", T("Ýapyk", "Закрыто")];
  const thumb = x => '<div class="qimg">' + (x.ph[0] ? '<img src="' + ph(x.ph[0]) + '" alt="">' : '<div style="height:100%;display:grid;place-items:center;background:var(--surface-2)">' + ic("search") + '</div>') + '</div>';
  const line = x => '<small>' + esc(V(x.e)) + ' · ' + esc(x.g ? nf(x.p) + " AED" : prT(x)) + '</small>';
  const hyL = x => x.hy ? '<div class="hzhy">' + x.hy.map(q => '<div><span>' + ic("check") + esc(hyN(q)) + '</span><b' + (q.p ? "" : ' class="s"') + '>' + (q.p ? nf(q.p) + " AED" : SOR()) + '</b></div>').join("") + '</div>' : "";
  function myRow(x) {
    const [k, t] = ago(x), can = x.st === "on" || x.st === "off";
    return '<div class="hz_q"><div class="r">' + thumb(x) + '<div class="t"><b>' + esc((x.g ? T("Gözleýärin: ", "Ищу: ") : "") + ttl(x)) + '</b>' + line(x) + '<br><span class="hz_st ' + k + '">' + esc(t) + '</span></div></div><div class="bt">' +
      (x.gorun ? '<button type="button" class="abtn ghost" data-am="yap" data-i="' + x.id + '">' + T("Berildi, ýap", "Сдано, закрыть") + '</button>' : '<button type="button" class="abtn ghost" data-am="poz" data-i="' + x.id + '">' + T("Poz", "Удалить") + '</button>') +
      (can ? '<button type="button" class="abtn ghost" data-am="uzalt" data-i="' + x.id + '">' + T("Ýene 14 gün", "Ещё 14 дней") + '</button>' : "") + (x.why === "Hasap ýapyldy" ? "" : '<button type="button" class="abtn ghost"' + (can ? ' style="grid-column:1/-1"' : "") + ' data-ed="' + x.id + '">' + T("Düzet", "Изменить") + '</button>') + '</div></div>';
  }
  function bindMy(root) {
    root.querySelectorAll("[data-ed]").forEach(b => b.onclick = () => { const x = MY.find(z => z.id === b.dataset.ed); if (x) edit(x); });
    root.querySelectorAll("[data-am]").forEach(b => b.onclick = async () => {
      const k = b.dataset.am, i = b.dataset.i;
      if (k === "poz" && !b.dataset.c) { b.dataset.c = "1"; b.textContent = T("Hakykatdanam poz?", "Точно удалить?"); return; }
      b.disabled = true;
      try { await post("/api/hz/amal", {id:i, acar:keys()[i], k}); if (k === "poz") { const a = keys(); delete a[i]; keep(a); MY = MY.filter(x => x.id !== i); } await load(); render(); }
      catch (e) { b.disabled = false; toast(e.message); }
    });
  }

  function detail(id) {
    const x = D.items.find(z => z.id === id); if (!x) return toast(erT("tapylmady"));
    const J = x.s === "jay", mt = (i, v, t) => v ? '<div class="mt">' + ic(i) + '<div class="t"><b>' + esc(v) + '</b><small>' + t + '</small></div></div>' : "", aed = n => n ? nf(n) + " AED" : "";
    const d = $("#detail"), P = x.ph.map(ph);
    d.innerHTML = '<div class="ovbar"><div class="in"><button class="icobtn" id="hzB" aria-label="Yza">' + ic("back") + '</button><b>' + x.id + '</b></div></div><div class="dwrap">' +
      (P.length ? '<div class="dimg"><div class="slides hz_slides" id="hzS">' + P.map((p, i) => '<img data-si="' + i + '" src="' + p + '" alt="">').join("") + '</div>' + (P.length > 1 ? '<button class="sarr l" data-sa="-1" aria-label="Öňki">‹</button><button class="sarr r" data-sa="1" aria-label="Indiki">›</button><span class="scnt" id="hzC">1 / ' + P.length + '</span>' : "") + '</div>' : "") +
      '<div class="dbody"><div class="mhead"><div class="dtitle">' + esc((x.g ? T("Gözleýärin: ", "Ищу: ") : "") + ttl(x)) + '</div><div class="pr"' + (prc(x)[1] ? "" : ' style="font-size:18px"') + '>' + esc(x.g ? nf(x.p) : prc(x)[0]) + '<small>' + esc(x.g ? "AED " + T("çenli", "макс.") : prc(x)[1]) + '</small></div><div class="meta"><span>' + ic("pin") + esc(V(x.e)) + '</span><span>' + ic("clock") + T("Ýene " + x.gun + " gün görünýär", "Видно ещё " + x.gun + " дн.") + '</span></div></div>' +
      hyL(x) + (x.g || x.hy && !x.km && !x.rug ? "" : '<div class="mtiles">' + mt(C[x.s].i, x.hy ? "" : V(x.t), T("Görnüşi", "Тип")) + mt("store", V(x.meb), T("Mebel", "Мебель")) + mt("flag", x.met, T("Ulag", "Транспорт")) + mt("note", V(x.bill), T("Kommunal", "Коммунальные")) + mt("cal", aed(x.mon), T("Aýlyk baha", "Цена в месяц")) + mt("lock", aed(x.dep), T("Girew", "Залог")) +
        mt(x.s === "rent" ? "gauge" : x.s === "id" ? "clock" : "car", x.km, x.s === "rent" ? T("Ýol çägi", "Лимит пробега") : x.s === "id" ? T("Wagty", "Срок") : T("Eltip bermek", "Доставка")) + mt("check", x.rug, l2(C[x.s].lic)) + '</div>') +
      (x.n ? '<div class="mdesc"><small>' + T("Düşündiriş", "Описание") + '</small><p style="overflow-wrap:anywhere">' + esc(x.n) + '</p></div>' : "") +
      '<div class="own"><span class="av">' + esc((x.ady || "?")[0].toUpperCase()) + '</span><div><b>' + esc(x.ady) + '</b><small>' + esc(x.g ? T("gözleýär", "ищет") : J ? V(x.who) : T("bildirişi goýan", "автор объявления")) + '</small>' + (x.bar ? '<span class="hz_nb">' + ic("check") + T("Nomeri barlanan", "Номер проверен") + '</span>' : "") + '</div></div>' +
      '<div class="warn">' + ic("alert") + '<div>' + (x.s === "id" ? T("<b>Pasportyňyzy galdyrmaň, iş wizasyny puldan satyn almaň.</b> Synagsyz prawa wada edene ynanmaň. Çek alyň.", "<b>Не оставляйте паспорт и не покупайте рабочую визу.</b> Не верьте обещаниям прав без экзамена. Берите чек.") : T("<b>Görmezden öň pul bermäň.</b>", "<b>Не платите, пока не увидите.</b>") + (x.g ? "" : J ? T(" Jaýy özüňiz görüň, şertnamany (Ejari) barlaň.", " Осмотрите жильё сами, проверьте договор (Ejari).") : x.s === "rent" ? T(" Ätiýaçlygy we lisenziýany soraň, maşyny alanyňyzda wideo ediň.", " Спросите страховку и лицензию, снимите машину на видео.") : T(" Iýmitde möhletini we gabyny barlaň.", " У продуктов проверьте срок и упаковку."))) +
      ' ' + T("TEK diňe bildiriş ýeri, şertnamanyň tarapy däl. Maglumat we rugsatlar üçin bildirişi goýan jogap berýär.", "TEK — только площадка и не сторона договора. За сведения и разрешения отвечает автор объявления.") + '</div></div>' +
      '<button type="button" class="rep" id="hzR">' + T("Şikaýat et", "Пожаловаться") + '</button></div></div>' +
      '<div class="dbar"><div class="in"><button type="button" class="sq" id="hzT" aria-label="Jaň et">' + ic("phone") + '</button><a class="cta" target="_blank" rel="noopener" href="/hw/' + x.id + '">' + ic("chat") + T("WhatsApp-da ýaz", "Написать в WhatsApp") + '</a></div></div>';
    $("#hzB").onclick = closeOv;
    const sl = $("#hzS");
    if (sl) { bindSlides(sl, $("#hzC"), null); d.querySelectorAll("[data-sa]").forEach(b => b.onclick = () => sl.scrollBy({left:+b.dataset.sa * sl.clientWidth, behavior:"smooth"})); sl.querySelectorAll("img").forEach(m => m.onclick = () => openLb(P, +m.dataset.si)); }
    $("#hzT").onclick = async () => { try { const r = await fetch("/api/hz/tel/" + x.id), j = await r.json(); if (!r.ok) throw new Error(erT(j.err)); location.href = "tel:+" + j.tel; toast("+" + j.tel); } catch (e) { toast(e.message); } };
    $("#hzR").onclick = async e => { const b = e.target; b.disabled = true; try { await post("/api/hz/sikayat", {id:x.id}); b.textContent = T("Şikaýatyňyz TEK-e gitdi", "Жалоба отправлена"); } catch (q) { b.disabled = false; toast(q.message); } };
    showOv(d);
  }

  /* 25.12: bildiriş goýmak üçin hasap gerek. Hasap açylandan soň forma şol ýerde açylýar */
  function start() {
    const go = again => { const m = AG.me(); if (m) { FD.v.ady = FD.v.ady || m.ad; FD.v.tel = FD.v.tel || (m.tel ? "+" + m.tel : ""); } form(again); };
    AG.any() ? go() : AG.open("ac", () => go(true));
  }
  function edit(x) {
    const v = {}; ["t","e","p","ady","n","m","km","dep","mon","met","un","rug","meb","bill","who","y"].forEach(k => { v[k] = x[k] ? String(x[k]) : ""; });
    v.tel = "+" + x.tel;
    if (x.s === "id") { v.hy = {}; (x.hy || (KONE[x.t] || [x.t]).map(t => ({t, p:x.p}))).forEach(q => { v.hy[q.t] = {p:q.p ? String(q.p) : "", n:q.n || ""}; }); }
    FD = {id:x.id, s:x.s, g:x.g, ph:[...x.ph], v}; form();
  }
  function form(again) {
    const z = C[FD.s], W = FD.v, g = FD.g, k = FD.s, J = k === "jay", must = D.rug[k];
    const f = (i, l, h, w) => '<label class="tf' + (w ? " w" : "") + '">' + ic(i) + '<div class="tx"><small>' + l + '</small>' + h + '</div></label>', num = 'inputmode="numeric" maxlength="9"';
    const inp = (n, p, x) => '<input class="inp" data-v="' + n + '" value="' + esc(W[n]) + '" placeholder="' + esc(p) + '" ' + (x || 'maxlength="60"') + '>', sel = (n, L) => '<select class="inp" data-v="' + n + '">' + opt(L, W[n] || "", T("Saýlaň", "Выберите")) + '</select>';
    const o = " " + T("(hökman däl)", "(необязательно)"), I = k === "id", H = W.hy = W.hy || {};
    const hyR = z.ty.map((t, i) => { const q = H[t], B = t === "Beýleki"; return '<div class="hzr' + (q ? " on" : "") + '"><label><input type="checkbox" data-hy="' + i + '"' + (q ? " checked" : "") + '><span>' + esc(V(t)) + '</span></label>' +
      '<div class="hp"' + (q ? "" : " hidden") + '><input class="inp" data-hp="' + i + '" value="' + esc(q && q.p || "") + '" placeholder="' + T("Baha", "Цена") + '" aria-label="' + esc(V(t)) + ', AED" ' + num + '><i>AED</i></div>' +
      (B ? '<input class="inp hn"' + (q ? "" : " hidden") + ' data-hn="' + i + '" value="' + esc(q && q.n || "") + '" placeholder="' + T("Näme edýäňiz? Ýazyň", "Какая услуга? Напишите") + '" maxlength="60">' : "") + '</div>'; }).join("");
    const d = $("#detail");
    d.innerHTML = '<div class="ovbar"><div class="in"><button class="icobtn" id="hzB" aria-label="Yza">' + ic("back") + '</button><b>' + (FD.id ? T("Bildirişi düzet", "Изменить объявление") : g ? T("Gözleýärin", "Ищу") : T("Bildiriş goý", "Новое объявление")) + '</b></div></div><div class="fbox">' + (FD.id ? '<p class="hzhn" style="margin-top:10px">' + T("Diňe bahany üýtgetseňiz bildiriş görünip durýar. Başga zady üýtgetseňiz TEK täzeden barlaýar.", "Если изменить только цену, объявление останется видимым. Остальные изменения TEK проверит заново.") + '</p>' : cats(k, "data-k")) + (g ? "" : '<div id="hzP"></div>') +
      '<div class="tfh">' + ic(z.i) + l2(z.l) + '</div>' + (I ? '<p class="hzhn">' + T("Edýän hyzmatlaryňyzy belläň. Bahasyny ýazmasaňyz, «Bahasyny soraň» diýip çykar.", "Отметьте свои услуги. Без цены будет написано «Цена по запросу».") + '</p><div class="hzrs" id="hzH">' + hyR + '</div>' : "") + '<div class="tfs">' + (I ? "" : f(z.i, T("Görnüşi", "Тип"), sel("t", z.ty))) + f("pin", T("Etrap", "Район"), sel("e", ETR)) +
      (g ? f("dollar", T("Näçe AED çenli", "Бюджет до, AED"), inp("p", "3500", num), 1)
        : J ? f("dollar", l2(z.pl), inp("p", "4500", num)) + f("lock", T("Girew, AED", "Залог, AED"), inp("dep", "4500", num)) + f("store", T("Mebel", "Мебель"), sel("meb", ["Mebelli","Mebelsiz"])) + f("note", T("Kommunal", "Коммунальные"), sel("bill", ["Hemmesi içinde","Tok, suw aýratyn"])) + f("flag", T("Metro ýa awtobus", "Метро или автобус"), inp("met", T("Metro 5 min pyýada", "Метро 5 мин пешком"), 'maxlength="50"'), 1)
        : k === "rent" ? f("tag", T("Marka we model", "Марка и модель"), inp("m", "Nissan Sunny")) + f("cal", T("Ýyl", "Год"), inp("y", "2024", 'inputmode="numeric" maxlength="4"')) + f("dollar", l2(z.pl), inp("p", "80", num)) + f("cal", T("Aýlyk baha, AED", "В месяц, AED"), inp("mon", "1700", num)) + f("lock", T("Girew, AED", "Залог, AED"), inp("dep", "1000", num)) + f("gauge", T("Ýol çägi", "Лимит пробега"), inp("km", "250 km", 'maxlength="40"'))
        : I ? f("clock", T("Näçe wagtda", "Срок"), inp("km", T("2 iş güni", "2 раб. дня"), 'maxlength="40"'))
        : f("tag", T("Harydyň ady", "Название товара"), inp("m", T("Tamdyr çöregi", "Тамдырный хлеб")), 1) + f("dollar", l2(z.pl), inp("p", "45", num)) + f("note", T("Näçesi üçin", "За сколько"), inp("un", "1 kg", 'maxlength="20"')) + f("car", T("Eltip bermek", "Доставка"), inp("km", T("Eltip berýäris", "Доставляем"), 'maxlength="40"'), 1)) + '</div>' +
      '<div class="tfh">' + ic("user") + T("Siz", "Вы") + '</div><div class="tfs">' + (J && !g ? f("user", T("Siz kim?", "Кто вы?"), sel("who", ["Eýesi","Agent","Rugsatly firma"]), 1) : "") + f("user", T("Adyňyz ýa firma ady", "Имя или фирма"), inp("ady", T("Adyňyz", "Имя"), 'maxlength="60" autocomplete="name"'), 1) + f("phone", T("WhatsApp belgiňiz", "Ваш WhatsApp"), inp("tel", "050 000 00 00", 'type="tel" inputmode="tel" autocomplete="tel" maxlength="22"'), 1) +
      (g ? "" : f("check", l2(z.lic) + (must ? "" : o), inp("rug", l2(z.lph), 'maxlength="40"'), 1)) +
      '<label class="tf w ta">' + ic("chat") + '<div class="tx"><small>' + T("Düşündiriş", "Описание") + '</small><textarea class="inp" data-v="n" maxlength="600" placeholder="' + (g ? T("Meselem: 2 adam, metro ýakyn bolsun, 1-nji ýanwardan", "Например: 2 человека, рядом с метро, с 1 января") : T("Gysga ýazyň", "Коротко")) + '">' + esc(W.n) + '</textarea></div></label></div>' +
      (g ? "" : '<div class="warn">' + ic("alert") + '<div>' + (J ? l2(ERR.gadagan) : k === "id" ? l2(ERR.wiza) + " " + l2(ERR.prawa) : k === "rent" ? T("Dubaýda maşyny kireýine bermek üçin rugsat gerek. Rugsatsyz bolsa jerime bildiriş goýana ýazylýar.", "В Дубае для проката нужна лицензия. Без неё штраф получает тот, кто сдаёт.") : T("Dubaýda haryt we iýmit satmak üçin rugsat gerek. Rugsatsyz bolsa jerime satyjynyň özüne ýazylýar.", "В Дубае для продажи товаров и продуктов нужна лицензия. Без неё штраф получает продавец.")) + '</div></div>') +
      '<label class="jog"><input type="checkbox" id="hzJ"' + (FD.jog ? " checked" : "") + '><span>' + (g ? T("Maglumat dogry we belgim görünse razy.", "Данные верны, согласен показать мой номер.") : T("<b>Jogapkärçilik mende.</b> Maglumat dogry, gerekli rugsatlar üçin özüm jogap berýärin. TEK diňe bildiriş ýeri. Belgim görünse razy.", "<b>Ответственность на мне.</b> Данные верны, за нужные разрешения отвечаю сам. TEK — только площадка. Согласен показать мой номер.")) + '</span></label>' +
      '<input class="hz_hp" data-v="w" tabindex="-1" autocomplete="off" aria-hidden="true"><div id="hzE" role="alert"></div><div class="savebar"><button type="button" class="abtn" id="hzGo">' + (FD.id ? T("Ýatda sakla", "Сохранить") : T("TEK-e barlaga iber", "Отправить на проверку")) + '</button></div></div>';
    let busy = 0;
    const dp = () => {
      const b = $("#hzP"); if (!b) return;
      const add = '<input type="file" id="hzF" accept="image/*" multiple>';
      b.innerHTML = FD.ph.length || busy ? '<div class="photos big">' + FD.ph.map((p, i) => '<div><img src="' + ph(p) + '" alt=""><button type="button" data-x="' + i + '" aria-label="Aýyr">' + ic("x") + '</button></div>').join("") + (busy ? '<label style="opacity:.7">' + T("Ýüklenýär… ", "Загрузка… ") + busy + '</label>' : FD.ph.length < 6 ? '<label>' + ic("cam") + T("Goş", "Добавить") + add + '</label>' : "") + '</div>'
        : '<label class="phbig">' + ic("cam") + T("Surat goş", "Добавить фото") + '<small>' + T("6-a çenli, birinji surat esasy bolýar", "До 6 фото, первое — главное") + '</small>' + add + '</label>';
      b.querySelectorAll("[data-x]").forEach(q => q.onclick = () => { FD.ph.splice(+q.dataset.x, 1); dp(); });
      if ($("#hzF")) $("#hzF").onchange = async e => {
        const L = [...e.target.files].slice(0, 6 - FD.ph.length), me = FD; busy = L.length; dp();
        for (const q of L) { try { const j = await post("/api/hz/surat", await shrinkBlob(q, 1400, .8), true); me.ph.push(j.f); } catch (x) { toast(x.message || T("Surat ýüklenmedi", "Фото не загрузилось")); } busy--; dp(); }
      };
    };
    dp();
    $("#hzB").onclick = closeOv;
    d.querySelectorAll("[data-k]").forEach(b => b.onclick = () => { if (b.dataset.k !== k && !busy) { FD.s = b.dataset.k; if (FD.s === "id") FD.g = false; delete W.t; delete W.km; form(true); } });
    d.querySelectorAll("[data-v]").forEach(i => i.oninput = () => { W[i.dataset.v] = i.value; const t = i.closest(".tf"); if (t) t.classList.remove("hz_err"); });
    d.querySelectorAll("[data-hy]").forEach(c => c.onchange = () => {
      const t = z.ty[+c.dataset.hy], w = c.closest(".hzr"); if (c.checked) H[t] = {p:w.querySelector("[data-hp]").value, n:(w.querySelector("[data-hn]") || {}).value || ""}; else delete H[t];
      w.classList.toggle("on", c.checked); w.querySelectorAll(".hp,.hn").forEach(q => { q.hidden = !c.checked; }); $("#hzH").classList.remove("hz_err");
      const n = w.querySelector(".hn"); if (n && c.checked) n.focus();
    });
    d.querySelectorAll("[data-hp]").forEach(i => i.oninput = () => { const q = H[z.ty[+i.dataset.hp]]; if (q) q.p = i.value; });
    d.querySelectorAll("[data-hn]").forEach(i => i.oninput = () => { const q = H[z.ty[+i.dataset.hn]]; if (q) q.n = i.value; i.classList.remove("hz_err"); });
    $("#hzJ").onchange = e => { FD.jog = e.target.checked; };
    const er = t => { $("#hzE").innerHTML = t ? '<div class="blk">' + ic("alert") + '<div>' + esc(t) + '</div></div>' : ""; if (t) $("#hzE").scrollIntoView({block:"center"}); };
    $("#hzGo").onclick = async () => {
      if (busy) return toast(T("Suratlar ýüklenýär, garaşyň", "Фото загружаются, подождите")); if (sending) return;
      const hy = I ? z.ty.filter(t => H[t]).map(t => ({t, p:H[t].p, n:H[t].n})) : null, bn = I && H["Beýleki"] && H["Beýleki"].n.trim().length < 2;
      if (I) { $("#hzH").classList.toggle("hz_err", !hy.length); d.querySelector("[data-hn]").classList.toggle("hz_err", !!bn); }
      const need = (I ? ["e","ady","tel"] : ["t","e","p","ady","tel"]).concat(g || I ? [] : J ? ["who"] : ["m"], !g && k === "rent" ? ["y"] : [], !g && must ? ["rug"] : []), miss = need.filter(n => !String(W[n] || "").trim());
      need.forEach(n => d.querySelector('[data-v="' + n + '"]').closest(".tf").classList.toggle("hz_err", miss.includes(n)));
      if (I && !hy.length) return er(l2(ERR.hyz)); if (miss.length || bn) return er(l2(ERR.doly)); if (!g && !FD.ph.length) return er(l2(ERR.surat)); if (!FD.jog) return er(l2(ERR.jog));
      er(""); sending = true; $("#hzGo").disabled = true;
      try {
        const q = Object.assign({}, W, {s:k, g, ph:FD.ph, jog:true, hy:hy || undefined});
        if (FD.id) {
          const j = await post("/api/hz/duzet", Object.assign(q, {id:FD.id, acar:keys()[FD.id]}));
          FD = null; closeOv(); await load(); if (!ADM) render(); sending = false;
          return toast(j.barlag ? T("Ýatda saklandy. TEK täzeden barlaýar", "Сохранено. TEK проверит заново") : T("Baha täzelendi", "Цена обновлена"));
        }
        await post("/api/hz/goy", q);   /* bildiriş hasaba baglanýar, telefonda açar saklamak gerek däl */
        FD = {s:k, g, ph:[], v:{ady:W.ady, tel:W.tel}}; sec = k; G = g; closeOv(); await load(); if (S.tab === "hz") render();
        toast(T("Iberildi. TEK barlandan soň görünýär", "Отправлено. Появится после проверки TEK"));
      } catch (x) { if (x.gir) { sending = false; AG.out(); return AG.open("gir", () => form(true)); } er(x.message); if ($("#hzGo")) $("#hzGo").disabled = false; }
      sending = false;
    };
    if (again) d.scrollTop = 0; else showOv(d);
  }

  /* ---------- TEK admin (diňe türkmençe) ---------- */
  async function admOpen() { AD = await api("/api/hz/admin"); ADM = "hz"; renderAdmin(); }
  function adm() {
    const L = AD.items, w = L.filter(x => x.st === "wait"), on = L.filter(x => x.gorun), old = L.filter(x => x.st !== "wait" && !x.gorun).slice(0, 40), s = AD.s, v = $("#view");
    const A = AD.agza || [], own = x => A.find(a => "g:" + a.id === x.us), nbY = x => { const a = own(x); return !!a && !a.tb.includes(x.tel); };
    const row = x => '<div class="hz_q">' + (x.hy && x.hy.length > 1 && x.st === "wait" ? '<span class="hz_st w" style="margin:0 0 10px">' + x.hy.length + ' hyzmat. Hersini aýratyn barlaň</span>' : "") + '<div class="r">' + thumb(x) + '<div class="t"><b>' + esc((x.g ? "Gözleýär: " : "") + ttl(x)) + '</b>' + line(x) + '<br><small>' + x.id + " · " + esc(l2(C[x.s].l)) + " · " + esc((x.who ? x.who + ": " : "") + x.ady) + '</small>' + (x.bel ? '<br><span class="hz_st r">' + esc(x.bel) + '</span>' : x.sikn ? '<br><span class="hz_st r">Şikaýat: ' + x.sikn + '</span>' : "") + (x.st === "no" ? '<br><span class="hz_st r">' + esc(x.why) + '</span>' : "") + '</div></div>' +
      hyL(x) + (x.ph.length ? '<div class="hzqp">' + x.ph.map((p, i) => '<img src="' + ph(p) + '" data-lb="' + x.id + '" data-n="' + i + '" alt="">').join("") + '</div>' : "") + (x.n ? '<p style="font-size:14px;margin:10px 0 0;overflow-wrap:anywhere">' + esc(x.n) + '</p>' : "") +
      '<ul class="chk"><li>' + ic(x.rug ? "check" : "alert") + '<span>' + (x.g ? "Gözleýän adam, rugsat gerek däl" : x.rug ? "Belgisi: <b>" + esc(x.rug) + "</b>. Barlaň" : "Rugsat belgisi ýazylmadyk") + '</span></li><li>' + ic("phone") + '<a href="https://wa.me/' + esc(x.tel) + '" target="_blank" rel="noopener">+' + esc(x.tel) + '</a>' + (nbY(x) ? ' <span style="color:var(--amber)">barlanmadyk: ýaz ýa <a href="tel:+' + esc(x.tel) + '">jaň et</a></span>' : own(x) ? ' <span class="hz_nb">' + ic("check") + 'barlanan</span>' : "") + '</li>' + (own(x) ? '<li>' + ic("user") + '<span>Hasap: ' + esc(own(x).ad) + ", " + esc(own(x).tel ? "+" + own(x).tel : own(x).mail) + '</span></li>' : "") + (x.wa ? '<li>' + ic("chat") + x.wa + ' gezek habarlaşdylar</li>' : "") + '</ul>' +
      '<div class="bt">' + (x.gorun ? "" : '<button type="button" class="abtn" data-ka="ok" data-i="' + x.id + '"' + (nbY(x) ? ' data-nb="' + esc(x.tel) + '" style="grid-column:1/-1">Nomer barlandy, tassykla' : '>Tassykla') + '</button>') + (x.st === "no" ? "" : '<button type="button" class="abtn danger" data-no="' + x.id + '">' + (x.gorun ? "Aýyr" : "Ret et") + '</button>') + (x.st === "wait" ? "" : '<button type="button" class="abtn ghost" data-ka="poz" data-i="' + x.id + '">Poz</button>') + '</div>' +
      '<div data-why="' + x.id + '" hidden><div class="bt">' + SEB.map(q => '<button type="button" class="abtn ghost" data-ka="no" data-i="' + x.id + '" data-q="' + q + '">' + q + '</button>').join("") + '</div></div></div>';
    const sw = (g, k, on, t, sm) => '<label class="hzsw"><span>' + t + (sm ? '<small>' + sm + '</small>' : "") + '</span><input type="checkbox" data-sw="' + g + '" data-k="' + k + '"' + (on ? " checked" : "") + '></label>';
    v.innerHTML = admBar("Bildirişler", true) + '<div class="adm">' +
      (isAdm() ? '<div class="ibox">' + sw("acyk", "", s.acyk, "Bölüm müşderä açyk", s.acyk ? "Hemme kişi görýär" : "Diňe TEK görýär") + '<details><summary style="padding:12px 0;font-weight:700;cursor:pointer">Bölümler we rugsat belgisi</summary>' + Object.keys(C).map(k => sw("bol", k, s.bol[k], C[k].l[0] + " bölümi açyk") + sw("rug", k, s.rug[k], C[k].l[0] + ": belgi hökman")).join("") + '</details></div>' : "") +
      '<h2 class="pttl">Barlamaly · ' + w.length + '</h2>' + (w.map(row).join("") || '<p class="hznote" style="margin:0">Täze bildiriş ýok.</p>') + '<h2 class="pttl">Görünýär · ' + on.length + '</h2>' + on.map(row).join("") + (old.length ? '<h2 class="pttl">Ýapyk · ' + old.length + '</h2>' + old.map(row).join("") : "") +
      (isAdm() && A.length ? '<h2 class="pttl">Hasaplar · ' + A.length + '</h2><div class="ibox"><input class="inp" id="agQ" placeholder="Ady, nomer ýa e-poçta" style="width:100%">' + A.map(a => { const lg = a.tel ? "+" + a.tel : a.mail, n = L.filter(x => x.us === "g:" + a.id).length; return '<div class="ag_u" data-ag="' + esc((a.ad + " " + lg).toLowerCase()) + '"><b>' + esc(a.ad) + '</b>' + (a.akt ? "" : ' <span class="hz_st r">Ýapyk</span>') + '<small>' + esc(lg) + ' · ' + n + ' bildiriş · ' + new Date(a.gos * 1000).toLocaleDateString("ru-RU") + '</small><div class="bt"><button type="button" class="abtn ghost" data-ak="parol" data-i="' + a.id + '">Täze parol</button><button type="button" class="abtn ' + (a.akt ? "danger" : "ghost") + '" data-ak="' + (a.akt ? "yap" : "ac") + '" data-i="' + a.id + '">' + (a.akt ? "Hasaby ýap" : "Gaýtadan aç") + '</button></div></div>'; }).join("") + '</div>' : "") + '</div>';
    if ($("#agQ")) $("#agQ").oninput = e => { const q = e.target.value.trim().toLowerCase(); v.querySelectorAll("[data-ag]").forEach(r => { r.hidden = !!q && !r.dataset.ag.includes(q); }); };
    v.querySelectorAll("[data-ak]").forEach(b => b.onclick = async () => {
      const k = b.dataset.ak;
      if (k !== "ac" && !b.dataset.c) { b.dataset.c = "1"; b.textContent = k === "yap" ? "Bildirişleri hem aýrylýar. Ýap?" : "Şol nomerden ýazdymy? Hawa"; return; }
      b.disabled = true;
      try {
        const j = await api("/api/ag/karar", {id:b.dataset.i, k});
        if (j.p) { b.closest(".bt").insertAdjacentHTML("afterend", '<small style="user-select:text">Täze parol: <b>' + esc(j.p) + '</b>. Diňe şu gezek görünýär, eýesine iberiň.</small>'); b.textContent = "Täze parol"; return; }
        toast(k === "yap" ? "Hasap ýapyldy" : "Hasap açyldy"); const y = scrollY; await admOpen(); scrollTo(0, y);
      } catch (e) { b.disabled = false; toast(erT(e.message)); }
    });
    $("#aBack").onclick = () => { load().then(renderTabbar); closeAdmin(); };
    v.querySelectorAll("[data-no]").forEach(b => b.onclick = () => { const e = v.querySelector('[data-why="' + b.dataset.no + '"]'); e.hidden = !e.hidden; });
    v.querySelectorAll("[data-lb]").forEach(m => m.onclick = () => openLb(L.find(x => x.id === m.dataset.lb).ph.map(ph), +m.dataset.n));
    v.querySelectorAll("[data-ka]").forEach(b => b.onclick = async () => {
      if (b.dataset.ka === "poz" && !b.dataset.c) { b.dataset.c = "1"; b.textContent = "Hakykatdanam poz?"; return; }
      b.disabled = true;
      try { await api("/api/hz/karar", {id:b.dataset.i, k:b.dataset.ka, why:b.dataset.q || "", nb:b.dataset.nb || ""}); toast(b.dataset.ka === "ok" ? "Tassyklandy, 14 gün görünýär" : b.dataset.ka === "no" ? "Aýryldy, eýesine sebäbi görünýär" : "Pozuldy"); const y = scrollY; await admOpen(); scrollTo(0, y); } catch (e) { b.disabled = false; toast(erT(e.message)); }
    });
    v.querySelectorAll("[data-sw]").forEach(i => i.onchange = async () => {
      const g = i.dataset.sw; i.disabled = true;
      try { AD.s = (await api("/api/hz/sazla", g === "acyk" ? {acyk:i.checked} : {[g]: {[i.dataset.k]: i.checked}})).s; toast("Ýatda saklandy"); if (g === "acyk") { await load(); adm(); } } catch (e) { i.checked = !i.checked; toast(e.message); }
      i.disabled = false;
    });
  }
  const waitN = () => AD ? AD.items.filter(x => x.st === "wait").length : "";
  const refresh = async () => { if (!isMkt()) return; const r = await fetch("/api/hz/admin", {headers:{"X-Tek-Token":getTok()}}); if (r.ok) AD = await r.json(); };
  /* 25.12: baş sahypa üçin */
  const nav = () => secs().map(k => ({k, i:C[k].i, l:l2(C[k].l).replace(", ", "/"), n:D.items.filter(x => x.s === k && !x.g).length}));
  const go = k => { sec = k; G = false; };
  const taze = () => { const r = D.items.filter(x => !x.g && x.ph.length).slice(0, 10);   /* 3-den az bolsa görünmeýär: boş ýaly duýulmasyn */
    return r.length < 3 ? "" : '<section class="bs_new"><div class="sh"><h2>' + T("Täze bildirişler", "Новые объявления") + '</h2></div><div class="rwrap"><button class="rarr l" aria-label="Çepe">' + ic("chev") + '</button><button class="rarr r" aria-label="Saga">' + ic("chev") + '</button><div class="rail">' + r.map(x => card(x)).join("") + '</div></div></section>'; };
  const mine = () => MY.map(myRow).join("");
  return {mine, bindMine:bindMy, nav, go, taze, bind:bindOpen, load, view, st, adm, admOpen, waitN, refresh, title: () => T("Bildirişler", "Объявления")};
})();
