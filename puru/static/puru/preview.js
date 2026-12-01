(async () => {
  const page = location.pathname.split("/").pop().replace(".html", "") || "index";
  const language = () => (document.documentElement.lang || "en").toLowerCase().split("-")[0];
  const labelColumn = () => Math.max(0, ["en", "zh", "ja", "ko", "es"].indexOf(language()));
  const signInLabels = ["Sign in", "登录", "ログイン", "로그인", "Iniciar sesión"];
  const main = document.querySelector("main");
  if (!main) return;

  const memberLinks = [
    ["/my/plans/", "My plans", "我的行程", "マイプラン", "내 일정", "Mis planes"],
    ["/my/calendar/", "Calendar", "我的日历", "カレンダー", "달력", "Calendario"],
    ["/my/footprints/", "Footprints", "我的足迹", "思い出", "추억", "Recuerdos"],
    ["/me/", "My Puru", "我的贴纸", "マイ Puru", "내 Puru", "Mi Puru"]
  ];
  const header = document.querySelector("header .nav-r");
  const mobile = document.querySelector("#menu");
  const menu = document.createElement("details");
  menu.className = "puru-member-menu";
  const summary = document.createElement("summary");
  const links = document.createElement("div");
  let data;
  menu.append(summary, links);
  if (header) header.insertBefore(menu, header.querySelector(".lang"));
  const stylesheet = document.createElement("link");
  stylesheet.rel = "stylesheet";
  stylesheet.href = "/static/puru/preview-nav.css";
  document.head.append(stylesheet);
  function labelMembers() {
    const col = labelColumn();
    summary.textContent = data?.username || signInLabels[col];
    for (const [path, ...labels] of memberLinks) {
      for (const target of [links, mobile].filter(Boolean)) {
        let a = target.querySelector('a[href="' + path + '"]');
        if (!a) {
          a = document.createElement("a");
          a.href = path;
          target.append(a);
        }
        if (a.textContent !== labels[col]) a.textContent = labels[col];
      }
    }
  }
  labelMembers();
  const footer = document.querySelector("footer");
  if (footer && !document.getElementById("credits")) {
    const marker = document.createElement("span");
    marker.id = "credits";
    footer.append(marker);
  }
  function addPublishedPlans() {
    const list = main.querySelector("#list, #rail");
    if (!list) return;
    const day = main.querySelector("[data-day][aria-pressed=true]")?.dataset.day || "all";
    const category = main.querySelector("[data-cat][aria-pressed=true]")?.dataset.cat || "all";
    const dates = {sat:"2026-12-05",sun:"2026-12-06"};
    const categories = {outdoors:"Outdoors",food:"Food",games:"Games",give:"Give back"};
    for (const [id, plan] of Object.entries(data.plans)) {
      if (!plan.extra) continue;
      let card = list.querySelector('article[data-live-key="' + CSS.escape(id) + '"]');
      if (!card) {
        card = document.createElement("article");
        card.className = "pc puru-live-plan";
        card.dataset.liveKey = id;
        card.dataset.id = id;
        card.tabIndex = 0;
        card.setAttribute("role","link");
        card.innerHTML = '<div class="in"><span class="when"></span><h3></h3><span class="where"></span><div class="row"><span class="cnt"></span><a class="join">View plan</a></div></div>';
        card.querySelector("a").href = plan.url;
        if (plan.image) {
          const cover = document.createElement("div");
          cover.className = "cover";
          const img = document.createElement("img");
          img.src = plan.image;
          img.alt = "";
          cover.append(img);
          card.prepend(cover);
        }
        list.append(card);
      }
      card.hidden = (day !== "all" && dates[day] !== plan.localDate) ||
                    (category !== "all" && categories[category] !== plan.category);
    }
  }
  let lang;
  let editing = false;
  const planElements = "article[data-id], .pin[data-id], [data-join]";
  function setText(element, value) {
    if (element && element.textContent !== value) element.textContent = value;
  }
  function render() {
    if (!data) return;
    labelMembers();
    addPublishedPlans();
    for (const item of main.querySelectorAll(planElements)) {
      const id = item.dataset.id || item.dataset.join;
      const plan = data.plans[id];
      if (!item.dataset.liveKey) item.hidden = !plan;
      if (!plan || !item.matches("article")) continue;
      setText(item.querySelector("h3"), plan.title);
      setText(item.querySelector(".where"), plan.venue);
      setText(item.querySelector(".cnt"), plan.going + " / " + plan.capacity);
      setText(item.querySelector(".when"), new Date(plan.starts).toLocaleString(lang, {
        timeZone: "Pacific/Auckland", weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit"
      }));
      for (const avatar of item.querySelectorAll(".stack .av")) avatar.hidden = true;
      if (plan.joined) setText(item.querySelector("[data-join]"), {
        en:"View plan", zh:"查看活动", ja:"プランを見る", ko:"일정 보기", es:"Ver plan"
      }[lang] || "View plan");
      const cover = item.querySelector(".cover img");
      if (cover && plan.image && cover.getAttribute("src") !== plan.image) cover.src = plan.image;
      item.setAttribute("aria-label", plan.title + ", " + plan.venue);
    }
    const count = main.querySelector("#count");
    if (count) {
      const visible = main.querySelectorAll("#list article[data-id]:not([hidden])").length;
      setText(count, count.textContent.replace(/\d+/, String(visible)));
    }
    const weekend = main.querySelector(".live b");
    if (weekend) setText(weekend, String(Object.values(data.plans).filter(p =>
      ["2026-12-05", "2026-12-06"].includes(p.localDate)).length));
    for (const block of data.blocks) {
      let el;
      try { el = main.querySelector(block.selector); } catch { continue; }
      if (!el) continue;
      if (el.matches("img")) {
        if (block.image && el.getAttribute("src") !== block.image) el.src = block.image;
        if (block.text) el.alt = block.text;
      } else if (block.text) {
        setText(el, block.text);
        if (el.hasAttribute("aria-label")) el.setAttribute("aria-label", block.text);
      }
    }
  }
  async function load() {
    const requested = language();
    const response = await fetch("/app/preview/" + page + "/?lang=" + encodeURIComponent(requested));
    if (!response.ok || requested !== language()) return;
    data = await response.json();
    const col = labelColumn();
    for (const target of [links, mobile].filter(Boolean)) {
      target.querySelector("[data-account-action]")?.remove();
      let action;
      if (data.member) {
        action = document.createElement("form");
        action.method = "post";
        action.action = "/logout/";
        const token = document.createElement("input");
        token.type = "hidden";
        token.name = "csrfmiddlewaretoken";
        token.value = data.csrf;
        const button = document.createElement("button");
        button.type = "submit";
        const signOut = ["Sign out", "退出登录", "ログアウト", "로그아웃", "Cerrar sesión"][col];
        button.textContent = signOut + " · " + data.username;
        action.append(token, button);
      } else {
        action = document.createElement("a");
        action.href = "/login/?next=/me/";
        action.textContent = signInLabels[col];
      }
      action.dataset.accountAction = "";
      target.prepend(action);
    }
    if (page === "index") {
      main.querySelector(".puru-invitations")?.remove();
      if (data.invitations.length) {
        const section = document.createElement("section");
        section.className = "puru-invitations";
        section.setAttribute("aria-label", "Your invitations");
        for (const invitation of data.invitations) {
          const link = document.createElement("a");
          link.href = invitation.url;
          const when = new Date(invitation.starts).toLocaleString(requested, {
            timeZone: "Pacific/Auckland", weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit"
          });
          link.textContent = invitation.sender + " invited you to " + invitation.title + " · " + when + " →";
          section.append(link);
        }
        main.prepend(section);
      }
    }
    lang = requested;
    render();
  }
  function blockSelector(el) {
    const pieces = [];
    while (el && el !== main) {
      if (el.id) { pieces.unshift("#" + CSS.escape(el.id)); break; }
      const siblings = [...el.parentElement.children].filter(sibling => sibling.tagName === el.tagName);
      pieces.unshift(el.localName + ":nth-of-type(" + (siblings.indexOf(el) + 1) + ")");
      el = el.parentElement;
    }
    return pieces.join(" > ");
  }
  // Carry the selected preview photo across a same-tab navigation. Keep the
  // protected artwork in this tab; a managed cover always takes precedence.
  function rememberCover(key, plan) {
    if (plan.image) return;
    const photo = main.querySelector('article[data-id="' + CSS.escape(key) + '"] .cover img');
    if (!photo?.complete || !photo.naturalWidth || !photo.src.startsWith("blob:")) return;
    try {
      const canvas = document.createElement("canvas");
      canvas.width = Math.min(photo.naturalWidth, 950);
      canvas.height = Math.round(canvas.width * photo.naturalHeight / photo.naturalWidth);
      if (canvas.height > 1500) return;
      canvas.getContext("2d").drawImage(photo, 0, 0, canvas.width, canvas.height);
      sessionStorage.setItem("puru-selected-cover", JSON.stringify({path:plan.url, image:canvas.toDataURL("image/jpeg", .84)}));
    } catch { /* Navigation also works when local storage is unavailable. */ }
  }
  function navigate(e) {
    if (e.type === "keydown" && e.key !== "Enter" && e.key !== " ") return;
    const item = e.target.closest(planElements);
    if (editing && main.contains(e.target)) {
      const el = e.target.closest("h1,h2,h3,h4,p,li,figcaption,img,summary");
      if (!el) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      const selector = blockSelector(el);
      const old = data.blocks.find(b => b.selector === selector);
      const query = new URLSearchParams({page, language: lang, selector,
        text: (el.matches("img") ? el.alt : el.textContent).trim().slice(0,1000)});
      location.assign(old ? "/manage/puru/previewblock/" + old.id + "/change/" : "/manage/puru/previewblock/add/?" + query);
      return;
    }
    if (e.target.closest("[data-post]")) {
      e.preventDefault();
      e.stopImmediatePropagation();
      location.assign("/events/new/");
      return;
    }
    if (!item) return;
    const plan = data?.plans[item.dataset.id || item.dataset.join];
    if (!plan) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    rememberCover(item.dataset.id || item.dataset.join, plan);
    if (item.matches("[data-join]") && data.member && !plan.joined) {
      const form = document.createElement("form");
      form.method = "post";
      form.action = plan.joinUrl;
      const field = document.createElement("input");
      field.type = "hidden";
      field.name = "csrfmiddlewaretoken";
      field.value = data.csrf;
      form.append(field);
      document.body.append(form);
      form.submit();
    } else {
      location.assign(plan.url);
    }
  }
  // Capture before the prototype's document/bubble handlers store a demo signup.
  window.addEventListener("click", navigate, true);
  window.addEventListener("keydown", navigate, true);
  await load();
  window.addEventListener("pageshow", e => { if (e.persisted) load(); });
  if (data?.editor && new URLSearchParams(location.search).get("edit") === "1") {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = "Edit page content";
    button.onclick = () => {
      editing = !editing;
      button.textContent = editing ? "Choose text or an image · Cancel" : "Edit page content";
    };
    links.append(button);
    menu.open = true;
  }
  let pending = false;
  new MutationObserver(() => {
    if (pending) return;
    pending = true;
    requestAnimationFrame(() => {
      pending = false;
      if (language() !== lang) load(); else render();
    });
  }).observe(main, {childList:true, subtree:true});
  new MutationObserver(load).observe(document.documentElement, {attributes:true, attributeFilter:["lang"]});
})();
