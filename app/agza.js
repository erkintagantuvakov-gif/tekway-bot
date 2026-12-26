"use strict";
/* 25.12.2026: ÖZBAŞDAK HASAP - nomer ýa e-poçta bilen. Serwer: agza.py.
   TEK beren hasaplardan (tek-at) aýry saklanýar: tek-ag. index.html-den $, ic, esc, toast, showOv, closeOv, hideOv, setTok, setMe ulanylýar. */
const AG = (() => {
  const T = (tm, ru) => LANG === "ru" ? ru : tm;
  const get = () => { try { return JSON.parse(localStorage.getItem("tek-ag") || "null"); } catch (e) { return null; } };
  const put = v => { try { v ? localStorage.setItem("tek-ag", JSON.stringify(v)) : localStorage.removeItem("tek-ag"); } catch (e) {} };
  const tok = () => (get() || {}).t || "", me = () => (get() || {}).m || null, any = () => !!(tok() || getTok());
  const head = () => Object.assign({}, getTok() ? {"X-Tek-Token": getTok()} : {}, tok() ? {"X-Tek-Agza": tok()} : {});
  let mail = false, W = {}, after = null, mode = "ac", via = "tel", step = 1, busy = false;
  const ERR = {
    tel:["Telefon belgisini doly ýazyň: 05X XXX XX XX ýa +993…", "Введите номер полностью: 05X XXX XX XX или +993…"], mail:["E-poçta salgysy nädogry.", "Неверный адрес почты."],
    parol:["Parol azyndan 6 belgi bolmaly.", "Пароль: минимум 6 символов."], gowsak:["Bu parol gaty ýeňil. Başgasyny saýlaň.", "Слишком простой пароль. Выберите другой."], ad:["Adyňyzy ýazyň.", "Введите имя."],
    bar:["Bu nomer ýa e-poçta bilen hasap eýýäm bar. «Girmek» basyň.", "Такой аккаунт уже есть. Нажмите «Войти»."],
    kod:["Kod nädogry. Gaýtadan ýazyň.", "Неверный код. Попробуйте ещё раз."], kodkone:["Kod köneldi. Täze kod alyň.", "Код устарел. Запросите новый."], hat:["Hat gitmedi. Birazdan gaýtalaň ýa nomer bilen açyň.", "Письмо не отправлено. Повторите позже или используйте номер."],
    mailyok:["E-poçta bilen açmak häzir işlemeýär. Nomer bilen açyň.", "Регистрация по почте сейчас недоступна. Используйте номер."], kop:["Köp synanyşyk. Biraz soňrak gaýtalaň.", "Слишком много попыток. Повторите позже."],
    yapyk:["Bu hasap ýapyldy. TEK bilen habarlaşyň.", "Аккаунт закрыт. Свяжитесь с TEK."], koneparol:["Parol nädogry.", "Неверный пароль."], gir:["Hasabyňyza täzeden giriň.", "Войдите заново."], bolum:["Bu bölüm häzir ýapyk.", "Раздел сейчас закрыт."],
    "Login ýa-da parol nädogry":["Login, nomer ýa parol nädogry.", "Неверный логин, номер или пароль."], "Köp synanyşyk. 15 minutdan soň gaýtadan.":["Köp synanyşyk. 15 minutdan soň gaýtalaň.", "Слишком много попыток. Повторите через 15 минут."]};
  const NET = () => T("Ugradylmady. Interneti barlaň.", "Не отправлено. Проверьте интернет.");
  async function call(path, body) {
    let r, j = {};
    try { r = await fetch(path, {method:"POST", headers:Object.assign({"Content-Type":"application/json"}, head()), body:JSON.stringify(body)}); } catch (e) { throw new Error(NET()); }
    try { j = await r.json(); } catch (e) {}
    if (!r.ok) { if (r.status === 401 && j.err === "gir") put(null); throw new Error(ERR[j.err] ? T(...ERR[j.err]) : NET()); }
    return j;
  }
  /* bir enjamda bir hasap: täze giriş öňküsini çalyşýar */
  const take = j => { if (j.ag) { setTok(""); VINS = null; put({t:j.ag, m:j.men}); } else { put(null); setTok(j.t); setMe(j.user); } };
  async function boot() {
    try { const r = await fetch("/api/ag", {headers:head()}); if (!r.ok) return; const j = await r.json(); mail = !!j.mail; if (tok()) j.men ? put({t:tok(), m:j.men}) : put(null); } catch (e) {}
  }

  const f = (i, l, h) => '<label class="tf w">' + ic(i) + '<div class="tx"><small>' + l + '</small>' + h + '</div></label>';
  const inp = (n, p, x) => '<input class="inp" data-a="' + n + '" value="' + esc(W[n] || "") + '" placeholder="' + esc(p) + '" ' + x + '>';
  const pw = (n, l, ac) => '<div class="tf w">' + ic("lock") + '<label class="tx"><small>' + l + '</small>' + inp(n, T("azyndan 6 belgi", "минимум 6 символов"), 'type="password" autocomplete="' + ac + '" maxlength="200"') + '</label><button type="button" class="ag_eye" data-eye="' + n + '" aria-label="' + T("Paroly görkez", "Показать пароль") + '">' + ic("eye") + '</button></div>';
  const TTL = () => ({ac:T("Hasap aç", "Регистрация"), gir:T("Girmek", "Вход"), unut:T("Täze parol", "Новый пароль"), parol:T("Paroly çalyşmak", "Сменить пароль"), poz:T("Hasabymy poz", "Удалить аккаунт")})[mode];

  function open(m, cb) { mode = m; after = cb || null; step = 1; via = "tel"; W = {}; draw(); if (!ovOpen) showOv($("#detail")); }
  function go(m) { mode = m; step = 1; draw(); $("#detail").scrollTop = 0; }
  function draw() {
    const d = $("#detail"), ac = mode === "ac", M = via === "mail" && mail; let h = "", btn = TTL();
    const lgn = M ? f("chat", T("E-poçta", "Почта"), inp("lg", "ady@gmail.com", 'type="email" inputmode="email" autocomplete="username" autocapitalize="none" maxlength="120"'))
      : f("phone", T("Telefon nomeriňiz", "Номер телефона"), inp("lg", "+993 6X XX XX XX", 'type="tel" inputmode="tel" autocomplete="username" maxlength="22"'));
    const kod = f("check", T("Hatdaky 6 sanly kod", "6-значный код из письма"), inp("kod", "000000", 'inputmode="numeric" autocomplete="one-time-code" maxlength="6"'));
    const sent = '<p class="ag_p">' + T("<b>" + esc(W.lg) + "</b> salgysyna kod iberdik. Görünmese «Spam» bukjasyna serediň.", "Мы отправили код на <b>" + esc(W.lg) + "</b>. Если его нет, проверьте «Спам».") + '</p>';
    if (ac && step === 1) {
      h = '<p class="ag_p">' + T("Hasap diňe bildiriş goýmak üçin gerek. Maşyn görmek we ýazmak hasapsyz hem bolýar.", "Аккаунт нужен только для размещения объявлений. Смотреть и писать можно без него.") + '</p>' +
        (mail ? '<div class="hzt"><button type="button" data-via="tel" class="' + (M ? "" : "on") + '">' + T("Nomer bilen", "По номеру") + '</button><button type="button" data-via="mail" class="' + (M ? "on" : "") + '">' + T("E-poçta bilen", "По почте") + '</button></div>' : "") +
        '<div class="ag_f">' + lgn + f("user", T("Adyňyz ýa firma ady", "Имя или фирма"), inp("ad", T("Adyňyz", "Имя"), 'autocomplete="name" maxlength="60"')) + pw("p", T("Parol oýlap tapyň", "Придумайте пароль"), "new-password") + '</div>' +
        '<p class="ag_p s">' + (M ? T("E-poçtaňyza 6 sanly kod gelýär.", "На почту придёт 6-значный код.") : T("SMS gelmeýär. Ilkinji bildirişiňizde TEK şu nomere WhatsApp-da ýazyp ýa jaň edip barlaýar.", "SMS не придёт. При первом объявлении TEK проверит номер по WhatsApp или звонком.")) + " " +
        T('Hasap açmak bilen <a href="/privacy.html#tk" target="_blank" rel="noopener">gizlinlik syýasatyna</a> razy bolýarsyňyz.', 'Регистрируясь, вы принимаете <a href="/privacy.html#ru" target="_blank" rel="noopener">политику конфиденциальности</a>.') + '</p>';
      if (M) btn = T("Kod iber", "Отправить код");
    } else if (ac) h = sent + '<div class="ag_f">' + kod + '</div>';
    else if (mode === "gir") h = '<div class="ag_f">' + f("user", mail ? T("Login, telefon nomeri ýa e-poçta", "Логин, номер телефона или почта") : T("Login ýa telefon nomeri", "Логин или номер телефона"), inp("lg", T("login ýa +993 6X XX XX XX", "логин или +993 6X XX XX XX"), 'autocomplete="username" autocapitalize="none" spellcheck="false" maxlength="120"')) + pw("p", T("Parol", "Пароль"), "current-password") + '</div><button type="button" class="ag_l" data-m="unut">' + T("Paroly unutdym", "Забыли пароль?") + '</button>';
    else if (mode === "unut" && step === 1) {
      const wa = "https://wa.me/" + WA + "?text=" + encodeURIComponent(T("Salam! TEK programmasynda parolymy unutdym. Hasabym şu nomerde.", "Здравствуйте! Я забыл пароль в приложении TEK. Аккаунт на этот номер."));
      h = '<div class="ibox"><h3>' + T("Hasabyňyz nomer bilen bolsa", "Если аккаунт по номеру") + '</h3><p class="ag_p">' + T("Şol nomerden TEK-e WhatsApp-da ýazyň. Täze parol bereris.", "Напишите TEK в WhatsApp с этого же номера. Мы дадим новый пароль.") + '</p><a class="abtn" style="width:100%" target="_blank" rel="noopener" href="' + wa + '">' + ic("chat") + T("WhatsApp-da ýaz", "Написать в WhatsApp") + '</a></div>' +
        (mail ? '<div class="ibox"><h3>' + T("Hasabyňyz e-poçta bilen bolsa", "Если аккаунт по почте") + '</h3><div class="ag_f">' + f("chat", T("E-poçta", "Почта"), inp("lg", "ady@gmail.com", 'type="email" inputmode="email" autocomplete="username" autocapitalize="none" maxlength="120"')) + '</div></div>' : "");
      btn = mail ? T("Kod iber", "Отправить код") : "";
    } else if (mode === "unut") h = '<p class="ag_p">' + T("<b>" + esc(W.lg) + "</b> bilen hasap bar bolsa, kod iberildi. «Spam» bukjasyna hem serediň.", "Если аккаунт <b>" + esc(W.lg) + "</b> есть, код отправлен. Проверьте и «Спам».") + '</p><div class="ag_f">' + kod + pw("p", T("Täze parol", "Новый пароль"), "new-password") + '</div>';
    else if (mode === "parol") h = '<div class="ag_f">' + pw("old", T("Köne parol", "Старый пароль"), "current-password") + pw("p", T("Täze parol", "Новый пароль"), "new-password") + '</div>';
    else h = '<div class="warn">' + ic("alert") + '<div>' + T("<b>Hasabyňyz we ähli bildirişleriňiz suratlary bilen pozulýar.</b> Yzyna gaýtaryp bolmaýar.", "<b>Аккаунт и все ваши объявления с фото будут удалены.</b> Вернуть их нельзя.") + '</div></div><div class="ag_f">' + pw("p", T("Parolyňyz", "Ваш пароль"), "current-password") + '</div>';
    d.innerHTML = '<div class="ovbar"><div class="in"><button class="icobtn" id="agB" aria-label="Yza">' + ic("back") + '</button><b>' + TTL() + '</b></div></div><form class="fbox ag" id="agF" novalidate>' + h +
      '<input class="hz_hp" data-a="w" tabindex="-1" autocomplete="off" aria-hidden="true"><div id="agE" role="alert"></div>' + (btn ? '<button class="abtn' + (mode === "poz" ? " danger" : "") + ' ag_go" id="agGo">' + btn + '</button>' : "") +
      (ac && step === 1 ? '<button type="button" class="ag_l" data-m="gir">' + T("Hasabym bar. Girmek", "У меня есть аккаунт. Войти") + '</button>' : mode === "gir" ? '<button type="button" class="ag_l" data-m="ac">' + T("Hasabym ýok. Hasap aç", "Нет аккаунта. Регистрация") + '</button>' : (ac || mode === "unut") && step === 2 ? '<button type="button" class="ag_l" id="agR">' + T("Kod gelmedi. Yza", "Код не пришёл. Назад") + '</button>' : "") + '</form>';
    $("#agB").onclick = () => { if (step === 2) { step = 1; draw(); } else if (mode === "unut") go("gir"); else closeOv(); };
    if ($("#agR")) $("#agR").onclick = () => { step = 1; W.kod = ""; draw(); };
    d.querySelectorAll("[data-a]").forEach(i => i.oninput = () => { W[i.dataset.a] = i.value; });
    d.querySelectorAll("[data-m]").forEach(b => b.onclick = () => go(b.dataset.m));
    d.querySelectorAll("[data-via]").forEach(b => b.onclick = () => { if (via !== b.dataset.via) { via = b.dataset.via; W.lg = ""; draw(); } });
    d.querySelectorAll("[data-eye]").forEach(b => b.onclick = () => { const i = d.querySelector('[data-a="' + b.dataset.eye + '"]'); i.type = i.type === "password" ? "text" : "password"; b.classList.toggle("on", i.type === "text"); });
    $("#agF").onsubmit = e => { e.preventDefault(); send(); };
  }
  const er = t => { const e = $("#agE"); if (e) e.innerHTML = t ? '<div class="blk">' + ic("alert") + '<div>' + esc(t) + '</div></div>' : ""; };
  function done(t) {
    toast(t); const cb = after; after = null;
    HZ.load().then(() => { if (cb) { render(); cb(); } else { closeOv(); render(); } });
  }
  async function send() {
    if (busy) return; er(""); busy = true; const b = $("#agGo"); if (b) b.disabled = true;
    try {
      if (mode === "ac") {
        if (via === "tel" && /@/.test(W.lg || "")) throw new Error(T(...ERR.tel));
        const j = await call("/api/ag/ac", {login:W.lg, ad:W.ad, p:W.p, kod:step === 2 ? W.kod || "0" : "", w:W.w || ""});
        if (j.ag) { take(j); done(T("Hasabyňyz açyldy", "Аккаунт создан")); } else { step = 2; draw(); }
      } else if (mode === "gir") {
        const j = await call("/api/login", {login:(W.lg || "").trim(), p:W.p || ""}); take(j);
        if (j.ag) done(T("Girdiňiz", "Вы вошли"));
        else { await loadVins(); if (after) done(T("Girdiňiz", "Вы вошли")); else { hideOv(); try { history.replaceState(null, ""); } catch (e) {} location.hash = "#admin"; } }
      } else if (mode === "unut" && step === 1) { if (!/@/.test(W.lg || "")) throw new Error(T(...ERR.mail)); await call("/api/ag/unut", {login:W.lg}); step = 2; draw(); }
      else if (mode === "unut") { take(await call("/api/ag/taze", {login:W.lg, kod:W.kod, p:W.p})); done(T("Parol çalşyldy", "Пароль изменён")); }
      else if (mode === "parol") { take(await call("/api/ag/parol", {old:W.old, p:W.p})); done(T("Parol çalşyldy. Beýleki enjamlarda täzeden girmeli", "Пароль изменён. На других устройствах войдите заново")); }
      else { await call("/api/ag/poz", {p:W.p}); put(null); done(T("Hasabyňyz pozuldy", "Аккаунт удалён")); }
    } catch (e) { er(e.message); }
    busy = false; const q = $("#agGo"); if (q) q.disabled = false;
  }

  /* ---------- Profil sahypasy ---------- */
  function prof() {
    const m = me();
    if (!m) return '<div class="ibox" style="text-align:center;padding:24px 18px"><div class="ag_av q">' + ic("user") + '</div><h3 style="margin:0 0 6px">' + T("Hasabyňyza giriň", "Войдите в аккаунт") + '</h3><p class="ag_p">' + T("Bildiriş goýmak ýa maşynyňyzyň ýagdaýyny görmek üçin.", "Чтобы разместить объявление или следить за своей машиной.") + '</p><div class="ag_2">' +
      (HZ.st() ? '<button class="abtn" id="agAc">' + T("Hasap aç", "Регистрация") + '</button>' : "") + '<button class="abtn' + (HZ.st() ? " ghost" : "") + '" id="agGir">' + T("Girmek", "Войти") + '</button></div></div>';
    return '<div class="ibox ag_me"><div class="ag_av">' + esc(m.ad[0].toUpperCase()) + '</div><div><b>' + esc(m.ad) + '</b><small>' + esc(m.tel ? "+" + m.tel : m.mail) + (m.bar ? ' <span class="hz_st g">' + T("Barlanan", "Проверен") + ' ✓</span>' : "") + '</small></div></div>' +
      '<h2 class="pttl">' + T("Meniň bildirişlerim", "Мои объявления") + '</h2>' + (HZ.mine() || '<p class="hznote" style="margin:0 2px 12px">' + T("Entek bildirişiňiz ýok.", "Объявлений пока нет.") + '</p>') + '<button class="abtn" id="agNew" style="width:100%;margin-bottom:14px">' + T("Bildiriş goý", "Разместить объявление") + '</button>' +
      '<div class="ibox"><button class="lrow" id="agPw"><div class="ic">' + ic("lock") + '</div>' + T("Paroly çalyşmak", "Сменить пароль") + '<span>›</span></button><button class="lrow" id="agOut"><div class="ic">' + ic("back") + '</div>' + T("Çykmak", "Выйти") + '<span></span></button><button class="lrow out" id="agPoz"><div class="ic">' + ic("x") + '</div>' + T("Hasabymy poz", "Удалить аккаунт") + '<span>›</span></button></div>';
  }
  function bind(v) {
    const on = (i, fn) => { if ($(i)) $(i).onclick = fn; };
    on("#agAc", () => open("ac")); on("#agGir", () => open("gir")); on("#agPw", () => open("parol")); on("#agPoz", () => open("poz"));
    on("#agOut", () => { put(null); toast(T("Çykdyňyz", "Вы вышли")); HZ.load().then(render); });
    on("#agNew", () => { S.tab = "hz"; render(); });
    if (me()) HZ.bindMine(v);
  }
  return {tok, me, any, head, boot, open, take, prof, bind, out:() => put(null)};
})();
