(() => {
  const endpoint = "https://hanpuli-geo-proxy.striped-file.workers.dev/api/profile-credit";

  const localeMatch = location.pathname.match(/^\/(zh-hans|zh|ja|de|fr|ru)(?=\/|$)/);
  const locale = localeMatch ? localeMatch[1] : "en";

  function restoreStructuredData(altName) {
    if (typeof altName !== "string" || !altName) return;
    for (const script of document.querySelectorAll('script[type="application/ld+json"]')) {
      try {
        const data = JSON.parse(script.textContent || "");
        const graph = Array.isArray(data?.["@graph"]) ? data["@graph"] : [];
        const person = graph.find((node) => node?.["@type"] === "Person");
        if (!person) continue;
        const names = Array.isArray(person.alternateName) ? person.alternateName : [];
        if (!names.includes(altName)) names.push(altName);
        person.alternateName = names;
        script.textContent = JSON.stringify(data);
      } catch {
        // Ignore unrelated or malformed structured-data blocks.
      }
    }
  }

  async function ensureSimplifiedChineseRegionalFont() {
    if (locale !== "zh-hans") return;
    if (document.fonts?.load) {
      await document.fonts.load(
        '16px "Hanpu Chinese"',
        "\u4eac\u534f\u6025\u613f\u6b66\u6c49\u77eb\u6a59\u85a6\u8350",
      );
    }
  }

  function restoreHome(data) {
    const aliasSlot = document.querySelector("template[data-regional-alias]");
    if (aliasSlot && typeof data.alias === "string" && data.alias) {
      const alias = document.createElement("p");
      alias.dataset.regionalAlias = "";
      alias.dataset.regionalIdentity = "";
      alias.textContent = data.alias;
      aliasSlot.replaceWith(alias);
    }

    // The service sends one line ("York · … · QMUL"); each item keeps its own line,
    // in the service's order and spelling.
    const educationSlot = document.querySelector("template[data-regional-education]");
    if (educationSlot && typeof data.education === "string" && data.education) {
      const fragment = document.createDocumentFragment();
      for (const item of data.education.split(" · ")) {
        if (!item.trim()) continue;
        const line = document.createElement("p");
        line.dataset.regionalEducation = "";
        line.textContent = item.trim();
        fragment.append(line);
      }
      educationSlot.replaceWith(fragment);
    }

    if (data.ledeNote) {
      const lede = document.querySelector(".z-hero .z-lede");
      if (lede && !lede.querySelector("[data-regional-footnote-mark]")) {
        const mark = document.createElement("sup");
        mark.className = "z-fn-mark";
        mark.dataset.regionalFootnoteMark = "";
        mark.setAttribute("aria-hidden", "true");
        mark.textContent = "*";
        (lede.querySelector(".z-sent:last-of-type") || lede).append(mark);
      }
      const holder = document.querySelector(".z-hero .z-s3");
      if (holder && !document.querySelector("[data-regional-footnote]")) {
        const note = document.createElement("p");
        note.className = "z-fn";
        note.dataset.regionalFootnote = "";
        note.dataset.regionalIdentity = "";
        note.setAttribute("role", "note");
        const star = document.createElement("span");
        star.setAttribute("aria-hidden", "true");
        star.textContent = "*";
        note.append(star, document.createTextNode(" " + data.ledeNote));
        holder.append(note);
      }
    }

    const footer = document.querySelector(".z-foot-id");
    if (footer && data.altName && !footer.querySelector("[data-regional-footer-name]")) {
      const line = document.createElement("p");
      line.dataset.regionalFooterName = "";
      line.dataset.regionalIdentity = "";
      line.textContent = `${data.altName} · ${data.location || ""}`;
      footer.append(line);
    }
  }

  function restoreChronology(data) {
    const chronology = document.querySelector("[data-chronology]");
    if (!chronology || typeof data.time !== "string" || typeof data.text !== "string") return;
    if (chronology.querySelector("[data-conditional-profile-credit]")) return;

    const row = document.createElement("div");
    row.className = "z-credit";
    row.dataset.conditionalProfileCredit = "";
    row.dataset.regionalIdentity = "";

    const time = document.createElement("time");
    time.textContent = data.time;
    const copy = document.createElement("p");
    copy.textContent = data.text;
    row.append(time, copy);

    const rows = Array.from(chronology.querySelectorAll(":scope > .z-credit"));
    const next = rows.find((item) => item.querySelector("time")?.textContent?.trim() === "2024");
    if (next) chronology.insertBefore(row, next);
    else chronology.append(row);
  }

  function restoreContexts(data) {
    const records = document.querySelector("#credit-map .contexts-records");
    const record = data.contextRecord;
    if (!records || !record || records.querySelector("[data-regional-context-record]")) return;

    const article = document.createElement("article");
    article.className = "contexts-record";
    article.dataset.regionalContextRecord = "";
    article.dataset.regionalIdentity = "";

    const date = document.createElement("p");
    // A year stays in the monospaced figures; a word is a note in the serif (as built by build_site.py).
    date.className = /\d/.test(record.date || "") ? "contexts-date" : "contexts-date contexts-label";
    date.textContent = record.date || "";

    const main = document.createElement("div");
    main.className = "contexts-record-main";
    const title = document.createElement("h3");
    title.textContent = record.title || "";
    const detail = document.createElement("p");
    detail.className = "contexts-detail";
    detail.textContent = record.detail || "";
    const credit = document.createElement("p");
    credit.className = "contexts-credit";
    const label = document.createElement("span");
    label.textContent = data.contextCreditLabel || "";
    credit.append(label, document.createTextNode(" " + (record.credit || "")));
    main.append(title, detail, credit);
    article.append(date, main);

    const first = records.querySelector(":scope > .contexts-record");
    if (first) first.insertAdjacentElement("afterend", article);
    else records.append(article);
  }

  // The Albatross note (subject and source of the film) is regional: it is appended to
  // the 2024 chronology row on home and to the Albatross record on Credits & contexts.
  function restoreAlbatrossNote(data) {
    const note = data.albatrossNote;
    if (typeof note !== "string" || !note) return;

    const row = Array.from(document.querySelectorAll("[data-chronology] > .z-credit")).find(
      (item) => item.querySelector("time")?.textContent?.trim() === "2024",
    );
    const copy = row?.querySelector("p");
    if (copy && !copy.querySelector("[data-regional-albatross-note]")) {
      const span = document.createElement("span");
      span.dataset.regionalAlbatrossNote = "";
      span.dataset.regionalIdentity = "";
      span.textContent = (/^(zh|zh-hans|ja)$/.test(locale) ? "" : " ") + note;
      copy.append(span);
    }

    const record = Array.from(document.querySelectorAll("#professional-contexts .contexts-record")).find(
      (item) => item.querySelector("h3")?.textContent?.trim() === "Albatross",
    );
    const detail = record?.querySelector(".contexts-detail");
    if (detail && !record.querySelector("[data-regional-albatross-note]")) {
      const line = document.createElement("p");
      line.className = "contexts-detail";
      line.dataset.regionalAlbatrossNote = "";
      line.dataset.regionalIdentity = "";
      line.textContent = note;
      detail.insertAdjacentElement("afterend", line);
    }
  }

  function restoreAbout(data) {
    const paragraph = document.querySelector("#quality .about-section-copy > p:first-child");
    if (!paragraph || typeof data.aboutQualityFirst !== "string" || !data.aboutQualityFirst) return;
    paragraph.dataset.regionalIdentity = "";
    paragraph.textContent = data.aboutQualityFirst;
  }

  function restoreEmailSlots(data) {
    for (const slot of document.querySelectorAll("[data-regional-email]")) {
      const kind = slot.dataset.regionalEmail;
      const address = kind === "mail-assistant" ? data.mailAssistantEmail : data.email;
      if (typeof address !== "string" || !address) continue;

      const link = document.createElement("a");
      link.href = "mailto:" + address;
      link.textContent = slot.dataset.label || address;

      const fragment = document.createDocumentFragment();
      if (slot.dataset.prefix) fragment.append(document.createTextNode(slot.dataset.prefix));
      fragment.append(link);
      slot.replaceWith(fragment);
    }
  }

  function restoreEducationalContext(data) {
    const trainspottingNote = document.querySelector("[data-regional-trainspotting-note]");
    if (
      trainspottingNote &&
      typeof data.trainspottingNote === "string" &&
      data.trainspottingNote
    ) {
      trainspottingNote.textContent = data.trainspottingNote;
      trainspottingNote.dataset.regionalEducation = "";
    }
  }

  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 2500);

  fetch(`${endpoint}?lang=${encodeURIComponent(locale)}`, {
    method: "GET",
    mode: "cors",
    cache: "no-store",
    credentials: "omit",
    referrerPolicy: "no-referrer",
    signal: controller.signal,
  })
    .then((response) => {
      if (response.status === 204) return null;
      if (!response.ok) throw new Error(`regional identity request failed: ${response.status}`);
      return response.json();
    })
    .then(async (data) => {
      if (!data) return;
      await ensureSimplifiedChineseRegionalFont();
      restoreStructuredData(data.altName);
      restoreHome(data);
      restoreChronology(data);
      restoreContexts(data);
      restoreAlbatrossNote(data);
      restoreAbout(data);
      restoreEmailSlots(data);
      restoreEducationalContext(data);
    })
    .catch(() => {
      // Fail closed: CN, unknown geolocation, an unreachable Worker, or a font failure
      // leaves all conditional identity material absent.
    })
    .finally(() => window.clearTimeout(timeout));
})();
