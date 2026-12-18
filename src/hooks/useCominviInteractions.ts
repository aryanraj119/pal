import { useEffect } from "react";
import mineralFrames from "../data/mineralFrames.json";

const MINERALS_COUNT = 5;

export function useCominviInteractions(routeKey: string = "/") {
  useEffect(() => {
    const html = document.documentElement;
    const pageWrap = document.querySelector<HTMLElement>(".page-wrap");
    if (!pageWrap) return;

    pageWrap.scrollTo({ top: 0 });
    html.setAttribute("data-menu-open", "false");

    // 1. Navbar Menu Open / Close & Label swap ("Menu" -> "Close")
    const menuBtn = document.querySelector<HTMLButtonElement>("button.is-menu");
    const menuLabelSpans = document.querySelectorAll<HTMLElement>(".is-menu_label-inner .is-label.is-menu");
    if (menuLabelSpans.length >= 2) {
      menuLabelSpans[1].textContent = "Close";
    }

    const setMenuOpen = (open: boolean) => {
      html.setAttribute("data-menu-open", open ? "true" : "false");
      if (menuBtn) {
        menuBtn.setAttribute("aria-expanded", open ? "true" : "false");
        menuBtn.setAttribute("aria-label", open ? "close menu" : "open menu");
      }
    };

    const handleMenuToggle = (e: Event) => {
      e.preventDefault();
      e.stopPropagation();
      const isOpen = html.getAttribute("data-menu-open") === "true";
      setMenuOpen(!isOpen);
    };

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && html.getAttribute("data-menu-open") === "true") {
        setMenuOpen(false);
      }
    };

    menuBtn?.addEventListener("click", handleMenuToggle);
    window.addEventListener("keydown", handleKeyDown);

    // 2. Hero Intro Video Playback (graceful overlay above picture-01.webp fallback)
    const introVideo = document.querySelector<HTMLVideoElement>('[data-cominvi-hero-intro-video="true"]');
    if (introVideo) {
      const showVideo = () => {
        introVideo.style.opacity = "1";
        introVideo.style.visibility = "visible";
        introVideo.style.transition = "opacity 0.5s ease";
      };
      const hideVideo = () => {
        introVideo.style.opacity = "0";
        introVideo.style.visibility = "hidden";
      };
      introVideo.addEventListener("playing", showVideo);
      introVideo.addEventListener("ended", hideVideo);
      introVideo.addEventListener("error", hideVideo);
      introVideo.play().catch(() => {
        hideVideo();
      });
    }

    // 3. Services & Team Interactive Viewers + Card Hover
    const setupInteractiveCards = (
      sectionSelector: string,
      cardSelector: string,
      hasExpandableDesc: boolean
    ) => {
      const section = document.querySelector<HTMLElement>(sectionSelector);
      if (!section) return () => {};
      const cards = Array.from(section.querySelectorAll<HTMLElement>(cardSelector));
      const images = Array.from(section.querySelectorAll<HTMLElement>(".services-viewer .service-image"));

      // Show first service/team image softly behind or only on hover; match live viewer behavior:
      let activeIdx = -1;
      const activate = (idx: number) => {
        activeIdx = idx;
        cards.forEach((card, i) => {
          const isActive = i === idx;
          card.classList.toggle("is-card-active", isActive);
          if (hasExpandableDesc) {
            const desc = card.querySelector<HTMLElement>(".desc");
            const p = desc?.querySelector<HTMLElement>("p");
            if (desc && p) {
              const h = p.scrollHeight || 68;
              card.style.setProperty("--desc-height", `${h}px`);
              card.style.setProperty("--desc-shift", `-${h + 14}px`);
            }
          }
        });
        images.forEach((img, i) => {
          img.classList.toggle("is-visible", i === idx);
        });
      };

      const clearActive = () => {
        if (activeIdx !== -1) activate(-1);
      };

      const cleanups: Array<() => void> = [];
      cards.forEach((card, idx) => {
        const onEnter = () => activate(idx);
        const onLeave = () => clearActive();
        card.addEventListener("mouseenter", onEnter);
        card.addEventListener("focus", onEnter);
        card.addEventListener("mouseleave", onLeave);
        card.addEventListener("blur", onLeave);
        cleanups.push(() => {
          card.removeEventListener("mouseenter", onEnter);
          card.removeEventListener("focus", onEnter);
          card.removeEventListener("mouseleave", onLeave);
          card.removeEventListener("blur", onLeave);
        });
      });

      return () => cleanups.forEach((fn) => fn());
    };

    const cleanupServices = setupInteractiveCards(".section_services", ".service-card", true);
    const cleanupTeams = setupInteractiveCards(".section_teams", ".team-card", false);

    // 4. Mobile Machine Card Accordion Toggle (<= 991px)
    const machineCards = Array.from(document.querySelectorAll<HTMLElement>(".machine-card"));
    const machineCleanups: Array<() => void> = [];
    machineCards.forEach((card) => {
      const onClick = () => {
        if (window.innerWidth > 991) return;
        const wasOpen = card.classList.contains("is-open");
        machineCards.forEach((c) => c.classList.remove("is-open"));
        if (!wasOpen) card.classList.add("is-open");
      };
      card.addEventListener("click", onClick);
      machineCleanups.push(() => card.removeEventListener("click", onClick));
    });

    // 5. Testimonials 01 / 02 Toggle
    const toggleContainer = document.querySelector<HTMLElement>(".testimonials .toggle");
    const toggleOptions = Array.from(document.querySelectorAll<HTMLElement>(".testimonials .toggle-option"));
    const toggleIds = Array.from(document.querySelectorAll<HTMLElement>(".testimonials .toggle-id"));
    const toggleIndicator = document.querySelector<HTMLElement>(".testimonials .toggle-indicator");
    const testimonials = Array.from(document.querySelectorAll<HTMLElement>(".testimonials .testimonial"));

    const switchTestimonial = (index: number) => {
      toggleIds.forEach((el, i) => el.classList.toggle("is-active", i === index));
      if (toggleIndicator) {
        toggleIndicator.style.transform = index === 0 ? "translate(0px, 0px)" : "translate(2.375em, 0px)";
      }
      testimonials.forEach((el, i) => {
        const isActive = i === index;
        el.classList.toggle("is-active", isActive);
        el.style.opacity = isActive ? "1" : "0";
      });
    };

    const toggleCleanups: Array<() => void> = [];
    if (toggleContainer && toggleOptions.length >= 2) {
      toggleOptions.forEach((opt, i) => {
        const onClick = () => switchTestimonial(i);
        opt.addEventListener("click", onClick);
        toggleCleanups.push(() => opt.removeEventListener("click", onClick));
      });
    }

    // 6. Scroll-driven Animations (Text Reveal tr="1", Technology fill, Minerals stage + scrub, Partners 3D Cylinder)
    const trParagraphs = Array.from(document.querySelectorAll<HTMLElement>('p[tr="1"]')).map((el) => ({
      el,
      chars: Array.from(el.querySelectorAll<HTMLElement>(".char")),
    }));

    const techSection = document.querySelector<HTMLElement>(".section_technology");
    const overlayGradients = Array.from(document.querySelectorAll<HTMLElement>(".section_technology .overlay-gradient"));
    const eyebrowWords = Array.from(document.querySelectorAll<HTMLElement>(".section_technology .eyebrow-word"));

    const mineralsStage = document.querySelector<HTMLElement>(".minerals-stage");
    const mineralNames = Array.from(document.querySelectorAll<HTMLElement>(".minerals-names .body-xl"));
    const mineralCircle2 = document.querySelector<HTMLElement>(".circle.is-2");
    const mineralImg = document.querySelector<HTMLImageElement>(".minerals_canvas");
    const eyebrowSliders = Array.from(document.querySelectorAll<HTMLElement>(".eyebrow-slider"));

    const partnersPinSpacer = document.querySelector<HTMLElement>(".section_partners .pin-spacer");
    const partnerWrapper = document.querySelector<HTMLElement>(".section_partners .pin-spacer .cylindar__text__wrapper");
    const partnerItems = partnerWrapper
      ? Array.from(partnerWrapper.querySelectorAll<HTMLElement>(".cylindar__text__item"))
      : [];

    const nextBg = document.querySelector<HTMLElement>(".section_next .next_background");
    const nextSection = document.querySelector<HTMLElement>(".section_next");

    // Preload a stride of 40 mineral frames once user scrolls near Minerals
    let framesPreloaded = false;
    const loadedFrames = new Map<number, string>();
    const preloadKeyframeUrls = () => {
      if (framesPreloaded) return;
      framesPreloaded = true;
      const total = mineralFrames.length;
      for (let i = 0; i < total; i += 12) {
        const idx = i;
        const img = new Image();
        img.onload = () => loadedFrames.set(idx, mineralFrames[idx]);
        img.src = mineralFrames[idx];
      }
    };

    const clamp = (val: number, min: number, max: number) => Math.max(min, Math.min(max, val));

    // Mineral click navigation inside stage
    const mineralCleanups: Array<() => void> = [];
    mineralNames.forEach((nameEl, idx) => {
      nameEl.style.pointerEvents = "auto";
      nameEl.style.cursor = "pointer";
      const onClick = () => {
        if (!mineralsStage) return;
        const wrapRect = pageWrap.getBoundingClientRect();
        const stageRect = mineralsStage.getBoundingClientRect();
        const stageTopInWrap = stageRect.top - wrapRect.top + pageWrap.scrollTop;
        const scrollable = Math.max(1, mineralsStage.offsetHeight - pageWrap.clientHeight);
        const targetRatio = idx / (MINERALS_COUNT - 1);
        pageWrap.scrollTo({
          top: stageTopInWrap + targetRatio * scrollable,
          behavior: "smooth",
        });
      };
      nameEl.addEventListener("click", onClick);
      mineralCleanups.push(() => nameEl.removeEventListener("click", onClick));
    });

    const updateScrollEffects = () => {
      const vh = window.innerHeight || 900;

      // A. Character opacity reveals for [tr="1"]
      for (const item of trParagraphs) {
        const rect = item.el.getBoundingClientRect();
        // Progress 0 when top enters 92% vh, 1 when bottom/center reaches 58% vh
        const start = vh * 0.92;
        const end = vh * 0.42;
        const progress = clamp((start - rect.top) / (start - end), 0, 1);
        const total = item.chars.length;
        for (let i = 0; i < total; i++) {
          const charThreshold = i / Math.max(1, total);
          const charProg = clamp((progress - charThreshold * 0.65) / 0.35, 0, 1);
          const op = (0.2 + 0.8 * charProg).toFixed(3);
          item.chars[i].style.opacity = op;
        }
      }

      // B. Technology text fill + "for underground performance" reveal
      if (techSection) {
        const rect = techSection.getBoundingClientRect();
        const fillProgress = clamp((vh * 0.85 - rect.top) / (vh * 0.55), 0, 1);
        const pct = `${(fillProgress * 100).toFixed(1)}%`;
        overlayGradients.forEach((g) => {
          g.style.width = pct;
        });
        const wordProg = clamp((vh * 0.82 - rect.top) / (vh * 0.35), 0, 1);
        eyebrowWords.forEach((w, idx) => {
          const local = clamp((wordProg - idx * 0.12) / 0.65, 0, 1);
          const y = ((1 - local) * 100).toFixed(1);
          const rot = ((1 - local) * 70).toFixed(1);
          w.style.transform = `translate(0%, ${y}%) rotate(${rot}deg)`;
        });
      }

      // C. Minerals sticky stage scrubbing
      if (mineralsStage) {
        const rect = mineralsStage.getBoundingClientRect();
        if (rect.top < vh * 1.5 && rect.bottom > -vh) {
          preloadKeyframeUrls();
        }
        const scrollable = Math.max(1, mineralsStage.offsetHeight - vh);
        const progress = clamp(-rect.top / scrollable, 0, 1);
        const activeMineral = Math.min(MINERALS_COUNT - 1, Math.floor(progress * MINERALS_COUNT));

        mineralNames.forEach((el, idx) => {
          const active = idx === activeMineral;
          el.classList.toggle("is-active", active);
          el.classList.toggle("is-o-15", !active);
        });

        if (mineralCircle2) {
          mineralCircle2.style.setProperty("--angle", `${(progress * 360).toFixed(1)}deg`);
        }

        eyebrowSliders.forEach((slider) => {
          const firstChild = slider.firstElementChild as HTMLElement | null;
          const stepH = firstChild ? firstChild.offsetHeight || 12 : 12;
          slider.style.transform = `translateY(-${activeMineral * stepH}px)`;
          slider.style.transition = "transform 0.35s cubic-bezier(0.5, 0, 0, 1)";
        });

        if (mineralImg && mineralFrames.length > 0 && rect.top <= 0 && rect.bottom >= vh * 0.5) {
          const targetFrame = Math.min(mineralFrames.length - 1, Math.floor(progress * (mineralFrames.length - 1)));
          // Find nearest preloaded keyframe
          const quantized = Math.round(targetFrame / 12) * 12;
          const cachedUrl = loadedFrames.get(clamp(quantized, 0, mineralFrames.length - 12));
          if (cachedUrl && mineralImg.src !== cachedUrl) {
            mineralImg.src = cachedUrl;
          }
        }
      }

      // D. Partners 3D Cylinder Scroll
      if (partnersPinSpacer && partnerWrapper && partnerItems.length > 0) {
        const rect = partnersPinSpacer.getBoundingClientRect();
        const scrollable = Math.max(1, partnersPinSpacer.offsetHeight - vh);
        const progress = clamp(-rect.top / scrollable, 0, 1);
        const stepDeg = 11.5385;
        const maxAngle = (partnerItems.length - 1) * stepDeg;
        const currentRotX = progress * maxAngle;
        const radius = window.innerWidth <= 767 ? 210 : 360;

        let bestIdx = 0;
        let bestDiff = Infinity;
        partnerItems.forEach((item, i) => {
          const itemAngleDeg = currentRotX - i * stepDeg;
          const diff = Math.abs(itemAngleDeg);
          if (diff < bestDiff) {
            bestDiff = diff;
            bestIdx = i;
          }
          const rad = (itemAngleDeg * Math.PI) / 180;
          const y = (-Math.sin(rad) * radius).toFixed(2);
          const z = (Math.cos(rad) * radius).toFixed(2);
          item.style.transform = `translate3d(-50%, -50%, 0px) translate3d(0px, ${y}px, ${z}px) rotateX(${itemAngleDeg.toFixed(4)}deg)`;
          const span = item.querySelector<HTMLElement>(".body-xl");
          if (span) {
            const isFront = diff < stepDeg * 0.5;
            span.classList.toggle("is-active", isFront);
            span.classList.toggle("is-o-20", !isFront);
          }
        });
        // Ensure exact single front highlight
        partnerItems.forEach((item, i) => {
          const span = item.querySelector<HTMLElement>(".body-xl");
          if (span) {
            span.classList.toggle("is-active", i === bestIdx);
            span.classList.toggle("is-o-20", i !== bestIdx);
          }
        });
      }

      // E. Next Section subtle background parallax
      if (nextSection && nextBg) {
        const rect = nextSection.getBoundingClientRect();
        if (rect.top < vh && rect.bottom > 0) {
          const p = clamp((vh - rect.top) / (vh + rect.height), 0, 1);
          const y = (40 * (1 - p)).toFixed(1);
          const sc = (1.2 - 0.12 * p).toFixed(3);
          nextBg.style.transform = `translate(0px, ${y}px) scale(${sc}, ${sc})`;
        }
      }
    };

    let rafId = 0;
    const onScroll = () => {
      if (rafId) return;
      rafId = requestAnimationFrame(() => {
        rafId = 0;
        updateScrollEffects();
      });
    };

    pageWrap.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll, { passive: true });
    updateScrollEffects();

    return () => {
      menuBtn?.removeEventListener("click", handleMenuToggle);
      window.removeEventListener("keydown", handleKeyDown);
      cleanupServices();
      cleanupTeams();
      machineCleanups.forEach((fn) => fn());
      toggleCleanups.forEach((fn) => fn());
      mineralCleanups.forEach((fn) => fn());
      pageWrap.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
      if (rafId) cancelAnimationFrame(rafId);
    };
  }, [routeKey]);
}
