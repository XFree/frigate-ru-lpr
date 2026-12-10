/* Frigate RU LPR Feed Card — fast WebSocket pagination, filters, inline clip modal & quick known-plate add */
(() => {
  const CARD_TAG = "frigate-ru-lpr-feed";

  function esc(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function fmtTs(epochSec) {
    const n = Number(epochSec);
    if (!Number.isFinite(n) || n <= 0) return "—";
    const d = new Date(n * 1000);
    const pad = (x) => String(x).padStart(2, "0");
    return `${pad(d.getDate())}.${pad(d.getMonth() + 1)} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
  }

  class FrigateRuLprFeedCard extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this._config = {
        camera: "camera_street_pole",
        page_size: 12,
        limit: 200,
        title: "События",
      };
      this._hass = null;
      this._state = {
        page: 1,
        pages: 1,
        total: 0,
        totalAll: 0,
        items: [],
        loading: false,
        error: "",
        onlyRecognized: false,
        knownOnly: false,
        fastOnly: false,
        q: "",
        modalClip: null, // { id, plate, ts, spd, known }
        modalCrop: null, // { src, plate }
        modalAdd: null, // { plate, id, name, alias, saving, err }
      };
      this._debounceTimer = null;
      this._lastPlateUpdated = null;
      this._lastKnownUpdated = null;
      this._initialLoaded = false;
      this._boundKeyDown = (e) => {
        if (e.key === "Escape") {
          this._closeModals();
        }
      };
    }

    static getStubConfig() {
      return {
        type: `custom:${CARD_TAG}`,
        camera: "camera_street_pole",
        page_size: 12,
        title: "События",
      };
    }

    setConfig(config) {
      this._config = {
        camera: (config && config.camera) || "camera_street_pole",
        page_size: Math.max(1, Math.min(25, Number((config && config.page_size) || 12))),
        limit: Math.max(12, Math.min(200, Number((config && config.limit) || 200))),
        title: (config && config.title) || "События",
      };
      this._render();
      if (this._hass) {
        this._loadEvents(false);
      }
    }

    getCardSize() {
      return 6;
    }

    getGridOptions() {
      return {
        columns: "full",
        min_columns: 6,
      };
    }

    connectedCallback() {
      window.addEventListener("keydown", this._boundKeyDown);
      if (this._hass && !this._initialLoaded) {
        this._loadEvents(false);
      }
    }

    disconnectedCallback() {
      window.removeEventListener("keydown", this._boundKeyDown);
      if (this._debounceTimer) {
        clearTimeout(this._debounceTimer);
        this._debounceTimer = null;
      }
    }

    set hass(hass) {
      const prevHass = this._hass;
      this._hass = hass;
      if (!hass) return;

      const plateEntity = hass.states["sensor.frigate_ru_lpr_plate"];
      const knownEntity = hass.states["sensor.frigate_ru_lpr_known_plates"];
      const pUpd = plateEntity ? plateEntity.last_updated : null;
      const kUpd = knownEntity ? knownEntity.last_updated : null;

      if (!prevHass || !this._initialLoaded) {
        this._lastPlateUpdated = pUpd;
        this._lastKnownUpdated = kUpd;
        this._initialLoaded = true;
        this._loadEvents(false);
        return;
      }

      const changed =
        (pUpd && pUpd !== this._lastPlateUpdated) ||
        (kUpd && kUpd !== this._lastKnownUpdated);
      this._lastPlateUpdated = pUpd;
      this._lastKnownUpdated = kUpd;

      const noModal =
        !this._state.modalClip && !this._state.modalCrop && !this._state.modalAdd;
      if (changed && this._state.page === 1 && noModal) {
        this._loadEvents(true);
      }
    }

    async _loadEvents(refresh = false) {
      if (!this._hass) return;
      this._state.loading = true;
      this._state.error = "";
      this._render();

      const msg = {
        type: "frigate_ru_lpr/events",
        camera: this._config.camera,
        page: this._state.page,
        page_size: this._config.page_size,
        limit: this._config.limit,
        only_recognized: this._state.onlyRecognized,
        known_only: this._state.knownOnly,
        q: this._state.q.trim(),
        refresh: Boolean(refresh),
      };
      if (this._state.fastOnly) {
        msg.min_speed = 50;
      }

      try {
        const res = await this._hass.callWS(msg);
        this._state.items = Array.isArray(res && res.items) ? res.items : [];
        this._state.total = Number((res && res.total) || 0);
        this._state.totalAll = Number((res && res.total_all) || this._state.total);
        this._state.pages = Math.max(1, Number((res && res.pages) || 1));
        this._state.page = Math.max(
          1,
          Math.min(this._state.pages, Number((res && res.page) || this._state.page))
        );
      } catch (err) {
        this._state.error = (err && err.message) || "Ошибка загрузки событий";
      } finally {
        this._state.loading = false;
        this._render();
      }
    }

    _closeModals() {
      if (!this._state.modalClip && !this._state.modalCrop && !this._state.modalAdd) {
        return;
      }
      this._state.modalClip = null;
      this._state.modalCrop = null;
      this._state.modalAdd = null;
      this._render();
    }

    async _saveKnownVehicle() {
      const m = this._state.modalAdd;
      if (!m || !this._hass) return;
      const vid = (m.id || "").trim();
      const plates = (m.plate || "").trim();
      if (!vid || !plates) {
        m.err = "Укажите ID и номер";
        this._render();
        return;
      }
      m.saving = true;
      m.err = "";
      this._render();
      try {
        await this._hass.callWS({
          type: "frigate_ru_lpr/known_plates/upsert",
          id: vid,
          plates,
          name: (m.name || "").trim(),
          alias: (m.alias || "").trim(),
        });
        this._state.modalAdd = null;
        await this._loadEvents(true);
      } catch (err) {
        m.saving = false;
        m.err = (err && err.message) || "Ошибка сохранения";
        this._render();
      }
    }

    _bindEvents() {
      const root = this.shadowRoot;
      if (!root) return;

      const searchEl = root.querySelector("#lpr-search");
      if (searchEl) {
        searchEl.addEventListener("input", (e) => {
          this._state.q = e.target.value || "";
          if (this._debounceTimer) clearTimeout(this._debounceTimer);
          this._debounceTimer = setTimeout(() => {
            this._state.page = 1;
            this._loadEvents(false);
          }, 260);
        });
      }

      const clearBtn = root.querySelector("#lpr-clear-q");
      if (clearBtn) {
        clearBtn.addEventListener("click", () => {
          this._state.q = "";
          this._state.page = 1;
          this._loadEvents(false);
        });
      }

      root.querySelectorAll("[data-filter]").forEach((el) => {
        el.addEventListener("click", () => {
          const key = el.getAttribute("data-filter");
          this._state[key] = !this._state[key];
          this._state.page = 1;
          this._loadEvents(false);
        });
      });

      const refreshBtn = root.querySelector("#lpr-refresh");
      if (refreshBtn) {
        refreshBtn.addEventListener("click", () => this._loadEvents(true));
      }

      const prevBtn = root.querySelector("#lpr-prev");
      if (prevBtn) {
        prevBtn.addEventListener("click", () => {
          if (this._state.page > 1) {
            this._state.page -= 1;
            this._loadEvents(false);
          }
        });
      }

      const nextBtn = root.querySelector("#lpr-next");
      if (nextBtn) {
        nextBtn.addEventListener("click", () => {
          if (this._state.page < this._state.pages) {
            this._state.page += 1;
            this._loadEvents(false);
          }
        });
      }

      root.querySelectorAll("[data-clip-idx]").forEach((el) => {
        el.addEventListener("click", (e) => {
          e.preventDefault();
          const idx = Number(el.getAttribute("data-clip-idx"));
          const item = this._state.items[idx];
          if (!item) return;
          this._state.modalClip = item;
          this._render();
        });
      });

      root.querySelectorAll("[data-crop-idx]").forEach((el) => {
        el.addEventListener("click", (e) => {
          e.preventDefault();
          const idx = Number(el.getAttribute("data-crop-idx"));
          const item = this._state.items[idx];
          if (!item) return;
          const cam = item.camera || this._config.camera;
          this._state.modalCrop = {
            src: `/api/frigate_ru_lpr/crop/${encodeURIComponent(cam)}/${encodeURIComponent(item.id)}/plate_0.jpg`,
            plate: item.plate || "",
            known: item.known_label || "",
          };
          this._render();
        });
      });

      root.querySelectorAll("[data-add-plate]").forEach((el) => {
        el.addEventListener("click", (e) => {
          e.stopPropagation();
          const plate = el.getAttribute("data-add-plate") || "";
          const slug = plate.toLowerCase().replace(/[^a-z0-9]+/g, "");
          this._state.modalAdd = {
            plate,
            id: `car_${slug}`,
            name: "",
            alias: "",
            saving: false,
            err: "",
          };
          this._render();
        });
      });

      const backdrop = root.querySelector(".modal-backdrop");
      if (backdrop) {
        backdrop.addEventListener("click", (e) => {
          if (e.target === backdrop) this._closeModals();
        });
      }
      root.querySelectorAll("[data-close-modal]").forEach((el) => {
        el.addEventListener("click", () => this._closeModals());
      });

      const saveBtn = root.querySelector("#modal-add-save");
      if (saveBtn) {
        ["id", "plate", "name", "alias"].forEach((k) => {
          const inp = root.querySelector(`#add-${k}`);
          if (inp && this._state.modalAdd) {
            inp.addEventListener("input", (e) => {
              this._state.modalAdd[k] = e.target.value;
            });
          }
        });
        saveBtn.addEventListener("click", () => this._saveKnownVehicle());
      }
    }

    _render() {
      const s = this._state;
      const start = s.total === 0 ? 0 : (s.page - 1) * this._config.page_size + 1;
      const end = Math.min(s.page * this._config.page_size, s.total);
      const countText =
        s.total !== s.totalAll
          ? `${start}–${end} из ${s.total} (всего ${s.totalAll})`
          : s.total > 0
          ? `${start}–${end} из ${s.total}`
          : "0 событий";

      const cardsHtml = s.items
        .map((item, idx) => {
          const cam = item.camera || this._config.camera;
          const eid = item.id || "";
          const frigSnap = `/api/frigate/notifications/${encodeURIComponent(eid)}/snapshot.jpg?height=480`;
          const winSnap = `/api/frigate_ru_lpr/crop/${encodeURIComponent(cam)}/${encodeURIComponent(eid)}/snapshot.jpg`;
          const primarySnap = item.has_window ? winSnap : frigSnap;
          const cropSrc = `/api/frigate_ru_lpr/crop/${encodeURIComponent(cam)}/${encodeURIComponent(eid)}/plate_0.jpg`;

          const plate = item.plate || "";
          const known = item.known_label || "";
          const extras = Array.isArray(item.extras) ? item.extras.filter(Boolean) : [];
          const cand = !plate && extras.length > 0 ? extras[0] : "";
          const spd = item.average_speed;
          const spdNum = typeof spd === "number" && spd > 0 ? spd : null;
          const spdCls =
            spdNum !== null ? (spdNum >= 65 ? "spd-high" : spdNum >= 50 ? "spd-med" : "") : "";
          const confPct =
            typeof item.confidence === "number" && item.confidence > 0
              ? `${Math.round(item.confidence * 100)}%`
              : "";

          return `
            <article class="ev-card ${known ? "ev-known" : ""}">
              <a class="thumb-wrap" href="/api/frigate/notifications/${esc(eid)}/clip.mp4" data-clip-idx="${idx}" title="Смотреть видео">
                <img
                  src="${esc(primarySnap)}"
                  onerror="if(this.dataset.fb)return;this.dataset.fb='1';this.src='${esc(frigSnap)}';"
                  alt="${esc(eid)}"
                  loading="lazy"
                />
                <span class="play-badge" aria-hidden="true">▶</span>
              </a>
              <div class="ev-body">
                <div class="plate-row">
                  ${
                    plate
                      ? `<span class="plate-pill">${esc(plate)}</span>${
                          known
                            ? `<span class="known-chip">${esc(known)}</span>`
                            : `<button class="add-btn" type="button" data-add-plate="${esc(plate)}" title="Добавить в справочник">+</button>`
                        }`
                      : `<span class="no-plate">Без номера${
                          cand ? ` <code class="cand">~${esc(cand)}</code>` : ""
                        }</span>`
                  }
                </div>
                <div class="meta-row">
                  <span>${esc(fmtTs(item.start_time))}</span>
                  ${confPct && plate ? `<span class="muted">· ${esc(confPct)}</span>` : ""}
                  ${
                    spdNum !== null
                      ? `<span class="spd ${spdCls}">· <b>${esc(spdNum)} км/ч</b></span>`
                      : ""
                  }
                </div>
                ${
                  plate && item.has_crop !== false
                    ? `<a class="crop-link" href="${esc(cropSrc)}" data-crop-idx="${idx}" title="Увеличить кроп">
                         <img class="crop-img" src="${esc(cropSrc)}" onerror="this.parentElement.style.display='none'" alt="plate" loading="lazy" />
                       </a>`
                    : ""
                }
              </div>
            </article>
          `;
        })
        .join("");

      let modalHtml = "";
      if (s.modalClip) {
        const mc = s.modalClip;
        const clipUrl = `/api/frigate/notifications/${encodeURIComponent(mc.id)}/clip.mp4`;
        modalHtml = `
          <div class="modal-backdrop">
            <div class="modal-box">
              <div class="modal-head">
                <div>
                  <b>${esc(mc.plate || "Проезд без номера")}</b>
                  ${mc.known_label ? `<span class="known-chip">${esc(mc.known_label)}</span>` : ""}
                  <span class="muted">${esc(fmtTs(mc.start_time))}${
          mc.average_speed ? ` · ${esc(mc.average_speed)} км/ч` : ""
        }</span>
                </div>
                <button class="icon-btn" type="button" data-close-modal>✕</button>
              </div>
              <video class="clip-video" controls autoplay playsinline src="${esc(clipUrl)}"></video>
              <div class="modal-foot">
                <a class="pill-link" href="${esc(clipUrl)}" target="_blank" rel="noopener">Открыть MP4 в новой вкладке ↗</a>
                <button class="pill-btn" type="button" data-close-modal>Закрыть</button>
              </div>
            </div>
          </div>
        `;
      } else if (s.modalCrop) {
        modalHtml = `
          <div class="modal-backdrop">
            <div class="modal-box modal-box-sm">
              <div class="modal-head">
                <div><b>${esc(s.modalCrop.plate)}</b> ${
          s.modalCrop.known ? `<span class="known-chip">${esc(s.modalCrop.known)}</span>` : ""
        }</div>
                <button class="icon-btn" type="button" data-close-modal>✕</button>
              </div>
              <img class="crop-zoom" src="${esc(s.modalCrop.src)}" alt="plate" />
            </div>
          </div>
        `;
      } else if (s.modalAdd) {
        const ma = s.modalAdd;
        modalHtml = `
          <div class="modal-backdrop">
            <div class="modal-box modal-box-sm">
              <div class="modal-head">
                <b>Добавить в справочник</b>
                <button class="icon-btn" type="button" data-close-modal>✕</button>
              </div>
              <div class="form-grid">
                <label>ID записи<input id="add-id" type="text" value="${esc(ma.id)}" /></label>
                <label>Номер(а)<input id="add-plate" type="text" value="${esc(ma.plate)}" /></label>
                <label>Название авто<input id="add-name" type="text" value="${esc(ma.name)}" placeholder="Например: Chery Tiggo" /></label>
                <label>Алиас (озвучка)<input id="add-alias" type="text" value="${esc(ma.alias)}" placeholder="Например: Сосед" /></label>
                ${ma.err ? `<div class="err-msg">${esc(ma.err)}</div>` : ""}
              </div>
              <div class="modal-foot">
                <button class="pill-btn" type="button" data-close-modal>Отмена</button>
                <button class="pill-btn primary" id="modal-add-save" type="button" ${
                  ma.saving ? "disabled" : ""
                }>${ma.saving ? "Сохранение..." : "Сохранить"}</button>
              </div>
            </div>
          </div>
        `;
      }

      const activeInput = this.shadowRoot && this.shadowRoot.activeElement;
      const wasSearchFocused = activeInput && activeInput.id === "lpr-search";
      const selStart = wasSearchFocused ? activeInput.selectionStart : null;

      this.shadowRoot.innerHTML = `
        <style>
          :host {
            display: block;
          }
          ha-card {
            padding: 14px;
            overflow: hidden;
          }
          .toolbar {
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
            margin-bottom: 10px;
          }
          .title-wrap {
            display: flex;
            align-items: baseline;
            gap: 8px;
          }
          .title {
            font-size: 1.15em;
            font-weight: 600;
          }
          .counter {
            font-size: 0.85em;
            color: var(--secondary-text-color);
          }
          .controls {
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            gap: 6px;
          }
          .search-wrap {
            position: relative;
            display: flex;
            align-items: center;
          }
          .search-wrap input {
            padding: 6px 26px 6px 10px;
            border-radius: 18px;
            border: 1px solid var(--divider-color, rgba(128,128,128,.35));
            background: var(--secondary-background-color, rgba(128,128,128,.08));
            color: var(--primary-text-color);
            font-size: 0.88em;
            width: 170px;
            outline: none;
          }
          .search-wrap input:focus {
            border-color: var(--primary-color);
          }
          .clear-q {
            position: absolute;
            right: 6px;
            background: none;
            border: none;
            color: var(--secondary-text-color);
            cursor: pointer;
            font-size: 13px;
            padding: 2px 4px;
          }
          .pill-btn, .pill-link {
            border: 1px solid var(--divider-color, rgba(128,128,128,.35));
            background: var(--secondary-background-color, rgba(128,128,128,.08));
            color: var(--primary-text-color);
            border-radius: 18px;
            padding: 5px 11px;
            font-size: 0.84em;
            cursor: pointer;
            text-decoration: none;
            line-height: 1.3;
          }
          .pill-btn.active, .pill-btn.primary {
            background: var(--primary-color);
            border-color: var(--primary-color);
            color: var(--text-primary-color, #fff);
            font-weight: 500;
          }
          .pill-btn:disabled {
            opacity: 0.4;
            cursor: default;
          }
          .pager {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            margin-left: 2px;
          }
          .page-num {
            font-size: 0.86em;
            font-weight: 600;
            min-width: 44px;
            text-align: center;
          }
          .grid {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(195px, 1fr));
            gap: 10px;
          }
          @media (max-width: 520px) {
            ha-card {
              padding: 10px;
            }
            .search-wrap input {
              width: 145px;
            }
            .grid {
              grid-template-columns: repeat(2, minmax(0, 1fr));
              gap: 8px;
            }
          }
          .ev-card {
            border: 1px solid var(--divider-color, rgba(128,128,128,.28));
            border-radius: 12px;
            overflow: hidden;
            background: var(--card-background-color);
            display: flex;
            flex-direction: column;
          }
          .ev-card.ev-known {
            border: 2px solid rgba(46, 160, 120, 0.8);
          }
          .thumb-wrap {
            position: relative;
            display: block;
            width: 100%;
            aspect-ratio: 16 / 10;
            background: #111;
            overflow: hidden;
          }
          .thumb-wrap img {
            width: 100%;
            height: 100%;
            object-fit: cover;
            display: block;
          }
          .play-badge {
            position: absolute;
            right: 6px;
            bottom: 6px;
            width: 24px;
            height: 24px;
            border-radius: 50%;
            background: rgba(0, 0, 0, 0.58);
            color: #fff;
            font-size: 11px;
            display: flex;
            align-items: center;
            justify-content: center;
            pointer-events: none;
          }
          .ev-body {
            padding: 8px 9px 9px;
            display: flex;
            flex-direction: column;
            gap: 5px;
          }
          .plate-row {
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            gap: 5px;
            min-height: 24px;
          }
          .plate-pill {
            display: inline-block;
            padding: 2px 7px;
            border-radius: 6px;
            border: 1.5px solid var(--divider-color, rgba(128,128,128,.55));
            background: var(--secondary-background-color, rgba(128,128,128,.08));
            font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
            font-weight: 700;
            font-size: 0.96em;
            letter-spacing: 0.03em;
          }
          .known-chip {
            font-size: 0.8em;
            font-weight: 600;
            color: #2ea078;
          }
          .add-btn {
            border: 1px solid var(--divider-color, rgba(128,128,128,.45));
            background: transparent;
            color: var(--secondary-text-color);
            border-radius: 50%;
            width: 22px;
            height: 22px;
            font-size: 14px;
            line-height: 1;
            cursor: pointer;
            padding: 0;
            margin-left: auto;
          }
          .add-btn:hover {
            border-color: var(--primary-color);
            color: var(--primary-color);
          }
          .no-plate {
            font-size: 0.84em;
            font-style: italic;
            color: var(--secondary-text-color);
          }
          .cand {
            font-style: normal;
            font-family: ui-monospace, monospace;
            padding: 1px 4px;
            border-radius: 4px;
            background: var(--secondary-background-color, rgba(128,128,128,.12));
          }
          .meta-row {
            font-size: 0.76em;
            color: var(--secondary-text-color);
            display: flex;
            flex-wrap: wrap;
            gap: 4px;
          }
          .spd {
            color: var(--primary-text-color);
          }
          .spd.spd-med {
            color: #fb8c00;
          }
          .spd.spd-high {
            color: #e53935;
          }
          .crop-link {
            display: inline-block;
            margin-top: 2px;
          }
          .crop-img {
            max-height: 36px;
            max-width: 100%;
            width: auto;
            border-radius: 5px;
            border: 1px solid var(--divider-color, rgba(128,128,128,.35));
            background: #111;
            display: block;
          }
          .empty, .err-msg {
            padding: 16px;
            text-align: center;
            color: var(--secondary-text-color);
          }
          .err-msg {
            color: #e53935;
            padding: 6px 0;
            text-align: left;
          }
          .muted {
            color: var(--secondary-text-color);
            font-size: 0.88em;
          }
          .modal-backdrop {
            position: fixed;
            inset: 0;
            z-index: 999;
            background: rgba(0, 0, 0, 0.72);
            display: flex;
            align-items: center;
            justify-content: center;
            padding: 16px;
          }
          .modal-box {
            background: var(--card-background-color, #fff);
            color: var(--primary-text-color);
            border-radius: 14px;
            width: min(760px, 100%);
            padding: 14px;
            box-shadow: 0 10px 32px rgba(0,0,0,.35);
            display: flex;
            flex-direction: column;
            gap: 10px;
          }
          .modal-box-sm {
            width: min(420px, 100%);
          }
          .modal-head {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 10px;
          }
          .icon-btn {
            background: none;
            border: none;
            font-size: 18px;
            cursor: pointer;
            color: var(--secondary-text-color);
            padding: 4px 8px;
          }
          .clip-video {
            width: 100%;
            max-height: 70vh;
            border-radius: 8px;
            background: #000;
          }
          .crop-zoom {
            width: 100%;
            max-height: 220px;
            object-fit: contain;
            background: #111;
            border-radius: 8px;
          }
          .modal-foot {
            display: flex;
            justify-content: flex-end;
            align-items: center;
            gap: 8px;
            flex-wrap: wrap;
          }
          .form-grid {
            display: flex;
            flex-direction: column;
            gap: 8px;
          }
          .form-grid label {
            display: flex;
            flex-direction: column;
            gap: 4px;
            font-size: 0.86em;
            color: var(--secondary-text-color);
          }
          .form-grid input {
            padding: 8px 10px;
            border-radius: 8px;
            border: 1px solid var(--divider-color, rgba(128,128,128,.35));
            background: var(--secondary-background-color, rgba(128,128,128,.08));
            color: var(--primary-text-color);
            font-size: 1em;
          }
        </style>
        <ha-card>
          <div class="toolbar">
            <div class="title-wrap">
              <span class="title">${esc(this._config.title)}</span>
              <span class="counter">${esc(countText)}${s.loading ? " · …" : ""}</span>
            </div>
            <div class="controls">
              <div class="search-wrap">
                <input id="lpr-search" type="search" value="${esc(s.q)}" placeholder="Поиск номера..." />
                ${s.q ? `<button class="clear-q" id="lpr-clear-q" type="button">✕</button>` : ""}
              </div>
              <button class="pill-btn ${s.onlyRecognized ? "active" : ""}" data-filter="onlyRecognized" type="button">С номером</button>
              <button class="pill-btn ${s.knownOnly ? "active" : ""}" data-filter="knownOnly" type="button">Свои</button>
              <button class="pill-btn ${s.fastOnly ? "active" : ""}" data-filter="fastOnly" type="button">≥50 км/ч</button>
              <button class="pill-btn" id="lpr-refresh" type="button" title="Обновить">↻</button>
              <div class="pager">
                <button class="pill-btn" id="lpr-prev" type="button" ${s.page <= 1 ? "disabled" : ""}>◀</button>
                <span class="page-num">${s.page}/${s.pages}</span>
                <button class="pill-btn" id="lpr-next" type="button" ${s.page >= s.pages ? "disabled" : ""}>▶</button>
              </div>
            </div>
          </div>
          ${s.error ? `<div class="err-msg">${esc(s.error)}</div>` : ""}
          ${
            s.items.length === 0 && !s.loading
              ? `<div class="empty">Нет событий по выбранному фильтру.</div>`
              : `<div class="grid">${cardsHtml}</div>`
          }
        </ha-card>
        ${modalHtml}
      `;

      this._bindEvents();
      if (wasSearchFocused) {
        const newSearch = this.shadowRoot.querySelector("#lpr-search");
        if (newSearch) {
          newSearch.focus();
          if (selStart !== null) {
            try {
              newSearch.setSelectionRange(selStart, selStart);
            } catch (_) {}
          }
        }
      }
    }
  }

  if (!customElements.get(CARD_TAG)) {
    customElements.define(CARD_TAG, FrigateRuLprFeedCard);
  }
  window.customCards = window.customCards || [];
  if (!window.customCards.some((c) => c.type === CARD_TAG)) {
    window.customCards.push({
      type: CARD_TAG,
      name: "Frigate RU LPR Feed",
      description: "Fast paginated license plate feed with filters, inline video, and known-vehicle add.",
    });
  }
})();
